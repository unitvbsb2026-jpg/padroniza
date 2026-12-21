"""Página da biblioteca de modelos e dos perfis de órgão."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from padroniza.core.exceptions import PadronizaError
from padroniza.services import TemplateService
from padroniza.ui.pages.base_page import BasePage


class TemplatesPage(BasePage):
    page_id = "templates"
    page_title = "Modelos"

    def __init__(self, template_service: TemplateService) -> None:
        super().__init__()
        self._service = template_service

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        title = QLabel("Modelos e perfis")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Modelos definem o tipo de documento (edital, resultado, convocação, portaria…). "
            "Perfis guardam a identidade de cada órgão — cabeçalho, logotipos, rodapé e "
            "fonte — e podem ser combinados com qualquer modelo."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        tabs = QTabWidget()
        layout.addWidget(tabs, 1)

        templates_tab = QWidget()
        t_layout = QVBoxLayout(templates_tab)
        header = QHBoxLayout()
        header.addWidget(
            QLabel('Use "Novo a partir de modelo" no Editor documental para criar documentos.'),
            1,
        )
        for label, slot in (
            ("Importar…", self._import),
            ("Exportar…", self._export),
            ("Excluir", self._delete),
        ):
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(slot)
            header.addWidget(btn)
        t_layout.addLayout(header)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(
            ["Identificador", "Nome", "Versão", "Origem", "Descrição"]
        )
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        t_layout.addWidget(self._table, 1)
        tabs.addTab(templates_tab, "Modelos de documento")

        profiles_tab = QWidget()
        p_layout = QVBoxLayout(profiles_tab)
        p_header = QHBoxLayout()
        p_header.addWidget(
            QLabel("Cadastre uma vez o cabeçalho, os logotipos e o rodapé de cada órgão."), 1
        )
        for label, slot in (
            ("Novo perfil…", self._new_profile),
            ("Criar a partir de um DOCX ou PDF publicado…", self._profile_from_docx),
            ("Editar…", self._edit_profile),
            ("Excluir", self._delete_profile),
        ):
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(slot)
            p_header.addWidget(btn)
        p_layout.addLayout(p_header)
        self._profiles = QTableWidget(0, 4)
        self._profiles.setHorizontalHeaderLabels(["Perfil", "Cabeçalho", "Fonte", "Identificador"])
        self._profiles.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._profiles.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._profiles.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._profiles.verticalHeader().setVisible(False)
        self._profiles.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._profiles.doubleClicked.connect(lambda _i: self._edit_profile())
        p_layout.addWidget(self._profiles, 1)
        tabs.addTab(profiles_tab, "Perfis de órgão")

    def refresh(self) -> None:
        templates = self._service.list_templates()
        self._table.setRowCount(len(templates))
        for row, t in enumerate(templates):
            values = [
                t.template_id,
                t.name,
                str(t.version),
                "Embutido" if t.is_builtin else "Usuário",
                t.description,
            ]
            for col, value in enumerate(values):
                self._table.setItem(row, col, QTableWidgetItem(value))
        for col in range(4):
            self._table.resizeColumnToContents(col)
        layouts = {
            "brasao_centro": "Brasão centralizado",
            "laterais": "Logotipos nas laterais",
            "esquerda": "Logotipo à esquerda",
            "somente_texto": "Somente texto",
        }
        profiles = self._service.list_profiles()
        self._profiles.setRowCount(len(profiles))
        for row, p in enumerate(profiles):
            values = [
                p.name,
                layouts.get(p.header_layout.value, p.header_layout.value),
                p.font_family or "—",
                p.profile_id,
            ]
            for col, value in enumerate(values):
                self._profiles.setItem(row, col, QTableWidgetItem(value))

    # -------------------------------------------------------------- profiles

    def _selected_profile(self) -> str | None:
        row = self._profiles.currentRow()
        item = self._profiles.item(row, 3) if row >= 0 else None
        return item.text() if item else None

    def _new_profile(self) -> None:
        from padroniza.ui.dialogs.profile_dialog import ProfileDialog

        if ProfileDialog(self, self._service).exec():
            self.refresh()

    def _edit_profile(self) -> None:
        from padroniza.ui.dialogs.profile_dialog import ProfileDialog

        profile_id = self._selected_profile()
        if not profile_id:
            QMessageBox.information(self, "Perfis", "Selecione um perfil.")
            return
        try:
            profile = self._service.get_profile(profile_id)
        except PadronizaError as exc:
            QMessageBox.critical(self, "Perfil", str(exc))
            return
        if ProfileDialog(self, self._service, profile).exec():
            self.refresh()

    def _profile_from_docx(self) -> None:
        from padroniza.ui.dialogs.profile_dialog import ProfileDialog

        path, _ = QFileDialog.getOpenFileName(
            self, "Documento já publicado", "", "Documentos (*.docx *.pdf)"
        )
        if not path:
            return
        try:
            draft = self._service.profile_from_reference(Path(path))
        except PadronizaError as exc:
            QMessageBox.critical(self, "Perfil", str(exc))
            return
        dialog = ProfileDialog(self, self._service, draft)
        dialog.setWindowTitle("Novo perfil a partir de documento — confira antes de salvar")
        if dialog.exec():
            self.refresh()

    def _delete_profile(self) -> None:
        profile_id = self._selected_profile()
        if not profile_id:
            return
        answer = QMessageBox.question(
            self,
            "Excluir perfil",
            f"Excluir o perfil {profile_id}? Documentos já criados não são afetados.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            if not self._service.delete_profile(profile_id):
                QMessageBox.information(
                    self, "Excluir", "Perfis prontos não podem ser excluídos (só editados)."
                )
            self.refresh()

    def _selected_id(self) -> str | None:
        row = self._table.currentRow()
        item = self._table.item(row, 0) if row >= 0 else None
        return item.text() if item else None

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Importar modelo", "", "Modelos (*.json)")
        if not path:
            return
        try:
            template = self._service.import_template(Path(path))
        except PadronizaError as exc:
            QMessageBox.critical(self, "Modelo inválido", str(exc))
            return
        self.refresh()
        QMessageBox.information(
            self, "Modelo importado", f"{template.name} (v{template.version}) importado."
        )

    def _export(self) -> None:
        template_id = self._selected_id()
        if not template_id:
            QMessageBox.information(self, "Exportar", "Selecione um modelo.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Exportar modelo", f"{template_id}.json", "Modelos (*.json)"
        )
        if path:
            try:
                self._service.export_template(template_id, Path(path))
            except PadronizaError as exc:
                QMessageBox.critical(self, "Erro", str(exc))

    def _delete(self) -> None:
        template_id = self._selected_id()
        if not template_id:
            return
        answer = QMessageBox.question(
            self,
            "Excluir modelo",
            f"Excluir o modelo {template_id}? Documentos já criados não são afetados.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if not self._service.delete_template(template_id):
            QMessageBox.information(self, "Excluir", "Modelos embutidos não podem ser excluídos.")
        self.refresh()


__all__ = ["TemplatesPage"]
