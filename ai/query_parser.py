"""
ai/query_parser.py
──────────────────
Natural language query parser powered by Groq API + Llama 3.

Converts a free-text user message into a structured JSON query:

Input:  "find iphone 13 under 500 dollars"
Output: {
    "product":   "iphone 13",
    "max_price": 500.0,
    "condition": "any",       # "new" | "used" | "any"
    "category":  "electronics"
}

Falls back to a keyword-based parser if the API call fails.
"""

from __future__ import annotations

import json
import re

from groq import AsyncGroq
from tenacity import retry, stop_after_attempt, wait_fixed

from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)

# ─── Groq client (shared) ─────────────────────────────────────────────────────
_groq_client: AsyncGroq | None = None


def _get_client() -> AsyncGroq:
    global _groq_client
    if _groq_client is None:
        _groq_client = AsyncGroq(api_key=config.GROQ_API_KEY)
    return _groq_client


# ─── System prompt ─────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are a product search query parser for a shopping assistant.

Given a user's natural language message, extract a structured JSON object with:
  - "product":   the product name to search (string, required)
  - "max_price": maximum price in numbers only (float or null)
  - "condition": "new", "used", or "any" (default "any")
  - "category":  one of "electronics", "clothing", "vehicles", "furniture", "sports", "other"

Rules:
  - Return ONLY valid JSON. No markdown, no explanation, no extra text.
  - If no max price is mentioned, set max_price to null.
  - Normalize the product name (lowercase, no special chars).
  - If the user says "cheap" or "budget", that is a price preference, not a product name.

Examples:
  Input:  "find iphone 13 under 500$"
  Output: {"product": "iphone 13", "max_price": 500.0, "condition": "any", "category": "electronics"}

  Input:  "cheap gaming laptop"
  Output: {"product": "gaming laptop", "max_price": null, "condition": "any", "category": "electronics"}

  Input:  "used mountain bike near me"
  Output: {"product": "mountain bike", "max_price": null, "condition": "used", "category": "sports"}
"""


@retry(stop=stop_after_attempt(3), wait=wait_fixed(2))
async def parse_query(raw_query: str) -> dict:
    """
    Convert a free-text user query into a structured dict using Llama 3 via Groq.

    Args:
        raw_query: Raw user input, e.g. "find iphone 13 under 500 dollars"

    Returns:
        Structured dict with keys: product, max_price, condition, category
    """
    logger.info(f"Parsing query: '{raw_query}'")

    try:
        client = _get_client()
        response = await client.chat.completions.create(
            model=config.GROQ_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": raw_query},
            ],
            temperature=0.1,       # Low temperature for deterministic output
            max_tokens=256,
            response_format={"type": "json_object"},
        )

        raw_output = response.choices[0].message.content
        parsed = json.loads(raw_output)

        # Validate required field
        if "product" not in parsed or not parsed["product"]:
            raise ValueError("Missing 'product' key in parsed output.")

        # Normalize types
        parsed["max_price"] = float(parsed["max_price"]) if parsed.get("max_price") else None
        parsed["condition"] = parsed.get("condition", "any").lower()
        parsed["category"] = parsed.get("category", "other").lower()

        logger.info(f"Parsed result: {parsed}")
        return parsed

    except Exception as e:
        logger.warning(f"Groq API failed ({e}), falling back to keyword parser.")
        return _fallback_parser(raw_query)


def _fallback_parser(raw_query: str) -> dict:
    """
    Simple regex-based fallback parser used when the Groq API is unavailable.
    Less accurate than Llama 3 but ensures the bot keeps working.
    """
    text = raw_query.lower().strip()

    # Extract max price: look for patterns like "under 500", "500$", "500 usd"
    price_match = re.search(
        r"(?:under|max|below|less than|up to)?\s*(\d[\d,\.]*)\s*(?:\$|usd|dollars|mad|dh|€)?",
        text,
    )
    max_price = float(price_match.group(1).replace(",", "")) if price_match else None

    # Strip noise words to extract product name
    stop_words = {
        "find", "search", "get", "show", "i want", "need", "looking for",
        "cheap", "budget", "affordable", "best", "good", "new", "used",
        "near me", "local", "under", "below", "max", "less than",
        "monitor", "alert", "watch", "track", "notify",
    }
    tokens = [w for w in text.split() if w not in stop_words and not w.isdigit()]
    product = " ".join(tokens[:5]).strip()  # keep first 5 meaningful tokens

    # Detect condition
    condition = "any"
    if "used" in text or "second hand" in text or "refurbished" in text:
        condition = "used"
    elif "new" in text:
        condition = "new"

    # Detect category
    category_map = {
        "electronics": ["phone", "laptop", "pc", "tablet", "iphone", "samsung", "computer", "gpu", "cpu"],
        "vehicles": ["car", "bike", "motorcycle", "truck", "scooter"],
        "clothing": ["shoes", "jacket", "shirt", "dress", "nike", "adidas"],
        "furniture": ["chair", "table", "sofa", "desk", "bed"],
        "sports": ["mountain bike", "bicycle", "gym", "tennis", "football"],
    }
    category = "other"
    for cat, keywords in category_map.items():
        if any(kw in text for kw in keywords):
            category = cat
            break

    return {
        "product": product,
        "max_price": max_price,
        "condition": condition,
        "category": category,
    }
