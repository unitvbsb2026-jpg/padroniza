"""Página real de gerenciamento de projetos conectada ao SQLite."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from padroniza.core.contracts import ProjectDTO, ProjectStatus, ProjectUpdateInput
from padroniza.core.exceptions import PadronizaError
from padroniza.services import ProjectService
from padroniza.ui.dialogs import ProjectDialog
from padroniza.ui.pages.base_page import BasePage
from padroniza.ui.themes import ThemePalette


class ProjectsPage(BasePage):
    """CRUD completo, duplicação, arquivamento, backup e restauração de projetos."""

    page_id = "projects"
    page_title = "Projetos"

    def __init__(
        self,
        project_service: ProjectService,
        backups_dir: Path,
        palette: ThemePalette,
        *,
        on_project_opened: Callable[[ProjectDTO | None], None],
        on_data_changed: Callable[[], None],
    ) -> None:
        super().__init__()
        self._service = project_service
        self._backups_dir = backups_dir
        self._palette = palette
        self._on_project_opened = on_project_opened
        self._on_data_changed = on_data_changed
        self._rows: list[ProjectDTO] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        # Cabeçalho
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Projetos")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Crie, edite, duplique, arquive e faça backup de projetos. "
            "Excluir um projeto preserva arquivos originais compartilhados."
        )
        subtitle.setObjectName("PageSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)

        new_btn = QPushButton("Novo projeto")
        new_btn.setObjectName("PrimaryButton")
        new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_btn.clicked.connect(self._create_project)
        header.addWidget(new_btn)
        layout.addLayout(header)

        # Barra de pesquisa e backup
        toolbar = QFrame()
        toolbar.setObjectName("SectionCard")
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(14, 10, 14, 10)
        tb_layout.setSpacing(10)

        self._search = QLineEdit()
        self._search.setPlaceholderText("Pesquisar por nome, instituição, edital ou responsável...")
        self._search.textChanged.connect(self.refresh)
        tb_layout.addWidget(self._search, 1)

        self._show_archived = QCheckBox("Mostrar arquivados")
        self._show_archived.setChecked(True)
        self._show_archived.toggled.connect(self.refresh)
        tb_layout.addWidget(self._show_archived)

        backup_btn = QPushButton("Backup")
        backup_btn.setObjectName("SecondaryButton")
        backup_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        backup_btn.clicked.connect(self._create_backup)
        tb_layout.addWidget(backup_btn)

        restore_btn = QPushButton("Restaurar")
        restore_btn.setObjectName("SecondaryButton")
        restore_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        restore_btn.clicked.connect(self._restore_backup)
        tb_layout.addWidget(restore_btn)

        layout.addWidget(toolbar)

        # Tabela de projetos
        self._table = QTableWidget(0, 6)
        self._table.setHorizontalHeaderLabels(
            ["Nome", "Instituição", "Edital", "Status", "Responsável", "Atualizado em"]
        )
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (2, 3, 4, 5):
            self._table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self._table.itemDoubleClicked.connect(lambda _item: self._open_selected())
        self._table.itemSelectionChanged.connect(self._update_action_states)
        layout.addWidget(self._table, 1)

        # Barra de ações do projeto selecionado
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self._btn_open = QPushButton("Abrir")
        self._btn_open.setObjectName("PrimaryButton")
        self._btn_edit = QPushButton("Editar")
        self._btn_edit.setObjectName("SecondaryButton")
        self._btn_duplicate = QPushButton("Duplicar")
        self._btn_duplicate.setObjectName("SecondaryButton")
        self._btn_archive = QPushButton("Arquivar")
        self._btn_archive.setObjectName("SecondaryButton")
        self._btn_delete = QPushButton("Excluir")
        self._btn_delete.setObjectName("SecondaryButton")

        self._btn_open.clicked.connect(self._open_selected)
        self._btn_edit.clicked.connect(self._edit_selected)
        self._btn_duplicate.clicked.connect(self._duplicate_selected)
        self._btn_archive.clicked.connect(self._toggle_archive_selected)
        self._btn_delete.clicked.connect(self._delete_selected)

        for btn in (
            self._btn_open,
            self._btn_edit,
            self._btn_duplicate,
            self._btn_archive,
            self._btn_delete,
        ):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            actions.addWidget(btn)

        actions.addStretch(1)
        self._count_label = QLabel("0 projeto(s)")
        self._count_label.setObjectName("MutedText")
        actions.addWidget(self._count_label)
        layout.addLayout(actions)

        self.refresh()

    def _selected_project(self) -> ProjectDTO | None:
        row = self._table.currentRow()
        if 0 <= row < len(self._rows):
            return self._rows[row]
        return None

    def _update_action_states(self) -> None:
        project = self._selected_project()
        has_sel = project is not None
        for btn in (
            self._btn_open,
            self._btn_edit,
            self._btn_duplicate,
            self._btn_archive,
            self._btn_delete,
        ):
            btn.setEnabled(has_sel)
        if project is not None:
            self._btn_archive.setText(
                "Reabrir" if project.status == ProjectStatus.ARCHIVED else "Arquivar"
            )

    def refresh(self) -> None:
        self._rows = self._service.list_projects(
            search=self._search.text(),
            include_archived=self._show_archived.isChecked(),
        )
        self._table.setRowCount(len(self._rows))
        for r, proj in enumerate(self._rows):
            updated_str = proj.updated_at.strftime("%d/%m/%Y %H:%M")
            values = (
                proj.name,
                proj.institution or "—",
                proj.notice_number or "—",
                "Ativo" if proj.status == ProjectStatus.ACTIVE else "Arquivado",
                proj.responsible or "—",
                updated_str,
            )
            for c, text in enumerate(values):
                self._table.setItem(r, c, QTableWidgetItem(text))

        self._count_label.setText(f"{len(self._rows)} projeto(s)")
        self._update_action_states()

    def _create_project(self) -> None:
        dialog = ProjectDialog(self)
        if dialog.exec() != ProjectDialog.DialogCode.Accepted:
            return
        created = self._service.create_project(dialog.build_input())
        self._on_project_opened(created)
        self._on_data_changed()
        self.refresh()

    def _open_selected(self) -> None:
        project = self._selected_project()
        if project is None:
            return
        self._service.set_last_project_id(project.id)
        self._on_project_opened(project)

    def _edit_selected(self) -> None:
        project = self._selected_project()
        if project is None:
            return
        dialog = ProjectDialog(self, existing=project)
        if dialog.exec() != ProjectDialog.DialogCode.Accepted:
            return
        payload = dialog.build_input()
        updated = self._service.update_project(
            project.id,
            ProjectUpdateInput(**payload.model_dump()),
        )
        self._on_project_opened(updated)
        self._on_data_changed()
        self.refresh()

    def _duplicate_selected(self) -> None:
        project = self._selected_project()
        if project is None:
            return
        self._service.duplicate_project(project.id)
        self._on_data_changed()
        self.refresh()

    def _toggle_archive_selected(self) -> None:
        project = self._selected_project()
        if project is None:
            return
        next_status = (
            ProjectStatus.ACTIVE
            if project.status == ProjectStatus.ARCHIVED
            else ProjectStatus.ARCHIVED
        )
        updated = self._service.set_status(project.id, next_status)
        self._on_project_opened(updated)
        self._on_data_changed()
        self.refresh()

    def _delete_selected(self) -> None:
        project = self._selected_project()
        if project is None:
            return
        reply = QMessageBox.question(
            self,
            "Confirmar exclusão",
            f"Deseja excluir o projeto '{project.name}'?\n\n"
            "Os arquivos originais importados em storage/imports/ serão preservados.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._service.delete_project(project.id)
        last_id = self._service.get_last_project_id()
        current = self._service.get_project(last_id) if last_id else None
        self._on_project_opened(current)
        self._on_data_changed()
        self.refresh()

    def _create_backup(self) -> None:
        try:
            info = self._service.create_backup(label="manual")
        except PadronizaError as exc:
            QMessageBox.critical(self, "Erro no backup", exc.message)
            return
        QMessageBox.information(
            self,
            "Backup concluído",
            f"Backup consistente salvo em:\n{info.path}\n({info.size_bytes} bytes)",
        )
        self._on_data_changed()

    def _restore_backup(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar backup SQLite",
            str(self._backups_dir),
            "Banco SQLite (*.db)",
        )
        if not selected:
            return
        reply = QMessageBox.question(
            self,
            "Confirmar restauração",
            "A restauração substituirá os dados atuais do banco.\n"
            "Um backup de segurança do estado atual será criado automaticamente.\n\n"
            "Deseja continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.restore_backup(Path(selected))
        except PadronizaError as exc:
            QMessageBox.critical(self, "Erro na restauração", exc.message)
            return
        self._on_data_changed()
        self.refresh()
        QMessageBox.information(
            self,
            "Restauração concluída",
            "Banco restaurado com sucesso. Uma cópia prévia de segurança foi salva.",
        )

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
