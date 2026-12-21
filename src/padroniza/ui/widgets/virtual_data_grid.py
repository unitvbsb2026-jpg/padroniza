"""Grade virtual paginada baseada em QTableView + QAbstractTableModel.

Evita carregar dezenas/centenas de milhares de registros na memória da UI e
sinaliza visualmente células vazias, linhas duplicadas e células editadas.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from padroniza.core.contracts import TablePageSliceDTO, TableRowSliceDTO
from padroniza.ui.themes import ThemePalette

_PAGE_SIZE = 100


class _PagedTableModel(QAbstractTableModel):
    """Modelo Qt somente leitura exibindo uma janela paginada de ``TableRowSliceDTO``."""

    def __init__(self, palette: ThemePalette) -> None:
        super().__init__()
        self._palette = palette
        self._headers: list[str] = []
        self._rows: list[TableRowSliceDTO] = []

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        if self._rows:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self._rows) - 1, max(len(self._headers) - 1, 0)),
            )

    def load_page(self, page: TablePageSliceDTO) -> None:
        self.beginResetModel()
        self._headers = list(page.headers)
        self._rows = list(page.rows)
        self.endResetModel()

    def clear(self) -> None:
        self.beginResetModel()
        self._headers = []
        self._rows = []
        self.endResetModel()

    def row_at(self, index: int) -> TableRowSliceDTO | None:
        return self._rows[index] if 0 <= index < len(self._rows) else None

    def header_at(self, index: int) -> str:
        return self._headers[index] if 0 <= index < len(self._headers) else ""

    def rowCount(  # noqa: N802
        self,
        parent: QModelIndex | QPersistentModelIndex = QModelIndex(),  # noqa: B008
    ) -> int:
        if parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(  # noqa: N802
        self,
        parent: QModelIndex | QPersistentModelIndex = QModelIndex(),  # noqa: B008
    ) -> int:
        if parent.isValid():
            return 0
        return len(self._headers)

    def headerData(  # noqa: N802
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self._headers):
            return self._headers[section]
        if orientation == Qt.Orientation.Vertical and 0 <= section < len(self._rows):
            return str(self._rows[section].row_index + 1)
        return None

    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if not index.isValid():
            return None
        row = self._rows[index.row()]
        if index.column() >= len(row.cells):
            return None
        cell = row.cells[index.column()]

        if role == Qt.ItemDataRole.DisplayRole:
            return "[vazio]" if cell.is_empty else cell.display_text
        if role == Qt.ItemDataRole.ToolTipRole:
            extra = f"Tipo: {cell.value_type.value} | Origem: {cell.source_ref}"
            if cell.formula:
                extra += f" | Fórmula: {cell.formula}"
            if row.is_duplicate:
                extra += " | Linha duplicada (preservada)"
            if cell.is_edited:
                extra += " | Editada manualmente"
            return extra
        if role == Qt.ItemDataRole.ForegroundRole and cell.is_empty:
            return QBrush(QColor(self._palette.text_muted))
        if role == Qt.ItemDataRole.BackgroundRole:
            if cell.is_edited:
                return QBrush(QColor(self._palette.status_info_bg))
            if row.is_duplicate:
                return QBrush(QColor(self._palette.status_warning_bg))
        return None


class VirtualDataGrid(QWidget):
    """Componente reutilizável com busca e navegação por páginas."""

    def __init__(
        self,
        palette: ThemePalette,
        *,
        on_fetch_page: object,
        on_edit_cell: Callable[[str, TableRowSliceDTO, int, str], None] | None = None,
    ) -> None:
        super().__init__()
        self._on_edit_cell = on_edit_cell
        self._palette = palette
        self._on_fetch_page = on_fetch_page  # Callable[[int, int, str], TablePageSliceDTO]
        self._table_id: str | None = None
        self._offset = 0
        self._total = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        toolbar = QHBoxLayout()
        self._search = QLineEdit()
        self._search.setPlaceholderText("Pesquisar na tabela (não altera os dados)...")
        self._search.returnPressed.connect(self._reset_and_load)
        toolbar.addWidget(self._search, 1)

        search_btn = QPushButton("Filtrar")
        search_btn.setObjectName("SecondaryButton")
        search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        search_btn.clicked.connect(self._reset_and_load)
        toolbar.addWidget(search_btn)

        if on_edit_cell is not None:
            self._edit_btn = QPushButton("Corrigir célula…")
            self._edit_btn.setObjectName("SecondaryButton")
            self._edit_btn.setToolTip(
                "Correção autorizada na Camada B: exige motivo e fica registrada na auditoria."
            )
            self._edit_btn.clicked.connect(self._request_edit)
            toolbar.addWidget(self._edit_btn)

        self._info = QLabel("Nenhuma tabela carregada.")
        self._info.setObjectName("MutedText")
        toolbar.addWidget(self._info)
        layout.addLayout(toolbar)

        self._model = _PagedTableModel(palette)
        self._view = QTableView()
        self._view.setModel(self._model)
        self._view.setAlternatingRowColors(True)
        self._view.setSortingEnabled(False)  # Nunca reordena silenciosamente
        self._view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._view.horizontalHeader().setDefaultSectionSize(150)
        if on_edit_cell is not None:
            self._view.doubleClicked.connect(lambda _i: self._request_edit())
        layout.addWidget(self._view, 1)

        pager = QHBoxLayout()
        self._prev_btn = QPushButton("Anterior")
        self._prev_btn.setObjectName("SecondaryButton")
        self._prev_btn.clicked.connect(self._prev_page)
        self._next_btn = QPushButton("Próxima")
        self._next_btn.setObjectName("SecondaryButton")
        self._next_btn.clicked.connect(self._next_page)
        self._page_label = QLabel("Página 0 de 0")
        self._page_label.setObjectName("MutedText")

        pager.addWidget(self._prev_btn)
        pager.addWidget(self._next_btn)
        pager.addWidget(self._page_label, 1)
        legend = QLabel(
            "Amarelo: linha duplicada preservada | Azul: editada | [vazio]: célula vazia"
        )
        legend.setObjectName("MutedText")
        pager.addWidget(legend)
        layout.addLayout(pager)
        self._update_pager()

    def _request_edit(self) -> None:
        if self._on_edit_cell is None or self._table_id is None:
            return
        index = self._view.currentIndex()
        row = self._model.row_at(index.row()) if index.isValid() else None
        if row is None:
            return
        self._on_edit_cell(
            self._table_id, row, index.column(), self._model.header_at(index.column())
        )

    def reload(self) -> None:
        """Recarrega a página atual (após uma correção autorizada)."""
        if self._table_id is not None:
            self._fetch_current()

    def load_table(self, table_id: str) -> None:
        self._table_id = table_id
        self._offset = 0
        self._search.clear()
        self._fetch_current()

    def load_static_page(self, page: TablePageSliceDTO) -> None:
        """Exibe uma pré-visualização em memória (antes da gravação no banco)."""
        self._table_id = None
        self._offset = page.offset
        self._total = page.total_rows
        self._model.load_page(page)
        self._info.setText(f"{page.table_name} — {page.total_rows} linha(s) (pré-visualização)")
        self._update_pager()

    def clear(self) -> None:
        self._table_id = None
        self._offset = 0
        self._total = 0
        self._model.clear()
        self._info.setText("Nenhuma tabela carregada.")
        self._update_pager()

    def _reset_and_load(self) -> None:
        self._offset = 0
        self._fetch_current()

    def _fetch_current(self) -> None:
        if self._table_id is None or not callable(self._on_fetch_page):
            return
        page: TablePageSliceDTO = self._on_fetch_page(
            self._table_id,
            self._offset,
            _PAGE_SIZE,
            self._search.text(),
        )
        self._total = page.total_rows
        self._model.load_page(page)
        self._info.setText(f"{page.table_name} [{page.layer.value}] — {page.total_rows} linha(s)")
        self._update_pager()

    def _prev_page(self) -> None:
        if self._offset >= _PAGE_SIZE:
            self._offset -= _PAGE_SIZE
            self._fetch_current()

    def _next_page(self) -> None:
        if self._offset + _PAGE_SIZE < self._total:
            self._offset += _PAGE_SIZE
            self._fetch_current()

    def _update_pager(self) -> None:
        total_pages = (self._total + _PAGE_SIZE - 1) // _PAGE_SIZE if self._total > 0 else 0
        current_page = (self._offset // _PAGE_SIZE) + 1 if total_pages > 0 else 0
        self._page_label.setText(f"Página {current_page} de {total_pages}")
        self._prev_btn.setEnabled(self._table_id is not None and self._offset > 0)
        self._next_btn.setEnabled(
            self._table_id is not None and self._offset + _PAGE_SIZE < self._total
        )

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._model.set_palette(palette)
