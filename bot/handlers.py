"""
bot/handlers.py
───────────────
All Telegram command and message handlers.

Handlers are registered in bot/bot.py.
Each handler is async and follows the python-telegram-bot v21 pattern.
"""

from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

from ai.query_parser import parse_query
from services.search_service import run_search
from services.alert_service import format_product_message
from database.models import (
    upsert_user,
    create_subscription,
    get_user_subscriptions,
    deactivate_subscription,
    deactivate_all_user_subscriptions,
)
from bot.keyboards import subscriptions_keyboard
from utils.logger import get_logger

logger = get_logger(__name__)

# ─── Helper ───────────────────────────────────────────────────────────────────

TYPING_ACTION = "typing"

HELP_TEXT = """
🤖 *AI Shopping Agent* — Commands

/start  — Register and get started
/help   — Show this message
/search \\<query\\> — Search for a product now
/monitor \\<query\\> — Subscribe to deal alerts
/subscriptions — View & manage your active alerts
/stop — Cancel all subscriptions

*Natural language examples:*
• `find iphone 13 under 500`
• `cheap gaming laptop`
• `monitor nike shoes under 200`
"""


async def _register_user(update: Update) -> None:
    """Upsert the Telegram user into MongoDB."""
    user = update.effective_user
    await upsert_user(
        user_id=user.id,
        username=user.username,
        first_name=user.first_name,
    )


# ══════════════════════════════════════════════════════════════════════════════
# Command handlers
# ══════════════════════════════════════════════════════════════════════════════

async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/start — register user and send welcome message."""
    await _register_user(update)
    user = update.effective_user
    await update.message.reply_text(
        f"👋 Welcome, *{user.first_name}*\\!\n\n"
        "I'm your *AI Shopping Agent*\\. Send me a product search in plain English "
        "and I'll find the best deals across multiple marketplaces\\.\n\n"
        "Type /help to see all commands\\.",
        parse_mode=ParseMode.MARKDOWN_V2,
    )


async def help_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/help — display command reference."""
    await update.message.reply_text(HELP_TEXT, parse_mode=ParseMode.MARKDOWN_V2)


async def search_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /search <query> — Parse query with AI and run scrapers.
    Also handles plain message searches detected in message_handler.
    """
    await _register_user(update)

    # Extract query either from command args or the message text itself
    raw_query = " ".join(context.args) if context.args else update.message.text
    if not raw_query or raw_query.strip() == "/search":
        await update.message.reply_text(
            "Please provide a search query\\.\nExample: `/search gaming laptop under 800`",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    await update.message.chat.send_action(TYPING_ACTION)

    # 1. Parse query with AI
    status_msg = await update.message.reply_text("🧠 Parsing your query…")
    parsed = await parse_query(raw_query)
    logger.info(f"Parsed query for user {update.effective_user.id}: {parsed}")

    # 2. Run scrapers
    await status_msg.edit_text("🔍 Scraping marketplaces…")
    results = await run_search(parsed)

    if not results:
        await status_msg.edit_text(
            "😕 No listings found\\. Try a different query or check back later\\.",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    # 3. Send results
    await status_msg.edit_text(
        f"🎯 Found *{len(results)}* deals for *{parsed.get('product', raw_query)}*\\:",
        parse_mode=ParseMode.MARKDOWN_V2,
    )

    for product in results:
        msg = format_product_message(product)
        try:
            await update.message.reply_text(
                msg,
                parse_mode=ParseMode.MARKDOWN_V2,
                disable_web_page_preview=False,
            )
        except Exception as e:
            logger.warning(f"Failed to send product card: {e}")


async def monitor_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /monitor <query> — Subscribe to deal alerts for a query.
    The scheduler will re-run this search every N minutes.
    """
    await _register_user(update)

    raw_query = " ".join(context.args) if context.args else ""
    if not raw_query:
        await update.message.reply_text(
            "Please provide a query to monitor\\.\nExample: `/monitor iphone 13 under 500`",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    await update.message.chat.send_action(TYPING_ACTION)

    # Parse the query with AI so we store the structured form
    parsed = await parse_query(raw_query)

    sub_id = await create_subscription(
        user_id=update.effective_user.id,
        raw_query=raw_query,
        parsed_query=parsed,
    )

    await update.message.reply_text(
        f"🔔 *Alert active\\!*\n\n"
        f"I'll monitor *{parsed.get('product', raw_query)}* and notify you when "
        f"new deals appear or prices drop\\.\n\n"
        f"Use /subscriptions to manage your alerts\\.",
        parse_mode=ParseMode.MARKDOWN_V2,
    )


async def subscriptions_handler(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """/subscriptions — list active subscriptions with cancel buttons."""
    await _register_user(update)

    subs = await get_user_subscriptions(update.effective_user.id)
    if not subs:
        await update.message.reply_text(
            "You have no active subscriptions\\.\n"
            "Use /monitor to set up a deal alert\\.",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    keyboard = subscriptions_keyboard(subs)
    await update.message.reply_text(
        f"📋 You have *{len(subs)}* active alert\\(s\\):",
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=keyboard,
    )


async def stop_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/stop — cancel all subscriptions for this user."""
    count = await deactivate_all_user_subscriptions(update.effective_user.id)
    if count:
        await update.message.reply_text(
            f"🛑 Cancelled *{count}* subscription\\(s\\)\\. You won't receive any more alerts\\.",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
    else:
        await update.message.reply_text("You have no active subscriptions to cancel\\.")


# ══════════════════════════════════════════════════════════════════════════════
# Inline keyboard callback handler
# ══════════════════════════════════════════════════════════════════════════════

async def button_callback_handler(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle inline keyboard button presses."""
    query = update.callback_query
    await query.answer()

    data = query.data

    if data.startswith("cancel_") and data != "cancel_all":
        sub_id = data.split("cancel_")[1]
        await deactivate_subscription(sub_id)
        await query.edit_message_text("✅ Subscription cancelled\\.", parse_mode=ParseMode.MARKDOWN_V2)

    elif data == "cancel_all":
        count = await deactivate_all_user_subscriptions(query.from_user.id)
        await query.edit_message_text(
            f"🛑 All *{count}* subscription\\(s\\) cancelled\\.",
            parse_mode=ParseMode.MARKDOWN_V2,
        )


# ══════════════════════════════════════════════════════════════════════════════
# Free-text message handler (NLP routing)
# ══════════════════════════════════════════════════════════════════════════════

MONITOR_KEYWORDS = {"monitor", "alert", "watch", "notify", "track"}


async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle plain text messages.
    Routes to monitor_handler or search_handler based on intent keywords.
    """
    if not update.message or not update.message.text:
        return

    text = update.message.text.lower().strip()
    first_word = text.split()[0] if text.split() else ""

    if first_word in MONITOR_KEYWORDS:
        # Strip the trigger word before passing to monitor handler
        context.args = update.message.text.split()[1:]
        await monitor_handler(update, context)
    else:
        # Default: treat as a search
        await search_handler(update, context)
