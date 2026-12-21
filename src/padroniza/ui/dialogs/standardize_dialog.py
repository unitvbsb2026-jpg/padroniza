"""Padronizar um documento existente: ler, revisar e aplicar um modelo/perfil."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from padroniza.core.contracts import DocumentDTO
from padroniza.core.exceptions import PadronizaError
from padroniza.services import StandardizeService, TemplateService
from padroniza.services.standardize_service import (
    DraftParagraph,
    DraftTable,
    StandardizationDraft,
)

_KINDS = {
    "titulo": "Título",
    "secao": "Seção",
    "item": "Item",
    "alinea": "Alínea",
    "anexo": "Anexo",
    "paragrafo": "Parágrafo",
}


class StandardizeDialog(QDialog):
    """Mostra o que foi lido (e o que não pôde ser trazido) antes de criar."""

    def __init__(
        self,
        parent: QWidget | None,
        *,
        project_id: str,
        service: StandardizeService,
        templates: TemplateService,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Padronizar documento existente")
        self.resize(980, 700)
        self._project_id = project_id
        self._service = service
        self._templates = templates
        self._draft: StandardizationDraft | None = None
        self.created: DocumentDTO | None = None

        layout = QVBoxLayout(self)
        intro = QLabel(
            "Escolha um documento <b>DOCX</b>, <b>PDF com texto</b> ou <b>TXT</b>. O texto é "
            "mantido exatamente como está — inclusive a numeração — e ganha o cabeçalho, o "
            "rodapé, a fonte e a página do modelo e do perfil escolhidos. Depois de exportar, "
            "o arquivo é conferido palavra por palavra."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        pick_row = QHBoxLayout()
        self._path = QLineEdit()
        self._path.setReadOnly(True)
        pick = QPushButton("Escolher arquivo…")
        pick.clicked.connect(self._pick)
        pick_row.addWidget(self._path, 1)
        pick_row.addWidget(pick)
        layout.addLayout(pick_row)

        self._summary = QLabel("")
        self._summary.setWordWrap(True)
        layout.addWidget(self._summary)
        self._items = QTableWidget(0, 2)
        self._items.setHorizontalHeaderLabels(["Tipo", "Conteúdo"])
        self._items.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._items.verticalHeader().setVisible(False)
        layout.addWidget(self._items, 1)
        self._warnings = QLabel("")
        self._warnings.setWordWrap(True)
        self._warnings.setStyleSheet("color: #B45309;")
        layout.addWidget(self._warnings)

        form = QFormLayout()
        self._template = QComboBox()
        for t in templates.list_templates():
            if t.table_block_count == 0:
                self._template.addItem(t.name, t.template_id)
        idx = self._template.findData("DOCUMENTO_LIVRE_V1")
        self._template.setCurrentIndex(max(idx, 0))
        form.addRow("Modelo (página, cabeçalho e rodapé):", self._template)
        self._profile = QComboBox()
        self._profile.addItem("Nenhum — usar o do modelo", None)
        for p in templates.list_profiles():
            self._profile.addItem(p.name, p.profile_id)
        form.addRow("Perfil do órgão:", self._profile)
        self._title = QLineEdit()
        form.addRow("Título do documento:", self._title)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        self._create_btn = QPushButton("Criar documento padronizado")
        self._create_btn.setObjectName("PrimaryButton")
        self._create_btn.setEnabled(False)
        self._create_btn.clicked.connect(self._create)
        buttons.addWidget(cancel)
        buttons.addWidget(self._create_btn)
        layout.addLayout(buttons)

    def _pick(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Documento para padronizar",
            "",
            "Documentos (*.docx *.pdf *.txt);;Todos (*.*)",
        )
        if path:
            self.load(Path(path))

    def load(self, path: Path) -> None:
        self._path.setText(str(path))
        try:
            draft = self._service.analyze(path)
        except PadronizaError as exc:
            QMessageBox.critical(self, "Não foi possível ler", str(exc))
            return
        self._draft = draft
        if not self._title.text().strip():
            self._title.setText(f"{path.stem} (padronizado)")
        self._summary.setText(
            f"<b>{draft.paragraph_count}</b> parágrafo(s), <b>{draft.table_count}</b> "
            f"tabela(s), <b>{draft.word_count}</b> palavra(s) lidas de {path.name}."
        )
        self._items.setRowCount(len(draft.items))
        for row, item in enumerate(draft.items):
            if isinstance(item, DraftTable):
                kind = "Tabela"
                text = f"Tabela {item.index}: {item.rows} linha(s), {item.columns} coluna(s)"
            else:
                assert isinstance(item, DraftParagraph)
                kind = _KINDS.get(item.kind, item.kind)
                text = item.text
            self._items.setItem(row, 0, QTableWidgetItem(kind))
            self._items.setItem(row, 1, QTableWidgetItem(text))
        self._items.resizeColumnToContents(0)
        self._warnings.setText(
            "\n".join(f"⚠ {w}" for w in draft.warnings) if draft.warnings else ""
        )
        self._create_btn.setEnabled(True)

    def _create(self) -> None:
        if self._draft is None:
            return
        title = self._title.text().strip()
        if not title:
            QMessageBox.warning(self, "Título", "Informe o título do documento.")
            return
        profile = self._profile.currentData()
        try:
            self.created = self._service.create_document(
                self._project_id,
                self._draft,
                template_id=str(self._template.currentData()),
                title=title,
                profile_id=str(profile) if profile else None,
            )
        except PadronizaError as exc:
            QMessageBox.critical(self, "Não foi possível criar", str(exc))
            return
        self.accept()


__all__ = ["StandardizeDialog"]
