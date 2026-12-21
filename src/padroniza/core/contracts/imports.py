"""Contratos puros do pipeline de importação universal."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from padroniza.core.contracts.cell import CellValue
from padroniza.core.contracts.common import AuditSeverity, DataLayer


class ImportFormat(StrEnum):
    """Formatos de entrada reconhecidos pelo PADRONIZA."""

    XLSX = "XLSX"
    XLS = "XLS"
    ODS = "ODS"
    CSV = "CSV"
    TSV = "TSV"
    DOCX = "DOCX"
    DOC = "DOC"
    ODT = "ODT"
    RTF = "RTF"
    PDF = "PDF"
    TXT = "TXT"
    JSON = "JSON"
    XML = "XML"
    HTML = "HTML"
    IMAGE = "IMAGE"
    UNKNOWN = "UNKNOWN"


class FileInspectionResult(BaseModel):
    """Resultado da inspeção de segurança e formato por assinatura binária."""

    model_config = ConfigDict(frozen=True)

    original_name: str
    size_bytes: int
    sha256: str
    detected_format: ImportFormat
    detected_mime: str
    extension_matches: bool
    has_macros: bool = False
    warnings: list[str] = Field(default_factory=list)


class ImportIssue(BaseModel):
    """Alerta ou divergência detectada durante leitura/pré-visualização."""

    model_config = ConfigDict(frozen=True)

    severity: AuditSeverity
    code: str
    message: str
    location: str | None = None


class ImportOptions(BaseModel):
    """Parâmetros controlados pelo usuário no assistente de importação."""

    model_config = ConfigDict(extra="forbid")

    has_header: bool = True
    header_row_index: int = Field(default=0, ge=0)
    selected_sources: list[str] | None = None  # Abas/tabelas/páginas selecionadas
    encoding: str | None = None  # None = autodetectar
    delimiter: str | None = None  # None = autodetectar
    quotechar: str = '"'
    decimal_separator: str | None = None
    json_record_path: str | None = None
    xml_record_tag: str | None = None
    max_preview_rows: int = Field(default=100, ge=1, le=5000)


class ImportedTable(BaseModel):
    """Tabela extraída com células brutas preservadas (sem DataFrame)."""

    model_config = ConfigDict(frozen=True)

    source_name: str  # Ex.: nome da aba, "Tabela 1", "Página 2 - Tabela 1"
    headers: list[str]
    rows: list[list[CellValue]]
    has_header: bool = True
    original_row_count: int
    column_count: int
    empty_row_indices: list[int] = Field(default_factory=list)
    duplicate_row_indices: list[int] = Field(default_factory=list)
    issues: list[ImportIssue] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ImportedDataset(BaseModel):
    """Conjunto completo extraído de um arquivo de origem."""

    model_config = ConfigDict(frozen=True)

    detected_format: ImportFormat
    tables: list[ImportedTable]
    issues: list[ImportIssue] = Field(default_factory=list)
    available_sources: list[str] = Field(default_factory=list)
    parameters_used: dict[str, Any] = Field(default_factory=dict)


class ImportSessionDTO(BaseModel):
    """Resumo serializável de uma sessão de importação persistida."""

    model_config = ConfigDict(frozen=True)

    id: str
    project_id: str
    source_file_id: str
    original_file_name: str
    source_sha256: str
    detected_format: str
    status: str
    issues_count: int
    tables_count: int
    created_at: datetime


class DataTableSummaryDTO(BaseModel):
    """Metadados de uma tabela persistida no banco local."""

    model_config = ConfigDict(frozen=True)

    id: str
    import_session_id: str
    origin_table_id: str | None = None
    name: str
    layer: DataLayer
    has_header: bool
    row_count: int
    column_count: int
    canonical_digest: str
    headers: list[str] = Field(default_factory=list)
    duplicate_count: int = 0
    empty_row_count: int = 0


class TableRowSliceDTO(BaseModel):
    """Linha paginada retornada para a grade virtual."""

    model_config = ConfigDict(frozen=True)

    row_id: str
    row_index: int
    display_order: int
    is_empty: bool
    is_duplicate: bool
    is_edited: bool
    cells: list[CellValue]


class TablePageSliceDTO(BaseModel):
    """Janela paginada de linhas para exibição sob demanda."""

    model_config = ConfigDict(frozen=True)

    table_id: str
    table_name: str
    layer: DataLayer
    headers: list[str]
    total_rows: int
    offset: int
    limit: int
    rows: list[TableRowSliceDTO]
