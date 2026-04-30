"""Financial Intelligence classifier agent.

Fast deterministic path for demo reliability, with a memory hook for human
corrections. The surrounding API exposes it as an agent workflow.
"""

from __future__ import annotations

import asyncio
import logging
import re
from pprint import pformat
from datetime import UTC, datetime
from uuid import uuid4

from src import config
from src.agent.sdk import Agent as CursorAgent
from src.persistence.client import get_db
from src.persistence.models import Classification, TransactionStatus

HIGH_RISK_TERMS = {
    "crypto",
    "bet",
    "casino",
    "wire",
    "western union",
    "gift card",
    "atm",
    "cash advance",
}
WEIRD_TERMS = {"unknown", "test", "temp", "manual", "adjustment", "reversal", "chargeback"}
logger = logging.getLogger(__name__)

CATEGORY_RULES = [
    ("Transport", ("uber", "bolt", "tfl", "trainline", "national rail")),
    ("Groceries", ("tesco", "sainsbury", "waitrose", "aldi", "lidl", "ocado")),
    ("Food & Drink", ("pret", "deliveroo", "ubereats", "starbucks", "costa", "restaurant")),
    ("Software", ("openai", "cursor", "github", "notion", "vercel", "aws", "google cloud")),
    ("Travel", ("ba ", "british airways", "easyjet", "airbnb", "booking.com", "hotel")),
    ("Income", ("payroll", "salary", "stripe payout", "invoice paid")),
    ("Finance", ("monzo", "revolut", "wise", "paypal", "bank fee")),
]


def classify_transaction(tx: dict) -> tuple[Classification, TransactionStatus]:
    merchant = str(tx.get("merchant_raw") or "")
    description = str(tx.get("description") or "")
    text = f"{merchant} {description}".lower()
    amount = float(tx.get("amount") or 0)

    category, confidence = _categorise(text)
    flags: list[str] = []
    fraud_score = 0.05

    if amount < 0:
        flags.append("money_out")
    if abs(amount) > 1000:
        fraud_score += 0.25
        flags.append("high_value")
    if any(term in text for term in HIGH_RISK_TERMS):
        fraud_score += 0.45
        confidence = max(confidence, 0.72)
        flags.append("high_risk_merchant")
    if any(term in text for term in WEIRD_TERMS):
        fraud_score += 0.30
        confidence = min(confidence, 0.68)
        flags.append("ambiguous_descriptor")
    if _looks_like_card_testing(text, amount):
        fraud_score += 0.45
        confidence = max(confidence, 0.78)
        flags.append("card_testing_pattern")

    learned_category = _lookup_memory_category(text)
    if learned_category:
        category = learned_category
        confidence = max(confidence, 0.92)
        flags.append("matched_human_memory")

    fraud_score = min(1.0, round(fraud_score, 2))
    confidence = min(1.0, round(confidence, 2))
    status = _status_for(confidence, fraud_score)
    rationale = _rationale(category, confidence, fraud_score, flags, amount, merchant)

    return (
        Classification(
            category=category,
            subcategory=None,
            fraud_score=fraud_score,
            confidence=confidence,
            rationale=rationale,
            flags=flags,
            model=config.WORKER_MODEL,
            agent_run_id=f"finint-{uuid4().hex[:12]}",
        ),
        status,
    )


def explain_transaction(tx: dict) -> str:
    if config.CURSOR_SDK_ENABLED:
        try:
            return asyncio.run(_explain_with_cursor_sdk(tx))
        except Exception as exc:
            logger.warning("Cursor SDK explain fallback to deterministic path: %s", exc)

    classification = tx.get("classification") or {}
    merchant = tx.get("merchant_raw", "this merchant")
    amount = tx.get("amount", "unknown")
    currency = tx.get("currency", "GBP")
    category = classification.get("category", "Uncategorised")
    confidence = classification.get("confidence", 0)
    fraud_score = classification.get("fraud_score", 0)
    rationale = classification.get("rationale", "No rationale available yet.")

    return (
        f"{merchant} appears to be a {category} transaction for {currency} {amount}. "
        f"The agent is {confidence:.0%} confident and estimated fraud risk at "
        f"{fraud_score:.0%}. {rationale}"
    )


async def _explain_with_cursor_sdk(tx: dict) -> str:
    agent = await CursorAgent.create(
        api_key=config.CURSOR_API_KEY or None,
        model={"id": config.WORKER_MODEL},
        local={"runtime": "cursor_sdk", "cwd": config.CURSOR_SDK_LOCAL_CWD},
    )
    run = await agent.send(
        "You are a financial assistant. Explain this transaction to a customer in 2-3 short "
        "sentences, include category, confidence, and fraud risk. Avoid alarmist language.\n\n"
        f"Transaction JSON:\n{pformat(tx, compact=False, width=100)}"
    )
    result = await run.wait()
    text = result.text.strip()
    if not text:
        raise RuntimeError("Cursor SDK returned empty explanation.")
    return text


def remember_review(tx: dict, category: str | None, notes: str | None) -> None:
    merchant = str(tx.get("merchant_raw") or "").strip()
    if not merchant or not category:
        return
    get_db()[config.MONGO_COLLECTION_FININT_META].update_one(
        {"_id": f"merchant:{_normalise(merchant)}"},
        {
            "$set": {
                "kind": "merchant_category_memory",
                "merchant_raw": merchant,
                "merchant_key": _normalise(merchant),
                "category": category,
                "notes": notes or "",
                "updated_at": datetime.now(UTC),
            }
        },
        upsert=True,
    )


def _categorise(text: str) -> tuple[str, float]:
    for category, needles in CATEGORY_RULES:
        if any(needle in text for needle in needles):
            return category, 0.9
    if re.search(r"\b\d{8,}\b", text):
        return "Unclear bank line", 0.52
    return "Other", 0.62


def _lookup_memory_category(text: str) -> str | None:
    for doc in get_db()[config.MONGO_COLLECTION_FININT_META].find(
        {"kind": "merchant_category_memory"}, {"merchant_key": 1, "category": 1}
    ):
        key = doc.get("merchant_key")
        if key and key in _normalise(text):
            return str(doc.get("category"))
    return None


def _looks_like_card_testing(text: str, amount: float) -> bool:
    return abs(amount) <= 5 and any(term in text for term in ("test", "verify", "auth"))


def _status_for(confidence: float, fraud_score: float) -> TransactionStatus:
    if confidence >= 0.85 and fraud_score < 0.5:
        return TransactionStatus.AUTO_CATEGORISED
    return TransactionStatus.NEEDS_REVIEW


def _rationale(
    category: str,
    confidence: float,
    fraud_score: float,
    flags: list[str],
    amount: float,
    merchant: str,
) -> str:
    signal = ", ".join(flags) if flags else "merchant/category pattern"
    return (
        f"Classified as {category} from '{merchant}' and amount {amount:.2f}. "
        f"Signals: {signal}. Confidence={confidence:.0%}; fraud={fraud_score:.0%}."
    )


def _normalise(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()
