"""Utilitários de segurança local: validação de caminhos, magic bytes e SHA-256."""

from padroniza.security.file_inspector import compute_sha256, inspect_file
from padroniza.security.libreoffice import convert_with_libreoffice
from padroniza.security.path_guard import (
    ensure_within_directory,
    resolve_non_overwriting_path,
    sanitize_filename,
)

__all__ = [
    "compute_sha256",
    "convert_with_libreoffice",
    "ensure_within_directory",
    "inspect_file",
    "resolve_non_overwriting_path",
    "sanitize_filename",
]
