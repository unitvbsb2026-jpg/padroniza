"""Repositório de persistência em lotes para tabelas importadas (Camadas A e B)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from padroniza.core.contracts import (
    CellType,
    CellValue,
    DataLayer,
    DataTableSummaryDTO,
    ImportedTable,
    ImportSessionDTO,
    TablePageSliceDTO,
    TableRowSliceDTO,
)
from padroniza.core.exceptions import PersistenceError
from padroniza.data.models import (
    DataCellModel,
    DataColumnModel,
    DataRowModel,
    DataTableModel,
    ImportSessionModel,
    SourceFileModel,
    generate_uuid,
)
from padroniza.importers.helpers import compute_canonical_digest


class DatasetRepository:
    """Grava e consulta grandes volumes de linhas/células em chunks eficientes."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_or_register_source_file(
        self,
        *,
        original_name: str,
        relative_path: str,
        size_bytes: int,
        detected_mime: str,
        detected_format: str,
        sha256: str,
    ) -> tuple[SourceFileModel, bool]:
        """Reutiliza registro idêntico (mesmo SHA-256) incrementando ``ref_count``."""
        existing = self._session.scalar(
            select(SourceFileModel).where(SourceFileModel.sha256 == sha256)
        )
        if existing is not None:
            existing.ref_count += 1
            self._session.flush()
            return existing, False

        model = SourceFileModel(
            original_name=original_name,
            relative_path=relative_path,
            size_bytes=size_bytes,
            detected_mime=detected_mime,
            detected_format=detected_format,
            sha256=sha256,
            ref_count=1,
        )
        self._session.add(model)
        self._session.flush()
        return model, True

    def create_import_session(
        self,
        *,
        project_id: str,
        source_file_id: str,
        detected_format: str,
        parameters: dict[str, Any],
        issues: list[dict[str, Any]],
        status: str = "COMPLETED",
    ) -> ImportSessionModel:
        session_model = ImportSessionModel(
            project_id=project_id,
            source_file_id=source_file_id,
            detected_format=detected_format,
            parameters_json=parameters,
            issues_json=issues,
            status=status,
        )
        self._session.add(session_model)
        self._session.flush()
        return session_model

    def persist_table_pair(
        self,
        *,
        import_session_id: str,
        table: ImportedTable,
        batch_size: int = 5000,
    ) -> tuple[str, str]:
        """Grava a tabela na Camada A (ORIGINAL imutável) e clona na Camada B (WORKING)."""
        digest = compute_canonical_digest(table.headers, table.rows)
        orig_id = self._insert_single_table(
            import_session_id=import_session_id,
            table=table,
            layer=DataLayer.ORIGINAL,
            origin_table_id=None,
            canonical_digest=digest,
            batch_size=batch_size,
        )
        work_id = self._insert_single_table(
            import_session_id=import_session_id,
            table=table,
            layer=DataLayer.WORKING,
            origin_table_id=orig_id,
            canonical_digest=digest,
            batch_size=batch_size,
        )
        return orig_id, work_id

    def _insert_single_table(
        self,
        *,
        import_session_id: str,
        table: ImportedTable,
        layer: DataLayer,
        origin_table_id: str | None,
        canonical_digest: str,
        batch_size: int,
    ) -> str:
        table_id = generate_uuid()
        table_model = DataTableModel(
            id=table_id,
            import_session_id=import_session_id,
            origin_table_id=origin_table_id,
            name=table.source_name,
            layer=layer.value,
            has_header=table.has_header,
            row_count=len(table.rows),
            column_count=table.column_count,
            canonical_digest=canonical_digest,
        )
        self._session.add(table_model)
        self._session.flush()

        # Colunas
        col_payloads: list[dict[str, Any]] = []
        for c_idx in range(table.column_count):
            name = table.headers[c_idx] if c_idx < len(table.headers) else f"Coluna {c_idx + 1}"
            inferred = _infer_column_type(table.rows, c_idx)
            col_payloads.append(
                {
                    "id": generate_uuid(),
                    "table_id": table_id,
                    "col_index": c_idx,
                    "original_name": name,
                    "display_name": name,
                    "inferred_type": inferred,
                    "is_visible": True,
                }
            )
        if col_payloads:
            self._session.execute(insert(DataColumnModel), col_payloads)

        # Linhas e células em blocos via SQLAlchemy Core para desempenho
        empty_set = set(table.empty_row_indices)
        dup_set = set(table.duplicate_row_indices)

        row_buffer: list[dict[str, Any]] = []
        cell_buffer: list[dict[str, Any]] = []
        chunk_rows = max(batch_size, 100)

        for r_idx, row in enumerate(table.rows):
            row_id = generate_uuid()
            row_buffer.append(
                {
                    "id": row_id,
                    "table_id": table_id,
                    "row_index": r_idx,
                    "display_order": r_idx,
                    "is_empty": r_idx in empty_set,
                    "is_duplicate": r_idx in dup_set,
                    "is_edited": False,
                }
            )
            for c_idx, cell in enumerate(row):
                cell_buffer.append(
                    {
                        "id": generate_uuid(),
                        "table_id": table_id,
                        "row_id": row_id,
                        "col_index": c_idx,
                        "raw_text": cell.raw_text,
                        "typed_value": cell.typed_value,
                        "value_type": cell.value_type.value,
                        "formula": cell.formula,
                        "number_format": cell.number_format,
                        "source_ref": cell.source_ref,
                        "confidence": cell.extraction_confidence,
                        "is_edited": cell.is_edited,
                    }
                )

            if len(row_buffer) >= chunk_rows:
                self._session.execute(insert(DataRowModel), row_buffer)
                self._session.execute(insert(DataCellModel), cell_buffer)
                row_buffer.clear()
                cell_buffer.clear()

        if row_buffer:
            self._session.execute(insert(DataRowModel), row_buffer)
        if cell_buffer:
            self._session.execute(insert(DataCellModel), cell_buffer)

        self._session.flush()
        return table_id

    def list_import_sessions(self, project_id: str) -> list[ImportSessionDTO]:
        stmt = (
            select(ImportSessionModel, SourceFileModel)
            .join(SourceFileModel, ImportSessionModel.source_file_id == SourceFileModel.id)
            .where(ImportSessionModel.project_id == project_id)
            .order_by(ImportSessionModel.created_at.desc())
        )
        results: list[ImportSessionDTO] = []
        for imp, sf in self._session.execute(stmt).all():
            t_count = int(
                self._session.scalar(
                    select(func.count(DataTableModel.id)).where(
                        DataTableModel.import_session_id == imp.id,
                        DataTableModel.layer == DataLayer.WORKING.value,
                    )
                )
                or 0
            )
            results.append(
                ImportSessionDTO(
                    id=imp.id,
                    project_id=imp.project_id,
                    source_file_id=sf.id,
                    original_file_name=sf.original_name,
                    source_sha256=sf.sha256,
                    detected_format=imp.detected_format,
                    status=imp.status,
                    issues_count=len(imp.issues_json or []),
                    tables_count=t_count,
                    created_at=imp.created_at,
                )
            )
        return results

    def list_tables(
        self,
        project_id: str,
        *,
        layer: DataLayer = DataLayer.WORKING,
    ) -> list[DataTableSummaryDTO]:
        stmt = (
            select(DataTableModel)
            .join(ImportSessionModel, DataTableModel.import_session_id == ImportSessionModel.id)
            .where(
                ImportSessionModel.project_id == project_id,
                DataTableModel.layer == layer.value,
            )
            .order_by(DataTableModel.created_at.desc())
        )
        models = self._session.scalars(stmt).all()
        summaries: list[DataTableSummaryDTO] = []
        for model in models:
            cols = self._session.scalars(
                select(DataColumnModel)
                .where(DataColumnModel.table_id == model.id)
                .order_by(DataColumnModel.col_index.asc())
            ).all()
            dup_count = int(
                self._session.scalar(
                    select(func.count(DataRowModel.id)).where(
                        DataRowModel.table_id == model.id,
                        DataRowModel.is_duplicate.is_(True),
                    )
                )
                or 0
            )
            empty_count = int(
                self._session.scalar(
                    select(func.count(DataRowModel.id)).where(
                        DataRowModel.table_id == model.id,
                        DataRowModel.is_empty.is_(True),
                    )
                )
                or 0
            )
            summaries.append(
                DataTableSummaryDTO(
                    id=model.id,
                    import_session_id=model.import_session_id,
                    origin_table_id=model.origin_table_id,
                    name=model.name,
                    layer=DataLayer(model.layer),
                    has_header=model.has_header,
                    row_count=model.row_count,
                    column_count=model.column_count,
                    canonical_digest=model.canonical_digest,
                    headers=[c.display_name for c in cols],
                    duplicate_count=dup_count,
                    empty_row_count=empty_count,
                )
            )
        return summaries

    def get_table_page(
        self,
        table_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
        search: str = "",
    ) -> TablePageSliceDTO:
        table = self._session.get(DataTableModel, table_id)
        if table is None:
            raise PersistenceError(f"Tabela não encontrada: {table_id}")

        cols = self._session.scalars(
            select(DataColumnModel)
            .where(DataColumnModel.table_id == table_id)
            .order_by(DataColumnModel.col_index.asc())
        ).all()
        headers = [c.display_name for c in cols]

        cleaned_search = search.strip()
        if cleaned_search:
            matching_row_ids = (
                select(DataCellModel.row_id)
                .where(
                    DataCellModel.table_id == table_id,
                    DataCellModel.raw_text.ilike(f"%{cleaned_search}%"),
                )
                .distinct()
            )
            total_rows = int(
                self._session.scalar(
                    select(func.count(DataRowModel.id)).where(
                        DataRowModel.table_id == table_id,
                        DataRowModel.id.in_(matching_row_ids),
                    )
                )
                or 0
            )
            row_models = self._session.scalars(
                select(DataRowModel)
                .where(
                    DataRowModel.table_id == table_id,
                    DataRowModel.id.in_(matching_row_ids),
                )
                .order_by(DataRowModel.display_order.asc())
                .offset(max(offset, 0))
                .limit(max(limit, 1))
            ).all()
        else:
            total_rows = table.row_count
            row_models = self._session.scalars(
                select(DataRowModel)
                .where(DataRowModel.table_id == table_id)
                .order_by(DataRowModel.display_order.asc())
                .offset(max(offset, 0))
                .limit(max(limit, 1))
            ).all()

        row_ids = [r.id for r in row_models]
        cells_by_row: dict[str, dict[int, CellValue]] = {rid: {} for rid in row_ids}
        if row_ids:
            cell_models = self._session.scalars(
                select(DataCellModel).where(
                    DataCellModel.table_id == table_id,
                    DataCellModel.row_id.in_(row_ids),
                )
            ).all()
            for cm in cell_models:
                cells_by_row[cm.row_id][cm.col_index] = CellValue(
                    raw_text=cm.raw_text,
                    typed_value=cm.typed_value,
                    value_type=CellType(cm.value_type),
                    formula=cm.formula,
                    number_format=cm.number_format,
                    source_ref=cm.source_ref,
                    extraction_confidence=cm.confidence,
                    is_edited=cm.is_edited,
                )

        rows_dto: list[TableRowSliceDTO] = []
        for rm in row_models:
            cell_map = cells_by_row[rm.id]
            ordered_cells = [
                cell_map.get(
                    c_idx, CellValue.empty(f"{table.name}:r{rm.row_index + 1}:c{c_idx + 1}")
                )
                for c_idx in range(table.column_count)
            ]
            rows_dto.append(
                TableRowSliceDTO(
                    row_id=rm.id,
                    row_index=rm.row_index,
                    display_order=rm.display_order,
                    is_empty=rm.is_empty,
                    is_duplicate=rm.is_duplicate,
                    is_edited=rm.is_edited,
                    cells=ordered_cells,
                )
            )

        return TablePageSliceDTO(
            table_id=table.id,
            table_name=table.name,
            layer=DataLayer(table.layer),
            headers=headers,
            total_rows=total_rows,
            offset=max(offset, 0),
            limit=max(limit, 1),
            rows=rows_dto,
        )

    def get_table_ownership(self, table_id: str) -> tuple[DataLayer, str]:
        """Retorna (camada, project_id) de uma tabela persistida."""
        table = self._session.get(DataTableModel, table_id)
        if table is None:
            raise PersistenceError(f"Tabela não encontrada: {table_id}")
        session_model = self._session.get(ImportSessionModel, table.import_session_id)
        if session_model is None:
            raise PersistenceError(f"Sessão de importação ausente para a tabela {table_id}")
        return DataLayer(table.layer), session_model.project_id

    def load_full_table(self, table_id: str) -> tuple[str, list[str], list[list[CellValue]]]:
        """Carrega todas as linhas ordenadas (usado por auditoria/paginação/exportação)."""
        table = self._session.get(DataTableModel, table_id)
        if table is None:
            raise PersistenceError(f"Tabela não encontrada: {table_id}")
        page = self.get_table_page(table_id, offset=0, limit=max(table.row_count, 1))
        return page.table_name, page.headers, [r.cells for r in page.rows]


def _infer_column_type(rows: list[list[CellValue]], col_index: int) -> str:
    types: set[str] = set()
    for row in rows[:200]:
        if col_index < len(row) and not row[col_index].is_empty:
            types.add(row[col_index].value_type.value)
    if not types:
        return CellType.EMPTY.value
    if len(types) == 1:
        return next(iter(types))
    return CellType.TEXT.value
