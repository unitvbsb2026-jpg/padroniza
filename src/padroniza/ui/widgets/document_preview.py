"""Widget de preview: exibe as páginas do PDF real gerado pelo exportador.

O preview não tem desenho próprio: ele rasteriza (via PyMuPDF) exatamente o PDF
que seria exportado, garantindo que o usuário veja o mesmo resultado publicado.
"""

from __future__ import annotations

import pymupdf
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap, QResizeEvent
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

_FIT_WIDTH = -1.0
_ZOOM_LEVELS: tuple[tuple[str, float], ...] = (
    ("Ajustar à largura", _FIT_WIDTH),
    ("50%", 0.5),
    ("75%", 0.75),
    ("100%", 1.0),
    ("125%", 1.25),
    ("150%", 1.5),
)


class DocumentPreview(QWidget):
    """Visualizador paginado de um PDF em memória, com navegação e zoom."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pdf: pymupdf.Document | None = None
        self._page_index = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        toolbar = QHBoxLayout()
        self._first_btn = QPushButton("⏮")
        self._first_btn.setToolTip("Primeira página")
        self._first_btn.clicked.connect(lambda: self.go_to_page(0))
        self._last_btn = QPushButton("⏭")
        self._last_btn.setToolTip("Última página")
        self._last_btn.clicked.connect(lambda: self.go_to_page(self.page_count - 1))
        self._prev_btn = QPushButton("◀ Anterior")
        self._prev_btn.clicked.connect(lambda: self.go_to_page(self._page_index - 1))
        self._next_btn = QPushButton("Próxima ▶")
        self._next_btn.clicked.connect(lambda: self.go_to_page(self._page_index + 1))
        self._page_lbl = QLabel("")
        self._page_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._zoom_combo = QComboBox()
        for label, factor in _ZOOM_LEVELS:
            self._zoom_combo.addItem(label, factor)
        self._zoom_combo.setCurrentIndex(0)
        self._zoom_combo.currentIndexChanged.connect(lambda _i: self._render_current())
        toolbar.addWidget(self._first_btn)
        toolbar.addWidget(self._prev_btn)
        toolbar.addWidget(self._page_lbl, 1)
        toolbar.addWidget(self._next_btn)
        toolbar.addWidget(self._last_btn)
        toolbar.addWidget(self._zoom_combo)
        layout.addLayout(toolbar)

        self._image_lbl = QLabel()
        self._image_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_lbl.setWordWrap(True)
        scroll = self._scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        scroll.setWidget(self._image_lbl)
        layout.addWidget(scroll, 1)

        self.show_message("Selecione um documento para visualização.")

    # ------------------------------------------------------------- public API

    @property
    def page_count(self) -> int:
        return self._pdf.page_count if self._pdf is not None else 0

    @property
    def current_page(self) -> int:
        """Página exibida (1-based); 0 quando não há documento."""
        return self._page_index + 1 if self._pdf is not None else 0

    def show_message(self, message: str) -> None:
        """Limpa o preview e exibe uma mensagem (estado vazio, erro, carregando)."""
        self._close_pdf()
        self._image_lbl.setPixmap(QPixmap())
        self._image_lbl.setText(message)
        self._page_lbl.setText("")
        self._update_buttons()

    def show_pdf(self, pdf_bytes: bytes) -> None:
        """Carrega um PDF em memória e exibe a primeira página."""
        self._close_pdf()
        self._pdf = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        self._page_index = 0
        self._render_current()

    def go_to_page(self, index: int) -> None:
        if self._pdf is None or not 0 <= index < self._pdf.page_count:
            return
        self._page_index = index
        self._render_current()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - API do Qt
        super().resizeEvent(event)
        if self._pdf is not None and self._zoom_combo.currentData() == _FIT_WIDTH:
            self._render_current()

    # --------------------------------------------------------------- helpers

    def _close_pdf(self) -> None:
        if self._pdf is not None:
            self._pdf.close()
        self._pdf = None
        self._page_index = 0

    def _render_current(self) -> None:
        if self._pdf is None:
            return
        zoom = float(self._zoom_combo.currentData() or 1.0)
        page = self._pdf[self._page_index]
        if zoom == _FIT_WIDTH:
            available = max(self._scroll.viewport().width() - 24, 200)
            zoom = available / (page.rect.width * 96 / 72)
        # 96 dpi / 72 pt para que 100% corresponda ao tamanho real em tela.
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom * 96 / 72, zoom * 96 / 72), alpha=False)
        image = QImage(
            pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888
        ).copy()
        self._image_lbl.setText("")
        self._image_lbl.setPixmap(QPixmap.fromImage(image))
        self._page_lbl.setText(f"Página {self._page_index + 1} de {self._pdf.page_count}")
        self._update_buttons()

    def _update_buttons(self) -> None:
        has_pdf = self._pdf is not None
        self._prev_btn.setEnabled(has_pdf and self._page_index > 0)
        self._first_btn.setEnabled(has_pdf and self._page_index > 0)
        self._next_btn.setEnabled(has_pdf and self._page_index + 1 < self.page_count)
        self._last_btn.setEnabled(has_pdf and self._page_index + 1 < self.page_count)
        self._zoom_combo.setEnabled(has_pdf)


__all__ = ["DocumentPreview"]
