"""Painel de propriedades dos blocos (cabeçalho, texto, tabela, assinatura e rodapé).

Edita apenas a Camada C. Cada alteração é validada pelos mesmos contratos usados
na exportação antes de ser salva; valores inválidos são recusados com mensagem.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from padroniza.core.contracts import (
    BlockDTO,
    BlockType,
    DataTableSummaryDTO,
    FooterBlockContentDTO,
    HeaderBlockContentDTO,
    SignatureBlockContentDTO,
    TableBlockContentDTO,
    TextBlockContentDTO,
)
from padroniza.rendering.text_model import header_lines
from padroniza.ui.widgets.column_picker import ColumnPickerWidget
from padroniza.ui.widgets.row_grouping import RowGroupingWidget

_CONTRACTS: dict[BlockType, type[BaseModel]] = {
    BlockType.HEADER: HeaderBlockContentDTO,
    BlockType.TEXT: TextBlockContentDTO,
    BlockType.TABLE: TableBlockContentDTO,
    BlockType.FOOTER: FooterBlockContentDTO,
    BlockType.SIGNATURE: SignatureBlockContentDTO,
}
_LAYOUTS = [
    ("brasao_centro", "Brasão centralizado, linhas abaixo"),
    ("laterais", "Logotipos nas laterais, texto no centro"),
    ("esquerda", "Logotipo à esquerda, texto ao lado"),
    ("somente_texto", "Somente texto"),
]
_ALIGN_LINE = [("center", "Centro"), ("left", "Esquerda"), ("right", "Direita")]
_NUMBERING = [
    ("nenhuma", "Sem numeração"),
    ("item", "Item numerado (1. / 1.1 / 1.1.1)"),
    ("alinea", "Alínea (a), b), c)…)"),
    ("marcador", "Marcador (•)"),
    ("inciso", "Inciso (I., II., III.…)"),
    ("anexo", "Anexo (ANEXO I, II…)"),
]

_ALIGN_TEXT = [
    ("left", "Esquerda"),
    ("center", "Centro"),
    ("right", "Direita"),
    ("justify", "Justificado"),
]
_ALIGN_TABLE = [
    ("auto", "Automático (números ao centro)"),
    ("left", "Esquerda"),
    ("center", "Centro"),
    ("right", "Direita"),
]

# (tipo, chave, rótulo, extras)
Field = tuple[str, str, str, dict[str, Any]]

_FIELDS: dict[BlockType, list[Field]] = {
    BlockType.HEADER: [
        ("choice", "layout", "Formato", {"options": _LAYOUTS}),
        ("headerlines", "lines", "Linhas do cabeçalho", {}),
        ("choice", "text_align", "Alinhamento do texto", {"options": _ALIGN_LINE}),
        ("logo", "center_logo_path", "Brasão / logotipo central", {}),
        ("logo", "left_logo_path", "Logotipo esquerdo", {}),
        ("logo", "right_logo_path", "Logotipo direito", {}),
        ("float", "logo_gap_mm", "Espaço entre brasão e texto (mm)", {"min": 0, "max": 30}),
        ("float", "logo_max_width_mm", "Largura máx. do logotipo (mm)", {"min": 5, "max": 150}),
        ("float", "logo_max_height_mm", "Altura máx. do logotipo (mm)", {"min": 5, "max": 80}),
        ("bool", "show_rule_line", "Linha abaixo do cabeçalho", {}),
        ("color", "rule_color", "Cor da linha", {}),
        (
            "float",
            "rule_width_pt",
            "Espessura da linha (pt)",
            {"min": 0.25, "max": 10, "step": 0.25},
        ),
    ],
    BlockType.TEXT: [
        ("richtext", "text", "Texto", {"height": 120}),
        ("choice", "numbering", "Numeração automática", {"options": _NUMBERING}),
        ("int", "level", "Nível do item (1 a 4)", {"min": 1, "max": 4}),
        ("text", "anchor", "Âncora (para citar com {ref:âncora})", {"hint": "ex.: inscricoes"}),
        ("choice", "align", "Alinhamento", {"options": _ALIGN_TEXT}),
        ("float", "indent_mm", "Recuo do bloco (mm)", {"min": 0, "max": 120}),
        ("float", "first_line_indent_mm", "Recuo da 1ª linha (mm)", {"min": 0, "max": 60}),
        (
            "float",
            "hanging_indent_mm",
            "Recuo pendurado do número (mm, 0 = junto ao texto)",
            {"min": 0, "max": 60},
        ),
        ("bool", "page_break_before", "Começar em nova página", {}),
        ("bool", "markup", "Interpretar marcação (**, ~~, __)", {}),
        ("float", "font_size_pt", "Tamanho da fonte (pt)", {"min": 6, "max": 72, "step": 0.5}),
        ("bool", "bold", "Tudo em negrito", {}),
        ("bool", "italic", "Itálico", {}),
        ("bool", "underline", "Sublinhado", {}),
        ("color", "color", "Cor do texto", {}),
        ("float", "line_spacing", "Entrelinha", {"min": 0.8, "max": 3, "step": 0.05}),
        ("float", "space_before_pt", "Espaço antes (pt)", {"min": 0, "max": 200}),
        ("float", "space_after_pt", "Espaço depois (pt)", {"min": 0, "max": 200}),
        ("bool", "keep_with_next", "Manter com o próximo bloco", {}),
    ],
    BlockType.TABLE: [
        ("float", "font_size_pt", "Fonte do corpo (pt)", {"min": 4, "max": 30, "step": 0.5}),
        ("optfloat", "header_font_size_pt", "Fonte do cabeçalho (pt)", {"min": 4, "max": 30}),
        ("optcolor", "header_background", "Fundo do cabeçalho", {}),
        ("color", "header_text_color", "Texto do cabeçalho", {}),
        ("bool", "zebra_striping", "Linhas alternadas", {}),
        ("color", "zebra_color", "Cor das linhas alternadas", {}),
        ("color", "border_color", "Cor das bordas", {}),
        ("float", "cell_padding_pt", "Margem interna lateral (pt)", {"min": 0, "max": 20}),
        ("optfloat", "cell_padding_v_pt", "Margem interna vertical (pt)", {"min": 0, "max": 20}),
        ("choice", "default_align", "Alinhamento padrão", {"options": _ALIGN_TABLE}),
        ("csv", "left_align_header_keywords", "Colunas à esquerda (palavras do título)", {}),
        ("csv", "emphasis_values", "Valores em negrito (separe por ;)", {}),
        (
            "float",
            "caption_font_size_pt",
            "Fonte da legenda (pt)",
            {"min": 5, "max": 20, "step": 0.5},
        ),
    ],
    BlockType.SIGNATURE: [
        ("text", "place_date", "Local e data", {"hint": "Cidade/UF, 10 de janeiro de 2026."}),
        ("choice", "place_date_align", "Alinhamento do local e data", {"options": _ALIGN_LINE}),
        ("signers", "signers", "Assinantes", {}),
        ("int", "columns", "Assinaturas por linha (1 a 3)", {"min": 1, "max": 3}),
        ("bool", "show_line", "Linha para assinatura", {}),
        ("float", "font_size_pt", "Tamanho da fonte (pt)", {"min": 6, "max": 24, "step": 0.5}),
        ("float", "space_before_pt", "Espaço antes (pt)", {"min": 0, "max": 200}),
        ("float", "signature_space_pt", "Espaço para assinar (pt)", {"min": 0, "max": 200}),
    ],
    BlockType.FOOTER: [
        ("multiline", "legend", "Legenda (acima da linha)", {"height": 60}),
        ("text", "institution_name", "Texto à esquerda", {}),
        ("text", "center_text", "Texto ao centro", {}),
        ("bool", "show_page_numbers", "Numerar páginas", {}),
        (
            "text",
            "page_number_text",
            "Formato da numeração",
            {"hint": "{pagina} e {total_paginas}"},
        ),
        ("text", "confidentiality_notice", "Aviso adicional (opcional)", {}),
        ("float", "font_size_pt", "Fonte (pt)", {"min": 5, "max": 20, "step": 0.5}),
        (
            "float",
            "legend_font_size_pt",
            "Fonte da legenda (pt)",
            {"min": 5, "max": 20, "step": 0.5},
        ),
        ("color", "text_color", "Cor do texto", {}),
        ("color", "legend_color", "Cor da legenda", {}),
        ("color", "rule_color", "Cor da linha", {}),
    ],
}


class _ColorField(QWidget):
    def __init__(self, value: str | None, *, optional: bool) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self._edit = QLineEdit(value or "")
        self._edit.setPlaceholderText("Padrão" if optional else "#000000")
        self._edit.setMaximumWidth(110)
        self._swatch = QPushButton(" ")
        self._swatch.setFixedWidth(34)
        self._swatch.clicked.connect(self._pick)
        self._edit.textChanged.connect(self._paint)
        row.addWidget(self._edit)
        row.addWidget(self._swatch)
        row.addStretch(1)
        self._paint()

    def _paint(self) -> None:
        color = QColor(self.value() or "#FFFFFF")
        self._swatch.setStyleSheet(
            f"background: {color.name() if color.isValid() else '#FFFFFF'};border: 1px solid #999;"
        )

    def _pick(self) -> None:
        current = QColor(self.value() or "#000000")
        chosen = QColorDialog.getColor(current, self, "Escolher cor")
        if chosen.isValid():
            self._edit.setText(chosen.name().upper())

    def value(self) -> str | None:
        text = self._edit.text().strip()
        if not text:
            return None
        return text if text.startswith("#") else f"#{text}"


class _LogoField(QWidget):
    def __init__(self, value: str | None) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self._edit = QLineEdit(value or "")
        self._edit.setPlaceholderText("Sem logotipo")
        pick = QPushButton("Escolher…")
        pick.clicked.connect(self._pick)
        clear = QPushButton("Remover")
        clear.clicked.connect(lambda: self._edit.setText(""))
        row.addWidget(self._edit, 1)
        row.addWidget(pick)
        row.addWidget(clear)

    def _pick(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Escolher logotipo", "", "Imagens (*.png *.jpg *.jpeg *.gif *.bmp *.tif *.tiff)"
        )
        if path:
            self._edit.setText(path)

    def value(self) -> str | None:
        text = self._edit.text().strip()
        return text or None


class _RichTextField(QWidget):
    """Texto com botões de negrito, itálico e sublinhado (aplicados à seleção)."""

    def __init__(self, value: str, height: int) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        for caption, marker, tip in (
            ("N", "**", "Negrito (**texto**)"),
            ("I", "~~", "Itálico (~~texto~~)"),
            ("S", "__", "Sublinhado (__texto__)"),
        ):
            btn = QPushButton(caption)
            btn.setFixedWidth(40)
            btn.setStyleSheet(
                "padding: 4px 0px;"
                + {"N": "font-weight: 700;", "I": "font-style: italic;",
                   "S": "text-decoration: underline;"}[caption]
            )  # fmt: skip
            btn.setToolTip(tip)
            btn.clicked.connect(lambda _c=False, m=marker: self._wrap(m))
            bar.addWidget(btn)
        hint = QLabel("{ref:âncora} cita o número de outro item")
        hint.setObjectName("MutedText")
        bar.addWidget(hint, 1)
        layout.addLayout(bar)
        self.edit = QPlainTextEdit(value)
        self.edit.setFixedHeight(height)
        layout.addWidget(self.edit)

    def _wrap(self, marker: str) -> None:
        cursor = self.edit.textCursor()
        selected = cursor.selectedText()
        if not selected:
            cursor.insertText(marker + marker)
            cursor.movePosition(QTextCursor.MoveOperation.Left, n=len(marker))
            self.edit.setTextCursor(cursor)
            return
        cursor.insertText(f"{marker}{selected.replace(chr(0x2029), chr(10))}{marker}")

    def value(self) -> str:
        return self.edit.toPlainText()


class _GridField(QWidget):
    """Tabela pequena editável (linhas do cabeçalho, assinantes)."""

    def __init__(self, headers: list[str], rows: list[list[Any]], checks: set[int]) -> None:
        super().__init__()
        self._checks = checks
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.grid = QTableWidget(0, len(headers))
        self.grid.setHorizontalHeaderLabels(headers)
        self.grid.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.grid.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.grid.verticalHeader().setVisible(False)
        self.grid.setMinimumHeight(140)
        for row in rows:
            self.add_row(row)
        layout.addWidget(self.grid)
        bar = QHBoxLayout()
        add = QPushButton("+ Linha")
        add.clicked.connect(lambda: self.add_row([""] * len(headers)))
        remove = QPushButton("Remover")
        remove.clicked.connect(self._remove)
        up = QPushButton("▲")
        up.clicked.connect(lambda: self._move(-1))
        down = QPushButton("▼")
        down.clicked.connect(lambda: self._move(1))
        for btn in (add, remove, up, down):
            bar.addWidget(btn)
        bar.addStretch(1)
        layout.addLayout(bar)

    def add_row(self, values: list[Any]) -> None:
        row = self.grid.rowCount()
        self.grid.insertRow(row)
        for col, value in enumerate(values):
            if col in self._checks:
                item = QTableWidgetItem("")
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if value else Qt.CheckState.Unchecked)
            else:
                item = QTableWidgetItem("" if value is None else str(value))
            self.grid.setItem(row, col, item)

    def rows(self) -> list[list[Any]]:
        out: list[list[Any]] = []
        for r in range(self.grid.rowCount()):
            values: list[Any] = []
            for c in range(self.grid.columnCount()):
                item = self.grid.item(r, c)
                if c in self._checks:
                    values.append(bool(item and item.checkState() == Qt.CheckState.Checked))
                else:
                    values.append(item.text() if item else "")
            out.append(values)
        return out

    def _remove(self) -> None:
        row = self.grid.currentRow()
        if row >= 0:
            self.grid.removeRow(row)

    def _move(self, delta: int) -> None:
        row = self.grid.currentRow()
        target = row + delta
        if row < 0 or not 0 <= target < self.grid.rowCount():
            return
        data = self.rows()
        data[row], data[target] = data[target], data[row]
        self.grid.setRowCount(0)
        for values in data:
            self.add_row(values)
        self.grid.selectRow(target)


class BlockEditor(QWidget):
    """Formulário contextual de propriedades do bloco selecionado."""

    applied = Signal(str, dict)  # block_id, novo conteúdo
    error = Signal(str)

    def __init__(
        self,
        *,
        list_tables: Callable[[], list[DataTableSummaryDTO]],
        store_logo: Callable[[Path], Path] | None = None,
        group_values: Callable[[str, int], list[tuple[str, int]]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._list_tables = list_tables
        self._store_logo = store_logo
        self._group_values = group_values
        self._filter: RowGroupingWidget | None = None
        self._block: BlockDTO | None = None
        self._widgets: dict[str, tuple[str, QWidget]] = {}
        self._table_combo: QComboBox | None = None
        self._picker: ColumnPickerWidget | None = None
        self._tables: list[DataTableSummaryDTO] = []

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._title = QLabel("Selecione um bloco para editar suas propriedades.")
        self._title.setWordWrap(True)
        self._layout.addWidget(self._title)
        self._form_host = QWidget()
        self._layout.addWidget(self._form_host, 1)
        self._apply_btn = QPushButton("Aplicar alterações")
        self._apply_btn.setObjectName("PrimaryButton")
        self._apply_btn.clicked.connect(self._apply)
        self._apply_btn.setVisible(False)
        self._layout.addWidget(self._apply_btn)

    # ----------------------------------------------------------------- build

    def clear(self) -> None:
        self._block = None
        self._rebuild_host()
        self._title.setText("Selecione um bloco para editar suas propriedades.")
        self._apply_btn.setVisible(False)

    def _rebuild_host(self) -> QFormLayout:
        self._layout.removeWidget(self._form_host)
        self._form_host.deleteLater()
        self._form_host = QWidget()
        self._layout.insertWidget(1, self._form_host, 1)
        self._widgets = {}
        self._table_combo = None
        self._picker = None
        self._filter = None
        form = QFormLayout(self._form_host)
        # Rótulo acima do campo: o painel cabe na coluna lateral sem rolagem horizontal.
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        return form

    def edit(self, block: BlockDTO) -> None:
        self._block = block
        form = self._rebuild_host()
        contract = _CONTRACTS.get(block.block_type)
        names = {
            BlockType.HEADER: "Cabeçalho",
            BlockType.TEXT: "Texto",
            BlockType.TABLE: "Tabela",
            BlockType.FOOTER: "Rodapé",
            BlockType.SIGNATURE: "Assinaturas",
        }
        if contract is None:
            self._title.setText("Este tipo de bloco não tem propriedades editáveis.")
            self._apply_btn.setVisible(False)
            return
        self._title.setText(f"<b>Propriedades — {names[block.block_type]}</b>")
        try:
            current = contract.model_validate(block.content).model_dump(mode="json")
        except ValidationError:
            current = dict(block.content)
        if block.block_type == BlockType.HEADER:
            if not current.get("left_logo_path"):
                current["left_logo_path"] = current.get("institution_logo_path")
            # Formato antigo (linhas institucionais/título/subtítulo) vira lista de linhas.
            header = HeaderBlockContentDTO.model_validate(current)
            current["lines"] = [line.model_dump() for line in header_lines(header)]
        if block.block_type == BlockType.TEXT and current.get("original_text") is not None:
            note = QLabel(
                "Texto trazido de um documento existente. Alterações aparecem como ressalva "
                "na auditoria, comparadas com o original."
            )
            note.setWordWrap(True)
            note.setObjectName("MutedText")
            form.addRow(note)

        if block.block_type == BlockType.TABLE:
            self._build_table_selector(form, current)

        for kind, key, label, extra in _FIELDS[block.block_type]:
            widget = self._make_widget(kind, current.get(key), extra)
            self._widgets[key] = (kind, widget)
            form.addRow(f"{label}:", widget)
        self._apply_btn.setVisible(True)

    def _build_table_selector(self, form: QFormLayout, current: dict[str, Any]) -> None:
        self._tables = self._list_tables()
        combo = QComboBox()
        for t in self._tables:
            combo.addItem(f"{t.name} — {t.row_count} linhas", t.id)
        idx = combo.findData(current.get("table_id"))
        if idx >= 0:
            combo.setCurrentIndex(idx)
        picker = ColumnPickerWidget()
        picker.setMinimumHeight(240)
        self._table_combo, self._picker = combo, picker

        def load(keep_selection: bool) -> None:
            table = next((t for t in self._tables if t.id == combo.currentData()), None)
            if table is None:
                picker.set_columns([])
                return
            if keep_selection and table.id == current.get("table_id"):
                labels = {int(k): v for k, v in (current.get("column_labels") or {}).items()}
                picker.set_columns(table.headers, current.get("visible_columns"), labels)
            else:
                picker.set_columns(table.headers)

        row_filter = RowGroupingWidget(none_label="Todas as linhas", show_mode=False)
        self._filter = row_filter

        def load_filter(keep: bool) -> None:
            table_id = str(combo.currentData())
            table = next((t for t in self._tables if t.id == table_id), None)
            current_filter = current.get("row_filter") if keep else None
            fn = (
                (lambda col: self._group_values(table_id, col))  # type: ignore[misc]
                if self._group_values is not None
                else None
            )
            row_filter.set_source(
                table.headers if table else [],
                fn,
                column=current_filter.get("column") if current_filter else None,
                selected=current_filter.get("values") if current_filter else None,
            )

        def on_table_changed(_index: int) -> None:
            load(False)
            load_filter(False)

        combo.currentIndexChanged.connect(on_table_changed)
        load(True)
        load_filter(True)
        form.addRow("Tabela (Camada B):", combo)
        form.addRow("Colunas publicadas:", picker)
        if self._group_values is not None:
            form.addRow("Publicar somente as linhas com:", row_filter)
        caption = QPlainTextEdit(str(current.get("caption") or ""))
        caption.setFixedHeight(50)
        self._widgets["caption"] = ("multiline", caption)
        form.addRow("Legenda abaixo da tabela:", caption)

    @staticmethod
    def _make_widget(kind: str, value: Any, extra: dict[str, Any]) -> QWidget:
        if kind == "text":
            w = QLineEdit("" if value is None else str(value))
            if extra.get("hint"):
                w.setPlaceholderText(str(extra["hint"]))
            return w
        if kind == "multiline":
            m = QPlainTextEdit("" if value is None else str(value))
            m.setFixedHeight(int(extra.get("height", 80)))
            return m
        if kind in ("float", "optfloat"):
            spin = QDoubleSpinBox()
            spin.setDecimals(2)
            spin.setRange(float(extra.get("min", 0)), float(extra.get("max", 1000)))
            spin.setSingleStep(float(extra.get("step", 1)))
            if kind == "optfloat":
                spin.setSpecialValueText("Igual ao padrão")
                spin.setMinimum(float(extra.get("min", 0)) - 1)
                spin.setValue(float(value) if value is not None else spin.minimum())
            else:
                spin.setValue(float(value or 0))
            return spin
        if kind == "bool":
            box = QCheckBox()
            box.setChecked(bool(value))
            return box
        if kind == "choice":
            combo = QComboBox()
            for opt_value, opt_label in extra["options"]:
                combo.addItem(opt_label, opt_value)
            idx = combo.findData(value)
            combo.setCurrentIndex(max(idx, 0))
            return combo
        if kind in ("color", "optcolor"):
            return _ColorField(value, optional=kind == "optcolor")
        if kind == "logo":
            return _LogoField(value)
        if kind == "csv":
            return QLineEdit("; ".join(value or []))
        if kind == "int":
            spin_i = QSpinBox()
            spin_i.setRange(int(extra.get("min", 0)), int(extra.get("max", 100)))
            spin_i.setValue(int(value or extra.get("min", 0)))
            return spin_i
        if kind == "richtext":
            return _RichTextField(
                "" if value is None else str(value), int(extra.get("height", 110))
            )
        if kind == "headerlines":
            rows = [
                [ln.get("text", ""), f"{float(ln.get('font_size_pt', 11)):g}",
                 bool(ln.get("bold")), bool(ln.get("italic"))]
                for ln in (value or [])
            ]  # fmt: skip
            return _GridField(["Texto", "Tamanho", "Negrito", "Itálico"], rows, {2, 3})
        if kind == "signers":
            rows = [
                [s.get("name", ""), s.get("role", ""), s.get("detail", "")] for s in value or []
            ]
            return _GridField(["Nome", "Cargo", "Detalhe (matrícula…)"], rows, set())
        raise ValueError(kind)

    # ----------------------------------------------------------------- apply

    def _read(self, kind: str, widget: QWidget) -> Any:
        if isinstance(widget, QPlainTextEdit):
            return widget.toPlainText()
        if kind == "csv" and isinstance(widget, QLineEdit):
            return [part.strip() for part in widget.text().split(";") if part.strip()]
        if isinstance(widget, QLineEdit):
            return widget.text()
        if isinstance(widget, QDoubleSpinBox):
            if kind == "optfloat" and widget.value() == widget.minimum():
                return None
            return round(widget.value(), 2)
        if isinstance(widget, QCheckBox):
            return widget.isChecked()
        if isinstance(widget, QComboBox):
            return widget.currentData()
        if isinstance(widget, (_ColorField, _LogoField, _RichTextField)):
            return widget.value()
        if isinstance(widget, QSpinBox):
            return widget.value()
        if isinstance(widget, _GridField) and kind == "headerlines":
            lines = []
            for text, size, bold, italic in widget.rows():
                try:
                    size_value = float(str(size).replace(",", "."))
                except ValueError as exc:
                    raise ValueError(f"Tamanho inválido na linha '{text}': {size}") from exc
                if str(text).strip():
                    lines.append(
                        {"text": text, "font_size_pt": size_value, "bold": bold, "italic": italic}
                    )
            return lines
        if isinstance(widget, _GridField) and kind == "signers":
            return [
                {"name": n, "role": r, "detail": d}
                for n, r, d in widget.rows()
                if str(n).strip() or str(r).strip()
            ]
        raise ValueError(kind)

    def collect(self) -> dict[str, Any]:
        """Conteúdo resultante (validado) do bloco em edição."""
        assert self._block is not None
        content = dict(self._block.content)
        for key, (kind, widget) in self._widgets.items():
            value = self._read(kind, widget)
            if kind == "color" and value is None:
                value = "#000000"
            if kind == "logo" and value and self._store_logo is not None:
                path = Path(value)
                if path.is_file() and "templates" not in path.parts:
                    value = str(self._store_logo(path))
            if kind == "text" and key == "confidentiality_notice" and not value:
                value = None
            content[key] = value
        if self._block.block_type == BlockType.HEADER:
            content.pop("institution_logo_path", None)
            for legacy in ("institution_name", "title_line", "subtitle_line"):
                content[legacy] = ""  # as linhas editadas acima substituem o formato antigo
        if self._table_combo is not None and self._picker is not None:
            if self._picker.checked_count() == 0:
                raise ValueError("Marque ao menos uma coluna para publicar.")
            content["table_id"] = self._table_combo.currentData()
            visible, labels = self._picker.selection()
            content["visible_columns"] = visible
            content["column_labels"] = {str(k): v for k, v in labels.items()}
        if self._filter is not None:
            column = self._filter.column()
            if column is None:
                content["row_filter"] = None
            else:
                chosen = self._filter.selected_values()
                if not chosen:
                    raise ValueError("Marque ao menos um valor no filtro de linhas.")
                content["row_filter"] = {"column": column, "values": chosen}
        contract = _CONTRACTS[self._block.block_type]
        return contract.model_validate(content).model_dump(mode="json")

    def _apply(self) -> None:
        if self._block is None:
            return
        try:
            content = self.collect()
        except (ValidationError, ValueError) as exc:
            self.error.emit(_friendly(exc))
            return
        except Exception as exc:
            self.error.emit(str(exc))
            return
        self.applied.emit(self._block.id, content)


def _friendly(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        parts = []
        for err in exc.errors():
            field = ".".join(str(p) for p in err.get("loc", ()))
            parts.append(f"• {field}: {err.get('msg')}")
        return "Valores inválidos:\n" + "\n".join(parts)
    return str(exc)


__all__ = ["BlockEditor"]
