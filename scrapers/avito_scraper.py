"""
scrapers/avito_scraper.py
─────────────────────────
Scrapes product listings from Avito.ma (Morocco) or Avito.ru.
Uses Playwright for JavaScript-rendered pages + BeautifulSoup for parsing.

Target: https://www.avito.ma/fr/maroc/<category>?q=<product>
"""

from __future__ import annotations

import asyncio
from urllib.parse import urlencode, quote_plus

from bs4 import BeautifulSoup
from playwright.async_api import async_playwright, TimeoutError as PWTimeout
from tenacity import retry, stop_after_attempt, wait_exponential

from scrapers.base_scraper import BaseScraper, ProductListing
from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)

BASE_URL = "https://www.avito.ma/fr/maroc"


class AvitoScraper(BaseScraper):
    """Scrapes Avito.ma marketplace."""

    source_name = "Avito"

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def scrape(self, parsed_query: dict) -> list[ProductListing]:
        """
        Scrape Avito listings for a given parsed query.
        Returns up to 20 raw listings (ranking happens later).
        """
        product = parsed_query.get("product", "")
        max_price = parsed_query.get("max_price")

        if not product:
            return []

        # Build search URL
        params = {"q": product}
        if max_price:
            params["price_max"] = int(max_price)

        url = f"{BASE_URL}/offres?{urlencode(params)}"
        logger.info(f"[Avito] Scraping: {url}")

        listings: list[ProductListing] = []

        try:
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(
                    headless=config.SCRAPER_HEADLESS,
                    args=["--no-sandbox", "--disable-dev-shm-usage"],
                )
                page = await browser.new_page()

                # Block images/fonts to speed up scraping
                await page.route(
                    "**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2,ttf}",
                    lambda r: r.abort(),
                )

                await page.goto(url, timeout=config.SCRAPER_TIMEOUT_MS, wait_until="domcontentloaded")

                # Wait for listing cards to appear
                try:
                    await page.wait_for_selector("article", timeout=10000)
                except PWTimeout:
                    logger.warning("[Avito] No article elements found — page may have changed.")

                html = await page.content()
                await browser.close()

        except Exception as e:
            logger.error(f"[Avito] Playwright error: {e}")
            return []

        listings = self._parse_html(html)
        logger.info(f"[Avito] Found {len(listings)} listings.")
        return listings

    def _parse_html(self, html: str) -> list[ProductListing]:
        """Parse Avito listing page HTML into standardized ProductListing dicts."""
        soup = BeautifulSoup(html, "lxml")
        results: list[ProductListing] = []

        # Avito uses <article> tags for each listing
        cards = soup.find_all("article")

        for card in cards[:20]:  # limit to first 20 cards
            try:
                # Title
                title_el = card.find("h3") or card.find("p", class_=lambda c: c and "title" in c.lower())
                title = title_el.get_text(strip=True) if title_el else "Unknown"

                # Price
                price_el = card.find(attrs={"itemprop": "price"}) or card.find(
                    class_=lambda c: c and "price" in c.lower()
                )
                raw_price = price_el.get_text(strip=True) if price_el else "0"
                price = self._safe_price(raw_price)

                # Link
                link_el = card.find("a", href=True)
                link = ""
                if link_el:
                    href = link_el["href"]
                    link = href if href.startswith("http") else f"https://www.avito.ma{href}"

                # Image
                img_el = card.find("img")
                image = img_el.get("src") or img_el.get("data-src") if img_el else None

                # Location
                loc_el = card.find(class_=lambda c: c and "location" in c.lower())
                location = loc_el.get_text(strip=True) if loc_el else None

                if title and link:
                    results.append(
                        ProductListing(
                            title=title,
                            price=price,
                            currency="MAD",
                            link=link,
                            image=image,
                            source=self.source_name,
                            location=location,
                        )
                    )

            except Exception as e:
                logger.debug(f"[Avito] Error parsing card: {e}")
                continue

        return results
