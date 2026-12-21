"""Composição inicial (bootstrap) de dependências, caminhos, logs e SQLite."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from padroniza.config import AppPaths, AppSettings, configure_logging
from padroniza.core.events import EventBus
from padroniza.data import create_session_factory, create_sqlite_engine, run_migrations


@dataclass(frozen=True, slots=True)
class ApplicationContext:
    """Contexto compartilhado montado na inicialização da aplicação."""

    settings: AppSettings
    paths: AppPaths
    event_bus: EventBus
    logger: logging.Logger
    engine: Engine
    session_factory: sessionmaker[Session]


def bootstrap(settings: AppSettings | None = None) -> ApplicationContext:
    """Inicializa configurações, diretórios, logging, migrações e engine SQLite."""
    resolved_settings = settings or AppSettings()
    paths = resolved_settings.build_paths()
    paths.ensure_directories()

    logger = configure_logging(
        paths.logs_dir,
        level=resolved_settings.log_level,
        max_bytes=resolved_settings.log_max_bytes,
        backup_count=resolved_settings.log_backup_count,
        enable_console=resolved_settings.environment != "test",
    )

    run_migrations(paths.database_path)
    engine = create_sqlite_engine(paths.database_path)
    session_factory = create_session_factory(engine)

    event_bus = EventBus()
    logger.info(
        "Bootstrap concluído | app=%s | env=%s | db=%s | libreoffice=%s | tesseract=%s",
        resolved_settings.app_name,
        resolved_settings.environment,
        paths.database_path.name,
        resolved_settings.has_libreoffice,
        resolved_settings.has_tesseract,
    )

    return ApplicationContext(
        settings=resolved_settings,
        paths=paths,
        event_bus=event_bus,
        logger=logger,
        engine=engine,
        session_factory=session_factory,
    )
