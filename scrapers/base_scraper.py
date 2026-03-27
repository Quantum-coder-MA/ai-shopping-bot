"""
scrapers/base_scraper.py
────────────────────────
Abstract base class for all marketplace scrapers.

Every scraper must:
  • Inherit from BaseScraper
  • Implement the `scrape` method
  • Return a list of ProductListing dicts matching the standard schema

Standard product schema:
{
    "title":    str,
    "price":    float,
    "currency": str,        # e.g. "USD", "MAD"
    "link":     str,        # absolute URL to listing
    "image":    str | None, # URL to thumbnail
    "source":   str,        # e.g. "Avito", "Ubuy"
    "location": str | None, # city / region
}
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TypedDict


class ProductListing(TypedDict):
    title: str
    price: float
    currency: str
    link: str
    image: str | None
    source: str
    location: str | None


class BaseScraper(ABC):
    """
    Abstract marketplace scraper.
    Subclasses implement `scrape()` and return a list of ProductListing dicts.
    """

    source_name: str = "Unknown"

    @abstractmethod
    async def scrape(self, parsed_query: dict) -> list[ProductListing]:
        """
        Perform the scrape and return standardized listings.

        Args:
            parsed_query: Structured query from the AI parser, e.g.
                {
                    "product":   "iphone 13",
                    "max_price": 500,
                    "condition": "any",
                    "category":  "electronics"
                }

        Returns:
            List of ProductListing dicts.
        """
        ...

    def _safe_price(self, raw: str) -> float:
        """
        Convert a raw price string like '$1,299' or '12 000 MAD' to a float.
        Returns 0.0 if parsing fails.
        """
        import re
        digits = re.sub(r"[^\d.]", "", raw.replace(",", "."))
        # Keep only first decimal point
        parts = digits.split(".")
        if len(parts) > 2:
            digits = parts[0] + "." + "".join(parts[1:])
        try:
            return float(digits)
        except ValueError:
            return 0.0
