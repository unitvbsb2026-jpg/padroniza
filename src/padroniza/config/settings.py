"""Configurações tipadas do PADRONIZA e autodetecção de ferramentas locais."""

from __future__ import annotations

import getpass
import os
import shutil
import sys
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from padroniza.config.paths import AppPaths

ThemeMode = Literal["light", "dark"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


def _default_operator() -> str:
    try:
        return getpass.getuser() or "usuario_local"
    except Exception:
        return "usuario_local"


def user_data_dir() -> Path:
    """Pasta de dados do usuário (gravável mesmo com o programa em "Arquivos de Programas")."""
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "PADRONIZA"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else Path.home() / ".local" / "share") / "padroniza"


def _detect_default_root() -> Path:
    """Raiz dos dados: o repositório em desenvolvimento; a pasta do usuário quando instalado."""
    if getattr(sys, "frozen", False):
        return user_data_dir()
    candidate = Path(__file__).resolve().parents[3]
    if (candidate / "pyproject.toml").is_file():
        return candidate
    return user_data_dir()


def detect_libreoffice_path() -> Path | None:
    """Detecta o executável do LibreOffice no sistema, sem modificar o ambiente."""
    in_path = shutil.which("soffice") or shutil.which("libreoffice")
    if in_path:
        return Path(in_path)

    windows_candidates = (
        Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
        Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
    )
    for candidate in windows_candidates:
        if candidate.is_file():
            return candidate
    return None


def detect_tesseract_path() -> Path | None:
    """Detecta o Tesseract: primeiro o embutido no instalador, depois o do sistema."""
    if getattr(sys, "frozen", False):
        bundled = Path(sys.executable).resolve().parent / "tesseract" / "tesseract.exe"
        if bundled.is_file():
            return bundled
    in_path = shutil.which("tesseract")
    if in_path:
        return Path(in_path)

    windows_candidates = (
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    )
    for candidate in windows_candidates:
        if candidate.is_file():
            return candidate
    return None


class AppSettings(BaseSettings):
    """Configurações globais carregáveis de ambiente (.env) ou valores padrão."""

    model_config = SettingsConfigDict(
        env_prefix="PADRONIZA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PADRONIZA"
    language: str = "pt-BR"
    theme: ThemeMode = "light"
    log_level: LogLevel = "INFO"
    environment: Literal["development", "production", "test"] = "development"

    # Nome registrado na trilha de auditoria e nos relatórios de conferência.
    operator_name: str = Field(default_factory=_default_operator, min_length=1, max_length=120)

    root_dir: Path = Field(default_factory=_detect_default_root)
    storage_dir: Path | None = None

    libreoffice_path: Path | None = Field(default_factory=detect_libreoffice_path)
    tesseract_path: Path | None = Field(default_factory=detect_tesseract_path)

    import_batch_size: int = Field(default=5000, ge=100, le=100_000)
    log_max_bytes: int = Field(default=5 * 1024 * 1024, ge=65_536)
    log_backup_count: int = Field(default=5, ge=1, le=20)

    def build_paths(self) -> AppPaths:
        """Retorna os caminhos estruturados derivados das configurações."""
        return AppPaths.from_root(self.root_dir, self.storage_dir)

    @property
    def has_libreoffice(self) -> bool:
        """Indica se o executável do LibreOffice está acessível."""
        return self.libreoffice_path is not None and self.libreoffice_path.is_file()

    @property
    def has_tesseract(self) -> bool:
        """Indica se o executável do Tesseract OCR está acessível."""
        return self.tesseract_path is not None and self.tesseract_path.is_file()
