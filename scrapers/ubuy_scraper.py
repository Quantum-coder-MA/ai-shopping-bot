"""
scrapers/ubuy_scraper.py
────────────────────────
Scrapes product listings from Ubuy.com — an international marketplace
with shipping to Morocco and North Africa.

Target: https://www.ubuy.ma/en/search/?q=<product>
"""

from __future__ import annotations

from urllib.parse import urlencode

from bs4 import BeautifulSoup
from playwright.async_api import async_playwright, TimeoutError as PWTimeout
from tenacity import retry, stop_after_attempt, wait_exponential

from scrapers.base_scraper import BaseScraper, ProductListing
from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)

BASE_URL = "https://www.ubuy.ma/en/search/"


class UbuyScraper(BaseScraper):
    """Scrapes Ubuy.ma international marketplace."""

    source_name = "Ubuy"

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def scrape(self, parsed_query: dict) -> list[ProductListing]:
        """
        Scrape Ubuy listings for a given parsed query.
        Returns up to 20 raw listings.
        """
        product = parsed_query.get("product", "")
        if not product:
            return []

        url = f"{BASE_URL}?{urlencode({'q': product})}"
        logger.info(f"[Ubuy] Scraping: {url}")

        try:
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(
                    headless=config.SCRAPER_HEADLESS,
                    args=["--no-sandbox", "--disable-dev-shm-usage"],
                )
                page = await browser.new_page()

                # Block heavy assets
                await page.route(
                    "**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2,ttf}",
                    lambda r: r.abort(),
                )

                # Set user agent to avoid bot detection
                await page.set_extra_http_headers(
                    {
                        "User-Agent": (
                            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/124.0.0.0 Safari/537.36"
                        )
                    }
                )

                await page.goto(url, timeout=config.SCRAPER_TIMEOUT_MS, wait_until="domcontentloaded")

                try:
                    await page.wait_for_selector(".product-img", timeout=10000)
                except PWTimeout:
                    logger.warning("[Ubuy] Product cards not found — page may have changed.")

                html = await page.content()
                await browser.close()

        except Exception as e:
            logger.error(f"[Ubuy] Playwright error: {e}")
            return []

        listings = self._parse_html(html)
        logger.info(f"[Ubuy] Found {len(listings)} listings.")
        return listings

    def _parse_html(self, html: str) -> list[ProductListing]:
        """Parse Ubuy search results HTML into standardized ProductListing dicts."""
        soup = BeautifulSoup(html, "lxml")
        results: list[ProductListing] = []

        # Ubuy typically uses product cards with class "product-description"
        cards = soup.select(".product-description, .product-card, [class*='product']")

        if not cards:
            # Fallback: try any div containing price indicators
            cards = soup.find_all("div", class_=lambda c: c and "product" in c.lower())

        for card in cards[:20]:
            try:
                # Title
                title_el = (
                    card.find("h3")
                    or card.find("h2")
                    or card.find(class_=lambda c: c and "title" in c.lower())
                    or card.find("a")
                )
                title = title_el.get_text(strip=True) if title_el else ""
                if not title or len(title) < 3:
                    continue

                # Price — look for USD price
                price_el = card.find(class_=lambda c: c and "price" in c.lower())
                raw_price = price_el.get_text(strip=True) if price_el else "0"
                price = self._safe_price(raw_price)

                # Link
                link_el = card.find("a", href=True)
                link = ""
                if link_el:
                    href = link_el["href"]
                    link = href if href.startswith("http") else f"https://www.ubuy.ma{href}"

                # Image — check for lazy-loaded images
                img_el = card.find("img")
                image = None
                if img_el:
                    image = (
                        img_el.get("data-src")
                        or img_el.get("data-lazy")
                        or img_el.get("src")
                    )

                if title and link:
                    results.append(
                        ProductListing(
                            title=title,
                            price=price,
                            currency="USD",
                            link=link,
                            image=image,
                            source=self.source_name,
                            location="International (ships to MA)",
                        )
                    )

            except Exception as e:
                logger.debug(f"[Ubuy] Error parsing card: {e}")
                continue

        return results
