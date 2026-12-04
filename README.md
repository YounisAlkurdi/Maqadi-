[English](README.md) | [العربية](README.ar.md)

# Maqadi — Shared Household Errands List (طلبات البيت)

Built for **Nmkkn AI Hackathon 2026** (November 22–30, 2026).

An Arabic-first (**RTL**) shared household shopping and errands web application (installable as a **PWA**). Families share one live list using a simple household invite code—no emails or passwords required. Its signature feature lets you paste messy Arabic WhatsApp messages (or dictate via Arabic voice input), and AI (with an offline rule-based fallback) extracts a clean, deduplicated, categorized list ready for confirmation.

---

## Key Features

- **Passwordless Household Access & Roles:** Create a household to receive an 8-character invite code or join with an existing code, display name, and member color (supports rejoin with the same code + display name and browser password-manager autofill). Household creators receive the `admin` role for rotating invite codes and removing members.
- **WhatsApp Paste → AI Extraction:** Paste messy family chat messages in Arabic; `gemini` or `anthropic` LLM extraction (or the built-in Arabic rule-based fallback when `LLM_PROVIDER=none`) extracts items, quantities, categories, urgency, and requester names, flags duplicates against open items for merging, and always lets the user review before saving. Raw pasted text is never stored or logged.
- **Arabic Voice Input:** Dictate items directly in Arabic (`ar-SA`) using the browser Web Speech API (Chrome/Edge) from quick-add or the paste dialog.
- **Categorized List & Smart Autocomplete:** 8 shopping categories (`produce`, `dairy_eggs`, `meat_poultry`, `bakery`, `pantry`, `cleaning`, `pharmacy`, `other`), urgent-first sorting, ETag-based polling (`304 Not Modified`), and item name autocomplete ranked by household purchase frequency (with curated Arabic defaults for new households).
- **Shop Mode (`shop.html`):** Distraction-free shopping trip view with large touch targets, instant bought/open toggling, and progress count.
- **Purchase History (`history.html`):** View recently bought items, one-tap re-add to the active list, and archive bought items (`clear-bought`).
- **WhatsApp Share:** Export open items formatted and grouped by category via Web Share API, clipboard, or WhatsApp share link.
- **PWA & Background Web Push:** Installable mobile/desktop web app with Service Worker shell caching (`sw.js`) and optional VAPID Web Push notifications when items are added or updated.
- **Privacy & Security:** Self-hosted `IBM Plex Sans Arabic` fonts (no external Google Fonts requests), no tracking cookies, SHA-256 hashed bearer tokens, rate-limited invite-code attempts, HTTP security headers (`Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`), a dedicated Arabic privacy policy (`privacy.html`), and self-service account deletion (`DELETE /api/v1/me`).

---

## Tech Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0 (async), SQLite (`aiosqlite`) locally / PostgreSQL (`asyncpg`, e.g. Supabase) in production, `pydantic-settings`, `httpx`, `pywebpush`.
- **Frontend:** Vanilla HTML/CSS/JS ES modules (multi-page app, Arabic RTL, laptop-first 1440px & responsive down to 360px), Service Worker (`sw.js`), Web App Manifest (`manifest.webmanifest`), self-hosted `woff2` fonts.
- **Testing & Quality:** `pytest`, `pytest-asyncio`, `ruff` (lint + format), GitHub Actions CI.
- **Deployment:** Docker (`Dockerfile`) and Render (`render.yaml`).

---

## Architecture

The backend follows **Clean Architecture** (`domain` ← `application` ← `interfaces`, with `infrastructure` implementing `domain.ports` and all wiring in `composition.py`):

```text
backend/app/
├── domain/          # Pure Python entities, enums, domain errors, Arabic normalization, ports
├── application/     # Use cases: households, items, paste_import, push
├── infrastructure/  # SQLAlchemy models & repos, SQLite/PostgreSQL DB, rate limiter, Web Push, LLM + rules extractors
├── interfaces/      # FastAPI routers (/api/v1/*), Pydantic schemas, auth deps, error handlers
├── composition.py   # Dependency injection / composition root
├── config.py        # Pydantic Settings (.env)
└── main.py          # FastAPI app, security headers middleware, CORS, static frontend mount
```

```text
frontend/
├── index.html       # Create / join household
├── list.html        # Main shared list, quick-add, autocomplete, voice & WhatsApp paste
├── shop.html        # In-store Shop Mode
├── history.html     # Recent bought items & quick re-add
├── household.html   # Invite code, member roles, push status, account deletion
├── privacy.html     # Arabic privacy policy
├── css/             # Design tokens, base, components, pages, local @font-face
├── fonts/           # Self-hosted IBM Plex Sans Arabic (400, 500, 600)
├── icons/           # SVG & PNG (192x192, 512x512) PWA icons
├── js/              # API client, auth guard, shell nav, voice helper, page modules
├── manifest.webmanifest
└── sw.js            # Service Worker (offline shell cache + push notifications)
```

---

## API Overview (`/api/v1`)

| Group | Endpoints |
|---|---|
| Health | `GET /healthz` |
| Households & Account | `POST /households`, `POST /households/join`, `POST /households/invite/rotate`, `GET /me`, `DELETE /me`, `DELETE /households/members/{member_id}` |
| Items | `GET /items` (ETag), `POST /items`, `PATCH /items/{item_id}`, `POST /items/{item_id}/status`, `GET /items/history`, `GET /items/suggestions`, `POST /items/clear-bought` |
| Paste Import | `POST /paste/preview`, `POST /paste/confirm` |
| Web Push | `GET /push/vapid-public-key`, `POST /push/subscribe`, `DELETE /push/subscribe`, `POST /push/test` |

---

## Local Setup

```bash
cd backend && uv sync --extra dev
cp ../.env.example ../.env
cd backend && uv run uvicorn app.main:app --reload
```

Or using the `Makefile` shortcuts:

```bash
make run      # Start FastAPI dev server (from backend/)
make test     # Run pytest
make lint     # Run ruff check & ruff format --check
make format   # Format code with ruff
```

Open `http://localhost:8000` in your browser, `http://localhost:8000/api/v1/healthz` for health check, and `http://localhost:8000/docs` for Swagger UI.

---

## Environment Variables

See [`.env.example`](.env.example) for all configuration options:

| Variable | Description | Default / Example |
|---|---|---|
| `APP_ENV` | Environment mode (`dev` / `production`) | `dev` |
| `DATABASE_URL` | SQLite locally or PostgreSQL (`postgresql+asyncpg://...`) | `sqlite+aiosqlite:///./maqadi.db` |
| `TOKEN_PEPPER` | Secret pepper for token handling in production | `change-me-in-production` |
| `LLM_PROVIDER` | AI extractor provider: `none`, `gemini`, or `anthropic` | `none` |
| `LLM_API_KEY` | API key for the chosen LLM provider (optional if `none`) | `""` |
| `LLM_MODEL` | Model name (e.g. `gemini-2.0-flash`) | `""` |
| `LLM_TIMEOUT_SECONDS` | Timeout per LLM request | `12` |
| `MAX_PASTE_CHARS` | Maximum allowed length of pasted text | `6000` |
| `CORS_ORIGINS` | Comma-separated allowed origins | `http://localhost:8000` |
| `VAPID_PUBLIC_KEY` | Optional Web Push public key | `""` |
| `VAPID_PRIVATE_KEY` | Optional Web Push PEM private key | `""` |
| `VAPID_SUBJECT` | VAPID contact URI (`mailto:...`) | `mailto:admin@maqadi.app` |

> The app works completely with `LLM_PROVIDER=none` using the Arabic rule-based extractor.

---

## Deployment (Docker & Render)

- **Docker:** [`Dockerfile`](Dockerfile) builds a multi-stage Python 3.12 image serving both the FastAPI backend and `frontend/` static files on port `8000`.
- **Render:** [`render.yaml`](render.yaml) configures a Docker web service (`region: frankfurt`, `plan: free`) ready to connect to a PostgreSQL database (such as Supabase on port `5432` with `postgresql+asyncpg://...`).
