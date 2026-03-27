"""
services/search_service.py
───────────────────────────
Orchestrates all scrapers and the ranking service.

Flow:
  1. Fan out to all enabled scrapers concurrently (asyncio.gather)
  2. Merge results into a single list
  3. Pass combined list to ranking_service.rank_products
  4. Return the top N ranked listings

Adding a new scraper: instantiate it in SCRAPERS below — nothing else changes.
"""

from __future__ import annotations

import asyncio

from scrapers.avito_scraper import AvitoScraper
from scrapers.ubuy_scraper import UbuyScraper
from scrapers.facebook_scraper import FacebookMarketplaceScraper
from scrapers.base_scraper import ProductListing
from services.ranking_service import rank_products
from utils.logger import get_logger

logger = get_logger(__name__)

# ─── Registered scrapers ───────────────────────────────────────────────────────
# To disable a scraper, simply comment it out.
SCRAPERS = [
    AvitoScraper(),
    UbuyScraper(),
    FacebookMarketplaceScraper(),
]


async def run_search(parsed_query: dict) -> list[ProductListing]:
    """
    Run all scrapers concurrently for a parsed query and return ranked results.

    Args:
        parsed_query: Structured query from ai.query_parser.parse_query()

    Returns:
        Ranked list of ProductListing dicts (top N, where N = config.MAX_RESULTS).
    """
    product = parsed_query.get("product", "<unknown>")
    logger.info(f"Starting search for: '{product}'  max_price={parsed_query.get('max_price')}")

    # Run all scrapers concurrently; catch individual failures gracefully
    tasks = [_safe_scrape(scraper, parsed_query) for scraper in SCRAPERS]
    results_per_scraper = await asyncio.gather(*tasks)

    # Flatten results from all scrapers
    all_products: list[ProductListing] = []
    for scraper, listings in zip(SCRAPERS, results_per_scraper):
        logger.info(f"  {scraper.source_name}: {len(listings)} raw listings")
        all_products.extend(listings)

    logger.info(f"Total raw listings before ranking: {len(all_products)}")

    # Rank and return top results
    ranked = rank_products(all_products, parsed_query)
    logger.info(f"Returning {len(ranked)} ranked listings.")
    return ranked


async def _safe_scrape(scraper, parsed_query: dict) -> list[ProductListing]:
    """
    Run a single scraper and return an empty list on any exception.
    Prevents one failing scraper from killing the entire search.
    """
    try:
        return await scraper.scrape(parsed_query)
    except Exception as e:
        logger.error(f"Scraper {scraper.source_name} failed: {e}")
        return []
