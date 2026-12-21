"""Testes de integração do banco SQLite, migrações Alembic e ProjectService."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import inspect

from padroniza.bootstrap import bootstrap
from padroniza.config import AppSettings
from padroniza.core.contracts import (
    ProjectCreateInput,
    ProjectStatus,
    ProjectUpdateInput,
)
from padroniza.data import UnitOfWork
from padroniza.data.models import ImportSessionModel, SourceFileModel
from padroniza.services import AppStatusService, ProjectService

EXPECTED_TABLES = {
    "projects",
    "source_files",
    "import_sessions",
    "data_tables",
    "data_columns",
    "data_rows",
    "data_cells",
    "templates",
    "header_configs",
    "footer_configs",
    "table_styles",
    "documents",
    "integrity_reports",
    "export_jobs",
    "audit_events",
    "application_settings",
}


def _close_ctx(ctx: object) -> None:
    ctx.engine.dispose()  # type: ignore[attr-defined]
    logger = ctx.logger  # type: ignore[attr-defined]
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


@pytest.mark.integration
def test_migracao_cria_16_tabelas_e_ativa_wal(tmp_path: Path) -> None:
    settings = AppSettings(
        environment="test",
        root_dir=tmp_path,
        storage_dir=tmp_path / "storage",
    )
    ctx = bootstrap(settings)
    try:
        table_names = set(inspect(ctx.engine).get_table_names())
        assert EXPECTED_TABLES.issubset(table_names)
        assert "alembic_version" in table_names

        with ctx.engine.connect() as conn:
            mode = conn.exec_driver_sql("PRAGMA journal_mode;").scalar()
            fk = conn.exec_driver_sql("PRAGMA foreign_keys;").scalar()
        assert str(mode).lower() == "wal"
        assert fk == 1
    finally:
        _close_ctx(ctx)


@pytest.mark.integration
def test_ciclo_de_vida_completo_do_projeto_e_auditoria(tmp_path: Path) -> None:
    settings = AppSettings(
        environment="test",
        root_dir=tmp_path,
        storage_dir=tmp_path / "storage",
    )
    ctx = bootstrap(settings)
    try:
        svc = ProjectService(ctx)
        created = svc.create_project(
            ProjectCreateInput(
                name="Concurso Teste 2026",
                institution="Prefeitura Exemplo",
                notice_number="001/2026",
                responsible="Ana Silva",
            )
        )
        assert created.status == ProjectStatus.ACTIVE
        assert svc.get_last_project_id() == created.id

        updated = svc.update_project(
            created.id,
            ProjectUpdateInput(name="Concurso Teste 2026 — Retificado"),
        )
        assert updated.name == "Concurso Teste 2026 — Retificado"

        clone = svc.duplicate_project(created.id)
        assert clone.id != created.id
        assert clone.name == "Concurso Teste 2026 — Retificado (Cópia)"

        archived = svc.set_status(clone.id, ProjectStatus.ARCHIVED)
        assert archived.status == ProjectStatus.ARCHIVED
        assert len(svc.list_projects(include_archived=False)) == 1
        assert len(svc.list_projects(include_archived=True)) == 2

        reopened = svc.set_status(clone.id, ProjectStatus.ACTIVE)
        assert reopened.status == ProjectStatus.ACTIVE

        found = svc.list_projects(search="Retificado")
        assert len(found) == 2

        snapshot = AppStatusService(ctx).get_dashboard_snapshot()
        assert snapshot.total_projects == 2
        assert snapshot.database_connected is True

        events = svc.list_audit_events()
        actions = {e.action for e in events}
        assert {
            "PROJECT_CREATED",
            "PROJECT_UPDATED",
            "PROJECT_DUPLICATED",
            "PROJECT_ARCHIVED",
            "PROJECT_REOPENED",
        }.issubset(actions)
    finally:
        _close_ctx(ctx)


@pytest.mark.integration
def test_excluir_projeto_preserva_source_files(tmp_path: Path) -> None:
    settings = AppSettings(
        environment="test",
        root_dir=tmp_path,
        storage_dir=tmp_path / "storage",
    )
    ctx = bootstrap(settings)
    try:
        svc = ProjectService(ctx)
        proj = svc.create_project(ProjectCreateInput(name="Projeto com Arquivo"))

        with UnitOfWork(ctx.session_factory) as uow:
            sf = SourceFileModel(
                original_name="resultado.xlsx",
                relative_path="imports/resultado_abc.xlsx",
                size_bytes=1234,
                detected_mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                detected_format="XLSX",
                sha256="a" * 64,
                ref_count=1,
            )
            uow._session.add(sf)  # type: ignore[union-attr]
            uow._session.flush()  # type: ignore[union-attr]
            imp = ImportSessionModel(
                project_id=proj.id,
                source_file_id=sf.id,
                detected_format="XLSX",
                status="COMPLETED",
            )
            uow._session.add(imp)  # type: ignore[union-attr]
            uow.commit()
            sf_id = sf.id

        protected = svc.delete_project(proj.id)
        assert protected == 1
        assert svc.get_project(proj.id) is None

        with UnitOfWork(ctx.session_factory) as uow:
            persisted_sf = uow._session.get(SourceFileModel, sf_id)  # type: ignore[union-attr]
            assert persisted_sf is not None
            assert persisted_sf.ref_count == 0
    finally:
        _close_ctx(ctx)


@pytest.mark.integration
def test_backup_e_restauracao_sqlite(tmp_path: Path) -> None:
    settings = AppSettings(
        environment="test",
        root_dir=tmp_path,
        storage_dir=tmp_path / "storage",
    )
    ctx = bootstrap(settings)
    try:
        svc = ProjectService(ctx)
        svc.create_project(ProjectCreateInput(name="Projeto Original"))
        backup = svc.create_backup(label="teste")
        assert Path(backup.path).is_file()

        svc.create_project(ProjectCreateInput(name="Projeto Posterior"))
        assert len(svc.list_projects()) == 2

        safety = svc.restore_backup(Path(backup.path))
        assert Path(safety.path).is_file()

        restored_names = [p.name for p in svc.list_projects()]
        assert restored_names == ["Projeto Original"]

        # Confirma integridade do SQLite restaurado.
        conn = sqlite3.connect(str(ctx.paths.database_path))
        try:
            assert conn.execute("PRAGMA integrity_check;").fetchone()[0] == "ok"
        finally:
            conn.close()
    finally:
        _close_ctx(ctx)


@pytest.mark.integration
def test_persistencia_de_tema(tmp_path: Path) -> None:
    settings = AppSettings(
        environment="test",
        root_dir=tmp_path,
        storage_dir=tmp_path / "storage",
    )
    ctx = bootstrap(settings)
    try:
        svc = ProjectService(ctx)
        assert svc.get_saved_theme() == "light"
        svc.save_theme("dark")
        assert svc.get_saved_theme() == "dark"
    finally:
        _close_ctx(ctx)
