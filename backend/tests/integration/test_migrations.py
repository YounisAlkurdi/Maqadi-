"""Integration tests for F16 numbered migrations, SQLite backups, and production guards."""

import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.infrastructure.db import create_db_engine
from app.infrastructure.migrations import (
    MIGRATIONS,
    Migration,
    MigrationBackupRequiredError,
    backup_sqlite_db,
    get_applied_versions,
    run_migrations,
)


def _create_legacy_r1_db(db_path: Path) -> None:
    """Create a Release-1-shaped SQLite DB (no members.role, no schema_version)."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE households (
                id VARCHAR(36) PRIMARY KEY,
                name VARCHAR(120) NOT NULL,
                invite_code VARCHAR(16) NOT NULL UNIQUE,
                created_at DATETIME NOT NULL
            );
            CREATE TABLE members (
                id VARCHAR(36) PRIMARY KEY,
                household_id VARCHAR(36) NOT NULL,
                display_name VARCHAR(60) NOT NULL,
                color VARCHAR(16) NOT NULL,
                token_hash VARCHAR(64) NOT NULL UNIQUE,
                created_at DATETIME NOT NULL
            );
            CREATE TABLE items (
                id VARCHAR(36) PRIMARY KEY,
                household_id VARCHAR(36) NOT NULL,
                name VARCHAR(120) NOT NULL,
                name_normalized VARCHAR(120) NOT NULL,
                quantity_text VARCHAR(80),
                note TEXT,
                category VARCHAR(32) NOT NULL,
                status VARCHAR(16) NOT NULL,
                urgency VARCHAR(16) NOT NULL,
                requested_by_member_id VARCHAR(36),
                bought_by_member_id VARCHAR(36),
                source VARCHAR(16) NOT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                bought_at DATETIME,
                archived_at DATETIME
            );
            """
        )
        conn.execute(
            "INSERT INTO households (id, name, invite_code, created_at) VALUES (?, ?, ?, ?)",
            ("hh-1", "بيت أبو أحمد", "ABCD1234", "2026-11-22T10:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO members (id, household_id, display_name, color, token_hash, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("m-1", "hh-1", "أبو أحمد", "#2A7F85", "hash-1", "2026-11-22T10:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO members (id, household_id, display_name, color, token_hash, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("m-2", "hh-1", "سارة", "#7A4A7D", "hash-2", "2026-11-22T10:05:00+00:00"),
        )
        conn.execute(
            "INSERT INTO items (id, household_id, name, name_normalized, quantity_text, note, "
            "category, status, urgency, requested_by_member_id, bought_by_member_id, source, "
            "created_at, updated_at, bought_at, archived_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "item-1",
                "hh-1",
                "حليب",
                "حليب",
                "2 لتر",
                None,
                "dairy_eggs",
                "open",
                "normal",
                "m-1",
                None,
                "manual",
                "2026-11-22T10:10:00+00:00",
                "2026-11-22T10:10:00+00:00",
                None,
                None,
            ),
        )
        conn.commit()
    finally:
        conn.close()


async def test_release1_sqlite_fixture_upgrades_without_losing_rows(tmp_path: Path) -> None:
    db_path = tmp_path / "r1.db"
    _create_legacy_r1_db(db_path)
    db_url = f"sqlite+aiosqlite:///{db_path}"
    engine = create_db_engine(db_url)
    try:
        applied = await run_migrations(engine, database_url=db_url)
        assert applied == [1, 2, 3, 4, 5, 6, 7]
        assert await get_applied_versions(engine) == {1, 2, 3, 4, 5, 6, 7}

        async with engine.connect() as conn:
            members = (
                await conn.execute(
                    text("SELECT id, role, recovery_key_hash FROM members ORDER BY created_at ASC")
                )
            ).fetchall()
            assert members == [("m-1", "admin", None), ("m-2", "member", None)]

            tokens = (
                await conn.execute(
                    text("SELECT member_id, token_hash FROM member_tokens ORDER BY member_id ASC")
                )
            ).fetchall()
            assert tokens == [("m-1", "hash-1"), ("m-2", "hash-2")]

            items = (
                await conn.execute(text("SELECT id, name, added_by_member_id FROM items"))
            ).fetchall()
            assert items == [("item-1", "حليب", None)]

        backups = list((tmp_path / "backups").glob("r1-*.db"))
        assert len(backups) == 1
    finally:
        await engine.dispose()


async def test_migrations_are_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "idem.db"
    db_url = f"sqlite+aiosqlite:///{db_path}"
    engine = create_db_engine(db_url)
    try:
        first = await run_migrations(engine, database_url=db_url)
        second = await run_migrations(engine, database_url=db_url)
        assert first == [1, 2, 3, 4, 5, 6, 7]
        assert second == []
        assert await get_applied_versions(engine) == {1, 2, 3, 4, 5, 6, 7}
    finally:
        await engine.dispose()


async def test_failed_migration_rolls_back_and_leaves_backup(tmp_path: Path) -> None:
    db_path = tmp_path / "rollback.db"
    _create_legacy_r1_db(db_path)
    db_url = f"sqlite+aiosqlite:///{db_path}"
    engine = create_db_engine(db_url)

    async def _failing_m2(conn: AsyncConnection) -> None:
        await conn.execute(
            text(
                "INSERT INTO households (id, name, invite_code, created_at) "
                "VALUES ('hh-tmp', 'tmp', 'TMP12345', :ts)"
            ),
            {"ts": datetime.now(UTC)},
        )
        raise RuntimeError("boom during migration")

    try:
        await run_migrations(engine, database_url=db_url)
        custom = (
            *MIGRATIONS,
            Migration(version=len(MIGRATIONS) + 1, name="broken", apply=_failing_m2),
        )
        with pytest.raises(RuntimeError, match="boom during migration"):
            await run_migrations(engine, database_url=db_url, migrations=custom)

        assert await get_applied_versions(engine) == {1, 2, 3, 4, 5, 6, 7}
        async with engine.connect() as conn:
            hh_ids = {
                row[0] for row in (await conn.execute(text("SELECT id FROM households"))).fetchall()
            }
            assert hh_ids == {"hh-1"}

        backups = list((tmp_path / "backups").glob("rollback-*.db"))
        assert len(backups) >= 1
    finally:
        await engine.dispose()


def test_sqlite_backup_keeps_last_five(tmp_path: Path) -> None:
    db_path = tmp_path / "keep5.db"
    _create_legacy_r1_db(db_path)
    db_url = f"sqlite+aiosqlite:///{db_path}"

    for _ in range(7):
        dest = backup_sqlite_db(db_url, keep=5)
        assert dest is not None and dest.exists()

    backups = list((tmp_path / "backups").glob("keep5-*.db"))
    assert len(backups) == 5


async def test_production_postgres_guard_blocks_unconfirmed_pending_migrations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "pg_guard.db"
    db_url = f"sqlite+aiosqlite:///{db_path}"
    engine = create_db_engine(db_url)
    try:
        monkeypatch.setattr(engine.dialect, "name", "postgresql")
        with pytest.raises(MigrationBackupRequiredError):
            await run_migrations(
                engine,
                database_url=db_url,
                app_env="production",
                backup_confirmed=False,
            )

        applied = await run_migrations(
            engine,
            database_url=db_url,
            app_env="production",
            backup_confirmed=True,
        )
        assert applied == [1, 2, 3, 4, 5, 6, 7]
    finally:
        await engine.dispose()


@pytest.mark.skipif(
    not os.environ.get("TEST_POSTGRES_URL"),
    reason="TEST_POSTGRES_URL not configured",
)
async def test_migrations_on_real_postgres() -> None:
    pg_url = os.environ["TEST_POSTGRES_URL"]
    engine = create_db_engine(pg_url)
    try:
        await run_migrations(
            engine,
            database_url=pg_url,
            app_env="production",
            backup_confirmed=True,
        )
        assert await get_applied_versions(engine) == {1, 2, 3, 4}
        # Idempotent second run
        assert await run_migrations(engine, database_url=pg_url, app_env="production") == []
    finally:
        await engine.dispose()
