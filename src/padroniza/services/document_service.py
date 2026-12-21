"""Serviço de aplicação do editor documental (Camada C — apresentação).

Opera exclusivamente sobre documentos, blocos, cabeçalho e rodapé. Nunca
altera os dados originais da Camada A nem os de trabalho da Camada B.
"""

from __future__ import annotations

import uuid
from typing import Any

from padroniza.bootstrap import ApplicationContext
from padroniza.core.contracts import (
    BlockType,
    DocumentCreateInput,
    DocumentDTO,
    DocumentUpdateInput,
    TableBlockContentDTO,
    TextBlockContentDTO,
)
from padroniza.core.exceptions import PersistenceError
from padroniza.data import UnitOfWork


class DocumentService:
    """Regras de aplicação para composição de documentos na Camada C."""

    def __init__(self, context: ApplicationContext) -> None:
        self._ctx = context

    def _uow(self) -> UnitOfWork:
        return UnitOfWork(self._ctx.session_factory)

    # ------------------------------------------------------------------ CRUD

    def create_document(
        self,
        project_id: str,
        data: DocumentCreateInput,
    ) -> DocumentDTO:
        with self._uow() as uow:
            model = uow.documents.add_document(
                project_id=project_id,
                title=data.title,
                template_id=data.template_id,
                header_config_id=data.header_config_id,
                footer_config_id=data.footer_config_id,
                page_config=data.page_config,
                blocks=[],
            )
            dto = uow.documents.get_document_dto(model.id)
            uow.commit()
        assert dto is not None
        self._ctx.logger.info(
            "Documento criado | id=%s | projeto=%s | título=%s",
            dto.id,
            project_id,
            dto.title,
        )
        return dto

    def get_document(self, document_id: str) -> DocumentDTO | None:
        with self._uow() as uow:
            return uow.documents.get_document_dto(document_id)

    def list_documents(
        self,
        project_id: str,
        *,
        search: str = "",
    ) -> list[DocumentDTO]:
        with self._uow() as uow:
            return uow.documents.list_documents(project_id, search=search)

    def update_document(
        self,
        document_id: str,
        data: DocumentUpdateInput,
    ) -> DocumentDTO | None:
        with self._uow() as uow:
            dto = uow.documents.update_document(document_id, data)
            uow.commit()
        return dto

    def delete_document(self, document_id: str) -> bool:
        with self._uow() as uow:
            ok = uow.documents.delete_document(document_id)
            uow.commit()
        return ok

    # ------------------------------------------------------------------ blocos

    def add_block(
        self,
        document_id: str,
        block_type: BlockType,
        content: dict[str, Any],
        *,
        order: int | None = None,
        after_block_id: str | None = None,
    ) -> DocumentDTO:
        """Insere um novo bloco no documento (Camada C apenas).

        Com ``after_block_id``, o bloco entra logo depois dele e a ordem é renumerada.
        """
        with self._uow() as uow:
            dto = uow.documents.get_document_dto(document_id)
            if dto is None:
                raise PersistenceError(f"Documento não encontrado: {document_id}")

            blocks = [
                {
                    "id": b.id,  # preserva a identidade dos blocos existentes
                    "block_type": b.block_type.value,
                    "order": b.order,
                    "content": b.content,
                    "is_visible": b.is_visible,
                }
                for b in dto.blocks
            ]

            if order is None:
                max_order = -1
                for b in blocks:
                    ord_val = b.get("order", 0)
                    if isinstance(ord_val, int) and ord_val > max_order:
                        max_order = ord_val
                order = max_order + 1

            new_block = {
                "id": str(uuid.uuid4()),
                "block_type": block_type.value,
                "order": order,
                "content": content,
                "is_visible": True,
            }

            def _get_order(item: dict[str, Any]) -> int:
                val = item.get("order", 0)
                if isinstance(val, int):
                    return val
                return 0

            blocks.sort(key=_get_order)
            anchor = next(
                (i for i, b in enumerate(blocks) if after_block_id and b["id"] == after_block_id),
                None,
            )
            if anchor is not None:
                blocks.insert(anchor + 1, new_block)
                for position, b in enumerate(blocks):
                    b["order"] = position
            else:
                blocks.append(new_block)

            dto = uow.documents.update_document(
                document_id,
                DocumentUpdateInput(title=dto.title),
                blocks=blocks,
            )
            uow.commit()
        assert dto is not None
        return dto

    def update_block(
        self,
        document_id: str,
        block_id: str,
        *,
        block_type: BlockType | None = None,
        content: dict[str, Any] | None = None,
        is_visible: bool | None = None,
        order: int | None = None,
    ) -> DocumentDTO:
        """Atualiza propriedades de um bloco existente."""
        with self._uow() as uow:
            dto = uow.documents.get_document_dto(document_id)
            if dto is None:
                raise PersistenceError(f"Documento não encontrado: {document_id}")

            blocks = [
                {
                    "id": b.id,
                    "block_type": (
                        block_type.value
                        if b.id == block_id and block_type is not None
                        else b.block_type.value
                    ),
                    "order": order if b.id == block_id and order is not None else b.order,
                    "content": content if b.id == block_id and content is not None else b.content,
                    "is_visible": (
                        is_visible if b.id == block_id and is_visible is not None else b.is_visible
                    ),
                }
                for b in dto.blocks
            ]

            def _get_order(item: dict[str, Any]) -> int:
                val = item.get("order", 0)
                if isinstance(val, int):
                    return val
                return 0

            blocks.sort(key=_get_order)

            dto = uow.documents.update_document(
                document_id,
                DocumentUpdateInput(title=dto.title),
                blocks=blocks,
            )
            uow.commit()
        assert dto is not None
        return dto

    def remove_block(self, document_id: str, block_id: str) -> bool:
        """Remove um bloco do documento."""
        with self._uow() as uow:
            dto = uow.documents.get_document_dto(document_id)
            if dto is None:
                return False
            blocks = [
                {
                    "id": b.id,
                    "block_type": b.block_type.value,
                    "order": b.order,
                    "content": b.content,
                    "is_visible": b.is_visible,
                }
                for b in dto.blocks
                if b.id != block_id
            ]

            def _get_order(item: dict[str, Any]) -> int:
                val = item.get("order", 0)
                if isinstance(val, int):
                    return val
                return 0

            blocks.sort(key=_get_order)
            ok = (
                uow.documents.update_document(
                    document_id,
                    DocumentUpdateInput(title=dto.title),
                    blocks=blocks,
                )
                is not None
            )
            uow.commit()
        return ok

    def reorder_blocks(
        self,
        document_id: str,
        ordered_block_ids: list[str],
    ) -> DocumentDTO | None:
        """Reordena blocos conforme a lista de IDs informada."""
        with self._uow() as uow:
            dto = uow.documents.reorder_blocks(document_id, ordered_block_ids)
            uow.commit()
        return dto

    # ------------------------------------------------------------------ conveniência

    def add_table_block(
        self,
        document_id: str,
        table_id: str,
        *,
        order: int | None = None,
        visible_columns: list[int] | None = None,
        column_labels: dict[int, str] | None = None,
        column_widths_mm: dict[int, float] | None = None,
        font_size_pt: float = 9.0,
        header_background: str | None = None,
        zebra_striping: bool = True,
    ) -> DocumentDTO:
        """Adiciona um bloco de tabela referenciando a Camada B."""
        content = TableBlockContentDTO(
            table_id=table_id,
            visible_columns=visible_columns,
            column_labels=column_labels or {},
            column_widths_mm=column_widths_mm or {},
            font_size_pt=font_size_pt,
            header_background=header_background,
            zebra_striping=zebra_striping,
        ).model_dump(mode="json")
        return self.add_block(
            document_id,
            BlockType.TABLE,
            content,
            order=order,
        )

    def add_text_block(
        self,
        document_id: str,
        text: str = "",
        *,
        order: int | None = None,
        align: str = "left",
        font_size_pt: float = 11.0,
        bold: bool = False,
        italic: bool = False,
    ) -> DocumentDTO:
        """Adiciona um bloco de texto livre."""
        content = TextBlockContentDTO(
            text=text,
            align=align,
            font_size_pt=font_size_pt,
            bold=bold,
            italic=italic,
        ).model_dump(mode="json")
        return self.add_block(
            document_id,
            BlockType.TEXT,
            content,
            order=order,
        )


__all__ = ["DocumentService"]
