"""Financial Intelligence API routes."""

from __future__ import annotations

import csv
import json
import random
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from io import StringIO
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from pymongo.errors import PyMongoError

from src import config
from src.agent.finint_agent import explain_transaction, remember_review
from src.persistence import transaction_store
from src.persistence.client import get_db
from src.persistence.models import HumanReview, ReviewDecision, Transaction, TransactionStatus

router = APIRouter(prefix="/api/finint", tags=["finint"])


class TransactionIn(BaseModel):
    account_id: str = "acc_demo"
    customer_id: str = "cust_demo"
    posted_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    amount: float
    currency: str = "GBP"
    merchant_raw: str
    description: str | None = None
    mcc: str | None = None
    country: str | None = None


class ReviewIn(BaseModel):
    decision: ReviewDecision
    reviewer: str = "demo-user"
    category: str | None = None
    notes: str | None = None


def serialize(doc: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in doc.items():
        out["id" if key == "_id" else key] = _json_value(value)
    return out


@router.get("/summary")
def get_summary() -> dict[str, int]:
    return transaction_store.summary()


@router.post("/transactions")
def create_transaction(payload: TransactionIn) -> dict[str, Any]:
    tx = Transaction(**payload.model_dump())
    tx_id = transaction_store.insert_one(tx)
    return {"ok": True, "id": tx_id, "transaction": serialize(tx.model_dump(by_alias=True))}


@router.post("/transactions/bulk")
async def create_bulk_transactions(request: Request) -> dict[str, Any]:
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type:
        form = await request.form()
        uploaded = form.get("file")
        if uploaded is None or not hasattr(uploaded, "file"):
            raise HTTPException(status_code=400, detail="Missing CSV file field named 'file'")
        try:
            raw = uploaded.file.read().decode("utf-8")
            rows = _parse_csv(raw)
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=400, detail="CSV must be valid UTF-8 text.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid CSV data: {exc}") from exc
    else:
        body = await request.json()
        if not isinstance(body, list):
            raise HTTPException(status_code=400, detail="Expected a JSON array")
        rows = [TransactionIn(**row) for row in body]

    ids = transaction_store.insert_many([Transaction(**row.model_dump()) for row in rows])
    return {"ok": True, "inserted": len(ids), "ids": ids}


@router.post("/transactions/seed")
def seed_transactions(n: int = 50) -> dict[str, Any]:
    n = max(1, min(n, 200))
    txs = [_seed_tx(i) for i in range(n)]
    ids = transaction_store.insert_many(txs)
    return {"ok": True, "inserted": len(ids), "ids": ids}


@router.get("/transactions")
def list_transactions(
    status: TransactionStatus | None = None,
    min_fraud: float | None = None,
    max_fraud: float | None = None,
    category: str | None = None,
    merchant: str | None = None,
    country: str | None = None,
    q: str | None = None,
    limit: int = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    nl = _parse_natural_language_query(q)
    resolved_status = status.value if status else nl.get("status")
    resolved_min_fraud = min_fraud if min_fraud is not None else nl.get("min_fraud")
    resolved_max_fraud = max_fraud if max_fraud is not None else nl.get("max_fraud")
    resolved_category = category or nl.get("category")
    resolved_country = country or nl.get("country")
    resolved_merchant = merchant or nl.get("merchant")
    resolved_search_text = nl.get("search_text")

    docs = transaction_store.list_transactions(
        status=resolved_status,
        min_fraud=resolved_min_fraud,
        max_fraud=resolved_max_fraud,
        category=resolved_category,
        merchant=resolved_merchant,
        country=resolved_country,
        search_text=resolved_search_text,
        limit=limit,
        cursor=cursor,
    )
    return {"items": [serialize(doc) for doc in docs], "summary": transaction_store.summary()}


@router.get("/transactions/events")
def transaction_events() -> StreamingResponse:
    return StreamingResponse(_event_stream(), media_type="text/event-stream")


@router.get("/transactions/{transaction_id}")
def get_transaction(transaction_id: str) -> dict[str, Any]:
    tx = transaction_store.get(transaction_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return serialize(tx)


@router.post("/transactions/{transaction_id}/review")
def review_transaction(transaction_id: str, payload: ReviewIn) -> dict[str, Any]:
    tx = transaction_store.get(transaction_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    review = HumanReview(**payload.model_dump())
    if not transaction_store.apply_review(transaction_id, review):
        raise HTTPException(status_code=409, detail="Review did not update the transaction")
    remember_review(tx, review.category or (tx.get("classification") or {}).get("category"), review.notes)
    updated = transaction_store.get(transaction_id)
    return {"ok": True, "transaction": serialize(updated or tx)}


@router.post("/transactions/{transaction_id}/explain")
def explain(transaction_id: str) -> dict[str, str]:
    tx = transaction_store.get(transaction_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return {"answer": explain_transaction(tx)}


def _event_stream() -> Iterator[str]:
    collection = get_db()[config.MONGO_COLLECTION_TRANSACTIONS]
    pipeline = [{"$match": {"operationType": {"$in": ["insert", "update", "replace"]}}}]
    try:
        with collection.watch(pipeline, full_document="updateLookup", max_await_time_ms=1000) as stream:
            yield _sse("summary", transaction_store.summary())
            for change in stream:
                doc = change.get("fullDocument")
                if doc:
                    yield _sse("transaction", serialize(doc))
                yield _sse("summary", transaction_store.summary())
    except PyMongoError as exc:
        yield _sse("error", {"message": str(exc)})


def _sse(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, default=str)}\n\n"


def _json_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _json_value(val) for key, val in value.items()}
    return value


def _parse_csv(raw: str) -> list[TransactionIn]:
    reader = csv.DictReader(StringIO(raw))
    rows = []
    for row_number, row in enumerate(reader, start=2):
        try:
            posted_at = _parse_date(row.get("posted_at"))
        except ValueError as exc:
            raise ValueError(
                f"row {row_number}: invalid posted_at '{row.get('posted_at')}' (expected ISO-8601 date/time)"
            ) from exc

        amount_raw = row.get("amount")
        try:
            amount = float(amount_raw or 0)
        except ValueError as exc:
            raise ValueError(
                f"row {row_number}: invalid amount '{amount_raw}' (expected numeric value)"
            ) from exc

        rows.append(
            TransactionIn(
                account_id=row.get("account_id") or "acc_demo",
                customer_id=row.get("customer_id") or "cust_demo",
                posted_at=posted_at,
                amount=amount,
                currency=row.get("currency") or "GBP",
                merchant_raw=row.get("merchant_raw") or row.get("merchant") or "Unknown merchant",
                description=row.get("description") or None,
                mcc=row.get("mcc") or None,
                country=row.get("country") or None,
            )
        )
    return rows


def _parse_date(raw: str | None) -> datetime:
    if not raw:
        return datetime.now(UTC)
    return datetime.fromisoformat(raw.replace("Z", "+00:00"))


def _parse_natural_language_query(q: str | None) -> dict[str, Any]:
    if not q:
        return {}
    text = q.lower().strip()
    if not text:
        return {}

    out: dict[str, Any] = {"search_text": q.strip()}
    status_map = {
        "needs review": TransactionStatus.NEEDS_REVIEW.value,
        "review": TransactionStatus.NEEDS_REVIEW.value,
        "approved": TransactionStatus.APPROVED.value,
        "fraud": TransactionStatus.FRAUD_CONFIRMED.value,
        "auto": TransactionStatus.AUTO_CATEGORISED.value,
        "auto categorised": TransactionStatus.AUTO_CATEGORISED.value,
        "dismissed": TransactionStatus.DISMISSED.value,
    }
    for key, status in status_map.items():
        if key in text:
            out["status"] = status
            break

    category_terms = [
        "transport",
        "groceries",
        "food",
        "software",
        "travel",
        "income",
        "finance",
        "utilities",
        "health",
        "shopping",
        "other",
    ]
    for term in category_terms:
        if term in text:
            out["category"] = "Food & Drink" if term == "food" else term.title()
            break

    if "high risk" in text or "suspicious" in text:
        out["min_fraud"] = 0.7
    if "low risk" in text:
        out["max_fraud"] = 0.3

    if "uk" in text or "gb" in text:
        out["country"] = "GB"
    if "spain" in text or "es" in text:
        out["country"] = "ES"
    if "usa" in text or "us" in text:
        out["country"] = "US"

    return out


def _seed_tx(idx: int) -> Transaction:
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
    merchant, amount, description = random.choice(merchants)
    return Transaction(
        account_id="acc_demo",
        customer_id="cust_demo",
        posted_at=datetime.now(UTC) - timedelta(days=random.randint(0, 14), minutes=idx),
        amount=amount,
        currency="GBP",
        merchant_raw=merchant,
        description=description,
        country=random.choice(["GB", "GB", "GB", "ES", "US"]),
    )