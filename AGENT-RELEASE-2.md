# AGENT-RELEASE-2.md — Flexible agent playbook for Maqadi Release 2

> **ملخص بالعربي:** هاد الملف تعليمات لأي agent بيشتغل على Release 2. الفرق عن `AGENTS.md`: الـ agent **ما بيفترض** إنو الكود مطابق للـ docs (لأنو فيه إضافات انعملت وما انكتبت). بيبدأ بـ **فحص الوضع الحقيقي**، بيصنّف كل شي (موجود / جزئي / ناقص / متعارض)، وبعدين بينفّذ فيزات Release 2 فوق الموجود بدون ما يكرّر أو يكسر. الأدوار: **مدير البيت** و**فرد من العيلة** فقط (بدون ضيف).
> الملف بالإنجليزي لأن الـ agents بتفهمه أدق، وكل نصوص الواجهة بالعربي.

Read order: `AGENTS.md` (still binding) → this file → `docs/01-PLAN.md` → `docs/02-ARCHITECTURE.md` → `docs/03-STITCH-DESIGN.md` → `docs/04-AGENT-PROMPTS.md` → **the actual code**.

---

## 1. Mission

Turn Maqadi from "a shared list" into **a list with clear responsibility**, for a household that has **one house manager (مدير البيت) and family members (أفراد العائلة)**:

- Who may edit/delete what (permissions).
- Product notes on items.
- When an item was requested and when it was bought (day + hour), and by whom.
- Whether someone else left a note on a request (R2 comments, optional).
- Plus: assignee, safe delete + history, recurring items, suggestions.

## 2. Source of truth and precedence

1. **The running code and tests** describe what exists today. The docs describe what was *planned*. They have drifted: **extra things were built that no md file mentions.** Do not assume the docs are complete or current.
2. When code and docs disagree: **do not "fix" the code to match the docs and do not delete extras.** Record the difference (Section 3) and keep the working behavior unless it violates a Hard Rule (Section 9).
3. Precedence for decisions: Hard Rules (Section 9) > this file's feature specs > `AGENTS.md` conventions > older docs > your own preferences.
4. The user's human instructions in the current task override everything above, except security/privacy Hard Rules (flag instead of obeying silently).

## 2.1 Known state (first scan reported by the repo's agent — verify in Phase 0, do not trust blindly)

**Exists but is not in the old docs:** Web Push (`push_subscriptions`, `sw.js`), Arabic voice input (`voice.js`), re-entry as the same member (`JoinHousehold`), `privacy.html`, self-delete (`DELETE /api/v1/me`), local fonts + CSP, a role `admin`, and something described as "password-manager autofill" (**unclear — find out what it is and report it**). Branches not yet merged: `feat/item-suggestions`, `docs/update-readme`.

**Production database is PostgreSQL (Supabase on Render); local dev is SQLite.** Everything in Release 2 must work on **both**.

**Role naming decision:** keep the stored value `admin` (and `member`). In this file "manager" = stored `admin`; Arabic label «مدير البيت». Do not rename it, do not add a duplicate role.

**Gap snapshot (from the scan; confirm with evidence):** F16 partial (manual `init_db`, no versioning/backup) · F17 partial (`admin` only gates code rotation/member removal) · F18 partial (`items.note` exists, no limit, not in AI contract) · F19 partial (UTC timestamps, `bought_by_member_id`, `requested_by_member_id` exist; no `added_by`, no `formatWhen`, no "قديم", no sort) · F20/F21/F22 missing · F23 partial on a branch · F24 skip · F25 partial.

**Extra verification required for the undocumented additions (put the results in the as-built report):**
- **Web Push:** payload must not carry item text or names beyond what is necessary; VAPID keys only in secrets; subscriptions scoped to member + household; deleted on member removal and on self-delete; isolation tested.
- **Voice input:** state where audio/transcript goes (browser speech APIs may send audio to a third party). `privacy.html` must say so. The transcript is raw user text: **never logged or persisted** (Hard Rule 5).
- **Self-delete (`/me`):** the last manager cannot self-delete without transferring management; assignments are cleared; items they requested/added keep working (decide and document: keep with a neutral name, never break foreign keys); their push subscriptions are removed.
- **Re-entry (`JoinHousehold` as the same member):** verify it cannot be used to **impersonate** another member (e.g. by name alone). If it can, that is a Hard Rule violation → "fix" verdict before F17 depends on identity.
- **"Password-manager" item:** Release 1 had no passwords by design. Identify what exists; if it introduces credentials, flag it for the human, do not extend it.

**Order of work:** (1) review and merge `feat/item-suggestions` and `docs/update-readme` — the suggestions branch must pass a household-isolation test first; (2) Phase 0 PR `docs/as-built-r2` (can be short: reuse the scan, add evidence); (3) F16 → F17 → F18 + F19 → F25 (Minimum Viable Release 2); (4) F20 → F23 delta → F21 → F22.

## 3. Phase 0 — Discovery (mandatory, no feature code yet)

Before writing any Release 2 feature code, produce `docs/06-AS-BUILT.md` on branch `docs/as-built-r2`. This is its own PR.

### 3.1 What to inspect
- Repo tree, `git log --oneline` (last ~100), open/closed issues and PRs if accessible.
- Backend: models, migrations (or lack of them), routers/endpoints (list them all), use cases, ports/adapters, `composition.py`, config/env vars.
- Frontend: every HTML page, every JS module, routes/links, design tokens, any storage use (localStorage, tokens).
- Tests: what is covered, what is not; run `make test` and `make lint`, record results.
- Behavior: run the app, click through every page at 1280px and 360px.
- Anything **not mentioned in the docs** (extra endpoints, extra fields, extra pages, extra settings, scripts, workers, dependencies).

### 3.2 Output template for `docs/06-AS-BUILT.md`

```markdown
# As-built report (Release 1 → Release 2 baseline)
Date / commit SHA:

## 1. Test & lint status
## 2. Endpoints (method, path, auth/household check, tests Y/N)
## 3. Data model as it really is (tables, columns, constraints)
## 4. Pages & modules (frontend)
## 5. Undocumented additions
| Item | Where | What it does | Verdict (keep / fix / flag / remove-request) | Reason |
## 6. Doc-vs-code differences
## 7. Hard Rule violations found (privacy, innerHTML, logging, secrets, layering, isolation)
## 8. Release 2 gap analysis
| Feature | State (exists / partial / missing / conflicting) | Evidence (file:line) | Plan |
## 9. Risks & open questions for the human
```

### 3.3 Handling undocumented additions
Classify each one:

| Verdict | When | Action |
|---|---|---|
| **keep** | Works, safe, does not conflict with Release 2 | Keep. Document it in the as-built report. Add missing tests **only** if you touch it. |
| **fix** | Works but breaks a Hard Rule (e.g. logs raw text, uses `innerHTML` with user data, missing household isolation) | Smallest possible fix, in a separate `fix/` PR **before** feature work that depends on it. |
| **flag** | Unclear purpose, risky, or overlaps a Release 2 feature | Do not touch. List under "open questions". Continue with the rest. |
| **remove-request** | Dangerous or clearly dead | **Never delete on your own.** Ask the human in the as-built report. |

### 3.4 Gap analysis rule
For each Release 2 feature (F16–F25) decide:

- **exists** → write only the missing tests/docs/permissions; no rewrite.
- **partial** → extend it; keep existing names, columns and URLs where they are not wrong.
- **missing** → build per spec.
- **conflicting** → propose the smallest adapter that satisfies the spec; if impossible, stop and ask.

Stop after Phase 0 only if there is a **real blocker** (tests cannot run, repo unreadable, contradictory requirements). Otherwise open the as-built PR and continue to Phase 1 on a new branch.

## 4. Flexibility rules (what the agent may adapt)

You are expected to adapt. Allowed without asking (note in the PR under "Assumptions"):

- **Names and paths:** use the repo's existing naming for tables, endpoints, modules. This file's names are targets, not mandates. Example: if `items.added_by` already exists, do not add `added_by_member_id`.
- **Order:** reorder features if dependencies are already satisfied. Merge two tiny features into one PR only if the diff stays reviewable (< ~500 lines excl. tests) — otherwise keep them separate.
- **Splitting:** split a feature into two PRs if it is too large.
- **Supporting changes:** small helpers, indexes, migrations, test fixtures needed by the feature.
- **UI details:** follow the existing design tokens and component style, not a new style.
- **Existing features that already satisfy a spec:** do not rebuild them.

**Not allowed without human approval:**

- New user-facing features that are not in this file or already built (write them in `docs/07-PROPOSALS.md` with problem, value, cost, risk — then continue).
- New dependencies (Alembic, frameworks, libraries), new services, background workers/cron, new notification channels (email, WhatsApp). Web Push already exists: keep it working, do not extend it.
- Accounts, passwords, payments, prices, location tracking, native apps, other languages.
- Deleting existing user-visible features or data.
- Rewriting working code "to make it cleaner".

If the situation is not covered: make the smallest reasonable assumption, record it, continue. Stop only on a real blocker.

## 5. Role model — two roles

The household has **a house manager and family members**. No guests.

| Code value | Arabic label | Who |
|---|---|---|
| `admin` (called "manager" in this file) | مدير البيت | Created the household. **One or more** allowed (e.g. both parents). |
| `member` | فرد | Everyone else who joined with the household code. |

The repo already stores `admin`/`member`: **keep those values** and treat "manager" everywhere in this file as `admin`. Do not add duplicates and do not add a `guest` role.

**Invariants**
1. A household always has **at least one manager**. Demoting/removing the last manager is rejected with a clear Arabic error.
2. Managers can transfer/share management (promote a member to manager; demote another manager).
3. Migration for existing data: the household creator becomes `manager`, everyone else `member`. If the creator cannot be determined, the earliest member becomes `manager` and the report says so.
4. Roles are stored server-side on the member. The client may hide buttons, but **authorization is enforced only on the server** through one pure domain function: `can(actor, action, item=None) -> bool` in `domain/permissions.py` (stdlib only). No `if role == ...` scattered in routers.
5. Identity stays token-based (no accounts). A lost token = a lost member; the manager removes and re-adds. Document it.

## 6. Permission matrix (target)

| Action | مدير البيت | فرد |
|---|:-:|:-:|
| Add item (manual) | ✓ | ✓ |
| Paste → AI preview → confirm | ✓ | ✓ |
| Edit item he added (while "مطلوب") | ✓ | ✓ |
| Edit item someone else added | ✓ | ✗ |
| Delete item he added (while "مطلوب") | ✓ | ✓ |
| Delete item someone else added | ✓ | ✗ |
| Mark bought | ✓ | ✓ |
| Undo bought | ✓ | only the one who marked it |
| Cancel item | ✓ | only the one who added it |
| Assign item to a member | ✓ | ✓ |
| Remove an assignment | ✓ | the assigner or the assignee |
| Clear all finished items at once | ✓ | ✗ |
| Manage recurring templates / apply them | ✓ | ✓ |
| Trash, restore, history log | ✓ | ✗ |
| Change roles, remove member, change household code, manage managers | ✓ | ✗ |
| Comment (R2 optional) | ✓ | ✓ |
| Delete comment | any | own only |

Where the existing app already allows less/more, **do not silently loosen**. If the current behavior is more restrictive than this matrix, keep it and note it; if more permissive, tighten to the matrix and note it.

## 7. Release 2 features

IDs are logical. If the repo already uses these IDs, prefix with `R2-` (e.g. `R2-F17`). One feature = one issue = one branch = one PR. For each: first check the as-built report; if it **exists/partial**, do the delta only.

### Phase A — Foundation (P0)

**F16 — Safe migrations**
- Numbered migrations + `schema_version` table, run by a small runner on the **existing SQLAlchemy engine** (no Alembic, no new dependency), wired in `composition.py`. Migrations must be **dialect-portable (SQLite + PostgreSQL)**: use SQLAlchemy Core or SQL that runs on both; no SQLite-only or Postgres-only syntax.
- **Expand-only changes:** add nullable columns/new tables/indexes; never drop or rewrite columns in the same release (safe rollback on production Postgres).
- Backup: on SQLite, automatic copy before migrating (stdlib `sqlite3` backup API, keep last 5; `make db-backup`). On PostgreSQL the runner **refuses to migrate production unless a backup confirmation is set** (e.g. `MIGRATION_BACKUP_CONFIRMED=true`), and the PR documents the Supabase backup/`pg_dump` step. `make migrate` for both.
- Timestamps: SQLite drops timezone info, Postgres keeps it. Normalize on read/write so the domain always sees timezone-aware UTC.
- If the repo already has a migration mechanism, use it; do not add a second one.
- AC: Release 1 database fixture upgrades with no row lost **on SQLite and on PostgreSQL (CI service container or local docker; not a new Python dependency)**; idempotent; failed migration rolls back; production guard tested.

**F17 — Roles & permissions (manager / member)**
- Role column already exists as `admin`/`member`; extend it (Section 5), `domain/permissions.py` with `can()`, `PermissionDenied` → 403 mapped in one place.
- Manager actions: change role, remove member, rotate household code, add/remove managers.
- UI: household page lists members and roles; buttons the user may not use are **hidden** (not disabled).
- AC: every cell of the Section 6 matrix (for existing actions) has a unit test on `can()`; each changed endpoint has an integration test for 403; last-manager invariant tested; **household isolation** tested; Arabic denial messages are short and consistent ("هاد الإجراء لمدير البيت فقط").

**F18 — Product notes**
- `items.note` (≤ 200 chars, plain text). Add an optional `note` field (`maxlength="200"`) to Quick-Add (`quick-add-extras`) as well as Edit, display `item.note` under the item name in `list.html` (`renderItemRow`), and make it prominent in `shop.html`.
- Update `SYSTEM_PROMPT` and the AI extractor contract with an optional `note` (separate brand/details into `note`, `null` when absent); the rule-based fallback returns `null` (or explicit parenthetical `(note)` only—never guess from extra voice/text). Preview lets the user edit it before confirming.
- `items.note` already exists: enforce the 200-char limit **on write only**. Never truncate or reject existing longer notes; they stay readable and editable down to the limit.
- AC: length 422 on write; `textContent` only; works with `LLM_PROVIDER=none`; no invented notes; 360px no horizontal scroll.

**F19 — Request & purchase timing**
- Store `created_at`, `updated_at`, `bought_at`, `bought_by`, `requested_by`, `added_by`. **Server is the only time source.** UTC in DB, shown in `Asia/Amman` through **one** shared `formatWhen()` (Arabic weekday names, 12-hour with ص/م).
- Card line: «طلبه **أبو أحمد** · الثلاثاء 3:20 م» / «اشتراه **سارة** · الأربعاء 5:45 م · بعد يوم و٢ ساعة». "قديم" badge for items requested > 3 days ago (one constant). Sort: oldest/newest first.
- `requested_by` (who actually asked) ≠ `added_by` (who typed/pasted it). Permissions use `added_by`; display uses `requested_by`.
- Already present: UTC `created_at`/`updated_at`/`bought_at`, `bought_by_member_id`, `requested_by_member_id`. Missing: `added_by`. Legacy rows keep `added_by = NULL`; permission checks use `COALESCE(added_by, requested_by)` (documented); display shows "—" when both are empty. Never invent data.
- AC: midnight-boundary tests; all 7 weekdays correct; client never supplies `bought_at`/`bought_by`; undo clears them.

### Phase B — Responsibility (P1)

**F20 — Assignee ("أنا بجيبه")**
- `items.assigned_to`; one-tap assign to self; manager/member can assign others (Section 6). Show name+color on the card. Filters: "أغراضي" / "غير معيّنة"; shopping mode "أغراضي فقط".
- Removing a member clears their assignments in the same transaction.
- AC: role tests, isolation, shopping-mode filter, no AI needed.

**F21 — Safe delete + history**
- Soft delete (`deleted_at`, `deleted_by`); **every read path excludes deleted rows** (test each). 5-second "تراجع" toast. Manager-only trash with restore; purge after 30 days (constant) on startup or first request of the day.
- `item_events` written in the **same transaction** as the action: add, edit (old/new structured values), buy, unbuy, assign, delete, restore, role change. Manager-only history page (last 100) + per-item history.
- No raw pasted text and no tokens in events. Cap 5,000 events per household.
- AC: purge tested (only > 30 days); isolation; restore manager-only.

### Phase C — Speed (P1)

**F22 — Recurring items**
- `recurring_templates` (name, quantity, category, note, weekly/biweekly/monthly, weekday or day-of-month, active, last_applied_at). Management UI + "make this recurring" on an item.
- **Generate on open, never in the background:** `due` endpoint returns due templates; UI shows "أغراضك الأسبوعية، تضيفها؟" with checkboxes and a confirm. Nothing is added without confirmation. Skip templates whose item is already "مطلوب".
- "Due" calculation is a pure domain function taking `today` (tested, Asia/Amman).
- AC: all cadences incl. month boundaries; `added_by` = the confirming member; no cron/worker.

**F23 — Suggestions from history**
- `GET .../suggestions?q=` → ≤ 5 names from this household's previous items, ranked by purchase frequency then recency; excludes deleted.
- Pure Arabic normalization (strip tashkeel; أ/إ/آ→ا; ة→ه; ى→ي) with tests. UI dropdown after 2 chars; selecting fills name + category + last note/quantity. Keyboard + `role="listbox"`.
- A version exists on `feat/item-suggestions` (`GET /api/v1/items/suggestions`, dropdown with `role="listbox"`). Merge it, then apply only the delta: `?q=` parameter, Arabic normalization, max 5, prefill category + last quantity/note.
- AC: household-only (explicit isolation test); < 100 ms on 5,000 items; works with `LLM_PROVIDER=none`.

### Phase D — Collaboration (optional, P2)

**F24 — Comments on items** — build **only if** a human says the family asked for it, or an equivalent already exists (then just align permissions/privacy). Behind `FEATURE_COMMENTS`.
- `item_comments` (≤ 300 chars), unread markers (`comment_reads`), badge "حدا علّق على طلبك" when someone else comments on an item you requested, light `unread-comments` endpoint (counts only), drawer UI.
- No threads, mentions, images, reactions, external notifications.
- AC: cross-device delivery < 10 s; no comment text in logs; deleted item hides its comments and restoring brings them back; flag off hides everything cleanly.

### Phase E — Release (P0 for launch)

**F25 — Hardening, demo data, deploy**
- Tests: privacy (no raw text / tokens / note-or-comment text in logs), isolation sweep over **every** endpoint (also the undocumented ones found in Phase 0), `can()` vs matrix.
- Update demo data (manager + members, varied dates incl. old items, assigned items, a due recurring template, one trashed item).
- Update `docs/02-ARCHITECTURE.md`, `docs/06-AS-BUILT.md`, `.env.example`.
- Upgrade a copy of the real DB: backup exists, migrate, verify counts.
- 360px/1280px, RTL, keyboard focus on every new screen. Deploy and walk the demo script.

**Minimum viable Release 2 (if time is short):** F16 → F17 → F18 → F19 → F25.

## 8. Data model targets (adapt to what exists)

```
members      role: manager|member
items        note, requested_by, added_by, created_at, updated_at, updated_by,
             bought_at, bought_by, assigned_to, deleted_at, deleted_by
item_events  id, household_id, item_id, actor, type, payload_json, created_at
recurring_templates, (optional) item_comments, comment_reads, schema_version
```
Every table is household-scoped. Column types must be portable across SQLite and PostgreSQL (store `payload_json` as TEXT, avoid DB-specific JSON/array/boolean tricks). Indexes on `(household_id, created_at)` and `(household_id, status, deleted_at)`. Map to existing column names when present.

## 9. Hard Rules (inherited from AGENTS.md, plus Release 2 additions)

1–10: unchanged from `AGENTS.md` (clean architecture, fixed stack, scope discipline, tests ship with code, privacy, AI advisory, RTL, safe DOM, secrets, honesty in PRs).

11. Permissions live in `domain/permissions.py`. No role checks in routers; the frontend never counts as security.
12. Store UTC; the server is the source of truth for timestamps; display `Asia/Amman` via one shared formatter.
13. Every schema change ships with a numbered migration and a test on a Release-1-shaped database.
14. Deletes are soft. Every read path excludes deleted rows (tested).
15. New text fields (notes/comments) are plain text, length-limited, rendered with `textContent`, never logged.
16. Household isolation tests are mandatory for **every** new or touched data route, including undocumented ones you modify.
17. Never expose raw tokens; store hashes only; never show another member's token.
18. Every migration and query must run on **both SQLite and PostgreSQL**. CI covers both before F16 is considered done.
19. Voice transcripts, pasted text and push payloads follow Rule 5: not logged, not persisted raw, and described honestly in `privacy.html`.

## 10. Per-feature protocol (the loop)

1. Read the as-built row for the feature. Decide: exists / partial / missing / conflicting.
2. Create the issue (template in `AGENTS.md`), branch `feat/fN-short-name`.
3. Write failing tests first for the acceptance criteria that are new.
4. Implement the smallest change; respect layers (`domain` ← `application` ← `interfaces`; wiring in `composition.py`).
5. Run `make lint` and `make test`; fix until green.
6. Manual check: 360px and 1280px, RTL, keyboard focus. Screenshots in the PR.
7. Open the PR using the template. Add the **Release 2 addendum** (Section 11).
8. Update docs touched by the change (`02-ARCHITECTURE.md`, `06-AS-BUILT.md`, `.env.example`).
9. Move to the next feature only when this one is merged or explicitly parked.

## 11. PR addendum (append to the standard template)

```markdown
## Release 2 addendum
- Feature ID & state before/after (exists/partial/missing → done):
- Existing behavior preserved (list):
- Undocumented additions touched (and verdict):
- Permission cells covered by tests:
- Migration number & backup verified: Y/N
- Household isolation tests added: Y/N
- Assumptions that need a human decision:
```

## 12. Final report (after F25)

Write `docs/08-RELEASE-2-REPORT.md`: what shipped, what was skipped and why, test/lint results, migration result on a real DB copy, list of undocumented additions and their final verdicts, open questions, and the demo script outcome.

## 13. Demo script (2 minutes, new things only)

1. Member tries to edit someone else's item → button hidden; devtools call → 403.
2. Paste "جيب لبن المراعي كامل الدسم" → preview fills the note.
3. Card shows «طلبه … · الثلاثاء 3:20 م».
4. Another member taps "أنا بجيبه" → name/color appears; shopping mode "أغراضي".
5. From a second device mark bought → «اشتراه … · الأربعاء 5:45 م · بعد يوم».
6. Recurring card "أغراضك الأسبوعية، تضيفها؟" → confirm.
7. Type "حل" → suggestion "حليب".
8. Delete by mistake → "تراجع"; manager opens history.

## 14. Definition of Done for Release 2

- [ ] `docs/06-AS-BUILT.md` exists and matches the final code.
- [ ] Every Release 2 feature is merged, or explicitly parked with a reason.
- [ ] `ruff check`, `ruff format --check`, `pytest` green in CI.
- [ ] Permission matrix: 100% of cells tested; a member cannot edit/delete another member's item (403 proven).
- [ ] Timestamps verified against 20 manual test items in `Asia/Amman`.
- [ ] Migration tested on a copy of real data; no lost rows; backup present.
- [ ] No Hard Rule violations remain (privacy sweep + isolation sweep green).
- [ ] Works with `LLM_PROVIDER=none` and at 360px without horizontal scroll.
- [ ] `docs/07-PROPOSALS.md` lists every idea that was *not* built.
