"""Página de Histórico exibindo a trilha imutável ``audit_events`` do SQLite."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from padroniza.services import ProjectService
from padroniza.ui.pages.base_page import BasePage


class HistoryPage(BasePage):
    """Lista eventos reais registrados em modo append-only no banco local."""

    page_id = "history"
    page_title = "Histórico"

    def __init__(self, project_service: ProjectService) -> None:
        super().__init__()
        self._service = project_service

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Histórico")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Trilha imutável (append-only) de criação/edição de projetos, backups e operações."
        )
        subtitle.setObjectName("PageSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)

        refresh_btn = QPushButton("Atualizar")
        refresh_btn.setObjectName("SecondaryButton")
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.clicked.connect(self.refresh)
        header.addWidget(refresh_btn)
        layout.addLayout(header)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(["Data/Hora", "Ação", "Entidade", "Ator", "Detalhes"])
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        for col in (0, 1, 2, 3):
            self._table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self._table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self._table, 1)

        self._count_label = QLabel("0 evento(s)")
        self._count_label.setObjectName("MutedText")
        layout.addWidget(self._count_label)

        self.refresh()

    def refresh(self) -> None:
        events = self._service.list_audit_events(limit=250)
        self._table.setRowCount(len(events))
        for r, evt in enumerate(events):
            values = (
                evt.created_at.strftime("%d/%m/%Y %H:%M:%S"),
                evt.action,
                evt.entity_type,
                evt.actor,
                evt.reason,
            )
            for c, text in enumerate(values):
                self._table.setItem(r, c, QTableWidgetItem(text))
        self._count_label.setText(f"{len(events)} evento(s)")
