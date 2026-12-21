"""Cadastro do perfil de um órgão ou banca (cabeçalho, logotipos, rodapé, valores)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from padroniza.core.contracts import HeaderLayout, HeaderLineDTO
from padroniza.core.exceptions import PadronizaError
from padroniza.services import TemplateService
from padroniza.templates import OrgProfileDTO, make_profile_id, render_content
from padroniza.ui.widgets.header_preview import FramePreview

LAYOUTS = [
    (HeaderLayout.CENTER_STACK, "Brasão centralizado, linhas abaixo"),
    (HeaderLayout.SIDES, "Logotipos nas laterais, texto no centro"),
    (HeaderLayout.LEFT, "Logotipo à esquerda, texto ao lado"),
    (HeaderLayout.TEXT_ONLY, "Somente texto"),
]
VALUE_FIELDS = [
    ("instituicao", "Instituição"),
    ("departamento", "Departamento / secretaria"),
    ("cidade", "Cidade/UF (assinatura)"),
    ("assinante_nome", "Nome de quem assina"),
    ("assinante_cargo", "Cargo de quem assina"),
    ("rodape_contato", "Contato no rodapé"),
]
FONTS = ["Arial", "Calibri", "Times New Roman", "Cambria", "Verdana", "Liberation Sans"]


class ProfileDialog(QDialog):
    """Criar ou editar um perfil; mostra o cabeçalho como sairá no PDF."""

    def __init__(
        self,
        parent: QWidget | None,
        service: TemplateService,
        profile: OrgProfileDTO | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Perfil do órgão")
        self.resize(1180, 760)
        self._service = service
        self._profile_id = profile.profile_id if profile else None
        self.saved: OrgProfileDTO | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(350)
        self._timer.timeout.connect(self._refresh_preview)

        root = QVBoxLayout(self)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        form_holder = QScrollArea()
        form_holder.setWidgetResizable(True)
        form_widget = QWidget()
        form_holder.setWidget(form_widget)
        column = QVBoxLayout(form_widget)

        basics = QFormLayout()
        self._name = QLineEdit(profile.name if profile else "")
        self._name.setPlaceholderText("Ex.: Corpo de Bombeiros Militar do DF")
        basics.addRow("Nome do perfil:", self._name)
        self._layout = QComboBox()
        for layout_value, layout_label in LAYOUTS:
            self._layout.addItem(layout_label, layout_value.value)
        basics.addRow("Formato do cabeçalho:", self._layout)
        self._align = QComboBox()
        for value, label in (("center", "Centralizado"), ("left", "À esquerda"),
                             ("right", "À direita")):  # fmt: skip
            self._align.addItem(label, value)
        basics.addRow("Alinhamento do texto:", self._align)
        self._font = QComboBox()
        self._font.setEditable(True)
        self._font.addItems(FONTS)
        basics.addRow("Fonte dos documentos:", self._font)
        column.addLayout(basics)

        lines_box = QGroupBox("Linhas do cabeçalho")
        lines_layout = QVBoxLayout(lines_box)
        hint = QLabel(
            "Uma linha por item. Linhas longas quebram sozinhas. Pode usar variáveis, "
            "como {instituicao|maiusculas} ou {processo|maiusculas}."
        )
        hint.setWordWrap(True)
        hint.setObjectName("MutedText")
        lines_layout.addWidget(hint)
        self._lines = QTableWidget(0, 4)
        self._lines.setHorizontalHeaderLabels(["Texto", "Tamanho", "Negrito", "Itálico"])
        self._lines.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._lines.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._lines.setMinimumHeight(170)
        lines_layout.addWidget(self._lines)
        line_buttons = QHBoxLayout()
        for caption, action in (
            ("+ Linha", self._add_line),
            ("Remover", self._remove_line),
            ("▲", lambda: self._move_line(-1)),
            ("▼", lambda: self._move_line(1)),
        ):
            btn = QPushButton(caption)
            btn.clicked.connect(action)
            line_buttons.addWidget(btn)
        line_buttons.addStretch(1)
        lines_layout.addLayout(line_buttons)
        column.addWidget(lines_box)

        logos_box = QGroupBox("Logotipos")
        logos_form = QFormLayout(logos_box)
        self._logo_edits: dict[str, QLineEdit] = {}
        for slot, label in (("center", "Brasão (centro)"), ("left", "Esquerda"),
                            ("right", "Direita")):  # fmt: skip
            edit = QLineEdit()
            edit.setPlaceholderText("Nenhum")
            pick = QPushButton("Escolher…")
            pick.clicked.connect(lambda _c=False, e=edit: self._pick_logo(e))
            clear = QPushButton("Limpar")
            clear.clicked.connect(lambda _c=False, e=edit: e.clear())
            row = QHBoxLayout()
            row.addWidget(edit, 1)
            row.addWidget(pick)
            row.addWidget(clear)
            holder = QWidget()
            holder.setLayout(row)
            logos_form.addRow(f"{label}:", holder)
            self._logo_edits[slot] = edit
            edit.textChanged.connect(self._schedule)
        self._logo_h = QDoubleSpinBox()
        self._logo_h.setRange(5.0, 80.0)
        self._logo_h.setSuffix(" mm")
        logos_form.addRow("Altura máxima:", self._logo_h)
        self._logo_w = QDoubleSpinBox()
        self._logo_w.setRange(5.0, 150.0)
        self._logo_w.setSuffix(" mm")
        logos_form.addRow("Largura máxima:", self._logo_w)
        column.addWidget(logos_box)

        style_box = QGroupBox("Linha divisória, rodapé e cores")
        style_form = QFormLayout(style_box)
        self._rule = QCheckBox("Mostrar linha abaixo do cabeçalho")
        style_form.addRow("", self._rule)
        self._rule_color = QLineEdit()
        self._rule_color.setPlaceholderText("#000000")
        style_form.addRow("Cor da linha:", self._rule_color)
        self._rule_width = QDoubleSpinBox()
        self._rule_width.setRange(0.25, 10.0)
        self._rule_width.setSingleStep(0.25)
        self._rule_width.setSuffix(" pt")
        style_form.addRow("Espessura:", self._rule_width)
        self._footer_left = QLineEdit()
        style_form.addRow("Rodapé — esquerda:", self._footer_left)
        self._footer_center = QLineEdit()
        self._footer_center.setPlaceholderText("Ex.: www.orgao.gov.br · contato@orgao.gov.br")
        style_form.addRow("Rodapé — centro:", self._footer_center)
        self._accent = QLineEdit()
        self._accent.setPlaceholderText("Opcional, ex.: #8B0000 (cabeçalho das tabelas)")
        style_form.addRow("Cor de destaque:", self._accent)
        column.addWidget(style_box)

        values_box = QGroupBox("Valores padrão (preenchem os modelos)")
        values_form = QFormLayout(values_box)
        self._values: dict[str, QLineEdit] = {}
        for key, label in VALUE_FIELDS:
            edit = QLineEdit()
            values_form.addRow(f"{label}:", edit)
            self._values[key] = edit
            edit.textChanged.connect(self._schedule)
        column.addWidget(values_box)
        column.addStretch(1)
        splitter.addWidget(form_holder)

        preview_box = QWidget()
        preview_layout = QVBoxLayout(preview_box)
        preview_layout.addWidget(QLabel("<b>Como vai sair</b> (cabeçalho e rodapé no PDF)"))
        self._preview = FramePreview()
        preview_layout.addWidget(self._preview, 1)
        splitter.addWidget(preview_box)
        splitter.setSizes([620, 520])
        root.addWidget(splitter, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Salvar perfil")
        save.setObjectName("PrimaryButton")
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        root.addLayout(buttons)

        self._load(profile)
        for widget in (self._name, self._rule_color, self._footer_left, self._footer_center,
                       self._accent):  # fmt: skip
            widget.textChanged.connect(self._schedule)
        for combo in (self._layout, self._align):
            combo.currentIndexChanged.connect(self._schedule)
        self._font.currentTextChanged.connect(self._schedule)
        for spin in (self._logo_h, self._logo_w, self._rule_width):
            spin.valueChanged.connect(self._schedule)
        self._rule.toggled.connect(self._schedule)
        self._lines.itemChanged.connect(self._schedule)
        self._schedule()

    # ------------------------------------------------------------------ data

    def _load(self, profile: OrgProfileDTO | None) -> None:
        p = profile or OrgProfileDTO(
            profile_id="NOVO_PERFIL",
            name="Novo perfil",
            header_lines=[
                HeaderLineDTO(text="{instituicao|maiusculas}", font_size_pt=10.5, bold=True),
                HeaderLineDTO(text="{departamento|maiusculas}", font_size_pt=10.0),
                HeaderLineDTO(text="{processo|maiusculas}", font_size_pt=10.0),
            ],
            show_rule_line=False,
            values={"instituicao": ""},
        )
        self._layout.setCurrentIndex(max(self._layout.findData(p.header_layout.value), 0))
        self._align.setCurrentIndex(max(self._align.findData(p.header_align), 0))
        self._font.setCurrentText(p.font_family or "Arial")
        for line in p.header_lines:
            self._append_line(line)
        for slot, edit in self._logo_edits.items():
            edit.setText(getattr(p, f"{slot}_logo_path") or "")
        self._logo_h.setValue(p.logo_max_height_mm)
        self._logo_w.setValue(p.logo_max_width_mm)
        self._rule.setChecked(p.show_rule_line)
        self._rule_color.setText(p.rule_color)
        self._rule_width.setValue(p.rule_width_pt)
        self._footer_left.setText(p.footer_left)
        self._footer_center.setText(p.footer_center)
        self._accent.setText(p.accent_color or "")
        for key, edit in self._values.items():
            edit.setText(p.values.get(key, ""))

    def _append_line(self, line: HeaderLineDTO) -> None:
        row = self._lines.rowCount()
        self._lines.blockSignals(True)
        self._lines.insertRow(row)
        self._lines.setItem(row, 0, QTableWidgetItem(line.text))
        self._lines.setItem(row, 1, QTableWidgetItem(f"{line.font_size_pt:g}"))
        for col, flag in ((2, line.bold), (3, line.italic)):
            item = QTableWidgetItem("")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if flag else Qt.CheckState.Unchecked)
            self._lines.setItem(row, col, item)
        self._lines.blockSignals(False)

    def _read_lines(self) -> list[HeaderLineDTO]:
        lines: list[HeaderLineDTO] = []
        for row in range(self._lines.rowCount()):
            text_item = self._lines.item(row, 0)
            size_item = self._lines.item(row, 1)
            text = text_item.text() if text_item else ""
            try:
                size = float((size_item.text() if size_item else "11").replace(",", "."))
            except ValueError:
                size = 11.0
            bold_item = self._lines.item(row, 2)
            italic_item = self._lines.item(row, 3)
            lines.append(
                HeaderLineDTO(
                    text=text,
                    font_size_pt=min(max(size, 5.0), 40.0),
                    bold=bool(bold_item and bold_item.checkState() == Qt.CheckState.Checked),
                    italic=bool(italic_item and italic_item.checkState() == Qt.CheckState.Checked),
                )
            )
        return lines

    def _build(self) -> OrgProfileDTO:
        name = self._name.text().strip() or "Perfil"
        accent = self._accent.text().strip() or None
        return OrgProfileDTO(
            profile_id=self._profile_id or make_profile_id(name),
            name=name,
            header_layout=HeaderLayout(str(self._layout.currentData())),
            header_lines=self._read_lines(),
            header_align=str(self._align.currentData()),
            left_logo_path=self._logo_edits["left"].text().strip() or None,
            right_logo_path=self._logo_edits["right"].text().strip() or None,
            center_logo_path=self._logo_edits["center"].text().strip() or None,
            logo_max_width_mm=self._logo_w.value(),
            logo_max_height_mm=self._logo_h.value(),
            show_rule_line=self._rule.isChecked(),
            rule_color=self._rule_color.text().strip() or "#000000",
            rule_width_pt=self._rule_width.value(),
            footer_left=self._footer_left.text().strip(),
            footer_center=self._footer_center.text().strip(),
            font_family=self._font.currentText().strip() or None,
            accent_color=accent,
            values={k: e.text().strip() for k, e in self._values.items()},
        )

    # --------------------------------------------------------------- preview

    def _schedule(self, *_args: Any) -> None:
        self._timer.start()

    def _refresh_preview(self) -> None:
        try:
            profile = self._build()
        except ValueError as exc:
            self._preview.setText(f"Confira os campos: {exc}")
            return
        values = {"processo": "Concurso Público", **profile.values}
        header = render_content(profile.header_content(), values)
        footer = {
            "institution_name": profile.footer_left,
            "center_text": render_content(profile.footer_center, values),
            "page_number_text": "Página {pagina} de {total_paginas}",
            "font_size_pt": 8.0,
        }
        self._preview.show_frame(header, footer, profile.font_family or "Arial")

    # --------------------------------------------------------------- actions

    def _add_line(self) -> None:
        self._append_line(HeaderLineDTO(text="", font_size_pt=10.0))
        item = self._lines.item(self._lines.rowCount() - 1, 0)
        if item is not None:
            self._lines.editItem(item)

    def _remove_line(self) -> None:
        row = self._lines.currentRow()
        if row >= 0:
            self._lines.removeRow(row)
            self._schedule()

    def _move_line(self, delta: int) -> None:
        row = self._lines.currentRow()
        target = row + delta
        if row < 0 or not 0 <= target < self._lines.rowCount():
            return
        lines = self._read_lines()
        lines[row], lines[target] = lines[target], lines[row]
        self._lines.setRowCount(0)
        for line in lines:
            self._append_line(line)
        self._lines.selectRow(target)
        self._schedule()

    def _pick_logo(self, edit: QLineEdit) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Escolher logotipo", "", "Imagens (*.png *.jpg *.jpeg *.gif *.bmp *.tif *.tiff)"
        )
        if path:
            edit.setText(path)

    def _save(self) -> None:
        if not self._name.text().strip():
            QMessageBox.warning(self, "Perfil", "Informe o nome do perfil.")
            return
        try:
            profile = self._build()
            logos = {
                slot: Path(edit.text().strip()) if edit.text().strip() else None
                for slot, edit in self._logo_edits.items()
            }
            self.saved = self._service.save_profile(profile, logos=logos)
        except (PadronizaError, ValueError) as exc:
            QMessageBox.critical(self, "Não foi possível salvar", str(exc))
            return
        self.accept()


__all__ = ["ProfileDialog"]
