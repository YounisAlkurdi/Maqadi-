[English](README.md) | [العربية](README.ar.md)

# Maqadi — Shared Household Errands List (طلبات البيت)

Built for **Nmkkn AI Hackathon 2026** (November 22–30, 2026) and extended in **Release 2**.

An Arabic-first (**RTL**) shared household shopping and errands web application (installable as a **PWA**). Families share one live list using a simple household invite code—no emails or passwords required. Its signature feature lets you paste messy Arabic WhatsApp messages (or dictate via Arabic voice input), and AI (with an offline rule-based fallback) extracts a clean, deduplicated, categorized list ready for confirmation.

---

## Key Features

- **Passwordless Household Access, Multi-Device Recovery & Roles:** Create a household to receive an 8-character invite code or join with an existing code, display name, and member color. Supports multi-device sessions (`member_tokens`), one-time recovery keys (`POST /me/recovery-key`, `POST /households/recover`), and server-enforced roles (`admin` house manager / `member`) via `domain/permissions.py` (`can()`), including manager promotion/demotion with a last-manager guard.
- **WhatsApp Paste → AI Extraction:** Paste messy family chat messages in Arabic; `gemini` or `anthropic` LLM extraction (or the built-in Arabic rule-based fallback when `LLM_PROVIDER=none`) extracts items, quantities, optional notes, categories, urgency, and requester names, flags duplicates against open items for merging, and always lets the user review, edit notes, and assign members before saving. Raw pasted text is never stored or logged.
- **Arabic Voice Input:** Dictate items directly in Arabic (`ar-SA`) using the browser Web Speech API (Chrome/Edge) from quick-add or the paste dialog.
- **Product Notes & Request/Purchase Timing:** Optional product notes (`≤ 200` chars) shown across quick-add, edit, paste preview, list cards, and Shop Mode. Server-authoritative UTC timestamps displayed in `Asia/Amman` (`طلبه ...`, `اشتراه ... · بعد ...`), `قديم` badge for items open > 3 days, and instant client-side sorting (urgent-first, oldest, newest).
- **Assignee ("أنا بجيبه") & Filters:** Any member can claim an unassigned item in one tap («أنا بجيبه»); the requester or house manager can assign items to any family member across quick-add, edit, and paste/voice preview. Includes **«الكل / أغراضي / غير معيّنة»** filters on the list and **«أغراضي فقط»** in Shop Mode.
- **Safe Delete, Manager Trash & Activity Log:** Soft delete (`deleted_at`) with a 5-second undo toast, manager-only Trash & Restore (auto-purged after 30 days), and an atomic `item_events` activity log (last 100 events, capped at 5,000 per household, no raw pasted text or tokens).
- **Recurring Items:** Weekly, biweekly, and monthly templates (`recurring_templates`) with month-boundary handling (`Asia/Amman`), «اجعله متكرراً» from any item, and an on-open confirmation banner («أغراضك الأسبوعية، تضيفها؟») with no background cron/workers.
- **Smart History Autocomplete:** `GET /items/suggestions?q=` with Arabic normalization (strips tashkeel/tatweel, unifies `أ/إ/آ→ا`, `ة→ه`, `ى→ي`), returning up to 5 household-scoped matches ranked by purchase frequency and recency, prefilling category, quantity, and note.
- **Shop Mode (`shop.html`) & Purchase History (`history.html`):** Distraction-free shopping view with large touch targets, progress bar, bought history with one-tap re-add, and manager-only archive (`clear-bought`), Trash, and Activity Log tabs.
- **WhatsApp Share, PWA & Background Web Push:** Export open items grouped by category via Web Share API, clipboard, or WhatsApp link; installable PWA with Service Worker (`sw.js`) and optional VAPID Web Push notifications.
- **Privacy & Security:** Self-hosted `IBM Plex Sans Arabic` fonts, no tracking cookies, SHA-256 hashed bearer tokens & recovery keys, rate-limited invite/recovery attempts, HTTP security headers, Arabic privacy policy (`privacy.html`), and self-service account deletion (`DELETE /api/v1/me`).

---

## Tech Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0 (async), SQLite (`aiosqlite`) locally / PostgreSQL (`asyncpg`, e.g. Supabase) in production, `pydantic-settings`, `httpx`, `pywebpush`.
- **Migrations:** Dialect-portable numbered migrations (`schema_version`) with automatic SQLite backups and a production PostgreSQL backup guard (`MIGRATION_BACKUP_CONFIRMED=true`).
- **Frontend:** Vanilla HTML/CSS/JS ES modules (multi-page app, Arabic RTL, laptop-first 1440px & responsive down to 360px), Service Worker (`sw.js`), Web App Manifest (`manifest.webmanifest`), self-hosted `woff2` fonts.
- **Testing & Quality:** `pytest`, `pytest-asyncio`, `ruff` (lint + format), GitHub Actions CI.
- **Deployment:** Docker (`Dockerfile`) and Render (`render.yaml`).

---

## Architecture

The backend follows **Clean Architecture** (`domain` ← `application` ← `interfaces`, with `infrastructure` implementing `domain.ports` and all wiring in `composition.py`):

```text
backend/app/
├── domain/          # Pure Python entities, enums, permissions (can()), recurring due logic, Arabic normalization, ports
├── application/     # Use cases: households, items, paste_import, recurring, push
├── infrastructure/  # SQLAlchemy models, numbered migrations, repos, SQLite/Postgres DB, rate limiter, Web Push, extractors
├── interfaces/      # FastAPI routers (/api/v1/*), Pydantic schemas, auth deps, error handlers
├── composition.py   # Dependency injection / composition root
├── config.py        # Pydantic Settings (.env)
└── main.py          # FastAPI app, security headers middleware, CORS, static frontend mount
```

```text
frontend/
├── index.html       # Create / join household / recover session
├── list.html        # Main shared list, quick-add, smart autocomplete, filters, recurring, voice & WhatsApp paste
├── shop.html        # In-store Shop Mode ("أغراضي فقط" filter & progress)
├── history.html     # Recent bought items, manager-only Trash & Activity Log
├── household.html   # Invite code, member roles, recovery key, push status, account deletion
├── privacy.html     # Arabic privacy policy
├── css/             # Design tokens, base, components, pages, local @font-face
├── fonts/           # Self-hosted IBM Plex Sans Arabic (400, 500, 600)
├── icons/           # SVG & PNG (192x192, 512x512) PWA icons
├── js/              # API client, auth guard, shell nav, time/item-row components, voice helper, page modules
├── manifest.webmanifest
└── sw.js            # Service Worker (offline shell cache + push notifications)
```

---

## API Overview (`/api/v1`)

| Group | Endpoints |
|---|---|
| Health | `GET /healthz` |
| Households & Account | `POST /households`, `POST /households/join`, `POST /households/recover`, `POST /me/recovery-key`, `POST /households/invite/rotate`, `PATCH /households/members/{member_id}/role`, `DELETE /households/members/{member_id}`, `GET /me`, `DELETE /me` |
| Items | `GET /items` (ETag, `sort`, `filter`), `POST /items`, `PATCH /items/{item_id}`, `DELETE /items/{item_id}`, `POST /items/{item_id}/restore`, `POST /items/{item_id}/status`, `POST /items/{item_id}/assign`, `DELETE /items/{item_id}/assign`, `GET /items/history`, `GET /items/trash`, `GET /items/events`, `GET /items/suggestions` (`?q=`), `POST /items/clear-bought` |
| Recurring | `GET /recurring`, `POST /recurring`, `PATCH /recurring/{template_id}`, `DELETE /recurring/{template_id}`, `GET /recurring/due`, `POST /recurring/apply` |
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
| `MIGRATION_BACKUP_CONFIRMED` | Required `true` when running pending migrations in `production` PostgreSQL | `false` |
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
- **Render:** [`render.yaml`](render.yaml) configures a Docker web service (`region: frankfurt`, `plan: free`) ready to connect to a PostgreSQL database (such as Supabase on port `5432` with `postgresql+asyncpg://...`). When deploying pending schema migrations to production PostgreSQL, take a database backup first and set `MIGRATION_BACKUP_CONFIRMED=true` in Render Environment Variables.
