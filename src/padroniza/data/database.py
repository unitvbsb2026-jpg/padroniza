"""Engine SQLite (modo WAL + foreign keys), sessões e backup/restauração nativos."""

from __future__ import annotations

import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from padroniza.core.contracts.projects import BackupInfo
from padroniza.core.exceptions import PersistenceError


def _configure_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
    """Ativa WAL, integridade referencial e timeout de bloqueio no SQLite."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA busy_timeout=5000;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
    finally:
        cursor.close()


def build_sqlite_url(database_path: Path) -> str:
    """Constrói URL SQLAlchemy segura para um arquivo SQLite local."""
    return f"sqlite:///{database_path.resolve().as_posix()}"


def create_sqlite_engine(database_path: Path) -> Engine:
    """Cria engine SQLAlchemy 2 configurado para uso local confiável."""
    database_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        build_sqlite_url(database_path),
        future=True,
        connect_args={"check_same_thread": False},
    )
    event.listen(engine, "connect", _configure_sqlite_pragma)
    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Cria fábrica de sessões ORM com expire_on_commit desativado."""
    return sessionmaker(bind=engine, class_=Session, expire_on_commit=False, future=True)


def backup_sqlite_database(
    database_path: Path, backups_dir: Path, *, label: str = "manual"
) -> BackupInfo:
    """Cria cópia consistente do banco usando a API nativa ``sqlite3.backup``."""
    if not database_path.is_file():
        raise PersistenceError(f"Banco de dados não encontrado para backup: {database_path}")

    backups_dir.mkdir(parents=True, exist_ok=True)
    safe_label = "".join(ch for ch in label if ch.isalnum() or ch in ("-", "_")) or "manual"
    timestamp = datetime.now(tz=UTC).strftime("%Y%m%d_%H%M%S_%f")
    backup_path = backups_dir / f"padroniza_{safe_label}_{timestamp}.db"

    source = sqlite3.connect(str(database_path))
    target = sqlite3.connect(str(backup_path))
    try:
        source.backup(target)
    except sqlite3.Error as exc:
        raise PersistenceError(f"Falha ao criar backup SQLite: {exc}") from exc
    finally:
        target.close()
        source.close()

    size = backup_path.stat().st_size
    return BackupInfo(
        path=str(backup_path),
        size_bytes=size,
        created_at=datetime.now(tz=UTC),
    )


def restore_sqlite_database(
    backup_path: Path,
    database_path: Path,
    backups_dir: Path,
) -> BackupInfo:
    """Restaura backup validando integridade e gerando cópia de segurança prévia."""
    if not backup_path.is_file():
        raise PersistenceError(f"Arquivo de backup não encontrado: {backup_path}")

    # Valida se o arquivo de backup é um SQLite íntegro antes de substituir.
    check_conn = sqlite3.connect(str(backup_path))
    try:
        row = check_conn.execute("PRAGMA integrity_check;").fetchone()
        if not row or row[0] != "ok":
            raise PersistenceError("O arquivo de backup falhou na verificação de integridade.")
    except sqlite3.Error as exc:
        raise PersistenceError(f"Backup inválido ou corrompido: {exc}") from exc
    finally:
        check_conn.close()

    safety_backup: BackupInfo | None = None
    if database_path.is_file():
        safety_backup = backup_sqlite_database(database_path, backups_dir, label="pre_restore")

    temp_target = database_path.with_suffix(".db.restoring")
    shutil.copy2(backup_path, temp_target)

    # Remove arquivos WAL/SHM antigos antes da troca atômica do banco principal.
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{database_path}{suffix}")
        if sidecar.exists():
            sidecar.unlink()

    temp_target.replace(database_path)
    return safety_backup or BackupInfo(
        path=str(backup_path),
        size_bytes=database_path.stat().st_size,
        created_at=datetime.now(tz=UTC),
    )
