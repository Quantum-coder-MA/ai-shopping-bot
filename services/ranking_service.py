"""
services/ranking_service.py
────────────────────────────
Ranks raw scraper results using a weighted scoring algorithm.

Scoring factors (all normalized to 0–1, higher = better):
  1. Price score      — cheaper relative to query max_price scores higher
  2. Keyword score    — how many query words appear in the title
  3. Freshness score  — placeholder (could use listing age if scrapers return it)

Final score = 0.5 * price_score + 0.3 * keyword_score + 0.2 * freshness_score

Returns the top N results sorted by final score descending.
"""

from __future__ import annotations

import re
from scrapers.base_scraper import ProductListing
from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)


def rank_products(
    products: list[ProductListing],
    parsed_query: dict,
) -> list[ProductListing]:
    """
    Score and rank a list of raw product listings.

    Args:
        products:     Combined results from all scrapers.
        parsed_query: Structured query from the AI parser.

    Returns:
        Top N listings sorted by score descending (N = config.MAX_RESULTS).
    """
    if not products:
        return []

    product_name: str = parsed_query.get("product", "")
    max_price: float | None = parsed_query.get("max_price")

    # Step 1: filter out listings with no title or no link
    valid = [p for p in products if p.get("title") and p.get("link")]

    # Step 2: filter by max_price if specified
    if max_price and max_price > 0:
        within_budget = [p for p in valid if p["price"] <= max_price or p["price"] == 0.0]
        # If filter removes everything, relax it (price might not have been parsed)
        valid = within_budget if within_budget else valid

    # Step 3: score each listing
    scored = []
    prices = [p["price"] for p in valid if p["price"] > 0]
    min_price = min(prices) if prices else 1.0
    max_found_price = max(prices) if prices else 1.0

    query_words = set(re.sub(r"[^\w\s]", "", product_name.lower()).split())

    for product in valid:
        score = _score(
            product=product,
            query_words=query_words,
            min_price=min_price,
            max_found_price=max_found_price,
            budget_ceiling=max_price,
        )
        scored.append((score, product))

    # Step 4: sort by score descending, deduplicate by link
    scored.sort(key=lambda x: x[0], reverse=True)

    seen_links: set[str] = set()
    results: list[ProductListing] = []

    for _, product in scored:
        link = product["link"]
        if link not in seen_links:
            seen_links.add(link)
            results.append(product)
        if len(results) >= config.MAX_RESULTS:
            break

    logger.info(
        f"Ranked {len(valid)} listings → returning top {len(results)}."
    )
    return results


# ─── Private scoring helpers ───────────────────────────────────────────────────

def _score(
    product: ProductListing,
    query_words: set[str],
    min_price: float,
    max_found_price: float,
    budget_ceiling: float | None,
) -> float:
    """Compute a composite score in range [0, 1] for a single product."""
    return (
        0.50 * _price_score(product["price"], min_price, max_found_price, budget_ceiling)
        + 0.30 * _keyword_score(product["title"], query_words)
        + 0.20 * _freshness_score(product)
    )


def _price_score(
    price: float,
    min_price: float,
    max_price: float,
    budget_ceiling: float | None,
) -> float:
    """
    Lower price → higher score.
    Products with price = 0 (unparseable) receive a neutral 0.5.
    Products over budget_ceiling receive a penalty of 0.1.
    """
    if price <= 0:
        return 0.5

    if budget_ceiling and price > budget_ceiling:
        return 0.1  # penalty for over-budget items

    price_range = max_price - min_price
    if price_range == 0:
        return 1.0

    # Invert: cheapest → 1.0, most expensive → 0.0
    return 1.0 - (price - min_price) / price_range


def _keyword_score(title: str, query_words: set[str]) -> float:
    """
    Fraction of query words found in the product title.
    Returns 1.0 if all query words are present.
    """
    if not query_words:
        return 0.5

    title_lower = title.lower()
    matches = sum(1 for word in query_words if word in title_lower)
    return matches / len(query_words)


def _freshness_score(product: ProductListing) -> float:
    """
    Freshness score placeholder.
    Future improvement: parse listing date and penalize old listings.
    Currently returns a neutral 0.5 for all listings.
    """
    return 0.5
