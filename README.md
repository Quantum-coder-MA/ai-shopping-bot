# 🛒 AI Shopping Agent — Telegram Bot

A production-ready Telegram bot that uses **Llama 3 via Groq** to understand natural language product queries, scrapes multiple marketplaces in real-time, ranks results, and delivers deal alerts — all inside Telegram.

---

## Features

| Feature | Details |
|---|---|
| 🧠 NLP Query Parsing | Groq API + Llama 3 converts free text into structured queries |
| 🔍 Multi-Site Scraping | Avito, Ubuy (Playwright + BeautifulSoup4) |
| 📊 Smart Ranking | Price, keyword match, listing freshness |
| 🔔 Deal Alerts | Subscribe to searches, get notified on new listings or price drops |
| ⏱ Background Jobs | APScheduler re-runs subscriptions every 5 minutes |
| 🗄 MongoDB Atlas | Stores users, subscriptions, product cache |

---

## Quick Start

### 1. Clone & install

```bash
git clone https://github.com/yourname/ai-shopping-bot.git
cd ai-shopping-bot
pip install -r requirements.txt
playwright install chromium
```

### 2. Configure environment

```bash
cp .env.example .env
# Fill in your values
```

### 3. Run locally (polling mode)

```bash
python main.py
```

---

## Telegram Commands

| Command | Description |
|---|---|
| `/start` | Register and welcome message |
| `/help` | Show all commands |
| `/search <query>` | Search for a product now |
| `/monitor <query>` | Subscribe to deal alerts |
| `/subscriptions` | View active subscriptions |
| `/stop` | Cancel all subscriptions |

**Natural language also works:**
- `find iphone 13 under 500`
- `cheap gaming laptop`
- `monitor nike shoes under 200`

---

## Project Structure

```
ai-shopping-bot/
├── bot/
│   ├── bot.py           # Bot initialization & webhook setup
│   ├── handlers.py      # Command & message handlers
│   └── keyboards.py     # Inline keyboard builders
├── ai/
│   └── query_parser.py  # Groq/Llama 3 NLP parser
├── scrapers/
│   ├── base_scraper.py  # Abstract base class
│   ├── avito_scraper.py
│   ├── ubuy_scraper.py
│   └── facebook_scraper.py
├── services/
│   ├── search_service.py   # Orchestrates scrapers
│   ├── ranking_service.py  # Scoring algorithm
│   └── alert_service.py    # Diff & notify logic
├── database/
│   ├── mongo.py         # Connection & client
│   └── models.py        # CRUD operations
├── scheduler/
│   └── jobs.py          # APScheduler background jobs
├── utils/
│   ├── config.py        # Settings from .env
│   └── logger.py        # Structured logging
├── main.py              # Entry point
├── Dockerfile
├── requirements.txt
└── .env.example
```

---

## Deployment on Render.com

See [Deployment](#deployment) section below.

### Environment Variables (Render Dashboard)

| Variable | Description |
|---|---|
| `TELEGRAM_BOT_TOKEN` | From @BotFather |
| `MONGO_URI` | MongoDB Atlas connection string |
| `GROQ_API_KEY` | From console.groq.com |
| `WEBHOOK_URL` | Your Render service URL |
| `PORT` | 8000 (Render sets this automatically) |
| `LOG_LEVEL` | INFO or DEBUG |

---

## Deployment

1. Push to GitHub
2. Create a **Web Service** on [Render.com](https://render.com)
3. Set environment variables in the Render dashboard
4. Render auto-detects the `Dockerfile`
5. The bot auto-switches from polling to webhook mode when `WEBHOOK_URL` is set

---

## Architecture Diagram

```
Telegram User
     │
     ▼
[Webhook / Polling]
     │
     ▼
[Handlers] ──► [AI Parser (Groq)] ──► structured query
     │
     ▼
[Search Service]
     ├──► Avito Scraper   (Playwright)
     └──► Ubuy Scraper    (Playwright)
     │
     ▼
[Ranking Service] ──► top 10 results
     │
     ▼
[Telegram Response]
     
[APScheduler] ──► every 5 min ──► re-run subscriptions
                                 ──► diff vs cache
                                 ──► send alerts
```

---

## License

MIT — free to use for academic and personal projects.
