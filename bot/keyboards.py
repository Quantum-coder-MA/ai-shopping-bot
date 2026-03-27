"""
bot/keyboards.py
────────────────
Reusable inline keyboard builders.
Keeps handler code clean and free of UI construction logic.
"""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup


def subscriptions_keyboard(subscriptions: list[dict]) -> InlineKeyboardMarkup:
    """
    Build an inline keyboard listing active subscriptions.
    Each row has the query text and a ❌ cancel button.
    """
    from bson import ObjectId

    buttons = []
    for sub in subscriptions:
        sub_id = str(sub["_id"])
        query_preview = sub["query"][:35] + ("…" if len(sub["query"]) > 35 else "")
        buttons.append(
            [
                InlineKeyboardButton(f"🔔 {query_preview}", callback_data=f"view_{sub_id}"),
                InlineKeyboardButton("❌ Cancel", callback_data=f"cancel_{sub_id}"),
            ]
        )

    buttons.append(
        [InlineKeyboardButton("🛑 Cancel All", callback_data="cancel_all")]
    )

    return InlineKeyboardMarkup(buttons)


def search_result_keyboard(link: str) -> InlineKeyboardMarkup:
    """Single button linking to a product listing."""
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔗 View Listing", url=link)]]
    )


def confirm_monitor_keyboard(query: str) -> InlineKeyboardMarkup:
    """Confirmation buttons for starting a price monitor."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Yes, monitor it", callback_data=f"monitor_confirm"),
                InlineKeyboardButton("❌ No thanks", callback_data="monitor_cancel"),
            ]
        ]
    )
