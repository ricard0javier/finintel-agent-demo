"""MongoDB singleton client — lazy initialisation via get_client()."""
import logging

from pymongo import ASCENDING, MongoClient
from pymongo.database import Database

from src import config

_client: MongoClient | None = None
logger = logging.getLogger(__name__)

def setup_indexes() -> None:
    logger.info("Setting up indexes for MongoDB client.")
    indexes = [
        {
            "collection": config.MONGO_COLLECTION_IDEMPOTENCY,
            "key": [("causationId", ASCENDING)],
            "unique": True,
            "name": "causationId_1",
        },
        {
            "collection": config.MONGO_COLLECTION_TASKS,
            "key": [("chat_id", 1), ("status", 1), ("created_at", -1)],
            "name": "list_running_idx",
        },
        {   "collection": config.MONGO_COLLECTION_SCHEDULED_JOBS,
            "key": [("job_id", ASCENDING), ("scheduled_fire_time", ASCENDING)],
            "name": "job_fire_time_unique",
        },
        {
            "collection": config.MONGO_COLLECTION_SCHEDULED_JOBS,
            "key": [("enabled", ASCENDING)],
            "name": "enabled_idx",
        },
        {
            "collection": config.MONGO_COLLECTION_SCHEDULED_JOBS,
            "key": [("chat_id", ASCENDING)],
            "name": "chat_id_idx",
        },
        {
            "collection": config.MONGO_COLLECTION_TRANSACTIONS,
            "key": [("status", ASCENDING), ("created_at", -1)],
            "name": "tx_status_created_idx",
        },
        {
            "collection": config.MONGO_COLLECTION_TRANSACTIONS,
            "key": [("customer_id", ASCENDING), ("posted_at", -1)],
            "name": "tx_customer_posted_idx",
        },
        {
            "collection": config.MONGO_COLLECTION_TRANSACTIONS,
            "key": [("classification.fraud_score", -1)],
            "name": "tx_fraud_score_idx",
        },
    ]
    for index_definition in indexes:
        get_db()[index_definition["collection"]].create_index(
            index_definition["key"],
            unique=index_definition.get("unique", False),
            name=index_definition["name"],
        )
        logger.info("Index %s created for collection %s.", index_definition["name"], index_definition["collection"])
    _setup_atlas_search_indexes()


def _setup_atlas_search_indexes() -> None:
    """Best-effort Atlas Search + Vector Search index creation.

    Atlas/local environments differ in command support. We attempt creation and
    safely continue if unsupported or already exists.
    """
    collection = config.MONGO_COLLECTION_TRANSACTIONS
    db = get_db()
    try:
        db.command(
            {
                "createSearchIndexes": collection,
                "indexes": [
                    {
                        "name": config.MONGO_ATLAS_SEARCH_INDEX,
                        "definition": {
                            "mappings": {
                                "dynamic": False,
                                "fields": {
                                    "merchant_raw": {"type": "string"},
                                    "description": {"type": "string"},
                                    "country": {"type": "string"},
                                    "search_text": {"type": "string"},
                                    "classification": {
                                        "type": "document",
                                        "fields": {
                                            "category": {"type": "string"},
                                            "rationale": {"type": "string"},
                                        },
                                    },
                                },
                            }
                        },
                    }
                ],
            }
        )
        logger.info("Atlas Search index ensured on %s.", collection)
    except Exception as exc:
        logger.warning("Atlas Search index setup skipped: %s", exc)

    try:
        db.command(
            {
                "createSearchIndexes": collection,
                "indexes": [
                    {
                        "name": config.MONGO_VECTOR_INDEX_TRANSACTIONS,
                        "definition": {
                            "fields": [
                                {
                                    "type": "vector",
                                    "path": "search_embedding",
                                    "numDimensions": config.EMBEDDING_DIMENSION,
                                    "similarity": "cosine",
                                }
                            ]
                        },
                    }
                ],
            }
        )
        logger.info("Vector Search index ensured on %s.", collection)
    except Exception as exc:
        logger.warning("Vector Search index setup skipped: %s", exc)

def get_client() -> MongoClient:
    global _client
    if _client is None:
        logger.info("Initialising MongoDB client at %s.", config.MONGO_URI)
        _client = MongoClient(config.MONGO_URI)
    return _client


def get_db() -> Database:
    return get_client()[config.MONGO_DB]


def close_client() -> None:
    global _client
    if _client:
        _client.close()
        _client = None
        logger.info("MongoDB client closed.")


