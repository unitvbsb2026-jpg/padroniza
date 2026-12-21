"""Importador CSV/TSV com detecção de encoding e separador (sem Pandas)."""

from __future__ import annotations

import csv
from pathlib import Path

from charset_normalizer import from_bytes

from padroniza.core.contracts import (
    AuditSeverity,
    CancellationToken,
    CellValue,
    ImportedDataset,
    ImportFormat,
    ImportIssue,
    ImportOptions,
    ProgressCallback,
    ProgressUpdate,
)
from padroniza.core.exceptions import ImportFileError
from padroniza.importers.base import BaseImporter
from padroniza.importers.helpers import build_imported_table

_CANDIDATE_DELIMITERS = (";", ",", "\t", "|")


def _detect_encoding(raw_bytes: bytes) -> tuple[str, bool]:
    """Detecta codificação priorizando UTF-8/BOM e favorecendo cp1252 em PT-BR."""
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig", True
    try:
        raw_bytes.decode("utf-8")
        return "utf-8", True
    except UnicodeDecodeError:
        pass

    result = from_bytes(raw_bytes[:200_000]).best()
    if result is not None and result.encoding:
        # Em amostras curtas em português, charset-normalizer pode confundir cp1252
        # com encodings do Leste Europeu (cp1250/cp1254/iso8859_2); nesses casos,
        # preferimos cp1252 no ambiente Windows PT-BR (com aviso ao usuário).
        detected = result.encoding.lower()
        if detected in ("cp1252", "latin_1", "iso8859_1"):
            return detected, False
        if result.language and result.language.lower() == "portuguese":
            return detected, False
        if detected in ("cp1250", "cp1254", "cp1257", "iso8859_2", "iso8859_9", "mac_roman"):
            try:
                raw_bytes.decode("cp1252")
                return "cp1252", False
            except UnicodeDecodeError:
                pass
        return result.encoding, False
    return "cp1252", False


def _detect_delimiter(sample_text: str, *, default_tab: bool = False) -> str:
    if default_tab:
        return "\t"
    try:
        dialect = csv.Sniffer().sniff(sample_text, delimiters=";,\t|")
        return dialect.delimiter
    except csv.Error:
        pass
    counts = {sep: sample_text.count(sep) for sep in _CANDIDATE_DELIMITERS}
    best = max(counts, key=lambda k: counts[k])
    return best if counts[best] > 0 else ","


class CsvImporter(BaseImporter):
    """Lê arquivos CSV e TSV preservando cada campo como texto bruto exato."""

    supported_formats = (ImportFormat.CSV, ImportFormat.TSV)

    def read(
        self,
        file_path: Path,
        options: ImportOptions,
        *,
        detected_format: ImportFormat,
        cancel_token: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
    ) -> ImportedDataset:
        issues: list[ImportIssue] = []
        raw_bytes = file_path.read_bytes()

        if options.encoding:
            encoding = options.encoding
            encoding_confident = True
        else:
            encoding, encoding_confident = _detect_encoding(raw_bytes)
            if not encoding_confident:
                issues.append(
                    ImportIssue(
                        severity=AuditSeverity.INFO,
                        code="ENCODING_DETECTED",
                        message=f"Codificação detectada automaticamente: {encoding}.",
                    )
                )

        try:
            text = raw_bytes.decode(encoding)
        except (UnicodeDecodeError, LookupError) as exc:
            raise ImportFileError(
                f"Não foi possível decodificar '{file_path.name}' com encoding '{encoding}': {exc}"
            ) from exc

        delimiter = options.delimiter or _detect_delimiter(
            text[:16_384],
            default_tab=(detected_format == ImportFormat.TSV),
        )

        if progress:
            progress(ProgressUpdate(current=1, total=2, message=f"Lendo {file_path.name}..."))

        reader = csv.reader(
            text.splitlines(),
            delimiter=delimiter,
            quotechar=options.quotechar or '"',
        )

        matrix: list[list[CellValue]] = []
        for r_idx, row in enumerate(reader, start=1):
            if cancel_token and r_idx % 2000 == 0:
                cancel_token.raise_if_cancelled()
            cells: list[CellValue] = []
            for c_idx, value in enumerate(row, start=1):
                ref = f"linha:{r_idx}:col:{c_idx}"
                # Campo completamente vazio em CSV vira EMPTY; com valor mantém exato.
                if value == "":
                    cells.append(CellValue.empty(ref))
                else:
                    cells.append(CellValue.from_raw_text(value, source_ref=ref))
            matrix.append(cells)

        table = build_imported_table(
            file_path.stem,
            matrix,
            options,
            issues=issues,
            metadata={"encoding": encoding, "delimiter": delimiter},
        )
        if progress:
            progress(ProgressUpdate(current=2, total=2, message="Leitura concluída."))

        return ImportedDataset(
            detected_format=detected_format,
            tables=[table],
            issues=table.issues,
            available_sources=[file_path.stem],
            parameters_used={
                "encoding": encoding,
                "delimiter": delimiter,
                "quotechar": options.quotechar,
                "has_header": options.has_header,
                "header_row_index": options.header_row_index,
            },
        )
