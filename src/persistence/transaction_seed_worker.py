"""Continuous synthetic transaction seeding worker."""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta
from random import choice, randint

from pymongo.errors import InvalidOperation as MongoInvalidOperation

from src.persistence import transaction_store
from src.persistence.models import Transaction

logger = logging.getLogger(__name__)


def build_seed_transaction(idx: int) -> Transaction:
    merchants = [
        ("Pret A Manger London", -8.75, "Lunch near Liverpool Street"),
        ("TFL Travel Charge", -3.40, "Contactless transport"),
        ("OpenAI API", -24.10, "Software subscription"),
        ("Tesco Metro Shoreditch", -41.30, "Groceries"),
        ("UNKNOWN WIRE TRANSFER ZR-991", -1850.00, "Manual outbound wire"),
        ("CRYPTO CASH ADVANCE 4839", -420.00, "Crypto purchase"),
        ("TEST AUTH VERIFY 0001", -1.00, "Small card verification"),
        ("Payroll ACME Ltd", 4500.00, "Monthly salary"),
        ("Booking.com Hotel Madrid", -730.00, "Travel booking"),
        ("GitHub", -19.00, "Developer tools"),
    ]
    merchant, amount, description = choice(merchants)
    return Transaction(
        account_id="acc_demo",
        customer_id="cust_demo",
        posted_at=datetime.now(UTC) - timedelta(days=randint(0, 14), minutes=idx),
        amount=amount,
        currency="GBP",
        merchant_raw=merchant,
        description=description,
        country=choice(["GB", "GB", "GB", "ES", "US"]),
    )


class TransactionSeedWorker:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._inserted = 0
        self._interval_seconds = 2.0

    def start(self, interval_seconds: float = 2.0) -> dict[str, float | int | bool]:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return self.status()
            self._interval_seconds = max(0.5, interval_seconds)
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run, name="transaction-seed-worker", daemon=True)
            self._thread.start()
            return self.status()

    def stop(self) -> dict[str, float | int | bool]:
        with self._lock:
            self._stop_event.set()
            thread = self._thread
        if thread:
            thread.join(timeout=3)
        with self._lock:
            self._thread = None
            return self.status()

    def status(self) -> dict[str, float | int | bool]:
        running = bool(self._thread and self._thread.is_alive() and not self._stop_event.is_set())
        return {
            "running": running,
            "inserted": self._inserted,
            "interval_seconds": self._interval_seconds,
        }

    def _run(self) -> None:
        idx = 0
        while not self._stop_event.is_set():
            try:
                transaction_store.insert_one(build_seed_transaction(idx))
                self._inserted += 1
                idx += 1
            except MongoInvalidOperation:
                # Happens during process teardown if a client is already closed.
                logger.info("Seed worker stopping: Mongo client is closed.")
                break
            except Exception:
                logger.exception("Seed worker insert failed; retrying next interval.")
            self._stop_event.wait(timeout=self._interval_seconds)


seed_worker = TransactionSeedWorker()
