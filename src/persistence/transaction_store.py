"""Financial Intelligence transaction persistence helpers."""

from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from pymongo.errors import PyMongoError
from voyageai import Client as VoyageClient

from src import config
from src.persistence.client import get_db
from src.persistence.models import (
    Classification,
    HumanReview,
    ReviewDecision,
    Transaction,
    TransactionStatus,
)


def _collection():
    return get_db()[config.MONGO_COLLECTION_TRANSACTIONS]


def _now() -> datetime:
    return datetime.now(UTC)


def _dump(tx: Transaction) -> dict[str, Any]:
    return tx.model_dump(by_alias=True)


@lru_cache(maxsize=1)
def _voyage_client() -> VoyageClient | None:
    if not config.VOYAGE_API_KEY.strip():
        return None
    return VoyageClient(api_key=config.VOYAGE_API_KEY.strip())


def _build_search_text(doc: dict[str, Any]) -> str:
    cls = doc.get("classification") or {}
    parts = [
        str(doc.get("merchant_raw") or ""),
        str(doc.get("description") or ""),
        str(cls.get("category") or ""),
        str(cls.get("subcategory") or ""),
        str(cls.get("rationale") or ""),
        str(doc.get("country") or ""),
    ]
    return " ".join(part.strip() for part in parts if part and part.strip())


def _try_embed(text: str, *, input_type: str) -> list[float] | None:
    if not text.strip():
        return None
    client = _voyage_client()
    if client is None:
        return None
    try:
        result = client.embed(
            [text],
            model=config.VOYAGE_EMBED_MODEL,
            input_type=input_type,
        )
        if result.embeddings:
            return list(result.embeddings[0])
    except Exception:
        return None
    return None


def _enrich_search_text(doc: dict[str, Any]) -> dict[str, Any]:
    text = _build_search_text(doc)
    doc["search_text"] = text
    return doc


def refresh_search_embedding(transaction_id: str) -> bool:
    """Compute and persist search_text + Voyage embedding for a transaction."""
    doc = get(transaction_id)
    if not doc:
        return False
    enriched = _enrich_search_text(dict(doc))
    embedding = _try_embed(enriched.get("search_text", ""), input_type="document")
    update: dict[str, Any] = {"search_text": enriched.get("search_text", "")}
    if embedding:
        update["search_embedding"] = embedding
    result = _collection().update_one({"_id": transaction_id}, {"$set": update})
    return result.modified_count > 0


def insert_one(tx: Transaction) -> str:
    doc = _enrich_search_text(_dump(tx))
    _collection().insert_one(doc)
    return str(doc["_id"])


def insert_many(transactions: list[Transaction]) -> list[str]:
    if not transactions:
        return []
    docs = [_enrich_search_text(_dump(tx)) for tx in transactions]
    _collection().insert_many(docs, ordered=False)
    return [str(doc["_id"]) for doc in docs]


def get(transaction_id: str) -> dict[str, Any] | None:
    return _collection().find_one({"_id": transaction_id})


def list_transactions(
    *,
    status: str | None = None,
    min_fraud: float | None = None,
    max_fraud: float | None = None,
    category: str | None = None,
    merchant: str | None = None,
    country: str | None = None,
    search_text: str | None = None,
    limit: int = 50,
    cursor: str | None = None,
) -> list[dict[str, Any]]:
    query: dict[str, Any] = {}
    if status:
        query["status"] = status
    if min_fraud is not None:
        query.setdefault("classification.fraud_score", {})["$gte"] = min_fraud
    if max_fraud is not None:
        query.setdefault("classification.fraud_score", {})["$lte"] = max_fraud
    if category:
        query["classification.category"] = {"$regex": f"^{category}$", "$options": "i"}
    if merchant:
        query["merchant_raw"] = {"$regex": merchant, "$options": "i"}
    if country:
        query["country"] = {"$regex": f"^{country}$", "$options": "i"}
    if search_text:
        hybrid_ids = _hybrid_candidate_ids(search_text, max(limit, config.MONGO_HYBRID_SEARCH_LIMIT))
        if hybrid_ids:
            query["_id"] = {"$in": hybrid_ids}
            docs = list(_collection().find(query))
            rank = {tx_id: idx for idx, tx_id in enumerate(hybrid_ids)}
            docs.sort(key=lambda doc: (rank.get(str(doc.get("_id")), 10_000),), reverse=False)
            return docs[: max(1, min(limit, 200))]
        query["$or"] = [
            {"merchant_raw": {"$regex": search_text, "$options": "i"}},
            {"description": {"$regex": search_text, "$options": "i"}},
            {"classification.category": {"$regex": search_text, "$options": "i"}},
            {"classification.rationale": {"$regex": search_text, "$options": "i"}},
        ]
    if cursor:
        query["_id"] = {"$lt": cursor}

    return list(
        _collection()
        .find(query, sort=[("created_at", -1), ("_id", -1)], limit=max(1, min(limit, 200)))
    )


def summary() -> dict[str, int]:
    counts = {
        status.value: _collection().count_documents({"status": status.value})
        for status in TransactionStatus
    }
    counts["total"] = _collection().count_documents({})
    return counts


def update_classification(
    transaction_id: str,
    classification: Classification,
    *,
    status: TransactionStatus,
) -> bool:
    result = _collection().update_one(
        {"_id": transaction_id},
        {
            "$set": {
                "classification": classification.model_dump(),
                "status": status.value,
                "updated_at": _now(),
            }
        },
    )
    return result.modified_count > 0


def mark_failed(transaction_id: str, error: str) -> bool:
    result = _collection().update_one(
        {"_id": transaction_id},
        {
            "$set": {
                "status": TransactionStatus.NEEDS_REVIEW.value,
                "classification": {
                    "category": "Needs review",
                    "subcategory": "Agent error",
                    "fraud_score": 0.5,
                    "confidence": 0.0,
                    "rationale": f"Classifier failed: {error[:300]}",
                    "flags": ["classifier_error"],
                    "model": "fallback",
                    "agent_run_id": "error",
                    "classified_at": _now(),
                },
                "updated_at": _now(),
            }
        },
    )
    return result.modified_count > 0


def apply_review(
    transaction_id: str,
    review: HumanReview,
) -> bool:
    status_by_decision = {
        ReviewDecision.APPROVE: TransactionStatus.APPROVED,
        ReviewDecision.CORRECT: TransactionStatus.APPROVED,
        ReviewDecision.MARK_FRAUD: TransactionStatus.FRAUD_CONFIRMED,
        ReviewDecision.REJECT: TransactionStatus.NEEDS_REVIEW,
        ReviewDecision.DISMISS: TransactionStatus.DISMISSED,
    }

    existing = get(transaction_id) or {}
    existing_classification = existing.get("classification")
    existing_flags = (existing_classification or {}).get("flags", [])
    merged_flags = list(existing_flags) if isinstance(existing_flags, list) else []

    update: dict[str, Any] = {
        "review": review.model_dump(),
        "status": status_by_decision[review.decision].value,
        "updated_at": _now(),
    }
    classification_changed = False

    classification_doc: dict[str, Any]
    if isinstance(existing_classification, dict):
        classification_doc = {
            "category": str(existing_classification.get("category") or "Needs review"),
            "subcategory": existing_classification.get("subcategory"),
            "fraud_score": float(existing_classification.get("fraud_score") or 0.0),
            "confidence": float(existing_classification.get("confidence") or 0.0),
            "rationale": str(existing_classification.get("rationale") or "Pending human review."),
            "flags": merged_flags,
            "model": str(existing_classification.get("model") or "human_review"),
            "agent_run_id": str(existing_classification.get("agent_run_id") or "human-review"),
            "classified_at": existing_classification.get("classified_at") or _now(),
        }
    else:
        classification_doc = {
            "category": "Needs review",
            "subcategory": None,
            "fraud_score": 0.0,
            "confidence": 0.0,
            "rationale": "Created from human review before automated classification.",
            "flags": merged_flags,
            "model": "human_review",
            "agent_run_id": "human-review",
            "classified_at": _now(),
        }

    if review.category:
        classification_doc["category"] = review.category
        classification_doc["confidence"] = 1.0
        merged_flags.append("human_corrected")
        classification_changed = True
    if review.decision == ReviewDecision.MARK_FRAUD:
        classification_doc["fraud_score"] = 1.0
        merged_flags.append("human_confirmed_fraud")
        classification_changed = True
    if merged_flags or classification_changed:
        classification_doc["flags"] = list(dict.fromkeys(merged_flags))
        update["classification"] = classification_doc

    result = _collection().update_one({"_id": transaction_id}, {"$set": update})
    return result.modified_count > 0


def _hybrid_candidate_ids(search_text: str, limit: int) -> list[str]:
    scores: dict[str, float] = {}

    text_pipeline = [
        {
            "$search": {
                "index": config.MONGO_ATLAS_SEARCH_INDEX,
                "text": {
                    "query": search_text,
                    "path": [
                        "merchant_raw",
                        "description",
                        "classification.category",
                        "classification.rationale",
                        "search_text",
                    ],
                    "fuzzy": {"maxEdits": 1, "prefixLength": 1},
                },
            }
        },
        {"$project": {"_id": 1, "score": {"$meta": "searchScore"}}},
        {"$limit": limit},
    ]
    try:
        for row in _collection().aggregate(text_pipeline):
            tx_id = str(row.get("_id"))
            scores[tx_id] = scores.get(tx_id, 0.0) + (0.45 * float(row.get("score") or 0.0))
    except PyMongoError:
        pass

    query_vector = _try_embed(search_text, input_type="query")
    if query_vector:
        vector_pipeline = [
            {
                "$vectorSearch": {
                    "index": config.MONGO_VECTOR_INDEX_TRANSACTIONS,
                    "path": "search_embedding",
                    "queryVector": query_vector,
                    "numCandidates": max(limit * 4, 40),
                    "limit": limit,
                }
            },
            {"$project": {"_id": 1, "score": {"$meta": "vectorSearchScore"}}},
        ]
        try:
            for row in _collection().aggregate(vector_pipeline):
                tx_id = str(row.get("_id"))
                scores[tx_id] = scores.get(tx_id, 0.0) + (0.55 * float(row.get("score") or 0.0))
        except PyMongoError:
            pass

    return [tx_id for tx_id, _ in sorted(scores.items(), key=lambda item: item[1], reverse=True)[:limit]]
