"""Dialect-portable numbered database migrations and SQLite backup runner."""

from __future__ import annotations

import asyncio
import sqlite3
import sys
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote

from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.config import get_settings
from app.infrastructure.db import create_db_engine
from app.infrastructure.models import Base

_META = MetaData()
_SCHEMA_VERSION = Table(
    "schema_version",
    _META,
    Column("version", Integer, primary_key=True),
    Column("name", String(120), nullable=False),
    Column("applied_at", DateTime(timezone=True), nullable=False),
)


class MigrationBackupRequiredError(RuntimeError):
    """Raised when pending production PostgreSQL migrations lack backup confirmation."""


@dataclass(frozen=True)
class Migration:
    """A numbered, idempotent, dialect-portable schema migration."""

    version: int
    name: str
    apply: Callable[[AsyncConnection], Awaitable[None]]


async def _m0001_r1_baseline(conn: AsyncConnection) -> None:
    """Ensure base Release 1 tables exist and upgrade legacy members without role."""
    await conn.run_sync(Base.metadata.create_all)
    columns = await conn.run_sync(
        lambda sync_conn: {col["name"] for col in inspect(sync_conn).get_columns("members")}
    )
    if "role" not in columns:
        await conn.execute(
            text("ALTER TABLE members ADD COLUMN role VARCHAR(16) NOT NULL DEFAULT 'member'")
        )
        await conn.execute(
            text(
                "UPDATE members SET role = 'admin' "
                "WHERE id = ("
                "SELECT m2.id FROM members m2 "
                "WHERE m2.household_id = members.household_id "
                "ORDER BY m2.created_at ASC, m2.id ASC LIMIT 1"
                ")"
            )
        )


async def _m0002_recovery_key_hash(conn: AsyncConnection) -> None:
    """Add nullable recovery_key_hash column and unique index on members."""
    columns = await conn.run_sync(
        lambda sync_conn: {col["name"] for col in inspect(sync_conn).get_columns("members")}
    )
    if "recovery_key_hash" not in columns:
        await conn.execute(text("ALTER TABLE members ADD COLUMN recovery_key_hash VARCHAR(64)"))
    await conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_members_recovery_key_hash "
            "ON members (recovery_key_hash)"
        )
    )


async def _m0003_item_added_by(conn: AsyncConnection) -> None:
    """Add nullable added_by_member_id column on items for permission ownership."""
    columns = await conn.run_sync(
        lambda sync_conn: {col["name"] for col in inspect(sync_conn).get_columns("items")}
    )
    if "added_by_member_id" not in columns:
        await conn.execute(text("ALTER TABLE items ADD COLUMN added_by_member_id VARCHAR(36)"))


async def _m0004_member_tokens(conn: AsyncConnection) -> None:
    """Create member_tokens table for multi-device sessions and backfill existing tokens."""
    await conn.run_sync(Base.metadata.create_all)
    await conn.execute(
        text(
            "INSERT INTO member_tokens (id, member_id, token_hash, created_at) "
            "SELECT id, id, token_hash, created_at FROM members "
            "WHERE token_hash IS NOT NULL "
            "AND token_hash NOT IN (SELECT token_hash FROM member_tokens)"
        )
    )


async def _m0005_item_assignee(conn: AsyncConnection) -> None:
    """Add nullable assigned_to_member_id and assigned_by_member_id columns on items."""
    columns = await conn.run_sync(
        lambda sync_conn: {col["name"] for col in inspect(sync_conn).get_columns("items")}
    )
    if "assigned_to_member_id" not in columns:
        await conn.execute(text("ALTER TABLE items ADD COLUMN assigned_to_member_id VARCHAR(36)"))
    if "assigned_by_member_id" not in columns:
        await conn.execute(text("ALTER TABLE items ADD COLUMN assigned_by_member_id VARCHAR(36)"))


async def _m0006_soft_delete_and_events(conn: AsyncConnection) -> None:
    """Add soft-delete columns on items, update unique open index, and create item_events."""
    columns = await conn.run_sync(
        lambda sync_conn: {col["name"] for col in inspect(sync_conn).get_columns("items")}
    )
    if "deleted_at" not in columns:
        await conn.execute(text("ALTER TABLE items ADD COLUMN deleted_at TIMESTAMP"))
    if "deleted_by_member_id" not in columns:
        await conn.execute(text("ALTER TABLE items ADD COLUMN deleted_by_member_id VARCHAR(36)"))

    await conn.run_sync(Base.metadata.create_all)
    await conn.execute(text("DROP INDEX IF EXISTS ix_items_open_unique"))
    await conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_items_open_unique "
            "ON items (household_id, name_normalized) "
            "WHERE status = 'open' AND archived_at IS NULL AND deleted_at IS NULL"
        )
    )
    await conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_items_hh_status_deleted "
            "ON items (household_id, status, deleted_at)"
        )
    )


async def _m0007_recurring_and_suggestion_index(conn: AsyncConnection) -> None:
    """Create recurring_templates table and item suggestion index."""
    await conn.run_sync(Base.metadata.create_all)
    await conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_items_hh_deleted_norm "
            "ON items (household_id, deleted_at, name_normalized)"
        )
    )


MIGRATIONS: tuple[Migration, ...] = (
    Migration(version=1, name="r1_baseline", apply=_m0001_r1_baseline),
    Migration(version=2, name="recovery_key_hash", apply=_m0002_recovery_key_hash),
    Migration(version=3, name="item_added_by", apply=_m0003_item_added_by),
    Migration(version=4, name="member_tokens", apply=_m0004_member_tokens),
    Migration(version=5, name="item_assignee", apply=_m0005_item_assignee),
    Migration(version=6, name="soft_delete_and_events", apply=_m0006_soft_delete_and_events),
    Migration(
        version=7,
        name="recurring_and_suggestion_index",
        apply=_m0007_recurring_and_suggestion_index,
    ),
)


def resolve_sqlite_path(database_url: str) -> Path | None:
    """Extract the local file Path from a SQLite SQLAlchemy URL, or None for non-file/Postgres."""
    url = make_url(database_url)
    if not url.drivername.startswith("sqlite"):
        return None
    db = unquote(url.database or "")
    if not db or db == ":memory:":
        return None
    return Path(db).resolve()


def backup_sqlite_db(
    database_url: str,
    *,
    backup_dir: Path | None = None,
    keep: int = 5,
) -> Path | None:
    """Create a consistent SQLite backup using stdlib sqlite3.backup, keeping the last `keep`."""
    src_path = resolve_sqlite_path(database_url)
    if src_path is None or not src_path.exists():
        return None

    target_dir = backup_dir or (src_path.parent / "backups")
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    dest_path = target_dir / f"{src_path.stem}-{stamp}{src_path.suffix}"

    src_conn = sqlite3.connect(str(src_path))
    dest_conn = sqlite3.connect(str(dest_path))
    try:
        src_conn.backup(dest_conn)
    finally:
        dest_conn.close()
        src_conn.close()

    pattern = f"{src_path.stem}-*{src_path.suffix}"
    backups = sorted(target_dir.glob(pattern), key=lambda p: p.name, reverse=True)
    for stale in backups[keep:]:
        stale.unlink(missing_ok=True)

    return dest_path


async def _ensure_schema_version_table(conn: AsyncConnection) -> None:
    await conn.run_sync(lambda sync_conn: _META.create_all(sync_conn, checkfirst=True))


async def get_applied_versions(engine: AsyncEngine) -> set[int]:
    """Return all migration version numbers already recorded in schema_version."""
    async with engine.begin() as conn:
        await _ensure_schema_version_table(conn)
        rows = await conn.execute(select(_SCHEMA_VERSION.c.version))
        return {int(row[0]) for row in rows.fetchall()}


async def run_migrations(
    engine: AsyncEngine,
    *,
    database_url: str = "",
    app_env: str = "dev",
    backup_confirmed: bool = False,
    migrations: Sequence[Migration] = MIGRATIONS,
) -> list[int]:
    """Apply pending migrations in order with pre-migration backup/guard and rollback."""
    applied = await get_applied_versions(engine)
    pending = sorted((m for m in migrations if m.version not in applied), key=lambda m: m.version)
    if not pending:
        return []

    is_sqlite = engine.dialect.name == "sqlite"
    if is_sqlite and database_url:
        backup_sqlite_db(database_url)
    elif not is_sqlite and app_env.lower().strip() == "production" and not backup_confirmed:
        raise MigrationBackupRequiredError(
            "Refusing to run pending migrations on production PostgreSQL without "
            "MIGRATION_BACKUP_CONFIRMED=true."
        )

    newly_applied: list[int] = []
    for migration in pending:
        async with engine.begin() as conn:
            await migration.apply(conn)
            await conn.execute(
                _SCHEMA_VERSION.insert().values(
                    version=migration.version,
                    name=migration.name,
                    applied_at=datetime.now(UTC),
                )
            )
        newly_applied.append(migration.version)

    return newly_applied


async def _cli_migrate() -> None:
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    try:
        applied = await run_migrations(
            engine,
            database_url=settings.database_url,
            app_env=settings.app_env,
            backup_confirmed=settings.migration_backup_confirmed,
        )
        print(f"Applied migrations: {applied or 'none (up to date)'}")
    finally:
        await engine.dispose()


def _cli_backup() -> None:
    settings = get_settings()
    dest = backup_sqlite_db(settings.database_url)
    if dest is None:
        print("No local SQLite database file to back up (or using PostgreSQL).")
    else:
        print(f"SQLite backup created: {dest}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "migrate"
    if cmd == "backup":
        _cli_backup()
    elif cmd == "migrate":
        asyncio.run(_cli_migrate())
    else:
        raise SystemExit(f"Unknown command: {cmd}")
