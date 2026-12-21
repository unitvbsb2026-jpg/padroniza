"""Gerenciamento seguro dos diretórios locais da aplicação."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class AppPaths:
    """Caminhos padrão utilizados pelo PADRONIZA no armazenamento local."""

    root_dir: Path
    storage_dir: Path
    projects_dir: Path
    imports_dir: Path
    exports_dir: Path
    templates_dir: Path
    backups_dir: Path
    logs_dir: Path
    database_path: Path

    @classmethod
    def from_root(cls, root_dir: Path, storage_dir: Path | None = None) -> AppPaths:
        """Constrói os caminhos a partir do diretório raiz do projeto ou app."""
        resolved_root = root_dir.resolve()
        resolved_storage = (
            storage_dir.resolve() if storage_dir is not None else (resolved_root / "storage")
        )
        return cls(
            root_dir=resolved_root,
            storage_dir=resolved_storage,
            projects_dir=resolved_storage / "projects",
            imports_dir=resolved_storage / "imports",
            exports_dir=resolved_storage / "exports",
            templates_dir=resolved_storage / "templates",
            backups_dir=resolved_storage / "backups",
            logs_dir=resolved_storage / "logs",
            database_path=resolved_storage / "padroniza.db",
        )

    def ensure_directories(self) -> None:
        """Cria os diretórios de armazenamento caso ainda não existam."""
        for directory in (
            self.storage_dir,
            self.projects_dir,
            self.imports_dir,
            self.exports_dir,
            self.templates_dir,
            self.backups_dir,
            self.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
