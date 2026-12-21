"""Inspeção de segurança, hash SHA-256 em streaming e detecção por magic bytes."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

from padroniza.core.contracts.imports import FileInspectionResult, ImportFormat
from padroniza.core.exceptions import ImportFileError

_CHUNK_SIZE = 1024 * 1024  # 1 MB

_EXT_FORMAT_MAP: dict[str, ImportFormat] = {
    ".xlsx": ImportFormat.XLSX,
    ".xlsm": ImportFormat.XLSX,
    ".xls": ImportFormat.XLS,
    ".ods": ImportFormat.ODS,
    ".csv": ImportFormat.CSV,
    ".tsv": ImportFormat.TSV,
    ".docx": ImportFormat.DOCX,
    ".docm": ImportFormat.DOCX,
    ".doc": ImportFormat.DOC,
    ".odt": ImportFormat.ODT,
    ".rtf": ImportFormat.RTF,
    ".pdf": ImportFormat.PDF,
    ".txt": ImportFormat.TXT,
    ".json": ImportFormat.JSON,
    ".xml": ImportFormat.XML,
    ".html": ImportFormat.HTML,
    ".htm": ImportFormat.HTML,
    ".png": ImportFormat.IMAGE,
    ".jpg": ImportFormat.IMAGE,
    ".jpeg": ImportFormat.IMAGE,
    ".tif": ImportFormat.IMAGE,
    ".tiff": ImportFormat.IMAGE,
}

_FORMAT_MIME_MAP: dict[ImportFormat, str] = {
    ImportFormat.XLSX: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ImportFormat.XLS: "application/vnd.ms-excel",
    ImportFormat.ODS: "application/vnd.oasis.opendocument.spreadsheet",
    ImportFormat.CSV: "text/csv",
    ImportFormat.TSV: "text/tab-separated-values",
    ImportFormat.DOCX: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ImportFormat.DOC: "application/msword",
    ImportFormat.ODT: "application/vnd.oasis.opendocument.text",
    ImportFormat.RTF: "application/rtf",
    ImportFormat.PDF: "application/pdf",
    ImportFormat.TXT: "text/plain",
    ImportFormat.JSON: "application/json",
    ImportFormat.XML: "application/xml",
    ImportFormat.HTML: "text/html",
    ImportFormat.IMAGE: "image/*",
    ImportFormat.UNKNOWN: "application/octet-stream",
}


def compute_sha256(file_path: Path) -> str:
    """Calcula SHA-256 em streaming sem carregar arquivos gigantes em memória."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(_CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _inspect_zip_container(file_path: Path) -> tuple[ImportFormat, bool, list[str]]:
    """Identifica o formato real dentro de contêineres ZIP (OOXML / OpenDocument)."""
    warnings: list[str] = []
    has_macros = False
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            names = set(zf.namelist())
            lower_names = {n.lower() for n in names}

            if any(
                n.endswith(("vbaproject.bin", "vbadata.xml")) or "/macros/" in n
                for n in lower_names
            ):
                has_macros = True
                warnings.append(
                    "Macros ou código embutido detectado no arquivo. "
                    "O PADRONIZA jamais executa macros."
                )

            if any(n.startswith("xl/") for n in names):
                return ImportFormat.XLSX, has_macros, warnings
            if any(n.startswith("word/") for n in names):
                return ImportFormat.DOCX, has_macros, warnings

            if "mimetype" in names:
                mime = zf.read("mimetype").decode("ascii", errors="ignore").strip()
                if "spreadsheet" in mime:
                    return ImportFormat.ODS, has_macros, warnings
                if "text" in mime:
                    return ImportFormat.ODT, has_macros, warnings
    except zipfile.BadZipFile:
        warnings.append("Arquivo ZIP inválido ou corrompido.")
    return ImportFormat.UNKNOWN, has_macros, warnings


def _detect_format_from_bytes(
    file_path: Path, header: bytes
) -> tuple[ImportFormat, bool, list[str]]:
    """Identifica formato real por magic bytes, sem confiar apenas na extensão."""
    ext = file_path.suffix.lower()
    ext_fmt = _EXT_FORMAT_MAP.get(ext, ImportFormat.UNKNOWN)

    if header.startswith(b"%PDF-"):
        return ImportFormat.PDF, False, []

    if header.startswith(b"PK\x03\x04") or header.startswith(b"PK\x05\x06"):
        return _inspect_zip_container(file_path)

    # Contêiner legado OLE2 (XLS / DOC)
    if header.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        if ext == ".doc":
            return ImportFormat.DOC, False, []
        if ext == ".xls":
            return ImportFormat.XLS, False, []
        return ImportFormat.XLS, False, ["Contêiner OLE2 detectado; assumindo planilha XLS."]

    if header.startswith(b"{\\rtf"):
        return ImportFormat.RTF, False, []

    # Imagens conhecidas
    if (
        header.startswith(b"\x89PNG\r\n\x1a\n")
        or header.startswith(b"\xff\xd8\xff")
        or header.startswith((b"II*\x00", b"MM\x00*"))
    ):
        return ImportFormat.IMAGE, False, []

    # Formatos textuais estruturados
    sample = header.lstrip(b"\xef\xbb\xbf\r\n\t ")
    if sample.startswith((b"{", b"[")):
        if ext_fmt == ImportFormat.JSON:
            return ImportFormat.JSON, False, []
        # Se terminar como JSON válido ou extensão desconhecida, trata como JSON
        if ext in (".json", ".txt", ""):
            return ImportFormat.JSON, False, []

    lower_sample = sample[:256].lower()
    if lower_sample.startswith((b"<!doctype html", b"<html", b"<table")):
        return ImportFormat.HTML, False, []
    if lower_sample.startswith(b"<?xml") or ext == ".xml":
        return ImportFormat.XML, False, []

    if ext_fmt in (ImportFormat.CSV, ImportFormat.TSV, ImportFormat.TXT, ImportFormat.HTML):
        return ext_fmt, False, []

    return ImportFormat.UNKNOWN, False, []


def inspect_file(file_path: Path) -> FileInspectionResult:
    """Executa inspeção completa (tamanho, SHA-256, magic bytes e macros)."""
    if not file_path.is_file():
        raise ImportFileError(f"Arquivo não encontrado: {file_path}")

    with file_path.open("rb") as fh:
        header = fh.read(4096)

    detected_fmt, has_macros, warnings = _detect_format_from_bytes(file_path, header)
    ext_fmt = _EXT_FORMAT_MAP.get(file_path.suffix.lower(), ImportFormat.UNKNOWN)
    ext_matches = ext_fmt == detected_fmt or (
        ext_fmt == ImportFormat.UNKNOWN and detected_fmt != ImportFormat.UNKNOWN
    )
    if ext_fmt != ImportFormat.UNKNOWN and detected_fmt != ImportFormat.UNKNOWN and not ext_matches:
        warnings.append(
            f"Extensão '{file_path.suffix}' diverge do formato real detectado "
            f"({detected_fmt.value}). Será usado o formato real."
        )

    return FileInspectionResult(
        original_name=file_path.name,
        size_bytes=file_path.stat().st_size,
        sha256=compute_sha256(file_path),
        detected_format=detected_fmt,
        detected_mime=_FORMAT_MIME_MAP.get(detected_fmt, "application/octet-stream"),
        extension_matches=ext_matches,
        has_macros=has_macros,
        warnings=warnings,
    )
