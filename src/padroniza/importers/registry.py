"""Fábrica padrão do registro de importadores universais."""

from __future__ import annotations

from padroniza.importers.base import BaseImporter, ImporterRegistry
from padroniza.importers.csv_importer import CsvImporter
from padroniza.importers.docx_importer import DocxImporter
from padroniza.importers.legacy_doc_importer import LegacyDocumentImporter, OcrImageImporter
from padroniza.importers.odf_importer import OdfImporter
from padroniza.importers.pdf_importer import PdfImporter
from padroniza.importers.structured_text_importer import StructuredTextImporter
from padroniza.importers.xls_importer import XlsImporter
from padroniza.importers.xlsx_importer import XlsxImporter


def create_default_registry() -> ImporterRegistry:
    """Registra todos os importadores suportados pelo PADRONIZA."""
    registry = ImporterRegistry()
    for importer in (
        XlsxImporter(),
        XlsImporter(),
        OdfImporter(),
        CsvImporter(),
        DocxImporter(),
        PdfImporter(),
        StructuredTextImporter(),
        LegacyDocumentImporter(),
        OcrImageImporter(),
    ):
        registry.register(importer)
    return registry


__all__ = ["BaseImporter", "ImporterRegistry", "create_default_registry"]
