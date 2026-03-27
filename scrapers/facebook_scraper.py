"""
scrapers/facebook_scraper.py
─────────────────────────────
Facebook Marketplace scraper — best-effort implementation.

⚠️  Note: Facebook Marketplace requires login for full access.
This scraper attempts the public search endpoint and gracefully returns
an empty list if it hits the login wall.

For a university project, this demonstrates the scraper architecture
while the primary data comes from Avito and Ubuy.
"""

from __future__ import annotations

from urllib.parse import urlencode

from bs4 import BeautifulSoup
from playwright.async_api import async_playwright, TimeoutError as PWTimeout

from scrapers.base_scraper import BaseScraper, ProductListing
from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)

BASE_URL = "https://www.facebook.com/marketplace/search"


class FacebookMarketplaceScraper(BaseScraper):
    """
    Facebook Marketplace scraper.
    Returns empty list gracefully if login is required.
    """

    source_name = "Facebook Marketplace"

    async def scrape(self, parsed_query: dict) -> list[ProductListing]:
        """
        Attempt to scrape Facebook Marketplace.
        Fails silently if the login wall is encountered.
        """
        product = parsed_query.get("product", "")
        if not product:
            return []

        params = {"query": product}
        max_price = parsed_query.get("max_price")
        if max_price:
            params["maxPrice"] = int(max_price)

        url = f"{BASE_URL}/?{urlencode(params)}"
        logger.info(f"[Facebook] Attempting scrape: {url}")

        try:
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(
                    headless=config.SCRAPER_HEADLESS,
                    args=["--no-sandbox", "--disable-dev-shm-usage"],
                )
                page = await browser.new_page()

                await page.goto(url, timeout=config.SCRAPER_TIMEOUT_MS, wait_until="domcontentloaded")

                # Detect login wall
                content = await page.content()
                if "log in" in content.lower() or "login" in content.lower():
                    logger.warning("[Facebook] Login wall detected — returning empty results.")
                    await browser.close()
                    return []

                html = content
                await browser.close()

        except Exception as e:
            logger.warning(f"[Facebook] Scraping failed (expected): {e}")
            return []

        listings = self._parse_html(html)
        logger.info(f"[Facebook] Found {len(listings)} listings.")
        return listings

    def _parse_html(self, html: str) -> list[ProductListing]:
        """Parse Facebook Marketplace listings HTML."""
        soup = BeautifulSoup(html, "lxml")
        results: list[ProductListing] = []

        # Facebook Marketplace uses aria-labels on listing divs
        cards = soup.find_all("div", attrs={"aria-label": True})

        for card in cards[:15]:
            try:
                title_el = card.find("span")
                title = title_el.get_text(strip=True) if title_el else ""
                if not title:
                    continue

                price_els = card.find_all("span")
                price = 0.0
                for el in price_els:
                    text = el.get_text(strip=True)
                    if any(c in text for c in ["$", "MAD", "€", "£"]):
                        price = self._safe_price(text)
                        break

                link_el = card.find("a", href=True)
                link = ""
                if link_el:
                    href = link_el["href"]
                    link = href if href.startswith("http") else f"https://www.facebook.com{href}"

                img_el = card.find("img")
                image = img_el.get("src") if img_el else None

                if title and link:
                    results.append(
                        ProductListing(
                            title=title,
                            price=price,
                            currency="MAD",
                            link=link,
                            image=image,
                            source=self.source_name,
                            location=None,
                        )
                    )
            except Exception as e:
                logger.debug(f"[Facebook] Card parse error: {e}")
                continue

        return results
