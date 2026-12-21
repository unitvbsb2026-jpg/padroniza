"""Módulo de configuração local do PADRONIZA."""

from padroniza.config.logging_config import configure_logging
from padroniza.config.paths import AppPaths
from padroniza.config.settings import (
    AppSettings,
    LogLevel,
    ThemeMode,
    detect_libreoffice_path,
    detect_tesseract_path,
)

__all__ = [
    "AppPaths",
    "AppSettings",
    "LogLevel",
    "ThemeMode",
    "configure_logging",
    "detect_libreoffice_path",
    "detect_tesseract_path",
]
