# 📡 tw-stock-radar

> **Language**: English ↔ [繁體中文](README.md)

A personal **Taiwan-stock AI monitoring radar**. It watches your **holdings / high-focus / general watchlist** (supporting TSE `.TW` and TPEx `.TWO` listed equities and ETFs, such as TSMC `2330.TW`, UMC `2303.TW`, and Yuanta Taiwan 50 `0050.TW`), computes technical indicators, detects abnormal events with a rules engine, and a resident **AI analyst** (any OpenAI-compatible LLM) proactively produces **structured research and risk reminders** — with Email / Telegram alerts on major events. The UI uses the **Taiwan color convention (🔴 up / 🟢 down)**.

> ⚠️ **Disclaimer**: This tool is for **personal monitoring and investment research only**.
> It **never places orders, never connects to any broker trading API, and never guarantees profit**. AI output is research and risk commentary, **not investment advice**. You are responsible for your own decisions.

<p align="center">
  <img src="docs/img/portfolio.png" width="80%" alt="Portfolio: heatmap + groups + P&L" />
</p>

---

## 🖼️ Screenshots

| Portfolio (heatmap + groups + P&L) | Candlestick (drag-to-pan / scroll-zoom / range buttons) |
| :---: | :---: |
| ![Portfolio](docs/img/portfolio.png) | ![Candles](docs/img/kline.png) |
| **Watchlist (buy-zone highlights)** | **AI Analyst (structured research)** |
| ![Watchlist](docs/img/watchlist.png) | ![AI](docs/img/ai_analyst.png) |

---

## ✨ Features

| Module | What it does |
| --- | --- |
| Real-time quotes | Polled via **yfinance** for live prices, and supports manually adding any custom Taiwan stock ticker (e.g. `2330.TW` or `0050.TW`) on the settings page |
| History / after-hours | **yfinance** historical data as primary; a startup `backfill` seeds daily bars + indicators so you see **the prior close even when the market is closed** |
| Cache updates | Built-in 18-hour daily bar cache to automatically prevent duplicate API requests and ensure smooth data updates |
| Indicators | MA5/10/20/60/120, RSI14, MACD, Bollinger, VWAP, volume ratio, distance-to-MA% |
| Signal Engine | 15 rule-based events (MA break/reclaim, RSI extremes, MACD cross, volume spike, % moves, near stop/target, cost breakout, entering buy zone…) |
| AI Analyst | Resident worker reads the event queue and calls the LLM for structured JSON; tiered **cooldown** (swing 2h / long-term & high-focus 4h) to cut noise |
| Scheduling | Tiered analysis cadence (pre-open / intraday / close, **Taipei Time TST 09:00 - 13:30**) |
| Holdings mgmt | **Long-term / swing** classification, **custom groups**, stop/target, bulk management |
| Watchlist | High-focus / general, **buy-zone status** (in-zone / below / above target), theme tags |
| News | Crawls popular Taiwan financial feeds: **Anue (鉅亨網), CNA (中央社), and UDN Money (經濟日報)** RSS fetch + AI summary & bullish/bearish read |
| Alerts | Telegram Bot + Email SMTP (gracefully marked `skipped` if unconfigured) |
| Dashboard | Streamlit, 7 pages: Overview / Portfolio / Watchlist / Signals / AI Analyst / News / Settings |

**Core design: the rules engine compresses raw ticks into events before the LLM sees anything** — the LLM never reads per-second ticks, saving tokens and noise. Resident processes coordinate purely through SQLite (WAL mode) `signals` / `alerts` status columns as an event queue — **no Redis / Kafka needed**.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph sources["Data sources (data_adapters/)"]
        YF["yfinance (Daily K + Latest quotes)"]
        RSS["Anue / CNA / UDN Money<br/>(Taiwan Stock News RSS)"]
    end
    MM["market_monitor"]
    TI["indicators/technical"]
    SE["signal_engine<br/>15 rule events"]
    DB[("SQLite (WAL)<br/>signals / alerts<br/>= event queue")]
    AW["ai_worker<br/>→ Any OpenAI-compatible LLM"]
    ALW["alert_worker<br/>Telegram / Email"]
    UI["Streamlit Dashboard<br/>7 pages"]

    YF --> MM
    RSS --> MM
    MM --> DB
    DB --> TI --> DB
    DB --> SE -->|critical → pending_ai| DB
    DB -->|poll pending_ai| AW -->|structured analysis| DB
    DB -->|high risk| ALW
    DB --> UI
```

---

## 🚀 Quickstart

> ⚠️ **Every API key is optional.** Missing keys cause **graceful degradation** (fallback or `skipped`), never a crash. The more you fill in, the more complete it gets.

### A. Local (venv)

```bash
git clone https://github.com/hankwu61/tw-stock-radar.git
cd tw-stock-radar

# macOS system python3 is usually too old (3.9); use 3.11+ (brew 3.12 recommended)
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env       # fill in your own keys (mainly LLM key; market data works out-of-the-box)

python scripts/init_db.py      # create tables
python scripts/seed_demo.py    # demo: 6 holdings + 31 watchlist entries (e.g. 2330.TW, 2303.TW, 0050.TW)
python scripts/backfill.py     # seed daily bars + indicators (instant data)

streamlit run app/main.py      # → http://localhost:8501
```

For live monitoring / AI / alerts, run the resident services (one terminal each):

```bash
python services/market_monitor.py   # market data & news ingestion
python services/signal_engine.py    # abnormal events & indicators detection
python services/ai_worker.py        # AI analyst
python services/alert_worker.py     # alert dispatcher
python services/scheduler.py        # Taipei Time tiered schedule analysis
```

### B. Docker (everything in one command)

```bash
cp .env.example .env
docker compose up --build  # Dashboard → http://localhost:8501
```

### C. Zeabur (cloud)

1. Fork this repo, connect it to Zeabur.
2. Set the env vars (same as `.env`); **mount a Persistent Volume at `/data`** and set `DB_PATH=/data/tw_stock_radar.sqlite`.
3. `start.sh` auto-runs init → seed → backfill → all services + dashboard.

---

## 🔑 Getting API keys (all optional)

| Service | Used for | Free tier | Sign up |
| --- | --- | --- | --- |
| **Any OpenAI-compatible LLM** | AI analyst | Varies by provider — see note below | — |
| **Telegram Bot** | Major-event push | Free | Get a bot token from [@BotFather](https://t.me/BotFather) |

> **LLM setup**: set `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` in `.env`. Common choices:
> - **OpenAI**: `LLM_MODEL=gpt-4o`, leave `LLM_BASE_URL` blank
> - **Groq** (free tier): `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_MODEL=llama-3.3-70b-versatile`
> - **Volcengine ARK**: `LLM_BASE_URL=https://ark.cn-beijing.volces.com/api/v3`, `LLM_MODEL=<endpoint-id>`
> - **Gemini** (OpenAI-compat): `LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`, `LLM_MODEL=gemini-2.0-flash`

> Just want to see the UI? **Leave everything blank** — demo data + backfill render the full dashboard.

---

## ❓ FAQ

- **No live quotes after hours / on weekends?** It fills the **prior close** from history, so the UI is never blank.
- **Do I need a paid Alpaca or Finnhub account?** No. Taiwan stock feeds are natively retrieved via `yfinance` without needing API keys.
- **Why is red = up and green = down?** It follows the **Taiwan convention** (🔴 up / 🟢 down), opposite of the US. Charts and tables are consistent.
- **Will the AI trade for me?** **No, and it never will.** There is zero order/trading API in this project — research and risk reminders only.

---

## 🔒 Security & Privacy

- **Keys live only in `.env`** (gitignored, never committed); this repo contains no real secrets.
- Self-hosting? Use **your own** keys; the sidebar credit is customizable via the `APP_CREDIT_NAME` env var.
- ⚠️ **This is single-user by design — there is no login / auth.** If you deploy it to a public URL, anyone can view and edit your settings — **don't share your live instance URL publicly; share this repo instead.**

---

## 🧪 Tests

```bash
pytest        # indicators, signal-engine rules, DB/queue, AI JSON parsing (mocked LLM)
```

---

## 🤝 Contributing

Issues and PRs welcome. Please run `pytest` (green) first. See [CONTRIBUTING.md](CONTRIBUTING.md).

## 📄 License

[MIT](LICENSE) © 2026 hankwu61
