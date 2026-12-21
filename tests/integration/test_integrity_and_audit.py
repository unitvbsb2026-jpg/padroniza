"""Testes de integração de integridade e auditoria (Fase 05).

Cobre: comparação célula-a-célula entre Camada A e B, detecção de adulteração,
edição autorizada com trilha de AuditEvent e geração de IntegrityReport.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from padroniza.bootstrap import bootstrap
from padroniza.config import AppSettings
from padroniza.core.contracts import (
    DataLayer,
    ImportOptions,
    IntegrityStatus,
    ProjectCreateInput,
)
from padroniza.core.exceptions import DataIntegrityError
from padroniza.services import ImportService, IntegrityService, ProjectService


def _close_ctx(ctx: object) -> None:
    ctx.engine.dispose()  # type: ignore[attr-defined]
    logger = ctx.logger  # type: ignore[attr-defined]
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def _make_ctx(tmp_path: Path) -> object:
    settings = AppSettings(
        environment="test",
        root_dir=tmp_path,
        storage_dir=tmp_path / "storage",
    )
    return bootstrap(settings)


def _import_csv(ctx: object, proj_id: str, tmp_path: Path, name: str = "dados.csv"):
    csv_path = tmp_path / name
    csv_path.write_text(
        "INSC;NOME;NOTA\n00012345;João Silva;8,50\n00099881;Maria Souza;7,00\n",
        encoding="utf-8",
    )
    svc = ImportService(ctx)
    session, tables = svc.import_file(proj_id, csv_path, ImportOptions())
    # list_tables retorna apenas WORKING; buscar ORIGINAL separadamente.
    orig_tables = svc.list_tables(proj_id, layer=DataLayer.ORIGINAL)
    return session, tables, orig_tables


@pytest.mark.integration
def test_integridade_aprovada_sem_alteracoes(tmp_path: Path) -> None:
    """Sem adulteração: relatório deve ser APROVADO."""
    ctx = _make_ctx(tmp_path)
    try:
        proj = ProjectService(ctx).create_project(ProjectCreateInput(name="Projeto Integridade"))
        ImportService(ctx)
        _, tables, _orig_tables = _import_csv(ctx, proj.id, tmp_path)

        work_table = next(t for t in tables if t.layer == DataLayer.WORKING)
        int_svc = IntegrityService(ctx)
        report = int_svc.generate_report(proj.id, work_table.id)

        assert report.status == IntegrityStatus.APPROVED
        assert report.divergence_count == 0
        assert report.source_sha256 != ""
        assert report.original_row_count == 2
    finally:
        _close_ctx(ctx)


@pytest.mark.integration
def test_integridade_reprovada_apos_adulteracao(tmp_path: Path) -> None:
    """Adulterar célula na Camada B: relatório deve ser REPROVADO."""
    ctx = _make_ctx(tmp_path)
    try:
        proj = ProjectService(ctx).create_project(ProjectCreateInput(name="Projeto Adulteracao"))
        imp_svc = ImportService(ctx)
        _, tables, _orig_tables = _import_csv(ctx, proj.id, tmp_path)

        work_table = next(t for t in tables if t.layer == DataLayer.WORKING)

        # Pega a primeira célula de dados (linha 0, coluna 0 = "00012345")
        page = imp_svc.get_table_page(work_table.id, offset=0, limit=10)
        first_row = page.rows[0]
        assert first_row.cells[0].raw_text == "00012345"

        # Adulteração proposital na Camada B (sem autorização).
        int_svc = IntegrityService(ctx)
        int_svc.edit_cell(
            table_id=work_table.id,
            row_id=first_row.row_id,
            col_index=0,
            new_raw_text="99999999",
            reason="Adulteracao indevida da inscricao",
            authorized=False,
        )

        report = int_svc.generate_report(proj.id, work_table.id)
        assert report.status == IntegrityStatus.REJECTED
        assert report.divergence_count >= 1
        assert any(not d.is_authorized for d in report.divergences)
    finally:
        _close_ctx(ctx)


@pytest.mark.integration
def test_integridade_aprovada_com_ressalvas_apos_edicao_autorizada(
    tmp_path: Path,
) -> None:
    """Edicao autorizada via AuditEvent: relatorio deve ser APROVADO_COM_RESSALVAS."""
    ctx = _make_ctx(tmp_path)
    try:
        proj = ProjectService(ctx).create_project(
            ProjectCreateInput(name="Projeto Edicao Autorizada")
        )
        imp_svc = ImportService(ctx)
        _, tables, _orig_tables = _import_csv(ctx, proj.id, tmp_path)

        work_table = next(t for t in tables if t.layer == DataLayer.WORKING)
        page = imp_svc.get_table_page(work_table.id, offset=0, limit=10)
        first_row = page.rows[0]
        assert first_row.cells[0].raw_text == "00012345"

        int_svc = IntegrityService(ctx)

        # Edicao autorizada (registra AuditEvent de TABLE_CELL_EDITED).
        int_svc.edit_cell(
            table_id=work_table.id,
            row_id=first_row.row_id,
            col_index=0,
            new_raw_text="00012345-RET",
            reason="Correcao autorizada pelo responsavel",
            authorized=True,
        )

        # Recupera o ID do evento de auditoria para passar como autorizado.
        events = ProjectService(ctx).list_audit_events(project_id=proj.id)
        edit_events = [e for e in events if e.action == "TABLE_CELL_EDITED"]
        assert len(edit_events) == 1

        report = int_svc.generate_report(
            proj.id,
            work_table.id,
            authorized_event_ids=[edit_events[0].id],
        )
        assert report.status == IntegrityStatus.APPROVED_WITH_WARNINGS
        assert report.divergence_count == 1
        assert report.authorized_changes and len(report.authorized_changes) == 1
        assert report.authorized_changes[0].is_authorized is True
    finally:
        _close_ctx(ctx)


@pytest.mark.integration
def test_edicao_celula_apenas_camada_b(tmp_path: Path) -> None:
    """Nao e possivel editar celula na Camada A (Original imutavel)."""
    ctx = _make_ctx(tmp_path)
    try:
        proj = ProjectService(ctx).create_project(ProjectCreateInput(name="Projeto Camada A"))
        imp_svc = ImportService(ctx)
        _, _work_tables, orig_tables = _import_csv(ctx, proj.id, tmp_path)

        orig_table = next(t for t in orig_tables if t.layer == DataLayer.ORIGINAL)
        page = imp_svc.get_table_page(orig_table.id, offset=0, limit=10)
        first_row = page.rows[0]

        int_svc = IntegrityService(ctx)
        with pytest.raises(DataIntegrityError):
            int_svc.edit_cell(
                table_id=orig_table.id,
                row_id=first_row.row_id,
                col_index=0,
                new_raw_text="TENTATIVA",
                reason="Tentativa de editar Original",
                authorized=False,
            )
    finally:
        _close_ctx(ctx)


@pytest.mark.integration
def test_integridade_relatorio_persistido_e_recuperavel(tmp_path: Path) -> None:
    """O relatorio gerado e persistido pode ser recuperado pelo ID."""
    ctx = _make_ctx(tmp_path)
    try:
        proj = ProjectService(ctx).create_project(ProjectCreateInput(name="Projeto Persistencia"))
        ImportService(ctx)
        _, tables, _orig_tables = _import_csv(ctx, proj.id, tmp_path)

        work_table = next(t for t in tables if t.layer == DataLayer.WORKING)
        int_svc = IntegrityService(ctx)
        report = int_svc.generate_report(proj.id, work_table.id)

        recovered = int_svc.get_report(report.id)
        assert recovered is not None
        assert recovered.id == report.id
        assert recovered.status == report.status == IntegrityStatus.APPROVED
        assert recovered.source_sha256 == report.source_sha256
        assert recovered.divergence_count == 0

        assert int_svc.get_report("nao-existe") is None
    finally:
        _close_ctx(ctx)
