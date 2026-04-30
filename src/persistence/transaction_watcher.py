"""MongoDB change-stream watcher for Financial Intelligence transactions."""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Callable
from time import sleep
from typing import Any

from pymongo.errors import PyMongoError

from src import config
from src.agent.finint_agent import classify_transaction
from src.persistence import transaction_store
from src.persistence.client import get_db

logger = logging.getLogger(__name__)


class TransactionWatcher:
    def __init__(
        self,
        stop_event: threading.Event,
        max_workers: int = 4,
        alert_callback: Callable[[str], None] | None = None,
    ) -> None:
        self.stop_event = stop_event
        self.max_workers = max_workers
        self.alert_callback = alert_callback
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="finint")
        self._alerted_keys: set[str] = set()
        self._alert_lock = threading.Lock()

    def run(self) -> None:
        logger.info("Starting Financial Intelligence transaction watcher.")
        while not self.stop_event.is_set():
            try:
                self._watch()
            except PyMongoError:
                logger.exception("Transaction change stream failed; retrying shortly.")
                self.stop_event.wait(timeout=2)
            except Exception:
                logger.exception("Transaction watcher failed unexpectedly; retrying shortly.")
                self.stop_event.wait(timeout=2)
        self._executor.shutdown(wait=False, cancel_futures=True)
        logger.info("Financial Intelligence transaction watcher stopped.")

    def _watch(self) -> None:
        collection = get_db()[config.MONGO_COLLECTION_TRANSACTIONS]
        kwargs: dict[str, Any] = {"max_await_time_ms": 1000}
        resume_token = self._get_resume_token()
        if resume_token:
            kwargs["resume_after"] = resume_token

        pipeline = [
            {
                "$match": {
                    "operationType": {"$in": ["insert", "update", "replace"]},
                }
            }
        ]
        with collection.watch(pipeline, full_document="updateLookup", **kwargs) as stream:
            while not self.stop_event.is_set():
                change = stream.try_next()
                if change is None:
                    sleep(0.05)
                    continue
                if stream.resume_token:
                    self._save_resume_token(stream.resume_token)
                tx = change.get("fullDocument")
                op_type = change.get("operationType")
                if tx and op_type == "insert":
                    self._executor.submit(self._classify, tx)
                    self._executor.submit(self._embed_async, str(tx.get("_id")))
                elif tx and op_type in ("update", "replace"):
                    if self._should_reembed(change):
                        self._executor.submit(self._embed_async, str(tx.get("_id")))

    def _classify(self, tx: dict[str, Any]) -> None:
        transaction_id = str(tx.get("_id"))
        try:
            classification, status = classify_transaction(tx)
            transaction_store.update_classification(transaction_id, classification, status=status)
            logger.info(
                "Classified transaction %s as %s (fraud=%.2f confidence=%.2f).",
                transaction_id,
                classification.category,
                classification.fraud_score,
                classification.confidence,
            )
            self._emit_review_alert(tx, status.value, classification.fraud_score)
        except Exception as exc:
            logger.exception("Failed to classify transaction %s.", transaction_id)
            transaction_store.mark_failed(transaction_id, str(exc))

    def _emit_review_alert(self, tx: dict[str, Any], status: str, fraud_score: float) -> None:
        if self.alert_callback is None:
            return
        if status not in ("needs_review", "fraud_confirmed"):
            return
        tx_id = str(tx.get("_id"))
        dedupe_key = f"{tx_id}:{status}"
        with self._alert_lock:
            if dedupe_key in self._alerted_keys:
                return
            self._alerted_keys.add(dedupe_key)
        merchant = str(tx.get("merchant_raw") or "Unknown merchant")
        amount = float(tx.get("amount") or 0.0)
        currency = str(tx.get("currency") or "GBP")
        message = (
            f"FinIntel alert: {status.replace('_', ' ')}\n"
            f"{merchant} {currency} {amount:.2f} (fraud={fraud_score:.2f})\n"
            f"id={tx_id}"
        )
        try:
            self.alert_callback(message)
        except Exception:
            logger.warning("Alert callback failed for transaction %s.", tx_id, exc_info=True)

    def _embed_async(self, transaction_id: str) -> None:
        try:
            transaction_store.refresh_search_embedding(transaction_id)
        except Exception:
            logger.exception("Failed to refresh embedding for transaction %s.", transaction_id)

    def _should_reembed(self, change: dict[str, Any]) -> bool:
        update_description = change.get("updateDescription") or {}
        updated = update_description.get("updatedFields") or {}
        removed = update_description.get("removedFields") or []
        if not updated and not removed:
            # replace operations may not provide granular diff; refresh defensively
            return change.get("operationType") == "replace"
        watched_prefixes = (
            "merchant_raw",
            "description",
            "country",
            "classification.",
            "review.",
            "status",
        )
        changed_fields = list(updated.keys()) + list(removed)
        if all(field.startswith("search_") for field in changed_fields):
            return False
        return any(field.startswith(prefix) for field in changed_fields for prefix in watched_prefixes)

    def _get_resume_token(self) -> dict[str, Any] | None:
        doc = get_db()[config.MONGO_COLLECTION_FININT_META].find_one({"_id": "tx_watcher_resume"})
        token = doc.get("token") if doc else None
        return token if isinstance(token, dict) else None

    def _save_resume_token(self, token: dict[str, Any]) -> None:
        get_db()[config.MONGO_COLLECTION_FININT_META].update_one(
            {"_id": "tx_watcher_resume"},
            {"$set": {"token": token}},
            upsert=True,
        )
