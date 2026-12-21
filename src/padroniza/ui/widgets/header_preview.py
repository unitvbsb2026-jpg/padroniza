"""Pré-visualização do cabeçalho e do rodapé (desenhados pelo mesmo motor do PDF)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

from padroniza.core.contracts import BlockDTO, BlockType, DocumentDTO, PageConfigDTO
from padroniza.core.exceptions import PadronizaError


def render_frame_pixmap(
    header: dict[str, Any] | None,
    footer: dict[str, Any] | None,
    *,
    font_family: str = "Arial",
    width_px: int = 620,
) -> QPixmap:
    """Desenha uma página com cabeçalho, um parágrafo de exemplo e rodapé."""
    import pymupdf

    from padroniza.exporters.pdf_exporter import PdfRenderer
    from padroniza.rendering import LayoutEngine, resolve_fonts

    now = datetime.now(tz=UTC)
    blocks: list[BlockDTO] = []
    if header is not None:
        blocks.append(BlockDTO(id="h", block_type=BlockType.HEADER, order=0, content=header))
    blocks.append(
        BlockDTO(
            id="t",
            block_type=BlockType.TEXT,
            order=1,
            content={
                "text": "Texto do documento (exemplo de pré-visualização).",
                "align": "center",
                "font_size_pt": 11.0,
            },
        )
    )
    if footer is not None:
        blocks.append(BlockDTO(id="f", block_type=BlockType.FOOTER, order=2, content=footer))
    config = PageConfigDTO(
        margin_top_mm=20.0,
        margin_bottom_mm=18.0,
        margin_left_mm=25.0,
        margin_right_mm=20.0,
        header_distance_mm=10.0,
        footer_distance_mm=8.0,
        font_family=font_family or "Arial",
    )
    document = DocumentDTO(
        id="preview",
        project_id="preview",
        title="Pré-visualização",
        page_config=config,
        blocks=blocks,
        created_at=now,
        updated_at=now,
    )
    fonts = resolve_fonts(config.font_family)
    pages = LayoutEngine(config, fonts=fonts).paginate(document)
    content = PdfRenderer(fonts).render(pages, title="Pré-visualização")
    with pymupdf.open(stream=content, filetype="pdf") as pdf:
        page = pdf[0]
        zoom = width_px / page.rect.width
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
        return QPixmap.fromImage(image.copy())


class FramePreview(QLabel):
    """Rótulo que mostra a pré-visualização (ou a mensagem de erro, se houver)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.setMinimumWidth(340)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet("background: #FFFFFF; border: 1px solid #C8C8C8; color: #A00;")
        self.setWordWrap(True)

    def show_frame(
        self, header: dict[str, Any] | None, footer: dict[str, Any] | None, font: str
    ) -> None:
        try:
            pixmap = render_frame_pixmap(
                header, footer, font_family=font, width_px=max(self.width() - 8, 320)
            )
        except (PadronizaError, ValueError, OSError) as exc:
            self.setPixmap(QPixmap())
            self.setText(f"Não foi possível desenhar: {exc}")
            return
        self.setText("")
        self.setPixmap(pixmap)


__all__ = ["FramePreview", "render_frame_pixmap"]
