"""Execução programática de migrações Alembic para o banco SQLite local."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

from padroniza.data.database import build_sqlite_url


def run_migrations(database_path: Path) -> None:
    """Aplica todas as migrações pendentes até ``head`` no banco especificado."""
    database_path.parent.mkdir(parents=True, exist_ok=True)
    migrations_dir = Path(__file__).resolve().parent
    alembic_cfg = Config()
    alembic_cfg.set_main_option("script_location", str(migrations_dir))
    alembic_cfg.set_main_option("sqlalchemy.url", build_sqlite_url(database_path))
    command.upgrade(alembic_cfg, "head")
