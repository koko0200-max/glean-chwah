"""PostgreSQL migration support — alembic config + SQLAlchemy models.

Dual-mode: SQLite for local dev, PostgreSQL for cloud deployment.
Activate PG mode by setting the ``GLEANCHWAH_DATABASE_URL`` env var
(compatible alias ``DATABASE_URL`` also accepted).

Usage::

    export GLEANCHWAH_DATABASE_URL=postgresql://user:pass@host:5432/gleanchwah
    python -m gleanchwah.multi_tenant.db migrate    # run migrations
    python -m gleanchwah.multi_tenant.db seed       # seed default data
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# Try to load SQLAlchemy + Alembic
_HAS_SQLALCHEMY = False
_HAS_ALEMBIC = False
try:
    from sqlalchemy import MetaData, create_engine, text  # noqa: F401

    _HAS_SQLALCHEMY = True
except ImportError:
    logger.debug("Non-critical error in db", exc_info=True)

try:
    import alembic  # noqa: F401  # noqa: F401

    _HAS_ALEMBIC = True
except ImportError:
    logger.debug("Non-critical error in db", exc_info=True)

DEFAULT_PG_URL = os.environ.get("GLEANCHWAH_DATABASE_URL") or os.environ.get("DATABASE_URL", "")
DEFAULT_SQLITE_URL = f"sqlite:///{Path.home()}/.gleanchwah/data/gleanchwah.db"


def get_database_url() -> str:
    """Return the active database URL (PG if configured, SQLite otherwise)."""
    return DEFAULT_PG_URL or DEFAULT_SQLITE_URL


def create_engine_from_url(url: str | None = None):
    """Create a SQLAlchemy engine for the configured database."""
    if not _HAS_SQLALCHEMY:
        raise ImportError("SQLAlchemy is required for PostgreSQL support.  pip install sqlalchemy")

    url = url or get_database_url()
    is_pg = url.startswith("postgresql://") or url.startswith("postgres://")

    if is_pg:
        return create_engine(
            url,
            pool_size=10,
            max_overflow=20,
            pool_pre_ping=True,
            pool_recycle=3600,
        )
    else:
        return create_engine(url, connect_args={"check_same_thread": False})


# ── SQLAlchemy models (for alembic autogenerate) ─────────────────────────


if _HAS_SQLALCHEMY:
    from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, String
    from sqlalchemy.orm import DeclarativeBase

    class Base(DeclarativeBase):
        pass

    class OrgModel(Base):
        __tablename__ = "orgs"
        id = Column(Integer, primary_key=True, autoincrement=True)
        name = Column(String(255), nullable=False)
        slug = Column(String(64), unique=True, nullable=False)

    class UserModel(Base):
        __tablename__ = "users"
        id = Column(Integer, primary_key=True, autoincrement=True)
        email = Column(String(255), unique=True, nullable=False)
        password_hash = Column(String(255), nullable=False)
        name = Column(String(255), nullable=False)
        org_id = Column(Integer, ForeignKey("orgs.id"), default=1)
        role = Column(String(32), default="member")
        email_verified = Column(Boolean, default=False)

    class ShortageModel(Base):
        __tablename__ = "shortages"
        id = Column(Integer, primary_key=True, autoincrement=True)
        org_id = Column(Integer, ForeignKey("orgs.id"), nullable=False, default=1)
        base_id = Column(Integer, nullable=False)
        product_id = Column(Integer, nullable=False)
        period = Column(String(7), nullable=False)
        shortage_qty = Column(Float, default=0)
        shortage_rate = Column(Float, default=0)

    class FreightModel(Base):
        __tablename__ = "freight"
        id = Column(Integer, primary_key=True, autoincrement=True)
        org_id = Column(Integer, ForeignKey("orgs.id"), nullable=False, default=1)
        base_id = Column(Integer, nullable=False)
        period = Column(String(7), nullable=False)
        total_cost = Column(Float, default=0)


# ── Migration runner ─────────────────────────────────────────────────────


def run_migrations(url: str | None = None) -> None:
    """Run alembic migrations programmatically."""
    url = url or get_database_url()
    engine = create_engine_from_url(url)

    if not _HAS_ALEMBIC:
        logger.warning("Alembic not installed — falling back to manual schema")
        _manual_migrate(engine)
        return

    from alembic import command
    from alembic.config import Config

    # Look for alembic.ini in project root
    proj_root = Path(__file__).resolve().parent.parent.parent
    alembic_ini = proj_root / "alembic.ini"
    if not alembic_ini.exists():
        logger.warning("alembic.ini not found — falling back to manual schema")
        _manual_migrate(engine)
        return

    alembic_cfg = Config(str(alembic_ini))
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(alembic_cfg, "head")
    logger.debug("Alembic migrations complete")


def _get_dialect_types(dialect_name: str) -> dict[str, str]:
    if dialect_name == "sqlite":
        return {
            "pk": "INTEGER PRIMARY KEY AUTOINCREMENT",
            "now": "CURRENT_TIMESTAMP",
            "bool": "INTEGER",
            "bool_false": "0",
        }
    return {"pk": "SERIAL PRIMARY KEY", "now": "NOW()", "bool": "BOOLEAN", "bool_false": "FALSE"}


def _create_orgs(conn, dt: dict[str, str]) -> None:
    conn.execute(
        text(f"""
        CREATE TABLE orgs (
            id {dt["pk"]},
            name VARCHAR(255) NOT NULL,
            slug VARCHAR(64) UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT {dt["now"]}
        )
    """)
    )


def _create_users(conn, dt: dict[str, str]) -> None:
    conn.execute(
        text(f"""
        CREATE TABLE users (
            id {dt["pk"]},
            email VARCHAR(255) UNIQUE NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            name VARCHAR(255) NOT NULL,
            org_id INTEGER REFERENCES orgs(id) DEFAULT 1,
            role VARCHAR(32) DEFAULT 'member',
            email_verified {dt["bool"]} DEFAULT {dt["bool_false"]},
            created_at TIMESTAMP DEFAULT {dt["now"]},
            updated_at TIMESTAMP DEFAULT {dt["now"]}
        )
    """)
    )


def _create_org_members(conn, dt: dict[str, str]) -> None:
    conn.execute(
        text(f"""
        CREATE TABLE org_members (
            id {dt["pk"]},
            org_id INTEGER NOT NULL REFERENCES orgs(id),
            user_id INTEGER NOT NULL REFERENCES users(id),
            role VARCHAR(32) DEFAULT 'member',
            joined_at TIMESTAMP DEFAULT {dt["now"]},
            UNIQUE(org_id, user_id)
        )
    """)
    )


def _create_schema_registry(conn, dt: dict[str, str]) -> None:
    conn.execute(
        text(f"""
        CREATE TABLE schema_registry (
            id {dt["pk"]},
            org_id INTEGER NOT NULL REFERENCES orgs(id),
            table_name VARCHAR(255) NOT NULL,
            schema_json TEXT NOT NULL,
            version INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT {dt["now"]},
            updated_at TIMESTAMP DEFAULT {dt["now"]},
            UNIQUE(org_id, table_name)
        )
    """)
    )


def _manual_migrate(engine) -> None:
    """Fallback: create tables directly (dialect-aware)."""
    if not _HAS_SQLALCHEMY:
        return

    from sqlalchemy import inspect

    inspector = inspect(engine)
    dt = _get_dialect_types(engine.dialect.name)

    table_creators = {
        "orgs": _create_orgs,
        "users": _create_users,
        "org_members": _create_org_members,
        "schema_registry": _create_schema_registry,
    }

    with engine.begin() as conn:
        for table, creator in table_creators.items():
            if not inspector.has_table(table):
                logger.debug("Creating table: %s", table)
                creator(conn, dt)

    logger.debug("Manual migration complete")


# ── Seed ─────────────────────────────────────────────────────────────────


def seed_default_data(url: str | None = None) -> None:
    """Seed default org and demo users."""
    url = url or get_database_url()
    engine = create_engine_from_url(url)

    with engine.begin() as conn:
        # Default org
        existing = conn.execute(text("SELECT COUNT(*) FROM orgs")).scalar()
        if existing == 0:
            conn.execute(
                text(
                    "INSERT INTO orgs (name, slug) VALUES (:name, :slug)",
                ),
                {"name": "默认组织", "slug": "default"},
            )
            logger.debug("Seeded default org")

    logger.debug("Seed complete")


# ── CLI ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys

    action = sys.argv[1] if len(sys.argv) > 1 else "migrate"

    if action == "migrate":
        run_migrations()
        print("Migrations applied.")
    elif action == "seed":
        seed_default_data()
        print("Seed data inserted.")
    elif action == "url":
        print(get_database_url())
    else:
        print(f"Unknown action: {action}.  Use: migrate | seed | url")
