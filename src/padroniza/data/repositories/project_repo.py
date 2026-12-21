"""Repositório SQLAlchemy de projetos."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from padroniza.core.contracts.projects import ProjectDTO, ProjectStatus
from padroniza.data.models import (
    DocumentModel,
    ExportJobModel,
    ImportSessionModel,
    ProjectModel,
    SourceFileModel,
)


class ProjectRepository:
    """Persistência de projetos com contadores agregados e proteção de originais."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, model: ProjectModel) -> ProjectModel:
        self._session.add(model)
        self._session.flush()
        return model

    def get_model(self, project_id: str) -> ProjectModel | None:
        return self._session.get(ProjectModel, project_id)

    def get_dto(self, project_id: str) -> ProjectDTO | None:
        model = self.get_model(project_id)
        if model is None:
            return None
        return self._to_dto(model)

    def list_dtos(
        self,
        *,
        search: str = "",
        include_archived: bool = True,
    ) -> list[ProjectDTO]:
        stmt = select(ProjectModel).order_by(ProjectModel.updated_at.desc())
        if not include_archived:
            stmt = stmt.where(ProjectModel.status == ProjectStatus.ACTIVE.value)
        cleaned = search.strip()
        if cleaned:
            pattern = f"%{cleaned}%"
            stmt = stmt.where(
                or_(
                    ProjectModel.name.ilike(pattern),
                    ProjectModel.institution.ilike(pattern),
                    ProjectModel.selection_process.ilike(pattern),
                    ProjectModel.notice_number.ilike(pattern),
                    ProjectModel.responsible.ilike(pattern),
                )
            )
        models = self._session.scalars(stmt).all()
        return [self._to_dto(m) for m in models]

    def count_all(self) -> int:
        return int(self._session.scalar(select(func.count(ProjectModel.id))) or 0)

    def count_documents(self) -> int:
        return int(self._session.scalar(select(func.count(DocumentModel.id))) or 0)

    def count_imports(self) -> int:
        return int(self._session.scalar(select(func.count(ImportSessionModel.id))) or 0)

    def delete_model(self, model: ProjectModel) -> int:
        """Exclui o projeto preservando todos os arquivos físicos em ``source_files``.

        Antes do delete em cascata das sessões de importação, decrementa ``ref_count``
        apenas dos arquivos vinculados, sem apagar nenhum registro de ``source_files``
        nem nenhum arquivo em ``storage/imports/``.
        """
        sessions = self._session.scalars(
            select(ImportSessionModel).where(ImportSessionModel.project_id == model.id)
        ).all()
        protected_files = 0
        for imp in sessions:
            sf = self._session.get(SourceFileModel, imp.source_file_id)
            if sf is not None:
                sf.ref_count = max(sf.ref_count - 1, 0)
                protected_files += 1
        self._session.delete(model)
        self._session.flush()
        return protected_files

    def _to_dto(self, model: ProjectModel) -> ProjectDTO:
        imports_count = int(
            self._session.scalar(
                select(func.count(ImportSessionModel.id)).where(
                    ImportSessionModel.project_id == model.id
                )
            )
            or 0
        )
        documents_count = int(
            self._session.scalar(
                select(func.count(DocumentModel.id)).where(DocumentModel.project_id == model.id)
            )
            or 0
        )
        exports_count = int(
            self._session.scalar(
                select(func.count(ExportJobModel.id)).where(ExportJobModel.project_id == model.id)
            )
            or 0
        )
        return ProjectDTO(
            id=model.id,
            name=model.name,
            description=model.description,
            institution=model.institution,
            selection_process=model.selection_process,
            notice_number=model.notice_number,
            reference_date=model.reference_date,
            responsible=model.responsible,
            status=ProjectStatus(model.status),
            default_template_id=model.default_template_id,
            created_at=model.created_at,
            updated_at=model.updated_at,
            imports_count=imports_count,
            documents_count=documents_count,
            exports_count=exports_count,
        )
