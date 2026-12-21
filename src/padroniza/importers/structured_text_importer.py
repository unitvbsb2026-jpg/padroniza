"""Importadores para JSON, XML (seguro/defusedxml), HTML (BeautifulSoup) e TXT."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup
from defusedxml import ElementTree as DefusedET

from padroniza.core.contracts import (
    AuditSeverity,
    CancellationToken,
    CellValue,
    ImportedDataset,
    ImportedTable,
    ImportFormat,
    ImportIssue,
    ImportOptions,
    ProgressCallback,
)
from padroniza.core.exceptions import ImportFileError
from padroniza.importers.base import BaseImporter
from padroniza.importers.csv_importer import CsvImporter, _detect_encoding
from padroniza.importers.helpers import build_imported_table


class StructuredTextImporter(BaseImporter):
    """Lê dados tabulares de JSON, XML (sem XXE), HTML e TXT."""

    supported_formats = (
        ImportFormat.JSON,
        ImportFormat.XML,
        ImportFormat.HTML,
        ImportFormat.TXT,
    )

    def read(
        self,
        file_path: Path,
        options: ImportOptions,
        *,
        detected_format: ImportFormat,
        cancel_token: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
    ) -> ImportedDataset:
        _ = progress
        if detected_format == ImportFormat.JSON:
            return self._read_json(file_path, options)
        if detected_format == ImportFormat.XML:
            return self._read_xml(file_path, options)
        if detected_format == ImportFormat.HTML:
            return self._read_html(file_path, options)
        return self._read_txt(file_path, options, cancel_token=cancel_token)

    def _read_json(self, file_path: Path, options: ImportOptions) -> ImportedDataset:
        raw_bytes = file_path.read_bytes()
        encoding, _ = _detect_encoding(raw_bytes)
        try:
            # parse_float=str evita perda de precisão decimal em JSON!
            data: Any = json.loads(raw_bytes.decode(encoding), parse_float=str, parse_int=str)
        except Exception as exc:
            raise ImportFileError(f"JSON inválido em '{file_path.name}': {exc}") from exc

        if options.json_record_path:
            for part in options.json_record_path.split("."):
                if isinstance(data, dict) and part in data:
                    data = data[part]
                else:
                    raise ImportFileError(
                        f"Caminho JSON não encontrado: '{options.json_record_path}'."
                    )

        if isinstance(data, dict):
            # Procura automaticamente a primeira lista caso o root seja objeto.
            lists = [(k, v) for k, v in data.items() if isinstance(v, list)]
            data = lists[0][1] if lists else [data]

        if not isinstance(data, list):
            raise ImportFileError("A estrutura JSON deve conter uma lista de registros.")

        matrix: list[list[CellValue]] = []
        if data and all(isinstance(item, dict) for item in data):
            keys: list[str] = []
            for item in data:
                for k in item:
                    if k not in keys:
                        keys.append(str(k))
            matrix.append(
                [
                    CellValue.from_raw_text(k, source_ref=f"json:header:{i + 1}")
                    for i, k in enumerate(keys)
                ]
            )
            for r_idx, item in enumerate(data, start=1):
                row_cells: list[CellValue] = []
                for _c_idx, k in enumerate(keys, start=1):
                    val = item.get(k)
                    ref = f"json:r{r_idx}:{k}"
                    if val is None:
                        row_cells.append(CellValue.empty(ref))
                    elif isinstance(val, (dict, list)):
                        row_cells.append(
                            CellValue.from_raw_text(
                                json.dumps(val, ensure_ascii=False), source_ref=ref
                            )
                        )
                    else:
                        row_cells.append(CellValue.from_raw_text(str(val), source_ref=ref))
                matrix.append(row_cells)
        else:
            for r_idx, item in enumerate(data, start=1):
                row_items = item if isinstance(item, list) else [item]
                matrix.append(
                    [
                        CellValue.empty(f"json:r{r_idx}:c{c_idx}")
                        if v is None
                        else CellValue.from_raw_text(str(v), source_ref=f"json:r{r_idx}:c{c_idx}")
                        for c_idx, v in enumerate(row_items, start=1)
                    ]
                )

        table = build_imported_table(file_path.stem, matrix, options)
        return ImportedDataset(
            detected_format=ImportFormat.JSON,
            tables=[table],
            issues=table.issues,
            available_sources=[file_path.stem],
            parameters_used={"encoding": encoding, "has_header": options.has_header},
        )

    def _read_xml(self, file_path: Path, options: ImportOptions) -> ImportedDataset:
        try:
            tree = DefusedET.parse(str(file_path))
        except Exception as exc:
            raise ImportFileError(f"XML inválido ou inseguro em '{file_path.name}': {exc}") from exc

        root = tree.getroot()
        if root is None:
            raise ImportFileError(f"XML vazio: '{file_path.name}'.")

        records = (
            list(root.findall(f".//{options.xml_record_tag}"))
            if options.xml_record_tag
            else list(root)
        )
        if not records:
            return ImportedDataset(
                detected_format=ImportFormat.XML,
                tables=[],
                issues=[
                    ImportIssue(
                        severity=AuditSeverity.WARNING,
                        code="NO_RECORDS_FOUND",
                        message="Nenhum registro XML encontrado.",
                    )
                ],
                available_sources=[],
            )

        keys: list[str] = []
        for rec in records:
            for child in rec:
                if child.tag not in keys:
                    keys.append(child.tag)

        matrix: list[list[CellValue]] = []
        if keys:
            matrix.append(
                [
                    CellValue.from_raw_text(k, source_ref=f"xml:header:{i + 1}")
                    for i, k in enumerate(keys)
                ]
            )
            for r_idx, rec in enumerate(records, start=1):
                row_cells: list[CellValue] = []
                for k in keys:
                    child = rec.find(k)
                    ref = f"xml:r{r_idx}:{k}"
                    if child is None or child.text is None:
                        row_cells.append(CellValue.empty(ref))
                    else:
                        row_cells.append(CellValue.from_raw_text(child.text, source_ref=ref))
                matrix.append(row_cells)
        else:
            for r_idx, rec in enumerate(records, start=1):
                text = rec.text
                ref = f"xml:r{r_idx}:{rec.tag}"
                matrix.append(
                    [
                        CellValue.empty(ref)
                        if text is None
                        else CellValue.from_raw_text(text, source_ref=ref)
                    ]
                )

        table = build_imported_table(root.tag, matrix, options)
        return ImportedDataset(
            detected_format=ImportFormat.XML,
            tables=[table],
            issues=table.issues,
            available_sources=[root.tag],
            parameters_used={"record_tag": options.xml_record_tag or "children"},
        )

    def _read_html(self, file_path: Path, options: ImportOptions) -> ImportedDataset:
        raw_bytes = file_path.read_bytes()
        encoding = options.encoding or _detect_encoding(raw_bytes)[0]
        soup = BeautifulSoup(raw_bytes.decode(encoding, errors="replace"), "lxml")
        for tag in soup(["script", "style"]):
            tag.decompose()

        html_tables = soup.find_all("table")
        available = [f"Tabela {i}" for i in range(1, len(html_tables) + 1)]
        if not html_tables:
            return ImportedDataset(
                detected_format=ImportFormat.HTML,
                tables=[],
                issues=[
                    ImportIssue(
                        severity=AuditSeverity.WARNING,
                        code="NO_TABLES_FOUND",
                        message="Nenhuma tag <table> encontrada no HTML.",
                    )
                ],
                available_sources=[],
            )

        selected = set(options.selected_sources) if options.selected_sources else None
        tables: list[ImportedTable] = []
        issues: list[ImportIssue] = []

        for t_idx, tbl in enumerate(html_tables, start=1):
            source_name = f"Tabela {t_idx}"
            if selected is not None and source_name not in selected:
                continue
            matrix: list[list[CellValue]] = []
            for r_idx, tr in enumerate(tbl.find_all("tr"), start=1):
                cells = tr.find_all(["th", "td"])
                row_cells: list[CellValue] = []
                for c_idx, cell in enumerate(cells, start=1):
                    ref = f"html:t{t_idx}:r{r_idx}:c{c_idx}"
                    text = cell.get_text()
                    row_cells.append(
                        CellValue.empty(ref)
                        if text == ""
                        else CellValue.from_raw_text(text, source_ref=ref)
                    )
                matrix.append(row_cells)
            parsed = build_imported_table(source_name, matrix, options)
            tables.append(parsed)
            issues.extend(parsed.issues)

        return ImportedDataset(
            detected_format=ImportFormat.HTML,
            tables=tables,
            issues=issues,
            available_sources=available,
            parameters_used={"encoding": encoding},
        )

    def _read_txt(
        self,
        file_path: Path,
        options: ImportOptions,
        *,
        cancel_token: CancellationToken | None,
    ) -> ImportedDataset:
        if options.delimiter:
            return CsvImporter().read(
                file_path,
                options,
                detected_format=ImportFormat.TXT,
                cancel_token=cancel_token,
            )

        raw_bytes = file_path.read_bytes()
        encoding = options.encoding or _detect_encoding(raw_bytes)[0]
        text = raw_bytes.decode(encoding, errors="replace")
        # Se parecer claramente delimitado (múltiplos ';' ou '\t'), reutiliza CsvImporter.
        sample = text[:8192]
        if sample.count(";") >= 3 or sample.count("\t") >= 3:
            return CsvImporter().read(
                file_path,
                options,
                detected_format=ImportFormat.TXT,
                cancel_token=cancel_token,
            )

        matrix = [
            [
                CellValue.empty(f"txt:r{idx}")
                if line == ""
                else CellValue.from_raw_text(line, source_ref=f"txt:r{idx}")
            ]
            for idx, line in enumerate(text.splitlines(), start=1)
        ]
        txt_opts = options.model_copy(update={"has_header": False})
        table = build_imported_table(file_path.stem, matrix, txt_opts)
        return ImportedDataset(
            detected_format=ImportFormat.TXT,
            tables=[table],
            issues=table.issues,
            available_sources=[file_path.stem],
            parameters_used={"encoding": encoding, "mode": "lines"},
        )
