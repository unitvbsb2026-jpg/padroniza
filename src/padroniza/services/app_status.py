"""DTOs e serviço de leitura de estado real da aplicação (Dashboard/Config)."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict

from padroniza import __version__
from padroniza.bootstrap import ApplicationContext
from padroniza.config import ThemeMode
from padroniza.data import UnitOfWork


class DashboardSnapshot(BaseModel):
    """Resumo factual exibido no Dashboard com contadores reais do SQLite."""

    model_config = ConfigDict(frozen=True)

    app_version: str
    active_project_name: str | None = None
    total_projects: int = 0
    total_documents: int = 0
    total_imports: int = 0
    total_templates: int = 0
    database_connected: bool = False
    has_reference_files: bool = False
    reference_files_count: int = 0
    storage_dir: str
    libreoffice_available: bool
    libreoffice_path: str | None = None
    tesseract_available: bool
    tesseract_path: str | None = None
    theme: ThemeMode


class AppStatusService:
    """Fornece diagnóstico real do ambiente e contadores persistidos no banco."""

    def __init__(self, context: ApplicationContext) -> None:
        self._ctx = context

    def get_dashboard_snapshot(
        self,
        *,
        theme: ThemeMode | None = None,
        active_project_name: str | None = None,
    ) -> DashboardSnapshot:
        """Coleta informações reais do ambiente e contadores do SQLite."""
        ref_dir = self._ctx.paths.root_dir / "reference" / "cruzeta"
        ref_files = (
            [p for p in ref_dir.iterdir() if p.is_file() and not p.name.startswith(".")]
            if ref_dir.is_dir()
            else []
        )
        total_projects = 0
        total_documents = 0
        total_imports = 0
        total_templates = 0
        db_connected = False

        if self._ctx.paths.database_path.is_file():
            with UnitOfWork(self._ctx.session_factory) as uow:
                total_projects = uow.projects.count_all()
                total_documents = uow.projects.count_documents()
                total_imports = uow.projects.count_imports()
            db_connected = True
        from padroniza.templates import TemplateRegistry

        total_templates = len(TemplateRegistry(self._ctx.paths.templates_dir).list_templates())

        return DashboardSnapshot(
            app_version=__version__,
            active_project_name=active_project_name,
            total_projects=total_projects,
            total_documents=total_documents,
            total_imports=total_imports,
            total_templates=total_templates,
            database_connected=db_connected,
            has_reference_files=len(ref_files) > 0,
            reference_files_count=len(ref_files),
            storage_dir=str(self._ctx.paths.storage_dir),
            libreoffice_available=self._ctx.settings.has_libreoffice,
            libreoffice_path=(
                str(self._ctx.settings.libreoffice_path)
                if self._ctx.settings.libreoffice_path is not None
                else None
            ),
            tesseract_available=self._ctx.settings.has_tesseract,
            tesseract_path=(
                str(self._ctx.settings.tesseract_path)
                if self._ctx.settings.tesseract_path is not None
                else None
            ),
            theme=theme or self._ctx.settings.theme,
        )

    def get_log_file_path(self) -> Path:
        """Retorna o caminho do arquivo de log principal."""
        return self._ctx.paths.logs_dir / "padroniza.log"
