"""
database/mongo.py
─────────────────
MongoDB Atlas connection using Motor (async driver).
Provides a single shared client and database reference.
"""

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)

_client: AsyncIOMotorClient | None = None


async def connect() -> None:
    """Initialize the MongoDB connection pool."""
    global _client
    if _client is None:
        logger.info("Connecting to MongoDB Atlas...")
        _client = AsyncIOMotorClient(config.MONGO_URI)
        # Ping to verify connection
        await _client.admin.command("ping")
        logger.info("MongoDB connection established.")


async def disconnect() -> None:
    """Close the MongoDB connection pool."""
    global _client
    if _client is not None:
        _client.close()
        _client = None
        logger.info("MongoDB connection closed.")


def get_db() -> AsyncIOMotorDatabase:
    """
    Returns the application database.
    Call connect() before using this.
    """
    if _client is None:
        raise RuntimeError("MongoDB is not connected. Call connect() first.")
    return _client[config.DB_NAME]
