"""
services/alert_service.py
──────────────────────────
Responsible for:
  1. Diffing new scrape results against the cached product list
  2. Detecting new listings and price drops
  3. Sending Telegram alert messages to subscribed users
  4. Formatting product cards for Telegram (used by both search & alerts)

Called by the scheduler (scheduler/jobs.py) on every background tick.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from telegram import Bot
from telegram.constants import ParseMode

from database.models import (
    get_cached_products,
    update_product_cache,
    mark_subscription_checked,
)
from scrapers.base_scraper import ProductListing
from utils.logger import get_logger

if TYPE_CHECKING:
    pass

logger = get_logger(__name__)

# Price drop threshold — alert if price drops by more than this fraction
PRICE_DROP_THRESHOLD = 0.05  # 5%


# ══════════════════════════════════════════════════════════════════════════════
# Formatting
# ══════════════════════════════════════════════════════════════════════════════

def _escape_md(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    special = r"\_*[]()~`>#+-=|{}.!"
    return re.sub(f"([{re.escape(special)}])", r"\\\1", str(text))


def format_product_message(product: ProductListing) -> str:
    """
    Format a single product listing as a Telegram MarkdownV2 message.

    Example output:
        🖥 Gaming Laptop ASUS ROG
        💰 4 500 MAD
        📍 Avito · Casablanca
        🔗 https://avito.ma/...
    """
    title    = _escape_md(product.get("title", "Unknown"))
    price    = product.get("price", 0)
    currency = _escape_md(product.get("currency", ""))
    source   = _escape_md(product.get("source", ""))
    location = _escape_md(product.get("location") or "")
    link     = product.get("link", "")

    # Format price
    if price and price > 0:
        price_str = f"{price:,.0f} {currency}".strip()
    else:
        price_str = "Price not listed"

    # Source + location line
    source_line = source
    if location:
        source_line += f" · {location}"

    return (
        f"*{title}*\n"
        f"💰 {_escape_md(price_str)}\n"
        f"📍 {source_line}\n"
        f"🔗 {link}"
    )


def format_alert_header(raw_query: str, alert_type: str) -> str:
    """Format the header message sent before alert product cards."""
    query_escaped = _escape_md(raw_query)
    if alert_type == "new":
        return f"🔔 *New deal found\\!*\nQuery: _{query_escaped}_\n"
    elif alert_type == "drop":
        return f"📉 *Price drop detected\\!*\nQuery: _{query_escaped}_\n"
    return f"🛎 *Deal Alert*\nQuery: _{query_escaped}_\n"


# ══════════════════════════════════════════════════════════════════════════════
# Diffing logic
# ══════════════════════════════════════════════════════════════════════════════

def _build_link_map(products: list[dict]) -> dict[str, dict]:
    """Build a {link: product} lookup for fast comparison."""
    return {p["link"]: p for p in products if p.get("link")}


def find_new_listings(
    current: list[ProductListing],
    cached: list[dict],
) -> list[ProductListing]:
    """
    Return listings in `current` whose links are not in `cached`.
    These are brand-new listings since the last check.
    """
    cached_links = {p["link"] for p in cached if p.get("link")}
    return [p for p in current if p.get("link") and p["link"] not in cached_links]


def find_price_drops(
    current: list[ProductListing],
    cached: list[dict],
) -> list[tuple[ProductListing, float]]:
    """
    Return (listing, old_price) tuples where the price dropped by more than
    PRICE_DROP_THRESHOLD compared to the cached version.
    """
    cached_map = _build_link_map(cached)
    drops = []

    for product in current:
        link = product.get("link")
        if not link or link not in cached_map:
            continue

        old_price = cached_map[link].get("price", 0)
        new_price = product.get("price", 0)

        if old_price > 0 and new_price > 0 and new_price < old_price:
            drop_ratio = (old_price - new_price) / old_price
            if drop_ratio >= PRICE_DROP_THRESHOLD:
                drops.append((product, old_price))

    return drops


# ══════════════════════════════════════════════════════════════════════════════
# Alert dispatch
# ══════════════════════════════════════════════════════════════════════════════

async def process_subscription_alerts(
    bot: Bot,
    sub: dict,
    current_results: list[ProductListing],
) -> None:
    """
    Compare current scrape results to the cache for this subscription.
    Send Telegram alerts for new listings and price drops.
    Update the cache and mark the subscription as checked.

    Args:
        bot:             Telegram Bot instance for sending messages.
        sub:             Subscription document from MongoDB.
        current_results: Fresh scrape results for this subscription's query.
    """
    sub_id  = str(sub["_id"])
    user_id = sub["user_id"]
    query   = sub.get("query", "")

    logger.info(f"Processing alerts for subscription {sub_id} (user {user_id}).")

    # Fetch previous cache
    cached = await get_cached_products(sub_id)

    if not cached:
        # First run — populate cache, no alerts yet
        logger.info(f"  First run for sub {sub_id}, populating cache.")
        await update_product_cache(sub_id, list(current_results))
        await mark_subscription_checked(sub_id)
        return

    alerts_sent = 0

    # ── New listings ──────────────────────────────────────────────────────
    new_listings = find_new_listings(current_results, cached)
    for product in new_listings[:3]:   # cap at 3 alerts per tick
        try:
            header = format_alert_header(query, "new")
            card   = format_product_message(product)
            await bot.send_message(
                chat_id=user_id,
                text=header + card,
                parse_mode=ParseMode.MARKDOWN_V2,
                disable_web_page_preview=False,
            )
            alerts_sent += 1
        except Exception as e:
            logger.warning(f"  Failed to send new-listing alert to {user_id}: {e}")

    # ── Price drops ───────────────────────────────────────────────────────
    price_drops = find_price_drops(current_results, cached)
    for product, old_price in price_drops[:3]:
        try:
            currency = product.get("currency", "")
            drop_pct = round(
                (old_price - product["price"]) / old_price * 100, 1
            )
            header = format_alert_header(query, "drop")
            card   = format_product_message(product)
            drop_note = (
                f"\n📉 Was: {old_price:,.0f} {_escape_md(currency)} "
                f"\\(-{_escape_md(str(drop_pct))}%\\)"
            )
            await bot.send_message(
                chat_id=user_id,
                text=header + card + drop_note,
                parse_mode=ParseMode.MARKDOWN_V2,
                disable_web_page_preview=False,
            )
            alerts_sent += 1
        except Exception as e:
            logger.warning(f"  Failed to send price-drop alert to {user_id}: {e}")

    logger.info(f"  Sent {alerts_sent} alert(s) for sub {sub_id}.")

    # ── Update cache & mark checked ───────────────────────────────────────
    await update_product_cache(sub_id, list(current_results))
    await mark_subscription_checked(sub_id)
