"""Entidades ORM das 16 tabelas definidas em docs/DATABASE.md."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from padroniza.data.models.base import Base, UUIDTimestampMixin, generate_uuid, utc_now


class ProjectModel(Base, UUIDTimestampMixin):
    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    institution: Mapped[str] = mapped_column(String(250), nullable=False, default="")
    selection_process: Mapped[str] = mapped_column(String(250), nullable=False, default="")
    notice_number: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    reference_date: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    responsible: Mapped[str] = mapped_column(String(180), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ATIVO", index=True)
    default_template_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("templates.id", ondelete="SET NULL"),
        nullable=True,
    )
    visual_settings_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class SourceFileModel(Base, UUIDTimestampMixin):
    __tablename__ = "source_files"

    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    relative_path: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    detected_mime: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    detected_format: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    ref_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ImportSessionModel(Base, UUIDTimestampMixin):
    __tablename__ = "import_sessions"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_file_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("source_files.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    detected_format: Mapped[str] = mapped_column(String(40), nullable=False)
    parameters_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    issues_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING")


class DataTableModel(Base, UUIDTimestampMixin):
    __tablename__ = "data_tables"

    import_session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("import_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    origin_table_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("data_tables.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    layer: Mapped[str] = mapped_column(String(20), nullable=False)  # ORIGINAL | WORKING
    has_header: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    column_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    canonical_digest: Mapped[str] = mapped_column(String(64), nullable=False, default="")


class DataColumnModel(Base):
    __tablename__ = "data_columns"
    __table_args__ = (UniqueConstraint("table_id", "col_index", name="uq_data_columns_table_idx"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    table_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("data_tables.id", ondelete="CASCADE"), nullable=False, index=True
    )
    col_index: Mapped[int] = mapped_column(Integer, nullable=False)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    display_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    inferred_type: Mapped[str] = mapped_column(String(30), nullable=False, default="TEXT")
    width_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class DataRowModel(Base):
    __tablename__ = "data_rows"
    __table_args__ = (
        Index("ix_data_rows_table_row_index", "table_id", "row_index"),
        Index("ix_data_rows_table_display_order", "table_id", "display_order"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    table_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("data_tables.id", ondelete="CASCADE"), nullable=False
    )
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False)
    is_empty: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class DataCellModel(Base):
    __tablename__ = "data_cells"
    __table_args__ = (
        Index("ix_data_cells_table_row_col", "table_id", "row_id", "col_index"),
        UniqueConstraint("row_id", "col_index", name="uq_data_cells_row_col"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    table_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("data_tables.id", ondelete="CASCADE"), nullable=False
    )
    row_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("data_rows.id", ondelete="CASCADE"), nullable=False
    )
    col_index: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    typed_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    value_type: Mapped[str] = mapped_column(String(30), nullable=False, default="EMPTY")
    formula: Mapped[str | None] = mapped_column(Text, nullable=True)
    number_format: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_ref: Mapped[str] = mapped_column(String(180), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class TemplateModel(Base, UUIDTimestampMixin):
    __tablename__ = "templates"
    __table_args__ = (UniqueConstraint("code", "version", name="uq_templates_code_version"),)

    code: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[str] = mapped_column(String(30), nullable=False, default="1.0.0")
    template_type: Mapped[str] = mapped_column(String(40), nullable=False, default="COMPLETO")
    definition_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class HeaderConfigModel(Base, UUIDTimestampMixin):
    __tablename__ = "header_configs"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    is_reusable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class FooterConfigModel(Base, UUIDTimestampMixin):
    __tablename__ = "footer_configs"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    is_reusable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class TableStyleModel(Base, UUIDTimestampMixin):
    __tablename__ = "table_styles"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    style_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    is_reusable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class DocumentModel(Base, UUIDTimestampMixin):
    __tablename__ = "documents"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    template_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("templates.id", ondelete="SET NULL"), nullable=True
    )
    header_config_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("header_configs.id", ondelete="SET NULL"), nullable=True
    )
    footer_config_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("footer_configs.id", ondelete="SET NULL"), nullable=True
    )
    page_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    blocks_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)


class IntegrityReportModel(Base):
    __tablename__ = "integrity_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    import_session_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("import_sessions.id", ondelete="SET NULL"), nullable=True
    )
    source_file_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    original_row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exported_row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    divergence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    divergences_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    authorized_changes_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class ExportJobModel(Base, UUIDTimestampMixin):
    __tablename__ = "export_jobs"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    integrity_report_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("integrity_reports.id", ondelete="SET NULL"), nullable=True
    )
    export_format: Mapped[str] = mapped_column(String(20), nullable=False)
    output_path: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING")
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    options_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class AuditEventModel(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_project_created", "project_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    actor: Mapped[str] = mapped_column(String(120), nullable=False, default="usuario_local")
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    previous_value_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    new_value_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class ApplicationSettingModel(Base):
    __tablename__ = "application_settings"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value_json: Mapped[Any] = mapped_column(JSON, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )
