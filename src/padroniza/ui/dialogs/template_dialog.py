"""Diálogo "Novo documento a partir de modelo"."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from padroniza.core.contracts import DataLayer, DocumentDTO
from padroniza.core.exceptions import PadronizaError
from padroniza.services import ImportService, TemplateService
from padroniza.templates import DocumentTemplateDTO
from padroniza.ui.widgets.column_picker import ColumnPickerWidget
from padroniza.ui.widgets.row_grouping import MODE_DOCUMENTS, RowGroupingWidget


class NewFromTemplateDialog(QDialog):
    """Escolha do modelo, da tabela (Camada B), das variáveis e dos logotipos."""

    def __init__(
        self,
        parent: QWidget | None,
        *,
        project_id: str,
        template_service: TemplateService,
        import_service: ImportService,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Novo documento a partir de modelo")
        self.setMinimumSize(720, 640)
        self.setModal(True)
        self._project_id = project_id
        self._templates = template_service
        self._imports = import_service
        self._fields: dict[str, QLineEdit | QPlainTextEdit] = {}
        self._logo_edits: dict[str, QLineEdit] = {}
        self._table_combos: list[QComboBox] = []
        self._pickers: list[ColumnPickerWidget] = []
        self._grouping: RowGroupingWidget | None = None
        self.created_many: list[DocumentDTO] = []
        self.created: DocumentDTO | None = None

        layout = QVBoxLayout(self)
        title = QLabel("Criar documento a partir de um modelo")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        top = QFormLayout()
        self._style_combo = QComboBox()
        for label, key in (
            ("Todos", "*"),
            ("IDIB", "IDIB_"),
            ("IDECAN", "IDECAN_"),
            ("Genérico (brasão centralizado)", ""),
            ("Cruzeta/RN", "CRUZETA_"),
            ("Meus modelos", "USER"),
        ):
            self._style_combo.addItem(label, key)
        self._style_combo.currentIndexChanged.connect(self._fill_templates)
        top.addRow("Padrão:", self._style_combo)
        self._template_combo = QComboBox()
        self._template_combo.setMaxVisibleItems(25)
        self._template_combo.currentIndexChanged.connect(self._load_template)
        top.addRow("Modelo:", self._template_combo)
        self._profile_combo = QComboBox()
        self._profile_combo.addItem("Nenhum — cabeçalho e rodapé do próprio modelo", None)
        for profile in self._templates.list_profiles():
            self._profile_combo.addItem(profile.name, profile.profile_id)
        self._profile_combo.setToolTip(
            "O perfil traz o cabeçalho, os logotipos, o rodapé, a fonte e os valores padrão "
            "do órgão. Cadastre perfis na página Modelos."
        )
        self._profile_combo.currentIndexChanged.connect(self._apply_profile_values)
        top.addRow("Perfil do órgão:", self._profile_combo)
        self._description = QLabel("")
        self._description.setWordWrap(True)
        top.addRow("", self._description)
        self._title = QLineEdit()
        self._title.setPlaceholderText("Ex.: Resultado preliminar — Guarda Civil Municipal")
        top.addRow("Título do documento:", self._title)
        layout.addLayout(top)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        layout.addWidget(self._scroll, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        create = QPushButton("Criar documento")
        create.setObjectName("PrimaryButton")
        create.clicked.connect(self._create)
        buttons.addWidget(cancel)
        buttons.addWidget(create)
        layout.addLayout(buttons)

        self._tables = self._imports.list_tables(project_id, layer=DataLayer.WORKING)
        self._fill_templates()

    def _fill_templates(self) -> None:
        """Lista os modelos do padrão escolhido (IDIB, IDECAN, genérico…)."""
        key = str(self._style_combo.currentData())
        self._template_combo.blockSignals(True)
        self._template_combo.clear()
        for template in self._templates.list_templates():
            tid = template.template_id
            if key == "USER":
                show = not template.is_builtin
            elif key == "":
                show = template.is_builtin and not tid.startswith(("IDIB_", "IDECAN_", "CRUZETA_"))
            elif key != "*":
                show = tid.startswith(key)
            else:
                show = True
            if not show:
                continue
            origin = "" if template.is_builtin else " (meu modelo)"
            tables = " · com tabela" if template.table_block_count else ""
            self._template_combo.addItem(f"{template.name}{tables}{origin}", tid)
        self._template_combo.blockSignals(False)
        self._load_template()

    # ------------------------------------------------------------------ build

    def _current_template(self) -> DocumentTemplateDTO | None:
        template_id = self._template_combo.currentData()
        if not template_id:
            return None
        return self._templates.get_template(str(template_id))

    def _load_template(self) -> None:
        template = self._current_template()
        container = QWidget()
        form = QFormLayout(container)
        self._fields.clear()
        self._logo_edits.clear()
        self._table_combos.clear()
        self._pickers.clear()
        self._grouping = None
        if template is None:
            self._scroll.setWidget(container)
            return
        self._description.setText(template.description)

        for index in range(max(template.table_block_count, 0)):
            combo = QComboBox()
            for table in self._tables:
                combo.addItem(f"{table.name} — {table.row_count} linhas", table.id)
            label = (
                "Tabela (Camada B):"
                if template.table_block_count == 1
                else (f"Tabela {index + 1} (Camada B):")
            )
            form.addRow(label, combo)
            self._table_combos.append(combo)
            picker = ColumnPickerWidget()
            picker.setMinimumHeight(220)
            form.addRow("Colunas publicadas:", picker)
            self._pickers.append(picker)
            combo.currentIndexChanged.connect(
                lambda _i, c=combo, p=picker: self._load_columns(c, p)
            )
            self._load_columns(combo, picker)

        if template.table_block_count == 1 and self._table_combos:
            grouping = RowGroupingWidget(none_label="Não separar (todas as linhas)", show_mode=True)
            self._grouping = grouping
            form.addRow("Separar por coluna (ex.: um resultado por cargo):", grouping)
            combo0 = self._table_combos[0]
            combo0.currentIndexChanged.connect(lambda _i: self._load_grouping())
            self._load_grouping()

        for slot, slot_label in template.logo_slots.items():
            row = QHBoxLayout()
            edit = QLineEdit()
            edit.setPlaceholderText("Nenhum logotipo (opcional)")
            pick = QPushButton("Escolher…")
            pick.clicked.connect(lambda _c=False, e=edit: self._pick_logo(e))
            row.addWidget(edit, 1)
            row.addWidget(pick)
            holder = QWidget()
            holder.setLayout(row)
            form.addRow(f"{slot_label}:", holder)
            self._logo_edits[slot] = edit
        if template.logo_slots:
            extract = QPushButton("Extrair logotipos de um DOCX ou PDF já publicado…")
            extract.clicked.connect(self._extract_logos)
            form.addRow("", extract)

        defaults = self._templates.default_values(template.template_id, self._project_id)
        for var in template.variables:
            widget: QLineEdit | QPlainTextEdit
            if var.multiline:
                widget = QPlainTextEdit(defaults.get(var.key, var.default))
                widget.setFixedHeight(80)
            else:
                widget = QLineEdit(defaults.get(var.key, var.default))
            if var.help_text:
                widget.setToolTip(var.help_text)
            form.addRow(f"{var.label}:", widget)
            self._fields[var.key] = widget
        self._scroll.setWidget(container)
        self._apply_profile_values()

    def _profile_id(self) -> str | None:
        value = self._profile_combo.currentData()
        return str(value) if value else None

    def _apply_profile_values(self) -> None:
        """Preenche os campos com os valores padrão do perfil escolhido."""
        profile_id = self._profile_id()
        for edit in self._logo_edits.values():
            edit.setPlaceholderText(
                "Do perfil (escolha só para trocar)" if profile_id else "Nenhum logotipo (opcional)"
            )
        if not profile_id:
            return
        try:
            profile = self._templates.get_profile(profile_id)
        except PadronizaError:
            return
        for key, value in profile.values.items():
            widget = self._fields.get(key)
            if widget is None or not value:
                continue
            if isinstance(widget, QPlainTextEdit):
                widget.setPlainText(value)
            else:
                widget.setText(value)

    def _load_grouping(self) -> None:
        if self._grouping is None or not self._table_combos:
            return
        table_id = str(self._table_combos[0].currentData())
        table = next((t for t in self._tables if t.id == table_id), None)
        self._grouping.set_source(
            table.headers if table else [],
            lambda col: self._templates.group_values(table_id, col),
        )

    def _load_columns(self, combo: QComboBox, picker: ColumnPickerWidget) -> None:
        table_id = combo.currentData()
        table = next((t for t in self._tables if t.id == table_id), None)
        picker.set_columns(table.headers if table else [])

    # ---------------------------------------------------------------- actions

    def _pick_logo(self, edit: QLineEdit) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Escolher logotipo", "", "Imagens (*.png *.jpg *.jpeg *.gif *.bmp *.tif *.tiff)"
        )
        if path:
            edit.setText(path)

    def _extract_logos(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Documento de referência", "", "Documentos (*.docx *.pdf)"
        )
        if not path:
            return
        try:
            logos = self._templates.extract_logos_from_reference(Path(path))
        except PadronizaError as exc:
            QMessageBox.warning(self, "Logotipos", str(exc))
            return
        for slot, logo in zip(self._logo_edits, logos, strict=False):
            self._logo_edits[slot].setText(str(logo))
        QMessageBox.information(
            self,
            "Logotipos",
            f"{len(logos)} imagem(ns) extraída(s) do cabeçalho, na ordem em que aparecem.",
        )

    def _create(self) -> None:
        template = self._current_template()
        if template is None:
            return
        if template.table_block_count and not self._tables:
            QMessageBox.warning(
                self, "Sem tabelas", "Importe um arquivo neste projeto antes de usar o modelo."
            )
            return
        title = self._title.text().strip()
        if not title:
            QMessageBox.warning(self, "Título", "Informe o título do documento.")
            return
        values = {
            key: (w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text())
            for key, w in self._fields.items()
        }
        logos = {
            slot: Path(edit.text().strip()) if edit.text().strip() else None
            for slot, edit in self._logo_edits.items()
        }
        table_options = []
        for picker in self._pickers:
            if picker.checked_count() == 0:
                QMessageBox.warning(self, "Colunas", "Marque ao menos uma coluna para publicar.")
                return
            visible, labels = picker.selection()
            table_options.append({"visible_columns": visible, "column_labels": labels})
        table_ids = [str(c.currentData()) for c in self._table_combos]
        group_column = self._grouping.column() if self._grouping is not None else None
        group_variable = "cargo" if "cargo" in values else "grupo"
        try:
            if group_column is not None and self._grouping is not None:
                groups = self._grouping.selected_values()
                if not groups:
                    QMessageBox.warning(self, "Separar", "Marque ao menos um valor.")
                    return
                if self._grouping.mode() == MODE_DOCUMENTS:
                    self.created_many = self._templates.create_documents_by_group(
                        self._project_id,
                        template.template_id,
                        table_id=table_ids[0],
                        group_column=group_column,
                        groups=groups,
                        title=title,
                        values=values,
                        logos=logos,
                        table_options=table_options[0] if table_options else None,
                        group_variable=group_variable,
                        profile_id=self._profile_id(),
                    )
                    self.created = self.created_many[0]
                else:
                    self.created = self._templates.create_document(
                        self._project_id,
                        template.template_id,
                        table_ids=table_ids,
                        title=title,
                        values=values,
                        logos=logos,
                        table_options=table_options,
                        sections=groups,
                        group_column=group_column,
                        group_variable=group_variable,
                        profile_id=self._profile_id(),
                    )
            else:
                self.created = self._templates.create_document(
                    self._project_id,
                    template.template_id,
                    table_ids=table_ids,
                    title=title,
                    values=values,
                    logos=logos,
                    table_options=table_options,
                    profile_id=self._profile_id(),
                )
        except PadronizaError as exc:
            QMessageBox.critical(self, "Não foi possível criar o documento", str(exc))
            return
        self.accept()


__all__ = ["NewFromTemplateDialog"]
