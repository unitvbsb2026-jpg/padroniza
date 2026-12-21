"""Repositório de documentos e blocos da Camada C (apresentação)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from padroniza.core.contracts import (
    BlockDTO,
    BlockType,
    DocumentDTO,
    PageConfigDTO,
)
from padroniza.data.models import DocumentModel


class DocumentRepository:
    """Persistência de documentos compostos na Camada C (sem tocar A ou B)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add_document(
        self,
        *,
        project_id: str,
        title: str,
        template_id: str | None = None,
        header_config_id: str | None = None,
        footer_config_id: str | None = None,
        page_config: PageConfigDTO | None = None,
        blocks: list[dict[str, Any]] | None = None,
    ) -> DocumentModel:
        """Cria um novo documento vinculado ao projeto."""
        model = DocumentModel(
            project_id=project_id,
            title=title,
            template_id=template_id,
            header_config_id=header_config_id,
            footer_config_id=footer_config_id,
            page_config_json=(page_config or PageConfigDTO()).model_dump(mode="json"),
            blocks_json=blocks or [],
        )
        self._session.add(model)
        self._session.flush()
        return model

    def get_document(self, document_id: str) -> DocumentModel | None:
        return self._session.get(DocumentModel, document_id)

    def get_document_dto(self, document_id: str) -> DocumentDTO | None:
        model = self.get_document(document_id)
        if model is None:
            return None
        return self._to_dto(model)

    def list_documents(
        self,
        project_id: str,
        *,
        search: str = "",
    ) -> list[DocumentDTO]:
        stmt = (
            select(DocumentModel)
            .where(DocumentModel.project_id == project_id)
            .order_by(DocumentModel.updated_at.desc())
        )
        cleaned = search.strip()
        if cleaned:
            pattern = f"%{cleaned}%"
            stmt = stmt.where(DocumentModel.title.ilike(pattern))
        models = self._session.scalars(stmt).all()
        return [self._to_dto(m) for m in models]

    def update_document(
        self,
        document_id: str,
        data: Any,
        blocks: list[dict[str, Any]] | None = None,
    ) -> DocumentDTO | None:
        model = self.get_document(document_id)
        if model is None:
            return None

        if data.title is not None:
            model.title = data.title.strip()
        if data.template_id is not None:
            model.template_id = data.template_id
        if data.header_config_id is not None:
            model.header_config_id = data.header_config_id
        if data.footer_config_id is not None:
            model.footer_config_id = data.footer_config_id
        if data.page_config is not None:
            model.page_config_json = data.page_config.model_dump(mode="json")
        if blocks is not None:
            model.blocks_json = blocks

        self._session.flush()
        return self._to_dto(model)

    def reorder_blocks(
        self,
        document_id: str,
        ordered_block_ids: list[str],
    ) -> DocumentDTO | None:
        """Reordena os blocos do documento conforme a lista de IDs informada."""
        model = self.get_document(document_id)
        if model is None:
            return None

        blocks = list(model.blocks_json or [])
        id_to_block = {str(b.get("id")): b for b in blocks if b.get("id")}
        ordered_blocks = [id_to_block[bid] for bid in ordered_block_ids if bid in id_to_block]
        remaining = [b for b in blocks if str(b.get("id")) not in set(ordered_block_ids)]
        # A ordem de exibição vem do campo "order": renumera para refletir a nova sequência.
        model.blocks_json = [
            {**block, "order": position}
            for position, block in enumerate(ordered_blocks + remaining)
        ]
        self._session.flush()
        return self._to_dto(model)

    def delete_document(self, document_id: str) -> bool:
        model = self.get_document(document_id)
        if model is None:
            return False
        self._session.delete(model)
        self._session.flush()
        return True

    def count_documents(self, project_id: str) -> int:
        return int(
            self._session.scalar(
                select(func.count(DocumentModel.id)).where(DocumentModel.project_id == project_id)
            )
            or 0
        )

    # ------------------------------------------------------------------ helpers

    def _to_dto(self, model: DocumentModel) -> DocumentDTO:
        blocks: list[BlockDTO] = []
        for b in model.blocks_json or []:
            blocks.append(
                BlockDTO(
                    id=str(b.get("id", "")),
                    block_type=BlockType(b.get("block_type", BlockType.TEXT.value)),
                    order=int(b.get("order", 0)),
                    content=b.get("content", {}),
                    is_visible=bool(b.get("is_visible", True)),
                )
            )
        return DocumentDTO(
            id=model.id,
            project_id=model.project_id,
            title=model.title,
            template_id=model.template_id,
            header_config_id=model.header_config_id,
            footer_config_id=model.footer_config_id,
            page_config=PageConfigDTO(**model.page_config_json or {}),
            blocks=blocks,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )


__all__ = ["DocumentRepository"]
