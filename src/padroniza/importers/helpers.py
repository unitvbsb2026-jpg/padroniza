"""Utilitários compartilhados para montagem fiel de ``ImportedTable``."""

from __future__ import annotations

import hashlib
import json

from padroniza.core.contracts import (
    AuditSeverity,
    CellValue,
    ImportedTable,
    ImportIssue,
    ImportOptions,
)


def compute_canonical_digest(headers: list[str], rows: list[list[CellValue]]) -> str:
    """Calcula hash SHA-256 canônico do conteúdo lógico da tabela (Camada A/B)."""
    digest = hashlib.sha256()
    digest.update(json.dumps(headers, ensure_ascii=False).encode("utf-8"))
    for row in rows:
        payload = [(cell.value_type.value, cell.raw_text, cell.formula) for cell in row]
        digest.update(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    return digest.hexdigest()


def build_imported_table(
    source_name: str,
    raw_matrix: list[list[CellValue]],
    options: ImportOptions,
    *,
    issues: list[ImportIssue] | None = None,
    metadata: dict[str, object] | None = None,
) -> ImportedTable:
    """Normaliza apenas largura estrutural (preenchendo células ausentes com EMPTY).

    Regras invioláveis aplicadas:
    - Não remove linhas vazias nem duplicadas.
    - Não altera ``raw_text``, acentos, espaços ou zeros à esquerda.
    - Apenas sinaliza índices de linhas vazias e duplicadas em metadados/issues.
    """
    collected_issues: list[ImportIssue] = list(issues or [])
    if not raw_matrix:
        return ImportedTable(
            source_name=source_name,
            headers=[],
            rows=[],
            has_header=options.has_header,
            original_row_count=0,
            column_count=0,
            issues=collected_issues,
            metadata=dict(metadata or {}),
        )

    max_cols = max((len(r) for r in raw_matrix), default=0)

    def _pad_row(row: list[CellValue], row_pos: int) -> list[CellValue]:
        if len(row) >= max_cols:
            return row
        padded = list(row)
        for col_idx in range(len(row), max_cols):
            padded.append(CellValue.empty(f"{source_name}:r{row_pos + 1}:c{col_idx + 1}"))
        return padded

    if options.has_header and options.header_row_index < len(raw_matrix):
        header_row = _pad_row(raw_matrix[options.header_row_index], options.header_row_index)
        headers = [
            cell.raw_text
            if (cell.raw_text is not None and cell.raw_text != "")
            else f"Coluna {i + 1}"
            for i, cell in enumerate(header_row)
        ]
        data_rows = [
            _pad_row(r, idx) for idx, r in enumerate(raw_matrix) if idx > options.header_row_index
        ]
    else:
        headers = [f"Coluna {i + 1}" for i in range(max_cols)]
        data_rows = [_pad_row(r, idx) for idx, r in enumerate(raw_matrix)]

    empty_indices: list[int] = []
    duplicate_indices: list[int] = []
    seen_signatures: set[tuple[str | None, ...]] = set()

    for idx, row in enumerate(data_rows):
        if all(cell.is_empty for cell in row):
            empty_indices.append(idx)
        signature = tuple(cell.raw_text for cell in row)
        if not all(v is None for v in signature):
            if signature in seen_signatures:
                duplicate_indices.append(idx)
            else:
                seen_signatures.add(signature)

    if empty_indices:
        collected_issues.append(
            ImportIssue(
                severity=AuditSeverity.INFO,
                code="EMPTY_ROWS_PRESERVED",
                message=(
                    f"{len(empty_indices)} linha(s) vazia(s) encontrada(s) e preservada(s) "
                    "na posição original."
                ),
                location=source_name,
            )
        )
    if duplicate_indices:
        collected_issues.append(
            ImportIssue(
                severity=AuditSeverity.WARNING,
                code="DUPLICATE_ROWS_PRESERVED",
                message=(
                    f"{len(duplicate_indices)} linha(s) duplicada(s) detectada(s) e preservada(s) "
                    "sem exclusão automática."
                ),
                location=source_name,
            )
        )

    return ImportedTable(
        source_name=source_name,
        headers=headers,
        rows=data_rows,
        has_header=options.has_header,
        original_row_count=len(data_rows),
        column_count=max_cols,
        empty_row_indices=empty_indices,
        duplicate_row_indices=duplicate_indices,
        issues=collected_issues,
        metadata=dict(metadata or {}),
    )
