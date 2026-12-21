"""Importador de PDF digital (pdfplumber + PyMuPDF) com aviso para PDFs escaneados."""

from __future__ import annotations

import os
from pathlib import Path

import pdfplumber
import pymupdf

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
    ProgressUpdate,
)
from padroniza.core.exceptions import ImportFileError
from padroniza.importers.base import BaseImporter
from padroniza.importers.helpers import build_imported_table

RawTable = list[list[str | None]]
_PARALLEL_MIN_PAGES = 24


def _extract_pages(path: str, pages: list[int]) -> list[tuple[int, int, RawTable]]:
    """Extrai as tabelas das páginas indicadas (executado também em processos filhos)."""
    found: list[tuple[int, int, RawTable]] = []
    with pdfplumber.open(path) as pdf:
        for p_idx in pages:
            extracted = pdf.pages[p_idx - 1].extract_tables() or []
            for t_idx, raw in enumerate(extracted, start=1):
                found.append((p_idx, t_idx, [list(row) for row in raw]))
    return found


def _extract_raw_tables(
    file_path: Path,
    pages: list[int],
    cancel_token: CancellationToken | None,
    progress: ProgressCallback | None,
    page_count: int,
) -> list[tuple[int, int, RawTable]]:
    """Extrai em paralelo (vários núcleos) quando o PDF é grande; o resultado e a
    ordem são idênticos aos da extração sequencial."""
    workers = min(os.cpu_count() or 1, 8)
    if len(pages) >= _PARALLEL_MIN_PAGES and workers > 1:
        from concurrent.futures import ProcessPoolExecutor

        size = max(len(pages) // (workers * 2), 4)
        chunks = [pages[i : i + size] for i in range(0, len(pages), size)]
        try:
            results: list[tuple[int, int, RawTable]] = []
            with ProcessPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(_extract_pages, str(file_path), c) for c in chunks]
                for done, future in enumerate(futures, start=1):
                    if cancel_token:
                        cancel_token.raise_if_cancelled()
                    results.extend(future.result())
                    if progress:
                        progress(
                            ProgressUpdate(
                                current=min(done * size, len(pages)),
                                total=page_count,
                                message="Extraindo tabelas do PDF (em paralelo)...",
                            )
                        )
            return results
        except (OSError, RuntimeError, ImportError):
            pass  # ambiente sem multiprocessamento: segue no modo sequencial
    results = []
    with pdfplumber.open(str(file_path)) as pdf:
        for done, p_idx in enumerate(pages, start=1):
            if cancel_token:
                cancel_token.raise_if_cancelled()
            if progress:
                progress(
                    ProgressUpdate(
                        current=done,
                        total=page_count,
                        message=f"Extraindo tabelas da Página {p_idx}...",
                    )
                )
            extracted = pdf.pages[p_idx - 1].extract_tables() or []
            for t_idx, raw in enumerate(extracted, start=1):
                results.append((p_idx, t_idx, [list(row) for row in raw]))
    return results


class PdfImporter(BaseImporter):
    """Extrai tabelas de PDFs digitais (texto) e escaneados (OCR) sem mascarar incertezas."""

    supported_formats = (ImportFormat.PDF,)

    def read(
        self,
        file_path: Path,
        options: ImportOptions,
        *,
        detected_format: ImportFormat,
        cancel_token: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
    ) -> ImportedDataset:
        try:
            with pymupdf.open(str(file_path)) as doc:
                page_count = doc.page_count
                text_chars = sum(len(page.get_text("text").strip()) for page in doc)
        except Exception as exc:
            raise ImportFileError(f"Falha ao abrir PDF '{file_path.name}': {exc}") from exc

        available = [f"Página {i}" for i in range(1, page_count + 1)]
        issues: list[ImportIssue] = []

        if page_count > 0 and text_chars == 0:
            return self._read_scanned(
                file_path, options, detected_format, page_count, cancel_token, progress
            )

        selected = set(options.selected_sources) if options.selected_sources else None
        tables: list[ImportedTable] = []

        wanted = [
            p for p in range(1, page_count + 1) if selected is None or f"Página {p}" in selected
        ]
        raw_tables = _extract_raw_tables(file_path, wanted, cancel_token, progress, page_count)
        for p_idx, t_idx, raw_table in raw_tables:
            source_name = f"Página {p_idx} - Tabela {t_idx}"
            matrix: list[list[CellValue]] = []
            for r_idx, row in enumerate(raw_table, start=1):
                row_cells: list[CellValue] = []
                for c_idx, cell in enumerate(row, start=1):
                    ref = f"p{p_idx}:t{t_idx}:r{r_idx}:c{c_idx}"
                    if cell is None or cell == "":
                        row_cells.append(CellValue.empty(ref))
                    else:
                        row_cells.append(CellValue.from_raw_text(str(cell), source_ref=ref))
                matrix.append(row_cells)
            parsed = build_imported_table(source_name, matrix, options)
            tables.append(parsed)
            issues.extend(parsed.issues)

        if not tables:
            issues.append(
                ImportIssue(
                    severity=AuditSeverity.WARNING,
                    code="NO_TABLES_EXTRACTED",
                    message=(
                        "O PDF contém texto, mas nenhuma estrutura tabular clara foi detectada "
                        "automaticamente."
                    ),
                )
            )
        else:
            issues.append(
                ImportIssue(
                    severity=AuditSeverity.INFO,
                    code="PDF_REVIEW_RECOMMENDED",
                    message=(
                        "Extração de PDF concluída. Revise cuidadosamente cabeçalhos e "
                        "quebras de linha antes de confirmar."
                    ),
                )
            )

        return ImportedDataset(
            detected_format=detected_format,
            tables=tables,
            issues=issues,
            available_sources=available,
            parameters_used={
                "page_count": page_count,
                "selected_sources": list(selected) if selected else available,
                "has_header": options.has_header,
                "header_row_index": options.header_row_index,
            },
        )

    def _read_scanned(
        self,
        file_path: Path,
        options: ImportOptions,
        detected_format: ImportFormat,
        page_count: int,
        cancel_token: CancellationToken | None,
        progress: ProgressCallback | None,
    ) -> ImportedDataset:
        """PDF sem texto selecionável: rasteriza cada página e aplica OCR local."""
        from PIL import Image

        from padroniza.importers.ocr import ocr_page, ocr_status, page_to_table

        available = [f"Página {i}" for i in range(1, page_count + 1)]
        issues: list[ImportIssue] = [
            ImportIssue(
                severity=AuditSeverity.WARNING,
                code="SCANNED_PDF_DETECTED",
                message=(
                    "Nenhum texto selecionável encontrado: o PDF parece escaneado e será lido "
                    "por OCR local, com revisão manual obrigatória."
                ),
            )
        ]
        ok, message = ocr_status()
        if not ok:
            issues.append(
                ImportIssue(severity=AuditSeverity.WARNING, code="OCR_UNAVAILABLE", message=message)
            )
            return ImportedDataset(
                detected_format=detected_format,
                tables=[],
                issues=issues,
                available_sources=available,
                parameters_used={"page_count": page_count, "ocr_required": True},
            )

        selected = set(options.selected_sources) if options.selected_sources else None
        tables: list[ImportedTable] = []
        with pymupdf.open(str(file_path)) as doc:
            for p_idx, page in enumerate(doc, start=1):
                label = f"Página {p_idx}"
                if selected is not None and label not in selected:
                    continue
                if cancel_token:
                    cancel_token.raise_if_cancelled()
                if progress:
                    progress(
                        ProgressUpdate(
                            current=p_idx, total=page_count, message=f"OCR da {label}..."
                        )
                    )
                pix = page.get_pixmap(dpi=300, alpha=False)
                image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                result = ocr_page(image, cancel_token)
                table = page_to_table(result, f"{label} - OCR", options, f"p{p_idx}:ocr")
                if table is None:
                    issues.append(
                        ImportIssue(
                            severity=AuditSeverity.WARNING,
                            code="OCR_NO_TEXT",
                            message=f"{label}: nenhum texto reconhecido.",
                            location=label,
                        )
                    )
                    continue
                tables.append(table)
                issues.extend(table.issues)
        return ImportedDataset(
            detected_format=detected_format,
            tables=tables,
            issues=issues,
            available_sources=available,
            parameters_used={"page_count": page_count, "ocr": True},
        )
