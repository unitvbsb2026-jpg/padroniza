"""Base declarativa SQLAlchemy 2 e utilitários de colunas comuns."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import DateTime, MetaData, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Convenção de nomes consistente para migrações Alembic confiáveis em SQLite.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def generate_uuid() -> str:
    """Gera UUID4 textual de 36 caracteres compatível com SQLite e PostgreSQL."""
    return str(uuid4())


def utc_now() -> datetime:
    """Retorna timestamp UTC atual com timezone explícito."""
    return datetime.now(tz=UTC)


class Base(DeclarativeBase):
    """Base ORM de todas as entidades persistidas do PADRONIZA."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UUIDTimestampMixin:
    """Chave primária UUID e timestamps de criação/atualização."""

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )
