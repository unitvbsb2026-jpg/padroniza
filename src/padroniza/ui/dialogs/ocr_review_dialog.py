"""Revisão humana do OCR antes da importação.

Mostra a tabela reconhecida com as células coloridas pela confiança e, ao lado,
o recorte da imagem original da célula selecionada. A importação só é liberada
depois que todas as células de baixa confiança foram vistas. Cada correção é
registrada (valor lido → valor corrigido) na trilha de auditoria.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from padroniza.core.contracts import ImportedDataset, ImportedTable
from padroniza.importers.ocr import LOW_CONFIDENCE

_HEADER_ROW = 0  # a primeira linha da grade é o cabeçalho da tabela
_RED = "#F8D7DA"
_AMBER = "#FFF3CD"
_BLUE = "#D6E4FF"
_INK = "#1A1A1A"  # texto escuro sobre os fundos de destaque (legível nos dois temas)
_ORIGINAL_ROLE = Qt.ItemDataRole.UserRole
_CONF_ROLE = Qt.ItemDataRole.UserRole + 1


class OcrReviewDialog(QDialog):
    def __init__(self, parent: QWidget | None, dataset: ImportedDataset) -> None:
        super().__init__(parent)
        self.setWindowTitle("Revisão do OCR — confira antes de importar")
        self.resize(1200, 760)
        self._dataset = dataset
        self._grids: list[QTableWidget] = []
        self._images: list[QImage | None] = []
        self._pending: set[tuple[int, int, int]] = set()
        self.corrections: list[dict[str, Any]] = []

        layout = QVBoxLayout(self)
        intro = QLabel(
            "O texto abaixo foi lido por OCR. <b>Vermelho</b>: confiança baixa (confira "
            "obrigatoriamente); <b>amarelo</b>: confiança média; <b>azul</b>: corrigido por você. "
            "Clique numa célula para ver o trecho original e dê duplo clique para corrigir."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self._tabs = QTabWidget()
        splitter.addWidget(self._tabs)

        side = QWidget()
        side_layout = QVBoxLayout(side)
        side_layout.addWidget(QLabel("<b>Trecho original</b>"))
        self._crop = QLabel("Selecione uma célula.")
        self._crop.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._crop.setMinimumSize(320, 140)
        self._crop.setStyleSheet("background: white; border: 1px solid #CCC;")
        side_layout.addWidget(self._crop)
        self._cell_info = QLabel("")
        self._cell_info.setWordWrap(True)
        side_layout.addWidget(self._cell_info)
        next_btn = QPushButton("Próxima célula duvidosa ▶")
        next_btn.clicked.connect(self._next_doubtful)
        side_layout.addWidget(next_btn)
        side_layout.addStretch(1)
        splitter.addWidget(side)
        splitter.setSizes([820, 360])
        layout.addWidget(splitter, 1)

        footer = QHBoxLayout()
        self._progress = QLabel("")
        footer.addWidget(self._progress, 1)
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        self._confirm = QPushButton("Confirmar revisão e importar")
        self._confirm.setObjectName("PrimaryButton")
        self._confirm.clicked.connect(self._accept)
        footer.addWidget(cancel)
        footer.addWidget(self._confirm)
        layout.addLayout(footer)

        for t_idx, table in enumerate(dataset.tables):
            self._tabs.addTab(self._build_grid(t_idx, table), table.source_name)
        self._update_progress()

    # ------------------------------------------------------------------ build

    def _build_grid(self, t_idx: int, table: ImportedTable) -> QTableWidget:
        image_path = table.metadata.get("ocr_image")
        self._images.append(QImage(str(image_path)) if image_path else None)
        columns = max(len(table.headers), max((len(r) for r in table.rows), default=0))
        grid = QTableWidget(len(table.rows) + 1, columns)
        grid.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        grid.setVerticalHeaderLabels(["Cabeçalho"] + [str(i + 1) for i in range(len(table.rows))])
        grid.setHorizontalHeaderLabels([f"Coluna {c + 1}" for c in range(columns)])
        grid.blockSignals(True)
        for c in range(columns):
            header = table.headers[c] if c < len(table.headers) else ""
            item = QTableWidgetItem(header)
            item.setData(_ORIGINAL_ROLE, header)
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            grid.setItem(_HEADER_ROW, c, item)
        for r, row in enumerate(table.rows, start=1):
            for c in range(columns):
                cell = row[c] if c < len(row) else None
                text = cell.raw_text if cell is not None and cell.raw_text is not None else ""
                item = QTableWidgetItem(text)
                item.setData(_ORIGINAL_ROLE, text)
                conf = cell.extraction_confidence if cell is not None else None
                item.setData(_CONF_ROLE, conf)
                if conf is not None and conf < LOW_CONFIDENCE:
                    item.setBackground(QBrush(QColor(_RED)))
                    item.setForeground(QBrush(QColor(_INK)))
                    self._pending.add((t_idx, r, c))
                elif conf is not None and conf < 0.95:
                    item.setBackground(QBrush(QColor(_AMBER)))
                    item.setForeground(QBrush(QColor(_INK)))
                grid.setItem(r, c, item)
        grid.blockSignals(False)
        grid.resizeColumnsToContents()
        grid.currentCellChanged.connect(lambda r, c, _pr, _pc, t=t_idx: self._on_select(t, r, c))
        grid.itemChanged.connect(lambda item, t=t_idx: self._on_edit(t, item))
        self._grids.append(grid)
        return grid

    # ---------------------------------------------------------------- actions

    def _on_select(self, t_idx: int, row: int, col: int) -> None:
        if row < 0 or col < 0:
            return
        self._pending.discard((t_idx, row, col))
        self._update_progress()
        table = self._dataset.tables[t_idx]
        boxes = table.metadata.get("ocr_boxes") or []
        box = None
        if row < len(boxes) and col < len(boxes[row]):
            box = boxes[row][col]
        image = self._images[t_idx]
        item = self._grids[t_idx].item(row, col)
        conf = item.data(_CONF_ROLE) if item is not None else None
        read = item.data(_ORIGINAL_ROLE) if item is not None else ""
        self._cell_info.setText(
            f"Lido pelo OCR: <b>{read or '(vazio)'}</b><br>"
            f"Confiança: {f'{conf:.0%}' if conf is not None else '—'}"
        )
        if image is None or image.isNull() or not box:
            self._crop.setText("Recorte indisponível.")
            return
        left, top, right, bottom = (int(v) for v in box)
        margin = 6
        crop = image.copy(
            max(left - margin, 0),
            max(top - margin, 0),
            min(right - left + 2 * margin, image.width()),
            min(bottom - top + 2 * margin, image.height()),
        )
        pixmap = QPixmap.fromImage(crop)
        self._crop.setPixmap(
            pixmap.scaled(
                self._crop.width() - 8,
                self._crop.height() - 8,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _on_edit(self, t_idx: int, item: QTableWidgetItem) -> None:
        original = item.data(_ORIGINAL_ROLE)
        if item.text() != original:
            item.setBackground(QBrush(QColor(_BLUE)))
            item.setForeground(QBrush(QColor(_INK)))
        self._update_progress()

    def _next_doubtful(self) -> None:
        if not self._pending:
            return
        t_idx, row, col = sorted(self._pending)[0]
        self._tabs.setCurrentIndex(t_idx)
        grid = self._grids[t_idx]
        grid.setCurrentCell(row, col)
        item = grid.item(row, col)
        if item is not None:
            grid.scrollToItem(item)

    def _update_progress(self) -> None:
        total_low = sum(
            1
            for t_idx, grid in enumerate(self._grids)
            for r in range(1, grid.rowCount())
            for c in range(grid.columnCount())
            if (item := grid.item(r, c)) is not None
            and item.data(_CONF_ROLE) is not None
            and float(item.data(_CONF_ROLE)) < LOW_CONFIDENCE
        )
        pending = len(self._pending)
        self._progress.setText(
            f"Células de baixa confiança conferidas: {total_low - pending} de {total_low}. "
            f"Correções: {len(self._collect())}."
        )
        self._confirm.setEnabled(pending == 0)
        if pending:
            self._confirm.setToolTip("Confira todas as células em vermelho para liberar.")
        else:
            self._confirm.setToolTip("")

    def _collect(self) -> list[dict[str, Any]]:
        fixes: list[dict[str, Any]] = []
        for t_idx, grid in enumerate(self._grids):
            for r in range(grid.rowCount()):
                for c in range(grid.columnCount()):
                    item = grid.item(r, c)
                    if item is None or item.text() == item.data(_ORIGINAL_ROLE):
                        continue
                    fixes.append(
                        {
                            "table": t_idx,
                            "row": r - 1,  # -1 = cabeçalho
                            "col": c,
                            "old": item.data(_ORIGINAL_ROLE),
                            "new": item.text(),
                            "confidence": item.data(_CONF_ROLE),
                        }
                    )
        return fixes

    def _accept(self) -> None:
        self.corrections = self._collect()
        self.accept()


__all__ = ["OcrReviewDialog"]
