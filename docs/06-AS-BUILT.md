# As-built report (Release 1 → Release 2 baseline)

- **Date:** 2026-12-08
- **Baseline commit SHA:** `cb3c481` (`main` — Merge PR #23 `feat/compliance-and-security`)
- **Unmerged branches on origin:**
  - `feat/item-suggestions` (`e97224a`): `GET /api/v1/items/suggestions` + frontend autocomplete (`list.js`) + 4 integration tests (incl. household isolation).
  - `docs/update-readme` (`6a3c571`): updated `README.md` & `README.ar.md`.

---

## 1. Test & lint status

Verified on `main` (`cb3c481`) via `backend/`:
- `uv run ruff check .`: **All checks passed**
- `uv run ruff format --check .`: **56 files already formatted**
- `uv run pytest -q`: **90 passed** (1 deprecation warning from `pytest-asyncio` / `starlette.testclient`)
- Architecture test (`tests/unit/test_architecture.py`): enforces `domain` stdlib-only imports.

---

## 2. Endpoints (method, path, auth/household check, tests Y/N)

All routes are mounted under `/api/v1` in `backend/app/main.py`:

| Method | Path | Auth & Household Check | Tests | Source |
|---|---|---|---|---|
| `GET` | `/api/v1/healthz` | Public | Yes (`test_healthz.py`) | `main.py:60-62` |
| `POST` | `/api/v1/households` | Public (creates household + `admin` member) | Yes (`test_households_api.py`) | `households.py:22-39` |
| `POST` | `/api/v1/households/join` | Public + IP/code rate limiter (creates `member` or **re-issues token for existing name**) | Yes (`test_households_api.py`) | `households.py:42-60` |
| `POST` | `/api/v1/households/invite/rotate` | `AuthDep` + `actor.role == ADMIN` | Yes (`test_households_api.py`) | `households.py:63-73` |
| `GET` | `/api/v1/me` | `AuthDep` (household-scoped) | Yes (`test_households_api.py`) | `households.py:76-86` |
| `DELETE` | `/api/v1/me` | `AuthDep` (self-delete; **no last-admin guard**) | Yes (`test_households_api.py`) | `households.py:102-112` |
| `DELETE` | `/api/v1/households/members/{member_id}` | `AuthDep` + `actor.role == ADMIN` + household-scoped | Yes (`test_households_api.py`) | `households.py:89-99` |
| `GET` | `/api/v1/items` | `AuthDep` + household-scoped + ETag (`304`) | Yes (`test_items_api.py`) | `items.py:21-35` |
| `POST` | `/api/v1/items` | `AuthDep` + household-scoped | Yes (`test_items_api.py`) | `items.py:38-53` |
| `GET` | `/api/v1/items/history` | `AuthDep` + household-scoped | Yes (`test_items_api.py`) | `items.py:56-64` |
| `PATCH` | `/api/v1/items/{item_id}` | `AuthDep` + household-scoped (**no creator-only check**) | Yes (`test_items_api.py`) | `items.py:67-91` |
| `POST` | `/api/v1/items/{item_id}/status` | `AuthDep` + household-scoped (**no creator/buyer restriction**) | Yes (`test_items_api.py`) | `items.py:94-108` |
| `POST` | `/api/v1/items/clear-bought` | `AuthDep` + household-scoped (**not restricted to admin**) | Yes (`test_items_api.py`) | `items.py:111-123` |
| `POST` | `/api/v1/paste/preview` | `AuthDep` + household-scoped | Yes (`test_paste_api.py`) | `paste.py:19-46` |
| `POST` | `/api/v1/paste/confirm` | `AuthDep` + household-scoped | Yes (`test_paste_api.py`) | `paste.py:49-72` |
| `GET` | `/api/v1/push/vapid-public-key` | Public (returns `configured` + `public_key` if set) | Yes (`test_push_api.py`) | `push.py:18-25` |
| `POST` | `/api/v1/push/subscribe` | `AuthDep` + household & member scoped | Yes (`test_push_api.py`) | `push.py:28-44` |
| `DELETE` | `/api/v1/push/subscribe` | `AuthDep` + household & member scoped | Yes (`test_push_api.py`) | `push.py:47-59` |
| `POST` | `/api/v1/push/test` | `AuthDep` + household-scoped | Yes (`test_push_api.py`) | `push.py:62-75` |

*(Note: `GET /api/v1/items/suggestions` exists on unmerged branch `feat/item-suggestions` with household-isolation tests.)*

---

## 3. Data model as it really is (tables, columns, constraints)

Defined in `backend/app/infrastructure/models.py` (works on SQLite locally and PostgreSQL/Supabase in production via `db.py`):

- **`households`** (`models.py:13-21`): `id` (PK, String 36), `name` (String 120), `invite_code` (String 16, unique, indexed), `created_at` (DateTime tz).
- **`members`** (`models.py:24-39`): `id` (PK, String 36), `household_id` (FK `households.id` `ON DELETE CASCADE`, indexed), `display_name` (String 60), `color` (String 16), `token_hash` (String 64, unique, indexed), `role` (String 16, default `"member"`), `created_at` (DateTime tz).
- **`items`** (`models.py:42-79`): `id` (PK, String 36), `household_id` (FK `households.id` `ON DELETE CASCADE`, indexed), `name` (String 120), `name_normalized` (String 120), `quantity_text` (String 80, nullable), `note` (Text, nullable), `category` (String 32), `status` (String 16, indexed), `urgency` (String 16), `requested_by_member_id` (FK `members.id` `ON DELETE SET NULL`, nullable), `bought_by_member_id` (FK `members.id` `ON DELETE SET NULL`, nullable), `source` (String 16), `created_at`, `updated_at`, `bought_at` (nullable), `archived_at` (nullable).
  - Partial unique index `ix_items_open_unique` on `(household_id, name_normalized) WHERE status = 'open' AND archived_at IS NULL` (both `sqlite_where` and `postgresql_where`).
- **`push_subscriptions`** (`models.py:82-97`): `id` (PK, String 36), `household_id` (FK `households.id` `ON DELETE CASCADE`, indexed), `member_id` (FK `members.id` `ON DELETE CASCADE`, indexed), `endpoint` (Text, unique), `p256dh` (String 255), `auth` (String 255), `created_at` (DateTime tz).
- **Migrations (`db.py:57-77`):** `init_db()` runs `Base.metadata.create_all` plus a manual `ALTER TABLE members ADD COLUMN role` check. No `schema_version` table or SQLite backup runner yet.

---

## 4. Pages & modules (frontend)

Static MPA mounted at `/` (`main.py:70-71`), Arabic RTL (`dir="rtl"`), self-hosted IBM Plex Sans Arabic (`css/fonts.css`, `fonts/*.woff2`):

- **Pages (`frontend/*.html`):** `index.html` (create/join + privacy link), `list.html` (main list, quick-add, voice, paste modal, WhatsApp share), `shop.html` (shop mode + progress bar), `history.html` (recent bought + clear-bought), `household.html` (invite code, members/roles, push status, logout, delete account), `privacy.html` (Arabic privacy policy).
- **JS modules (`frontend/js/`):** `api.js` (Bearer token in `localStorage` under `maqadi_token`), `guard.js`, `pwa.js`, `shell.js`, `voice.js`, `components/` (`categories.js`, `category-group.js`, `item-row.js`, `keywords.js`, `toast.js`), `pages/` (`index.js`, `list.js`, `shop.js`, `history.js`, `household.js`), plus `sw.js` (`maqadi-v7` on `main`; `maqadi-v8` on `feat/item-suggestions`) and `manifest.webmanifest`.

---

## 5. Undocumented additions

| Item | Where | What it does | Verdict | Reason |
|---|---|---|---|---|
| **Web Push (`push_subscriptions`, VAPID, `sw.js`)** | `application/push.py`, `infrastructure/push.py`, `interfaces/api/push.py`, `sw.js` | Sends background push notifications on `item.created` / `item.updated` (bought). `ON DELETE CASCADE` removes subscriptions on member/self-delete. | **keep** | Works, household/member scoped, VAPID keys in env, tested (`test_push_api.py`). Note: payload includes `item_name` (`push.py:122,133`); keep/verify privacy expectation in R2. |
| **Arabic Voice Input** | `frontend/js/voice.js`, `list.html`, `list.js` | Uses browser `SpeechRecognition` (`ar-SA`) for quick-add & paste modal. Transcript is not logged or persisted in backend. | **flag** | Works and does not log transcript, **but `privacy.html` does not yet disclose that browser Web Speech API may send audio to browser vendor (Google/Apple/Microsoft) servers** (Required by Rule 19). |
| **Self-delete (`DELETE /api/v1/me`)** | `application/households.py:277-285`, `interfaces/api/households.py:102-112`, `household.html`, `household.js` | Lets authenticated member delete their own row (`ON DELETE CASCADE` deletes push subs; `ON DELETE SET NULL` preserves items safely). | **fix** (in F17) | Works & tested, **but lacks a last-manager (`admin`) guard**: the sole `admin` can delete themselves leaving a household with zero admins (violates Section 5 invariant). |
| **Re-entry (`JoinHousehold` by name + code)** | `application/households.py:173-189` | Matches `normalize_ar(display_name)` in the household and rotates/issues a new token + color. | **flag / fix** | **Impersonation risk:** anyone with the invite code who types an existing member's (or `admin`'s) display name receives a fresh token for that account and takes over their role. Must be decided/fixed before F17 relies on `admin` identity. |
| **Password-manager autofill** | `frontend/index.html:51,56`, `frontend/js/pages/index.js:71-85` | Uses `autocomplete="username"` / `current-password` on display name + invite code and calls `navigator.credentials.store(new PasswordCredential(...))`. | **flag** | Does **not** add server-side passwords (still token-based), stores `displayName` + `invite_code` in browser password manager. Needs human confirmation whether to keep or remove. |
| **`admin` / `member` role** | `domain/enums.py`, `models.py`, `application/households.py` | Gates `RotateInviteCode` and `RemoveMember`. | **keep** | Matches Section 5 decision (`admin` = manager). Extend in F17. |
| **Security headers + local fonts + `privacy.html`** | `main.py:29-47`, `frontend/css/fonts.css`, `frontend/fonts/`, `frontend/privacy.html` | CSP, `X-Frame-Options: DENY`, `nosniff`, self-hosted `woff2` fonts, Arabic privacy page. | **keep** | Improves security/privacy. Update `privacy.html` for voice disclosure (Rule 19). |
| **Docker + Render + Postgres (`asyncpg`)** | `Dockerfile`, `render.yaml`, `infrastructure/db.py` | Production deployment config and dialect support. | **keep** | Required for production. |

---

## 6. Doc-vs-code differences

- `02-ARCHITECTURE.md` lists `application/history.py`, `application/dedupe.py`, `application/share.py`, `interfaces/api/history.py`, `share.py`, `events.py` (SSE), and `frontend/js/realtime.js` — in the actual codebase, history/clear-bought live in `items.py`, SSE was replaced by `ETag` polling + Web Push, and WhatsApp share formatting lives in `frontend/js/pages/list.js`.
- `02-ARCHITECTURE.md` expects `docs/` folder; `01-PLAN.md`–`04-AGENT-PROMPTS.md` sit at repo root (this report starts `docs/` as requested by `AGENT-RELEASE-2.md`).
- `TOKEN_PEPPER` is present in `.env.example` and `render.yaml`, while `hash_token()` in `application/households.py:18-20` uses plain `hashlib.sha256` without pepper.

---

## 7. Hard Rule violations found

- **Safe DOM (`innerHTML`):** **0 violations** (`git grep` confirms `frontend/` uses `textContent` / DOM APIs only).
- **Logging / Raw Text:** **0 raw-text or token logging violations** (`git grep` confirms only `push.py` logs HTTP status/exceptions).
- **Layering (`domain` stdlib-only):** **0 violations** (`test_architecture.py` passes).
- **Identity / Impersonation (`JoinHousehold`):** Re-joining with invite code + existing `display_name` overwrites that member's token (`households.py:173-189`), enabling role takeover of an `admin`. Needs fix/decision before F17.
- **Voice privacy disclosure (Rule 19):** `privacy.html` states no data is sent to third parties, which omits browser Web Speech API audio processing.

---

## 8. Release 2 gap analysis

| Feature | State | Evidence (`file:line`) | Plan |
|---|---|---|---|
| **F16 — Safe migrations** | **partial** | `infrastructure/db.py:57-77` | Add portable `schema_version` + numbered migrations for SQLite & PostgreSQL, SQLite backup API, Postgres `MIGRATION_BACKUP_CONFIRMED` guard. |
| **F17 — Roles & permissions** | **partial** | `domain/enums.py:6-8`, `application/households.py:217-274` | Add `domain/permissions.py` (`can()`), `PermissionDenied` -> 403, promote/demote managers, last-manager guard (incl. `/me`), item edit/cancel/clear-bought permissions, hide unauthorized UI buttons. |
| **F18 — Product notes** | **partial** | `models.py:52`, `list.html:60-67,100-103`, `item-row.js:21-42`, `prompts.py:30-31` | Add optional `note` input to Quick-Add (`quick-add-extras`), display `item.note` in `list.html` & `shop.html`, enforce ≤200 chars on write (422), add `note` to `SYSTEM_PROMPT` & LLM schema (rules return `null`), editable in paste preview. |
| **F19 — Request & purchase timing** | **partial** | `models.py:56-66`, `domain/entities.py:46-94` | Add `added_by_member_id` (nullable for legacy, permissions use `COALESCE(added_by, requested_by)`), `formatWhen()` (`Asia/Amman`), "قديم" badge (>3 days), oldest/newest sort. |
| **F20 — Assignee ("أنا بجيبه")** | **missing** | — | Add `assigned_to_member_id`, one-tap self-assign + assign others, filters ("أغراضي" / "غير معيّنة"), shopping mode filter, clear on member removal. |
| **F21 — Safe delete + history** | **missing** | — | Add `deleted_at`, `deleted_by`, soft-delete read filtering, 5s undo toast, admin-only trash/restore + 30-day purge, `item_events` audit log (cap 5,000). |
| **F22 — Recurring items** | **missing** | — | Add `recurring_templates`, due calculation in domain (`Asia/Amman`), prompt-on-open confirmation UI. |
| **F23 — Suggestions from history** | **partial (branch)** | Branch `feat/item-suggestions` | Merge `feat/item-suggestions` first, then apply delta: `?q=` query param, Arabic normalization, max 5, prefill category + last quantity/note. |
| **F24 — Comments (P2)** | **missing (skip)** | — | Skip unless explicitly requested (`FEATURE_COMMENTS`). |
| **F25 — Hardening & deploy** | **partial** | `Dockerfile`, `render.yaml`, `main.py` | Privacy & isolation sweep across all endpoints, demo data, update `02-ARCHITECTURE.md` & `.env.example`, verify SQLite+Postgres upgrade & 360px/1280px RTL. |

---

## 9. Risks & open questions for the human

1. **Merge order:** Merge `feat/item-suggestions` and `docs/update-readme` into `main` before starting F16/F17.
2. **Re-entry (`JoinHousehold`) impersonation:** Should we disable token overwrite on `JoinHousehold` when `display_name` already exists (or block re-entry for `admin` members) so another family member with the invite code cannot take over the `admin` account?
3. **Password-manager autofill (`PasswordCredential` in `index.js`):** Keep as-is or remove?
4. **Web Push payload (`push.py:122,133`):** Currently includes item name (e.g., `تمت إضافة: حليب`). Confirm this is acceptable or switch to generic text without item names.
5. **Voice privacy (`privacy.html`):** We will add a clear sentence in `privacy.html` noting that voice dictation uses the browser's Web Speech API (audio may be processed by the browser provider) and transcripts are not stored by Maqadi.
