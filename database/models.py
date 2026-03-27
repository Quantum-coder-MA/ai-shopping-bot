"""
database/models.py
──────────────────
Data access layer — all MongoDB CRUD operations.

Collections:
  • users            — registered Telegram users
  • subscriptions    — active deal alert subscriptions
  • products_cache   — last-seen listings per subscription (for diffing)

Every function is async and uses the Motor driver.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from database.mongo import get_db
from utils.logger import get_logger

logger = get_logger(__name__)

# ─── Collection name constants ────────────────────────────────────────────────
USERS_COL = "users"
SUBS_COL = "subscriptions"
CACHE_COL = "products_cache"


# ══════════════════════════════════════════════════════════════════════════════
# User operations
# ══════════════════════════════════════════════════════════════════════════════

async def upsert_user(user_id: int, username: str | None, first_name: str) -> None:
    """
    Insert or update a user record.
    Sets created_at on first insert; always updates last_seen.
    """
    db = get_db()
    await db[USERS_COL].update_one(
        {"user_id": user_id},
        {
            "$set": {
                "username": username,
                "first_name": first_name,
                "last_seen": datetime.now(timezone.utc),
            },
            "$setOnInsert": {
                "user_id": user_id,
                "created_at": datetime.now(timezone.utc),
            },
        },
        upsert=True,
    )
    logger.debug(f"Upserted user {user_id}.")


async def get_user(user_id: int) -> dict | None:
    """Fetch a user document by Telegram user_id."""
    db = get_db()
    return await db[USERS_COL].find_one({"user_id": user_id})


# ══════════════════════════════════════════════════════════════════════════════
# Subscription operations
# ══════════════════════════════════════════════════════════════════════════════

async def create_subscription(
    user_id: int,
    raw_query: str,
    parsed_query: dict[str, Any],
) -> str:
    """
    Create a new deal-alert subscription.
    Returns the inserted document _id as a string.
    """
    db = get_db()
    doc = {
        "user_id": user_id,
        "query": raw_query,
        "parsed_query": parsed_query,
        "active": True,
        "created_at": datetime.now(timezone.utc),
        "last_checked": None,
    }
    result = await db[SUBS_COL].insert_one(doc)
    logger.info(f"Subscription created for user {user_id}: '{raw_query}'")
    return str(result.inserted_id)


async def get_user_subscriptions(user_id: int) -> list[dict]:
    """Return all active subscriptions for a user."""
    db = get_db()
    cursor = db[SUBS_COL].find({"user_id": user_id, "active": True})
    return await cursor.to_list(length=50)


async def get_all_active_subscriptions() -> list[dict]:
    """Return every active subscription (used by the scheduler)."""
    db = get_db()
    cursor = db[SUBS_COL].find({"active": True})
    return await cursor.to_list(length=1000)


async def deactivate_subscription(sub_id: str) -> None:
    """Mark a subscription as inactive (soft delete)."""
    from bson import ObjectId

    db = get_db()
    await db[SUBS_COL].update_one(
        {"_id": ObjectId(sub_id)},
        {"$set": {"active": False}},
    )


async def deactivate_all_user_subscriptions(user_id: int) -> int:
    """
    Deactivate all subscriptions for a user.
    Returns the number of documents modified.
    """
    db = get_db()
    result = await db[SUBS_COL].update_many(
        {"user_id": user_id, "active": True},
        {"$set": {"active": False}},
    )
    logger.info(f"Deactivated {result.modified_count} subscriptions for user {user_id}.")
    return result.modified_count


async def mark_subscription_checked(sub_id: str) -> None:
    """Update last_checked timestamp after a scheduler run."""
    from bson import ObjectId

    db = get_db()
    await db[SUBS_COL].update_one(
        {"_id": ObjectId(sub_id)},
        {"$set": {"last_checked": datetime.now(timezone.utc)}},
    )


# ══════════════════════════════════════════════════════════════════════════════
# Product cache operations
# ══════════════════════════════════════════════════════════════════════════════

async def get_cached_products(sub_id: str) -> list[dict]:
    """
    Retrieve previously cached product listings for a subscription.
    Used by the alert service to detect new listings.
    """
    db = get_db()
    doc = await db[CACHE_COL].find_one({"sub_id": sub_id})
    return doc.get("products", []) if doc else []


async def update_product_cache(sub_id: str, products: list[dict]) -> None:
    """
    Overwrite the product cache for a subscription.
    Called after each scheduler run.
    """
    db = get_db()
    await db[CACHE_COL].update_one(
        {"sub_id": sub_id},
        {
            "$set": {
                "products": products,
                "updated_at": datetime.now(timezone.utc),
            },
            "$setOnInsert": {"sub_id": sub_id},
        },
        upsert=True,
    )
    logger.debug(f"Updated product cache for subscription {sub_id} ({len(products)} items).")
