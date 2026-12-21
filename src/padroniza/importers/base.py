"""Interface comum ``BaseImporter`` e registro extensível de importadores."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from padroniza.core.contracts import (
    CancellationToken,
    ImportedDataset,
    ImportFormat,
    ImportOptions,
    ProgressCallback,
)
from padroniza.core.exceptions import ImportFileError


class BaseImporter(ABC):
    """Contrato único implementado por todos os importadores do PADRONIZA."""

    supported_formats: tuple[ImportFormat, ...]

    @abstractmethod
    def read(
        self,
        file_path: Path,
        options: ImportOptions,
        *,
        detected_format: ImportFormat,
        cancel_token: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
    ) -> ImportedDataset:
        """Lê o arquivo preservando dados brutos sem alterar o arquivo original."""


class ImporterRegistry:
    """Resolve dinamicamente o importador adequado para um ``ImportFormat``."""

    def __init__(self) -> None:
        self._importers: dict[ImportFormat, BaseImporter] = {}

    def register(self, importer: BaseImporter) -> None:
        for fmt in importer.supported_formats:
            self._importers[fmt] = importer

    def get(self, fmt: ImportFormat) -> BaseImporter:
        importer = self._importers.get(fmt)
        if importer is None:
            raise ImportFileError(f"Formato ainda não suportado para importação: {fmt.value}")
        return importer

    def supports(self, fmt: ImportFormat) -> bool:
        return fmt in self._importers
