"""Async SQLAlchemy database engine and session setup (SQLite + PostgreSQL)."""

from typing import Any

from sqlalchemy import event, inspect, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.infrastructure.models import Base


def _configure_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    cursor.close()


def _normalize_database_url(database_url: str) -> str:
    """Ensure PostgreSQL URLs use the asyncpg driver for async SQLAlchemy."""
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+asyncpg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return database_url


def create_db_engine(database_url: str) -> AsyncEngine:
    """Create an async SQLAlchemy engine for SQLite or PostgreSQL."""
    database_url = _normalize_database_url(database_url)
    if database_url.startswith("sqlite"):
        engine = create_async_engine(database_url, echo=False)
        event.listen(engine.sync_engine, "connect", _configure_sqlite_pragmas)
    else:
        # PostgreSQL (Supabase): use asyncpg driver, connection pool tuned for free tier
        engine = create_async_engine(
            database_url,
            echo=False,
            pool_size=3,
            max_overflow=2,
            pool_timeout=30,
            pool_recycle=1800,
        )
    return engine


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async session factory bound to the given engine."""
    return async_sessionmaker(engine, expire_on_commit=False)


async def init_db(engine: AsyncEngine) -> None:
    """Create all database tables and indexes if they do not exist."""
    async with engine.begin() as conn:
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
