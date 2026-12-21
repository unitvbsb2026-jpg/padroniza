"""Serviço de aplicação de integridade e auditoria de dados (Fase 05).

Compara Camada A (Original, imutável) contra Camada B (Trabalho, editável)
célula-a-célula, detecta adulterações não autorizadas e gera o
``IntegrityReport`` com status APROVADO / APROVADO_COM_RESSALVAS / REPROVADO.
"""

from __future__ import annotations

from sqlalchemy import select

from padroniza.bootstrap import ApplicationContext
from padroniza.core.contracts import (
    AuditSeverity,
    CellDivergence,
    CellValue,
    DataLayer,
    IntegrityIssue,
    IntegrityReportDTO,
    IntegrityStatus,
)
from padroniza.core.exceptions import DataIntegrityError, PersistenceError
from padroniza.data import UnitOfWork
from padroniza.data.models import (
    AuditEventModel,
    DataCellModel,
    DataRowModel,
    DataTableModel,
    ImportSessionModel,
    IntegrityReportModel,
    SourceFileModel,
)


class IntegrityService:
    """Audita a integridade das camadas de dados e emite relatórios."""

    def __init__(self, context: ApplicationContext) -> None:
        self._ctx = context

    def _uow(self) -> UnitOfWork:
        return UnitOfWork(self._ctx.session_factory)

    # ------------------------------------------------------------------ edição

    def edit_cell(
        self,
        table_id: str,
        row_id: str,
        col_index: int,
        new_raw_text: str | None,
        *,
        reason: str,
        authorized: bool = True,
        actor: str | None = None,
    ) -> None:
        """Edita uma célula da Camada B registrando o evento de auditoria.

        Quando ``authorized`` é True, o ``AuditEvent`` fica disponível para
        justificar a divergência em relatórios de integridade posteriores.
        """
        actor = actor or self._ctx.settings.operator_name
        if not reason or len(reason.strip()) < 5:
            raise DataIntegrityError("Informe o motivo da correção (mínimo de 5 caracteres).")
        with self._uow() as uow:
            session = uow._session
            assert session is not None

            table = session.get(DataTableModel, table_id)
            if table is None:
                raise PersistenceError(f"Tabela não encontrada: {table_id}")
            if table.layer != DataLayer.WORKING.value:
                raise DataIntegrityError(
                    "Somente células da Camada B (Trabalho) podem ser editadas."
                )

            cell = session.scalar(
                select(DataCellModel).where(
                    DataCellModel.row_id == row_id,
                    DataCellModel.col_index == col_index,
                    DataCellModel.table_id == table_id,
                )
            )
            if cell is None:
                raise PersistenceError(f"Célula não encontrada: row={row_id} col={col_index}")

            previous = {
                "raw_text": cell.raw_text,
                "typed_value": cell.typed_value,
                "value_type": cell.value_type,
                "is_edited": cell.is_edited,
            }

            cell.raw_text = new_raw_text
            cell.typed_value = new_raw_text
            cell.is_edited = True

            row = session.get(DataRowModel, row_id)
            if row is not None:
                row.is_edited = True

            import_session = session.get(ImportSessionModel, table.import_session_id)
            project_id = import_session.project_id if import_session else None

            uow.audit.record(
                action="TABLE_CELL_EDITED",
                entity_type="data_cell",
                entity_id=cell.id,
                project_id=project_id,
                actor=actor,
                reason=reason,
                previous_value=previous,
                new_value={
                    "raw_text": new_raw_text,
                    "typed_value": new_raw_text,
                    "value_type": cell.value_type,
                    "is_edited": True,
                    "authorized": authorized,
                },
            )
            uow.commit()

    # ------------------------------------------------------------------ comparação

    def compare_layers(
        self,
        table_id: str,
        *,
        authorized_event_ids: list[str] | None = None,
    ) -> list[CellDivergence]:
        """Compara Camada A (ORIGINAL) vs Camada B (WORKING) célula-a-célula.

        Retorna divergências. Quando um ``AuditEvent`` de ``TABLE_CELL_EDITED``
        cobre a célula, a divergência é tratada como autorizada.
        """
        authorized_event_ids = authorized_event_ids or []

        with self._uow() as uow:
            session = uow._session
            assert session is not None

            table = session.get(DataTableModel, table_id)
            if table is None:
                raise PersistenceError(f"Tabela não encontrada: {table_id}")
            origin_id = table.origin_table_id
            if origin_id is None:
                return []

            authorized_cells = self._load_authorized_cells(uow, authorized_event_ids)

            origin_page = uow.datasets.get_table_page(
                origin_id, offset=0, limit=max(1, table.row_count or 1)
            )
            work_page = uow.datasets.get_table_page(
                table_id, offset=0, limit=max(1, table.row_count or 1)
            )

            if origin_page.table_name != work_page.table_name:
                raise DataIntegrityError(
                    f"Inconsistência de nome entre camadas para tabela {table_id}"
                )

        divergences: list[CellDivergence] = []

        orig_by_coord: dict[tuple[int, int], CellValue] = {}
        for r in origin_page.rows:
            for c_idx, c in enumerate(r.cells):
                orig_by_coord[(r.row_index, c_idx)] = c

        work_by_coord: dict[tuple[int, int], CellValue] = {}
        for r in work_page.rows:
            for c_idx, c in enumerate(r.cells):
                work_by_coord[(r.row_index, c_idx)] = c

        all_coords = set(orig_by_coord) | set(work_by_coord)
        for row_index, col_index in sorted(all_coords):
            orig_cell = orig_by_coord.get((row_index, col_index))
            work_cell = work_by_coord.get((row_index, col_index))

            if orig_cell is None or work_cell is None:
                divergences.append(
                    CellDivergence(
                        table_id=table_id,
                        table_name=work_page.table_name,
                        row_index=row_index,
                        col_index=col_index,
                        source_ref=(
                            work_cell.source_ref
                            if work_cell
                            else (orig_cell.source_ref if orig_cell else "")
                        ),
                        expected_raw_text=orig_cell.raw_text if orig_cell else None,
                        actual_raw_text=work_cell.raw_text if work_cell else None,
                        expected_value_type=(orig_cell.value_type.value if orig_cell else None),
                        actual_value_type=(work_cell.value_type.value if work_cell else None),
                        is_authorized=(row_index, col_index) in authorized_cells,
                        severity=AuditSeverity.CRITICAL,
                    )
                )
                continue

            if _cells_differ(orig_cell, work_cell):
                divergences.append(
                    CellDivergence(
                        table_id=table_id,
                        table_name=work_page.table_name,
                        row_index=row_index,
                        col_index=col_index,
                        source_ref=work_cell.source_ref,
                        expected_raw_text=orig_cell.raw_text,
                        actual_raw_text=work_cell.raw_text,
                        expected_value_type=orig_cell.value_type.value,
                        actual_value_type=work_cell.value_type.value,
                        is_authorized=(row_index, col_index) in authorized_cells,
                        severity=AuditSeverity.CRITICAL,
                    )
                )

        return divergences

    def authorized_edits(self, table_id: str) -> list[dict[str, object]]:
        """Correções autorizadas (``TABLE_CELL_EDITED``) feitas nesta tabela da Camada B.

        Retorna, da mais antiga para a mais recente: id do evento, linha, coluna,
        valor anterior, novo valor, motivo, responsável e data.
        """
        with self._uow() as uow:
            session = uow._session
            assert session is not None
            cell_ids = select(DataCellModel.id).where(DataCellModel.table_id == table_id)
            events = session.scalars(
                select(AuditEventModel)
                .where(
                    AuditEventModel.action == "TABLE_CELL_EDITED",
                    AuditEventModel.entity_id.in_(cell_ids),
                )
                .order_by(AuditEventModel.created_at.asc())
            ).all()
            result: list[dict[str, object]] = []
            for event in events:
                if not (event.new_value_json or {}).get("authorized", False):
                    continue  # edição sem autorização: nunca justifica divergência
                cell = session.get(DataCellModel, event.entity_id)
                row = session.get(DataRowModel, cell.row_id) if cell else None
                previous = event.previous_value_json or {}
                new = event.new_value_json or {}
                result.append(
                    {
                        "event_id": event.id,
                        "row_index": row.row_index if row else None,
                        "col_index": cell.col_index if cell else None,
                        "previous": previous.get("raw_text"),
                        "new": new.get("raw_text"),
                        "reason": event.reason,
                        "actor": event.actor,
                        "created_at": event.created_at.isoformat(),
                    }
                )
            return result

    def _load_authorized_cells(self, uow: UnitOfWork, event_ids: list[str]) -> set[tuple[int, int]]:
        """Retorna coordenadas (row_index, col_index) de edições autorizadas."""
        authorized: set[tuple[int, int]] = set()
        if not event_ids:
            return authorized
        session = uow._session
        assert session is not None

        rows = session.scalars(
            select(AuditEventModel).where(AuditEventModel.id.in_(event_ids))
        ).all()
        for event in rows:
            if event.action != "TABLE_CELL_EDITED" or not event.entity_id:
                continue
            if not (event.new_value_json or {}).get("authorized", False):
                continue
            cell = session.get(DataCellModel, event.entity_id)
            if cell is None:
                continue
            row = session.get(DataRowModel, cell.row_id)
            if row is None:
                continue
            authorized.add((row.row_index, cell.col_index))
        return authorized

    # ------------------------------------------------------------------ relatório

    def generate_report(
        self,
        project_id: str,
        table_id: str,
        *,
        exported_row_count: int = 0,
        authorized_event_ids: list[str] | None = None,
    ) -> IntegrityReportDTO:
        """Gera e persiste um ``IntegrityReport`` para uma tabela."""
        authorized_event_ids = authorized_event_ids or []

        with self._uow() as uow:
            session = uow._session
            assert session is not None

            table = session.get(DataTableModel, table_id)
            if table is None:
                raise PersistenceError(f"Tabela não encontrada: {table_id}")

            db_session = session.get(ImportSessionModel, table.import_session_id)
            if db_session is None:
                raise PersistenceError(
                    f"Sessão de importação não encontrada para tabela {table_id}"
                )
            source_file = session.get(SourceFileModel, db_session.source_file_id)
            if source_file is None:
                raise PersistenceError(
                    f"Arquivo de origem não encontrado para sessão {db_session.id}"
                )

            divergences = self.compare_layers(table_id, authorized_event_ids=authorized_event_ids)

            authorized_issues = [
                IntegrityIssue(
                    code="AUTHORIZED_CELL_EDIT",
                    message=(
                        f"Edição autorizada na linha {d.row_index + 1}, "
                        f"coluna {d.col_index + 1}: {d.expected_raw_text!r} → "
                        f"{d.actual_raw_text!r}"
                    ),
                    severity=AuditSeverity.INFO,
                    location=d.source_ref,
                    is_authorized=True,
                )
                for d in divergences
                if d.is_authorized
            ]

            critical = [
                d
                for d in divergences
                if d.severity == AuditSeverity.CRITICAL and not d.is_authorized
            ]
            warnings_only = [d for d in divergences if d.severity != AuditSeverity.CRITICAL]
            has_authorized = len(authorized_issues) > 0

            if critical:
                status = IntegrityStatus.REJECTED
            elif warnings_only or has_authorized:
                status = IntegrityStatus.APPROVED_WITH_WARNINGS
            else:
                status = IntegrityStatus.APPROVED

            divergence_issues = [
                IntegrityIssue(
                    code="CELL_DIVERGENCE",
                    message=(
                        f"Linha {d.row_index + 1}, coluna {d.col_index + 1}: "
                        f"esperado {d.expected_raw_text!r}, "
                        f"encontrado {d.actual_raw_text!r}"
                    ),
                    severity=d.severity,
                    location=d.source_ref,
                    is_authorized=d.is_authorized,
                )
                for d in divergences
            ]

            report_model = IntegrityReportModel(
                project_id=project_id,
                import_session_id=table.import_session_id,
                source_file_name=source_file.original_name,
                source_sha256=source_file.sha256,
                original_row_count=table.row_count,
                processed_row_count=table.row_count,
                exported_row_count=exported_row_count,
                divergence_count=len(divergences),
                status=status.value,
                divergences_json=[i.model_dump(mode="json") for i in divergence_issues],
                authorized_changes_json=[i.model_dump(mode="json") for i in authorized_issues],
            )
            session.add(report_model)
            session.flush()
            report_id = report_model.id

            uow.audit.record(
                action="INTEGRITY_REPORT_GENERATED",
                entity_type="integrity_report",
                entity_id=report_id,
                project_id=project_id,
                reason=(
                    f"Relatório de integridade gerado para tabela "
                    f"'{table.name}' com status {status.value} "
                    f"({len(divergences)} divergência(s))."
                ),
                new_value={
                    "table_id": table_id,
                    "table_name": table.name,
                    "status": status.value,
                    "divergence_count": len(divergences),
                },
            )
            uow.commit()

        return IntegrityReportDTO(
            id=report_id,
            project_id=project_id,
            import_session_id=table.import_session_id,
            source_file_name=source_file.original_name,
            source_sha256=source_file.sha256,
            original_row_count=table.row_count,
            processed_row_count=table.row_count,
            exported_row_count=exported_row_count,
            divergence_count=len(divergences),
            status=status,
            divergences=divergence_issues,
            authorized_changes=authorized_issues,
            created_at=report_model.created_at,
        )

    def get_report(self, report_id: str) -> IntegrityReportDTO | None:
        """Recupera um relatório de integridade pelo ID."""
        with self._uow() as uow:
            session = uow._session
            assert session is not None

            model = session.get(IntegrityReportModel, report_id)
            if model is None:
                return None
            return IntegrityReportDTO(
                id=model.id,
                project_id=model.project_id,
                import_session_id=model.import_session_id,
                source_file_name=model.source_file_name,
                source_sha256=model.source_sha256,
                original_row_count=model.original_row_count,
                processed_row_count=model.processed_row_count,
                exported_row_count=model.exported_row_count,
                divergence_count=model.divergence_count,
                status=IntegrityStatus(model.status),
                divergences=[IntegrityIssue(**item) for item in (model.divergences_json or [])],
                authorized_changes=[
                    IntegrityIssue(**item) for item in (model.authorized_changes_json or [])
                ],
                created_at=model.created_at,
            )


def _cells_differ(a: CellValue, b: CellValue) -> bool:
    """Verifica se duas células divergem em conteúdo relevante."""
    if a.raw_text != b.raw_text:
        return True
    if a.value_type != b.value_type:
        return True
    return a.formula != b.formula
