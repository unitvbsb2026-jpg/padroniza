"""Importadores para documentos legados (DOC, RTF) e adaptador opcional OCR."""

from __future__ import annotations

import tempfile
from pathlib import Path

from striprtf.striprtf import rtf_to_text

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
from padroniza.importers.docx_importer import DocxImporter
from padroniza.importers.helpers import build_imported_table
from padroniza.security import convert_with_libreoffice


class LegacyDocumentImporter(BaseImporter):
    """Converte DOC/RTF via LibreOffice em pasta temporária isolada."""

    supported_formats = (ImportFormat.DOC, ImportFormat.RTF)

    def read(
        self,
        file_path: Path,
        options: ImportOptions,
        *,
        detected_format: ImportFormat,
        cancel_token: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
    ) -> ImportedDataset:
        if detected_format == ImportFormat.DOC:
            with tempfile.TemporaryDirectory(prefix="padroniza_doc_") as tmp:
                converted = convert_with_libreoffice(
                    file_path,
                    Path(tmp),
                    target_format="docx",
                )
                dataset = DocxImporter().read(
                    converted,
                    options,
                    detected_format=ImportFormat.DOCX,
                    cancel_token=cancel_token,
                    progress=progress,
                )
            return ImportedDataset(
                detected_format=ImportFormat.DOC,
                tables=dataset.tables,
                issues=[
                    ImportIssue(
                        severity=AuditSeverity.WARNING,
                        code="LEGACY_CONVERTED_VIA_LIBREOFFICE",
                        message=(
                            "Arquivo DOC legado convertido temporariamente via LibreOffice. "
                            "Confira a pré-visualização para validar a fidelidade."
                        ),
                    ),
                    *dataset.issues,
                ],
                available_sources=dataset.available_sources,
                parameters_used={**dataset.parameters_used, "converted_from": "DOC"},
            )

        # RTF: tenta extração local simples via striprtf (sem modificar o original).
        try:
            raw_text = file_path.read_text(encoding="latin-1", errors="replace")
            plain = str(rtf_to_text(raw_text))  # type: ignore[no-untyped-call]
        except Exception as exc:
            raise ImportFileError(f"Falha ao ler arquivo RTF '{file_path.name}': {exc}") from exc

        matrix = [
            [
                CellValue.empty(f"rtf:r{i}")
                if not line
                else CellValue.from_raw_text(line, source_ref=f"rtf:r{i}")
            ]
            for i, line in enumerate(plain.splitlines(), start=1)
        ]
        table = build_imported_table(
            file_path.stem, matrix, options.model_copy(update={"has_header": False})
        )
        return ImportedDataset(
            detected_format=ImportFormat.RTF,
            tables=[table],
            issues=[
                ImportIssue(
                    severity=AuditSeverity.WARNING,
                    code="RTF_PLAIN_TEXT_EXTRACTION",
                    message=(
                        "RTF importado como linhas de texto. Para tabelas complexas em RTF, "
                        "converta via LibreOffice ou salve como DOCX."
                    ),
                ),
                *table.issues,
            ],
            available_sources=[file_path.stem],
        )


class OcrImageImporter(BaseImporter):
    """Importa tabelas de imagens (PNG, JPG, TIFF multipágina) via OCR local."""

    supported_formats = (ImportFormat.IMAGE,)

    def read(
        self,
        file_path: Path,
        options: ImportOptions,
        *,
        detected_format: ImportFormat,
        cancel_token: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
    ) -> ImportedDataset:
        from PIL import Image, ImageSequence

        from padroniza.importers.ocr import ocr_page, ocr_status, page_to_table

        available_ok, message = ocr_status()
        if not available_ok:
            raise ImportFileError(message)
        try:
            image = Image.open(file_path)
            frames = [frame.copy() for frame in ImageSequence.Iterator(image)]
        except Exception as exc:
            raise ImportFileError(f"Não foi possível abrir a imagem '{file_path.name}'.") from exc

        tables: list[ImportedTable] = []
        issues: list[ImportIssue] = []
        sources = [f"Imagem {i}" for i in range(1, len(frames) + 1)]
        selected = set(options.selected_sources) if options.selected_sources else None
        for idx, frame in enumerate(frames, start=1):
            source = sources[idx - 1]
            if selected is not None and source not in selected:
                continue
            if cancel_token:
                cancel_token.raise_if_cancelled()
            if progress:
                progress(
                    ProgressUpdate(
                        current=idx, total=len(frames), message=f"Reconhecendo texto ({source})..."
                    )
                )
            result = ocr_page(frame, cancel_token)
            table = page_to_table(result, source, options, f"img{idx}")
            if table is None:
                issues.append(
                    ImportIssue(
                        severity=AuditSeverity.WARNING,
                        code="OCR_NO_TEXT",
                        message=f"{source}: nenhum texto reconhecido.",
                        location=source,
                    )
                )
                continue
            tables.append(table)
            issues.extend(table.issues)
        return ImportedDataset(
            detected_format=detected_format,
            tables=tables,
            issues=issues,
            available_sources=sources,
            parameters_used={"ocr": True, "frames": len(frames)},
        )
