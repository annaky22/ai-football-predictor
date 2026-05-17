# AI Football Predictor

A desktop football analytics + AI-signal application for Windows.

The app combines three roles in a single Windows desktop binary:

1. **Pre-match scanner** — pulls historical / season stats from
   [`soccerdata`](https://github.com/probberechts/soccerdata) (FBref, Understat,
   ClubElo, …) and runs the rule-based strategy engine.
2. **Live analyst** — multi-provider live scraper (Fotmob → Sofascore →
   Flashscore → API-Football) with browser-like headers, automatic failover on
   403/429/5xx, TTL caching and per-provider health monitoring. Reads score,
   xG, dangerous attacks, possession, corners, shots, cards, momentum,
   pressure index and re-evaluates strategies every ~20 seconds.
3. **AI commentator + Telegram publisher** — uses Gemini / OpenAI / DeepSeek
   to write a short post in Ukrainian and ships it to one or many Telegram
   channels.

Everything runs locally on the user's machine. The default DB is a single
SQLite file. No cloud, no Postgres, no Redis — minimal moving parts.

## Architecture

```
            ┌──────────────────────────────┐
            │   PySide6 desktop UI         │
            │   (7 tabs)                   │
            └────────────┬─────────────────┘
                         │ HTTP (127.0.0.1:8765)
            ┌────────────▼─────────────────┐
            │ FastAPI backend              │
            │  • /live  /signals          │
            │  • /strategies /telegram    │
            │  • /ai /settings /stats     │
            └─────────┬─────────────┬──────┘
                      │             │
        ┌─────────────▼──┐   ┌──────▼──────────┐
        │ Strategy engine│   │ Services        │
        │ • 8 strategies │   │ • live monitor  │
        │ • rule based   │   │ • dispatcher    │
        │   + Poisson    │   │ • prematch scan │
        └────┬─────┬─────┘   └──────┬──────────┘
             │     │                │
   ┌─────────▼─┐ ┌─▼────────────┐ ┌─▼─────────────┐
   │ Sofascore │ │ soccerdata    │ │ AI provider   │
   │  (live)   │ │ (pre-match)   │ │ (Gemini/      │
   │ async     │ │ thread-pool   │ │  OpenAI/      │
   │ httpx     │ │               │ │  DeepSeek/    │
   └───────────┘ └───────────────┘ │  Stub)        │
                                   └─────┬─────────┘
                                         │
                                ┌────────▼─────────┐
                                │ Telegram         │
                                │ publisher        │
                                │ (multi-channel)  │
                                └──────────────────┘
                          ┌──────────────────────────┐
                          │ SQLite (./data/afp.db)   │
                          │ matches • signals •      │
                          │ strategies • channels    │
                          └──────────────────────────┘
```

## 8 prediction strategies

| Key                  | Назва (UA)                       | Trigger                                                                    |
|----------------------|----------------------------------|----------------------------------------------------------------------------|
| `second_half_goal`   | Гол у 2 таймі                    | 0:0 / 1:0 / 0:1 на 55-75 хв, високий live xG, shots і pressure              |
| `fouls_cards`        | Фоли / жовті картки ТБ           | Агресивні команди, дербі, суворий суддя, високий темп карток                |
| `corners_pressure`   | Кутові під тиском                | Фаворит програє/нічия, possession ≥55%, ≥6 shots, pressure ≥40              |
| `late_goal_hunter`   | Гол після 75'                    | ≥70 хв, відкритий футбол (shots/min ≥0.2), різниця ≤1 голу                  |
| `btts`               | BTTS — обидві забивають          | Пре-матч BTTS% ≥55, xG ≥1.2; live — Poisson на залишковий xG двох сторін     |
| `over_2_5`           | Over 2.5 (TM>2.5)                 | Poisson tail від суми xG; live проектує залишковий xG проти лінії 2.5       |
| `underdog_pressure`  | Underdog Pressure                | Elo gap ≥50, аутсайдер домінує по shots/xG/DA/momentum                       |
| `red_card_impact`    | Червона картка — імпакт          | Після ЧК — очікуваний xG переваги +25%, P(гол) = 1 - exp(-λ) × motivation   |

Each strategy returns a `StrategyResult(triggered, market, pick, probability, confidence, risk, reasoning, features, minute)`.

## Project layout

```
ai-football-predictor/
├── pyproject.toml           hatchling build + uv-friendly
├── .env.example             local config template
├── src/afp/
│   ├── config.py            pydantic-settings, .env-based
│   ├── logger.py            loguru → stderr + rotating file
│   ├── cli.py               afp CLI (init-db, live-once, …)
│   ├── db/
│   │   ├── base.py          declarative Base + TimestampMixin
│   │   ├── models.py        Match, LiveSnapshot, Strategy, Signal, …
│   │   └── session.py       engine + init_db()
│   ├── schemas/match.py     pydantic data flow (TeamForm, PreMatchStats, LiveStats, MatchSnapshot, SignalOut)
│   ├── live/                  multi-provider live scraping layer
│   │   ├── fetcher.py         pluggable HTTP backend (httpx / cloudscraper / playwright)
│   │   ├── base.py            LiveProvider abstract base + ProviderError
│   │   ├── cache.py           async-safe TTL cache (coalesces concurrent requests)
│   │   ├── manager.py         LiveProviderManager — failover, health, dedup
│   │   ├── factory.py         builds a manager from settings
│   │   └── providers/         Sofascore / Fotmob / Flashscore / API-Football
│   ├── scrapers/
│   │   └── prematch.py        async wrapper around soccerdata
│   ├── strategies/          8 rule-based evaluators + registry
│   ├── ai/                  provider abstraction (gemini/openai/deepseek/stub)
│   ├── telegram_bot/        publisher + HTML formatter
│   ├── services/            live_monitor, prematch_scanner, signal_dispatcher
│   ├── api/                 FastAPI app + 8 routers
│   └── ui/                  PySide6 main window + 7 tabs
└── tests/                   pytest unit tests
```

## Installation (Windows)

The app requires Python 3.11 – 3.13.

```powershell
git clone https://github.com/annaky22/ai-football-predictor.git
cd ai-football-predictor

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -U pip
pip install -e .[dev]

copy .env.example .env
notepad .env
```

Edit `.env` to set at minimum:

* `AFP_AI_PROVIDER` — one of `gemini`, `openai`, `deepseek`, or `stub`.
* The matching API key (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`).
  If none is set, the app falls back to the **Stub** provider so signals are
  still produced (without an LLM-generated description).
* `TELEGRAM_BOT_TOKEN` — leave empty if you don't want auto-posting yet.

## Running

```powershell
# Initialise the SQLite database
afp init-db

# Sanity check
afp list-strategies
afp telegram-check        # only if you set TELEGRAM_BOT_TOKEN

# Headless: do one Sofascore poll + dispatch and exit (useful for cron)
afp live-once -v

# Run just the FastAPI backend (e.g. for the UI in another terminal)
afp-backend

# Run the desktop app (boots the backend in the background automatically)
afp-ui
```

The desktop app exposes seven tabs:

* **Live** — start/stop the Sofascore monitor, see live match table.
* **Pre-match** — scan upcoming fixtures for a league/season.
* **Strategies** — enable / disable strategies, tune their `min_confidence`.
* **AI Signals** — historical signal log with confidence, market, posted state.
* **Telegram** — CRUD channels, test-ping the bot.
* **Statistics** — totals, posted count, win-rate, per-strategy.
* **Settings** — view current config + AI provider / Telegram status.

## Configuration

All settings come from `.env` (or real environment variables). The most useful
keys (full list in [`.env.example`](.env.example)):

| Variable                       | Default                              | Notes                                       |
|--------------------------------|--------------------------------------|---------------------------------------------|
| `AFP_DATABASE_URL`             | `sqlite:///./data/afp.db`            | Any SQLAlchemy URL                          |
| `AFP_BACKEND_HOST`             | `127.0.0.1`                          | Only the desktop UI talks to it             |
| `AFP_BACKEND_PORT`             | `8765`                               |                                             |
| `AFP_AI_PROVIDER`              | `stub`                               | gemini / openai / deepseek / stub           |
| `AFP_LIVE_PROVIDERS`           | `fotmob,sofascore,flashscore,api_football` | Failover order                        |
| `AFP_LIVE_FETCHER`             | `httpx`                              | httpx / cloudscraper / playwright           |
| `AFP_LIVE_PROXY_URL`           | _(empty)_                            | Shared HTTP(S) proxy for every provider     |
| `AFP_LIVE_POLL_INTERVAL_SEC`   | `20`                                 | Base polling interval                       |
| `AFP_LIVE_POLL_JITTER_SEC`     | `5`                                  | Random extra wait so calls aren't periodic  |
| `AFP_LIVE_LIST_CACHE_TTL`      | `20`                                 | TTL of the cached live-matches list         |
| `AFP_LIVE_SNAPSHOT_CACHE_TTL`  | `10`                                 | TTL of the per-match snapshot cache         |
| `API_FOOTBALL_KEY`             | _(empty)_                            | Enables the API-Football provider           |
| `AFP_MIN_SIGNAL_CONFIDENCE`    | `60`                                 | Global confidence floor for Telegram posts  |
| `SOCCERDATA_DIR`               | `./soccerdata_cache`                 | Where soccerdata caches its HTML / JSON     |
| `AFP_LOG_LEVEL`                | `INFO`                               |                                             |

## Development

```bash
# Lint
ruff check src tests

# Unit tests (mocks Sofascore, doesn't hit the network)
pytest -q
```

The test suite covers:

* All 8 strategies — both pre-match and live branches.
* Sofascore + Fotmob provider parsing (respx-mocked HTTP).
* `HttpFetcher` browser-headers + retry-vs-failover behaviour on 403/500.
* `LiveProviderManager` failover, TTL caching, request coalescing, health.
* AI Stub provider and Telegram HTML formatter.
* Strategy registry.

## Live-scraping notes & anti-bot

* Sofascore and Fotmob are undocumented and aggressively rate-limit. The
  default 20s poll + random jitter is conservative.
* Switch backend with `AFP_LIVE_FETCHER`:
  * `httpx` (default) — rotating Chrome/Firefox UAs, full browser headers.
  * `cloudscraper` — bypasses Cloudflare challenges. Install with
    `pip install -e .[scraping]`.
  * `playwright` — headless Chromium (heavy). Install with
    `pip install -e .[browser]` then `playwright install chromium`.
* If your IP gets blocked, set `AFP_LIVE_PROXY_URL=http://user:pass@host:port`.
* The Live tab in the UI shows live provider health: 🟢 ok · 🟡 degraded ·
  🔴 blocked · ⚫ disabled · ⚪ unknown, plus the last HTTP code and error.
* `soccerdata` first run is slow (Cloudflare-protected pages take time).
* This is a **personal-use** tool. Don't run it commercially; respect the data
  sources' terms of service.

## Roadmap

Planned, not yet implemented:

* Self-learning weight calibration per strategy
* Android client (Flutter) once the data model is stable
* OCR / odds movement scanner
* Multi-account Telegram posting

## License

MIT — see [LICENSE](LICENSE).
