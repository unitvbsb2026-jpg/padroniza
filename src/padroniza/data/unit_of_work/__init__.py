"""Unit of Work transacional para operações consistentes no SQLite."""

from __future__ import annotations

from types import TracebackType
from typing import Self

from sqlalchemy.orm import Session, sessionmaker

from padroniza.data.repositories import (
    AuditEventRepository,
    DatasetRepository,
    DocumentRepository,
    ProjectRepository,
    SettingsRepository,
)


class UnitOfWork:
    """Controla o ciclo de vida transacional e expõe os repositórios."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None
        self.projects: ProjectRepository
        self.audit: AuditEventRepository
        self.settings: SettingsRepository
        self.datasets: DatasetRepository
        self.documents: DocumentRepository

    def __enter__(self) -> Self:
        session = self._session_factory()
        self._session = session
        self.projects = ProjectRepository(session)
        self.audit = AuditEventRepository(session)
        self.settings = SettingsRepository(session)
        self.datasets = DatasetRepository(session)
        self.documents = DocumentRepository(session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._session is None:
            return
        try:
            if exc_type is not None:
                self._session.rollback()
        finally:
            self._session.close()
            self._session = None

    def commit(self) -> None:
        """Confirma atomicamente as alterações da transação corrente."""
        if self._session is not None:
            self._session.commit()

    def rollback(self) -> None:
        """Reverte as alterações pendentes da transação corrente."""
        if self._session is not None:
            self._session.rollback()
