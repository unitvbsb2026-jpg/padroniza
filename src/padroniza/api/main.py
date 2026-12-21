"""API FastAPI que reaproveita os serviços do PADRONIZA sem tocar na interface.

Prova de conceito da futura versão web: os endpoints chamam exatamente os
mesmos serviços usados pelo aplicativo desktop. O contexto (banco, pastas,
logs) é criado na inicialização do servidor, nunca no import do módulo.

Execução local:

    uvicorn --factory padroniza.api.main:create_app --host 127.0.0.1 --port 8000

Não há autenticação: não exponha esta API fora da máquina local.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

from padroniza import __version__
from padroniza.bootstrap import ApplicationContext, bootstrap
from padroniza.config import AppSettings
from padroniza.core.contracts import ExportJobDTO, IntegrityReportDTO
from padroniza.core.exceptions import PadronizaError, PersistenceError
from padroniza.exporters import ExportFormat
from padroniza.services import (
    DocumentService,
    ExportService,
    ProjectService,
    TemplateService,
)


class HealthResponse(BaseModel):
    status: str
    version: str


class ProjectResponse(BaseModel):
    id: str
    name: str
    institution: str
    status: str


class DocumentResponse(BaseModel):
    id: str
    title: str
    template_id: str | None
    blocks: int
    updated_at: datetime


class TemplateResponse(BaseModel):
    template_id: str
    name: str
    version: int
    builtin: bool


class ExportRequest(BaseModel):
    format: ExportFormat
    filename: str | None = None


class ExportResponse(BaseModel):
    file_name: str
    format: str
    sha256: str
    page_count: int | None
    integrity_status: str | None
    integrity_report_id: str | None
    approved: bool
    issues: list[str]


def _ctx(request: Request) -> ApplicationContext:
    ctx: ApplicationContext = request.app.state.ctx
    return ctx


def create_app(settings: AppSettings | None = None) -> FastAPI:
    """Cria a aplicação FastAPI; o contexto é montado no ciclo de vida do servidor."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        ctx = bootstrap(settings or AppSettings())
        app.state.ctx = ctx
        try:
            yield
        finally:
            ctx.engine.dispose()

    app = FastAPI(
        title="PADRONIZA API",
        description="Serviços do PADRONIZA expostos via HTTP (uso local).",
        version=__version__,
        lifespan=lifespan,
    )

    @app.get("/api/v1/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok", version=__version__)

    @app.get("/api/v1/projects", response_model=list[ProjectResponse])
    def list_projects(request: Request) -> list[ProjectResponse]:
        projects = ProjectService(_ctx(request)).list_projects()
        return [
            ProjectResponse(id=p.id, name=p.name, institution=p.institution, status=p.status.value)
            for p in projects
        ]

    @app.get("/api/v1/projects/{project_id}", response_model=ProjectResponse)
    def get_project(project_id: str, request: Request) -> ProjectResponse:
        p = ProjectService(_ctx(request)).get_project(project_id)
        if not p:
            raise HTTPException(status_code=404, detail="Projeto não encontrado")
        return ProjectResponse(
            id=p.id, name=p.name, institution=p.institution, status=p.status.value
        )

    @app.get("/api/v1/projects/{project_id}/documents", response_model=list[DocumentResponse])
    def list_documents(project_id: str, request: Request) -> list[DocumentResponse]:
        docs = DocumentService(_ctx(request)).list_documents(project_id)
        return [
            DocumentResponse(
                id=d.id,
                title=d.title,
                template_id=d.template_id,
                blocks=len(d.blocks),
                updated_at=d.updated_at,
            )
            for d in docs
        ]

    @app.get("/api/v1/projects/{project_id}/exports", response_model=list[ExportJobDTO])
    def list_exports(project_id: str, request: Request) -> list[ExportJobDTO]:
        return ExportService(_ctx(request)).list_exports(project_id)

    @app.get("/api/v1/templates", response_model=list[TemplateResponse])
    def list_templates(request: Request) -> list[TemplateResponse]:
        return [
            TemplateResponse(
                template_id=t.template_id, name=t.name, version=t.version, builtin=t.is_builtin
            )
            for t in TemplateService(_ctx(request)).list_templates()
        ]

    @app.post("/api/v1/documents/{document_id}/exports", response_model=ExportResponse)
    def export_document(document_id: str, body: ExportRequest, request: Request) -> ExportResponse:
        try:
            result = ExportService(_ctx(request)).export_document(
                document_id, body.format, filename=body.filename, actor="api_local"
            )
        except PersistenceError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PadronizaError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return ExportResponse(
            file_name=result.path.name,
            format=result.export_format.value,
            sha256=result.sha256,
            page_count=result.page_count,
            integrity_status=result.integrity_status,
            integrity_report_id=result.integrity_report_id,
            approved=result.approved,
            issues=list(result.audit_issues),
        )

    @app.get("/api/v1/integrity-reports/{report_id}", response_model=IntegrityReportDTO)
    def get_report(report_id: str, request: Request) -> IntegrityReportDTO:
        report = ExportService(_ctx(request)).get_report(report_id)
        if report is None:
            raise HTTPException(status_code=404, detail="Relatório não encontrado")
        return report

    return app


__all__ = ["create_app"]
