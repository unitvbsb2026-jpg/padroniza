"""Auditoria pós-exportação: confere o arquivo efetivamente gravado.

O arquivo exportado (PDF, DOCX ou XLSX) é relido pelos importadores do próprio
PADRONIZA — o mesmo caminho usado para arquivos de terceiros — e cada célula é
comparada com a Camada B. A auditoria não confia na estrutura interna usada para
gerar o arquivo: ela verifica o que realmente está no disco.

Regras de comparação:
- DOCX e XLSX: igualdade exata do texto (célula vazia = vazia).
- PDF: o formato não guarda espaços múltiplos nem distingue quebra de linha
  visual de espaço. Diferenças apenas de espaçamento causadas pela quebra de
  linha são aceitas; se o valor original tiver espaçamento irregular (espaços
  duplos, nas pontas ou quebras de linha), a célula gera ressalva, porque esse
  detalhe não pode ser comprovado no PDF.
- Qualquer outra diferença, linha ausente, linha extra, ordem trocada ou
  cabeçalho diferente é divergência crítica (REPROVADO).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from padroniza.core.contracts import (
    AuditSeverity,
    BlockType,
    DocumentDTO,
    ImportFormat,
    ImportOptions,
    IntegrityIssue,
    IntegrityStatus,
    TableBlockContentDTO,
)
from padroniza.core.exceptions import PadronizaError
from padroniza.exporters.xlsx_exporter import TEXT_SHEET
from padroniza.importers import create_default_registry
from padroniza.integrity.text_audit import audit_text
from padroniza.rendering import (
    PageLayout,
    TableData,
    column_count,
    column_title,
    published_columns,
    published_rows,
)
from padroniza.security.file_inspector import inspect_file

_MAX_LISTED_ISSUES = 300
_WS = re.compile(r"\s+")


@dataclass(frozen=True, slots=True)
class ExpectedTable:
    """O que deveria estar no arquivo para um bloco de tabela."""

    block_id: str
    table_id: str
    name: str
    headers: list[str]
    rows: list[list[str | None]]
    source_refs: list[list[str]]
    hidden_columns: list[str]
    renamed_columns: list[tuple[str, str]] = field(default_factory=list)
    filter_note: str | None = None


@dataclass(slots=True)
class ExportAuditResult:
    """Resultado da conferência de um arquivo exportado."""

    status: IntegrityStatus
    expected_rows: int
    exported_rows: int
    compared_cells: int
    divergence_count: int
    issues: list[IntegrityIssue] = field(default_factory=list)
    truncated: bool = False
    compared_words: int = 0

    @property
    def approved(self) -> bool:
        return self.status != IntegrityStatus.REJECTED


def expected_tables(document: DocumentDTO, tables: Mapping[str, TableData]) -> list[ExpectedTable]:
    """Monta, a partir da Camada B, o conteúdo esperado de cada bloco de tabela."""
    result: list[ExpectedTable] = []
    for block in sorted(document.blocks, key=lambda b: b.order):
        if block.block_type != BlockType.TABLE or not block.is_visible:
            continue
        content = TableBlockContentDTO.model_validate(block.content)
        data = tables[content.table_id]
        columns = published_columns(content, data)
        hidden = [
            data.headers[c] if c < len(data.headers) else f"Coluna {c + 1}"
            for c in range(column_count(data))
            if c not in set(columns)
        ]
        renamed = [
            (data.headers[c] if c < len(data.headers) else f"Coluna {c + 1}", title)
            for c in columns
            if (title := column_title(content, data, c))
            != (data.headers[c] if c < len(data.headers) else "")
        ]
        rows: list[list[str | None]] = []
        refs: list[list[str]] = []
        row_indices = published_rows(content, data)
        filter_note = None
        if content.row_filter is not None:
            column = column_title(content, data, content.row_filter.column)
            filter_note = (
                f"Tabela '{data.name}': publicadas {len(row_indices)} de {len(data.rows)} "
                f"linha(s), filtradas por '{column}' = "
                + ", ".join(f"'{v}'" for v in content.row_filter.values)
                + "."
            )
        for row in (data.rows[i] for i in row_indices):
            values: list[str | None] = []
            row_refs: list[str] = []
            for c in columns:
                cell = row[c] if c < len(row) else None
                values.append(cell.raw_text if cell is not None else None)
                row_refs.append(cell.source_ref if cell is not None else f"c{c + 1}")
            rows.append(values)
            refs.append(row_refs)
        result.append(
            ExpectedTable(
                block_id=block.id,
                table_id=data.table_id,
                name=data.name,
                headers=[column_title(content, data, c) for c in columns],
                rows=rows,
                source_refs=refs,
                hidden_columns=hidden,
                renamed_columns=renamed,
                filter_note=filter_note,
            )
        )
    return result


def _norm(value: str | None) -> str:
    return "" if value is None else value


def _irregular_spacing(value: str) -> bool:
    return value != " ".join(value.split()) or "\n" in value or "\t" in value


class _Collector:
    def __init__(self) -> None:
        self.issues: list[IntegrityIssue] = []
        self.critical = 0
        self.warnings = 0
        self.total = 0

    def add(self, issue: IntegrityIssue) -> None:
        self.total += 1
        if issue.severity == AuditSeverity.CRITICAL:
            self.critical += 1
        elif issue.severity == AuditSeverity.WARNING:
            self.warnings += 1
        if len(self.issues) < _MAX_LISTED_ISSUES:
            self.issues.append(issue)


def _compare_cell(expected: str | None, actual: str | None, *, is_pdf: bool) -> tuple[bool, bool]:
    """Retorna (igual, ressalva_de_espacamento)."""
    exp, act = _norm(expected), _norm(actual)
    if exp == act:
        return True, False
    if not is_pdf:
        return False, False
    if _WS.sub(" ", exp).strip() == _WS.sub(" ", act).strip():
        return True, _irregular_spacing(exp)
    if _WS.sub("", exp) == _WS.sub("", act):
        # Palavra longa quebrada caractere a caractere em várias linhas.
        return True, _irregular_spacing(exp)
    return False, False


def audit_exported_file(
    path: Path,
    document: DocumentDTO,
    tables: Mapping[str, TableData],
    *,
    pages: list[PageLayout] | None = None,
) -> ExportAuditResult:
    """Relê ``path`` e compara com a Camada B. Nunca levanta por divergência:
    problemas viram itens do relatório (e o status vira REPROVADO)."""
    expected = expected_tables(document, tables)
    collector = _Collector()
    expected_rows = sum(len(t.rows) for t in expected)

    try:
        inspection = inspect_file(path)
        importer = create_default_registry().get(inspection.detected_format)
        dataset = importer.read(
            path, ImportOptions(has_header=True), detected_format=inspection.detected_format
        )
    except PadronizaError as exc:
        collector.add(
            IntegrityIssue(
                code="EXPORT_UNREADABLE",
                message=f"O arquivo exportado não pôde ser relido para conferência: {exc}",
                severity=AuditSeverity.CRITICAL,
                location=path.name,
            )
        )
        return ExportAuditResult(
            status=IntegrityStatus.REJECTED,
            expected_rows=expected_rows,
            exported_rows=0,
            compared_cells=0,
            divergence_count=collector.critical + collector.warnings,
            issues=collector.issues,
        )

    is_pdf = inspection.detected_format == ImportFormat.PDF
    extracted = [t for t in dataset.tables if (t.headers or t.rows) and t.source_name != TEXT_SHEET]
    cursor = 0
    exported_rows = 0
    compared = 0
    pdf_spacing_cells = 0

    for exp in expected:
        if exp.hidden_columns:
            # Escolha explícita de colunas para publicação: registrada, não é ressalva.
            collector.add(
                IntegrityIssue(
                    code="COLUMNS_NOT_PUBLISHED",
                    message=(
                        f"Tabela '{exp.name}': {len(exp.hidden_columns)} coluna(s) não "
                        "publicada(s) por escolha do usuário: "
                        + ", ".join(f"'{c}'" for c in exp.hidden_columns)
                    ),
                    severity=AuditSeverity.INFO,
                    location=exp.name,
                )
            )
        if exp.filter_note:
            collector.add(
                IntegrityIssue(
                    code="ROWS_FILTERED",
                    message=exp.filter_note,
                    severity=AuditSeverity.INFO,
                    location=exp.name,
                )
            )
        for original, title in exp.renamed_columns:
            collector.add(
                IntegrityIssue(
                    code="COLUMN_RENAMED",
                    message=(
                        f"Tabela '{exp.name}': coluna '{original}' publicada com o título "
                        f"'{title}' (apenas apresentação)."
                    ),
                    severity=AuditSeverity.INFO,
                    location=exp.name,
                )
            )
        actual_rows: list[list[str | None]] = []
        consumed = 0
        while cursor < len(extracted) and (consumed == 0 or len(actual_rows) < len(exp.rows)):
            table = extracted[cursor]
            headers_match = [_norm(h) for h in table.headers] == [_norm(h) for h in exp.headers]
            if not headers_match and is_pdf:
                headers_match = [_WS.sub("", _norm(h)) for h in table.headers] == [
                    _WS.sub("", h) for h in exp.headers
                ]
            if not headers_match:
                collector.add(
                    IntegrityIssue(
                        code="HEADER_MISMATCH",
                        message=(
                            f"Cabeçalho exportado diferente do esperado na tabela '{exp.name}' "
                            f"({table.source_name}): esperado {exp.headers}, "
                            f"encontrado {table.headers}."
                        ),
                        severity=AuditSeverity.CRITICAL,
                        location=table.source_name,
                    )
                )
            actual_rows.extend([c.raw_text for c in row] for row in table.rows)
            cursor += 1
            consumed += 1

        exported_rows += len(actual_rows)
        if consumed == 0:
            collector.add(
                IntegrityIssue(
                    code="TABLE_MISSING",
                    message=f"A tabela '{exp.name}' não foi encontrada no arquivo exportado.",
                    severity=AuditSeverity.CRITICAL,
                    location=exp.name,
                )
            )
            continue
        if len(actual_rows) != len(exp.rows):
            collector.add(
                IntegrityIssue(
                    code="ROW_COUNT_MISMATCH",
                    message=(
                        f"Tabela '{exp.name}': {len(exp.rows)} linha(s) esperadas, "
                        f"{len(actual_rows)} encontradas no arquivo."
                    ),
                    severity=AuditSeverity.CRITICAL,
                    location=exp.name,
                )
            )
        for r_idx, exp_row in enumerate(exp.rows):
            if r_idx >= len(actual_rows):
                break
            act_row = actual_rows[r_idx]
            if len(act_row) != len(exp_row):
                collector.add(
                    IntegrityIssue(
                        code="COLUMN_COUNT_MISMATCH",
                        message=(
                            f"Tabela '{exp.name}', linha {r_idx + 1}: {len(exp_row)} coluna(s) "
                            f"esperadas, {len(act_row)} encontradas."
                        ),
                        severity=AuditSeverity.CRITICAL,
                        location=f"{exp.name}:r{r_idx + 1}",
                    )
                )
            for c_idx, exp_value in enumerate(exp_row):
                act_value = act_row[c_idx] if c_idx < len(act_row) else None
                compared += 1
                equal, spacing_note = _compare_cell(exp_value, act_value, is_pdf=is_pdf)
                if not equal:
                    collector.add(
                        IntegrityIssue(
                            code="CELL_DIVERGENCE",
                            message=(
                                f"Tabela '{exp.name}', linha {r_idx + 1}, coluna "
                                f"'{exp.headers[c_idx]}': esperado {exp_value!r}, "
                                f"encontrado {act_value!r}."
                            ),
                            severity=AuditSeverity.CRITICAL,
                            location=exp.source_refs[r_idx][c_idx],
                        )
                    )
                elif spacing_note:
                    pdf_spacing_cells += 1
                    collector.add(
                        IntegrityIssue(
                            code="PDF_SPACING_UNVERIFIABLE",
                            message=(
                                f"Tabela '{exp.name}', linha {r_idx + 1}, coluna "
                                f"'{exp.headers[c_idx]}': o valor tem espaçamento irregular "
                                f"({exp_value!r}), que o formato PDF não permite comprovar."
                            ),
                            severity=AuditSeverity.WARNING,
                            location=exp.source_refs[r_idx][c_idx],
                        )
                    )

    leftover = sum(len(t.rows) for t in extracted[cursor:])
    if leftover:
        exported_rows += leftover
        collector.add(
            IntegrityIssue(
                code="EXTRA_ROWS",
                message=f"O arquivo contém {leftover} linha(s) de tabela além das esperadas.",
                severity=AuditSeverity.CRITICAL,
                location=path.name,
            )
        )

    text = audit_text(path, inspection.detected_format, document, tables, pages=pages)
    for issue in text.issues:
        collector.add(issue)

    if collector.critical:
        status = IntegrityStatus.REJECTED
    elif collector.warnings:
        status = IntegrityStatus.APPROVED_WITH_WARNINGS
    else:
        status = IntegrityStatus.APPROVED
    return ExportAuditResult(
        status=status,
        expected_rows=expected_rows,
        exported_rows=exported_rows,
        compared_cells=compared,
        divergence_count=collector.critical + collector.warnings,
        issues=collector.issues,
        truncated=collector.total > len(collector.issues),
        compared_words=text.compared_words,
    )


__all__ = ["ExpectedTable", "ExportAuditResult", "audit_exported_file", "expected_tables"]
