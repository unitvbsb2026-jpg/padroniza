"""Serviços de aplicação de Projetos, Histórico e Preferências persistidas."""

from __future__ import annotations

from pathlib import Path

from padroniza.bootstrap import ApplicationContext
from padroniza.config import ThemeMode
from padroniza.core.contracts import (
    AuditEventDTO,
    BackupInfo,
    ProjectCreateInput,
    ProjectDTO,
    ProjectStatus,
    ProjectUpdateInput,
)
from padroniza.core.exceptions import PersistenceError
from padroniza.data import UnitOfWork, backup_sqlite_database, restore_sqlite_database
from padroniza.data.models import ProjectModel

THEME_SETTING_KEY = "ui.theme"
LAST_PROJECT_SETTING_KEY = "workspace.last_project_id"


class ProjectService:
    """Regras de aplicação para ciclo de vida de projetos (UI e futura API)."""

    def __init__(self, context: ApplicationContext) -> None:
        self._ctx = context

    def _uow(self) -> UnitOfWork:
        return UnitOfWork(self._ctx.session_factory)

    def create_project(self, data: ProjectCreateInput) -> ProjectDTO:
        """Cria um novo projeto e registra o evento correspondente na trilha."""
        with self._uow() as uow:
            model = ProjectModel(
                name=data.name.strip(),
                description=data.description.strip(),
                institution=data.institution.strip(),
                selection_process=data.selection_process.strip(),
                notice_number=data.notice_number.strip(),
                reference_date=data.reference_date.strip(),
                responsible=data.responsible.strip(),
                status=ProjectStatus.ACTIVE.value,
            )
            uow.projects.add(model)
            uow.audit.record(
                action="PROJECT_CREATED",
                entity_type="project",
                entity_id=model.id,
                project_id=model.id,
                reason=f"Projeto '{model.name}' criado.",
                new_value={"name": model.name, "institution": model.institution},
            )
            uow.settings.set(
                LAST_PROJECT_SETTING_KEY,
                model.id,
                description="Último projeto aberto pelo usuário.",
            )
            dto = uow.projects.get_dto(model.id)
            uow.commit()
        assert dto is not None
        self._ctx.logger.info("Projeto criado | id=%s | nome=%s", dto.id, dto.name)
        return dto

    def get_project(self, project_id: str) -> ProjectDTO | None:
        with self._uow() as uow:
            return uow.projects.get_dto(project_id)

    def list_projects(
        self,
        *,
        search: str = "",
        include_archived: bool = True,
    ) -> list[ProjectDTO]:
        with self._uow() as uow:
            return uow.projects.list_dtos(search=search, include_archived=include_archived)

    def update_project(self, project_id: str, data: ProjectUpdateInput) -> ProjectDTO:
        """Atualiza metadados do projeto registrando valores anteriores e novos."""
        with self._uow() as uow:
            model = uow.projects.get_model(project_id)
            if model is None:
                raise PersistenceError(f"Projeto não encontrado: {project_id}")

            prev: dict[str, str] = {}
            new: dict[str, str] = {}
            for field in (
                "name",
                "description",
                "institution",
                "selection_process",
                "notice_number",
                "reference_date",
                "responsible",
            ):
                incoming = getattr(data, field)
                if incoming is not None:
                    cleaned = incoming.strip()
                    current = str(getattr(model, field))
                    if cleaned != current:
                        prev[field] = current
                        new[field] = cleaned
                        setattr(model, field, cleaned)

            if new:
                uow.audit.record(
                    action="PROJECT_UPDATED",
                    entity_type="project",
                    entity_id=model.id,
                    project_id=model.id,
                    reason=f"Projeto '{model.name}' atualizado.",
                    previous_value=prev,
                    new_value=new,
                )
            dto = uow.projects.get_dto(model.id)
            uow.commit()
        assert dto is not None
        return dto

    def duplicate_project(self, project_id: str, *, new_name: str | None = None) -> ProjectDTO:
        """Duplica metadados e configurações visuais de um projeto existente."""
        with self._uow() as uow:
            original = uow.projects.get_model(project_id)
            if original is None:
                raise PersistenceError(f"Projeto não encontrado: {project_id}")

            clone_name = (new_name or f"{original.name} (Cópia)").strip()
            clone = ProjectModel(
                name=clone_name,
                description=original.description,
                institution=original.institution,
                selection_process=original.selection_process,
                notice_number=original.notice_number,
                reference_date=original.reference_date,
                responsible=original.responsible,
                status=ProjectStatus.ACTIVE.value,
                default_template_id=original.default_template_id,
                visual_settings_json=dict(original.visual_settings_json),
            )
            uow.projects.add(clone)
            uow.audit.record(
                action="PROJECT_DUPLICATED",
                entity_type="project",
                entity_id=clone.id,
                project_id=clone.id,
                reason=f"Duplicado a partir de '{original.name}'.",
                new_value={"source_project_id": original.id, "name": clone.name},
            )
            dto = uow.projects.get_dto(clone.id)
            uow.commit()
        assert dto is not None
        return dto

    def set_status(self, project_id: str, status: ProjectStatus) -> ProjectDTO:
        """Arquiva ou reabre um projeto."""
        with self._uow() as uow:
            model = uow.projects.get_model(project_id)
            if model is None:
                raise PersistenceError(f"Projeto não encontrado: {project_id}")
            previous_status = model.status
            model.status = status.value
            action = "PROJECT_ARCHIVED" if status == ProjectStatus.ARCHIVED else "PROJECT_REOPENED"
            reason = (
                f"Projeto '{model.name}' arquivado."
                if status == ProjectStatus.ARCHIVED
                else f"Projeto '{model.name}' reaberto."
            )
            uow.audit.record(
                action=action,
                entity_type="project",
                entity_id=model.id,
                project_id=model.id,
                reason=reason,
                previous_value={"status": previous_status},
                new_value={"status": status.value},
            )
            dto = uow.projects.get_dto(model.id)
            uow.commit()
        assert dto is not None
        return dto

    def delete_project(self, project_id: str) -> int:
        """Exclui o projeto sem apagar arquivos originais em ``source_files``."""
        with self._uow() as uow:
            model = uow.projects.get_model(project_id)
            if model is None:
                raise PersistenceError(f"Projeto não encontrado: {project_id}")
            name = model.name
            protected_files = uow.projects.delete_model(model)
            uow.audit.record(
                action="PROJECT_DELETED",
                entity_type="project",
                entity_id=project_id,
                project_id=None,
                reason=(
                    f"Projeto '{name}' excluído. "
                    f"{protected_files} arquivo(s) original(is) preservado(s)."
                ),
                previous_value={"id": project_id, "name": name},
            )
            if uow.settings.get(LAST_PROJECT_SETTING_KEY) == project_id:
                uow.settings.set(LAST_PROJECT_SETTING_KEY, None)
            uow.commit()
        return protected_files

    def list_audit_events(
        self,
        *,
        project_id: str | None = None,
        limit: int = 200,
    ) -> list[AuditEventDTO]:
        with self._uow() as uow:
            return uow.audit.list_recent(project_id=project_id, limit=limit)

    def get_saved_theme(self) -> ThemeMode:
        with self._uow() as uow:
            value = uow.settings.get(THEME_SETTING_KEY, self._ctx.settings.theme)
            return "dark" if value == "dark" else "light"

    def save_theme(self, theme: ThemeMode) -> None:
        with self._uow() as uow:
            uow.settings.set(
                THEME_SETTING_KEY,
                theme,
                description="Tema visual preferido da interface desktop.",
            )
            uow.commit()

    def get_last_project_id(self) -> str | None:
        with self._uow() as uow:
            value = uow.settings.get(LAST_PROJECT_SETTING_KEY)
            return str(value) if isinstance(value, str) and value else None

    def set_last_project_id(self, project_id: str | None) -> None:
        with self._uow() as uow:
            uow.settings.set(LAST_PROJECT_SETTING_KEY, project_id)
            uow.commit()

    def create_backup(self, *, label: str = "manual") -> BackupInfo:
        """Executa backup consistente do SQLite e registra o evento."""
        info = backup_sqlite_database(
            self._ctx.paths.database_path,
            self._ctx.paths.backups_dir,
            label=label,
        )
        with self._uow() as uow:
            uow.audit.record(
                action="DATABASE_BACKUP_CREATED",
                entity_type="database",
                reason=f"Backup criado em '{Path(info.path).name}'.",
                new_value={"path": info.path, "size_bytes": info.size_bytes},
            )
            uow.commit()
        return info

    def auto_backup(self, *, max_age_hours: float = 24.0, keep: int = 14) -> BackupInfo | None:
        """Backup automático: no máximo um por dia, mantendo os ``keep`` mais recentes.

        Backups manuais nunca são apagados por esta rotina.
        """
        import time

        folder = self._ctx.paths.backups_dir
        if not self._ctx.paths.database_path.is_file():
            return None
        autos = sorted(folder.glob("padroniza_automatico_*.db")) if folder.is_dir() else []
        if autos and time.time() - autos[-1].stat().st_mtime < max_age_hours * 3600:
            return None
        info = self.create_backup(label="automatico")
        autos = sorted(folder.glob("padroniza_automatico_*.db"))
        for old in autos[:-keep]:
            old.unlink(missing_ok=True)
        return info

    def restore_backup(self, backup_path: Path) -> BackupInfo:
        """Restaura um backup SQLite íntegro com cópia de segurança prévia."""
        self._ctx.engine.dispose()
        safety = restore_sqlite_database(
            backup_path,
            self._ctx.paths.database_path,
            self._ctx.paths.backups_dir,
        )
        with self._uow() as uow:
            uow.audit.record(
                action="DATABASE_BACKUP_RESTORED",
                entity_type="database",
                reason=f"Banco restaurado a partir de '{backup_path.name}'.",
                new_value={"backup_path": str(backup_path), "safety_backup": safety.path},
            )
            uow.commit()
        return safety
