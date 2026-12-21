"""Validação segura de caminhos locais e proteção contra sobrescrita."""

from __future__ import annotations

from pathlib import Path

from padroniza.core.exceptions import SecurityError


def ensure_within_directory(base_dir: Path, target_path: Path) -> Path:
    """Garante que ``target_path`` resida dentro de ``base_dir`` (anti path traversal)."""
    resolved_base = base_dir.resolve()
    resolved_target = target_path.resolve()
    try:
        resolved_target.relative_to(resolved_base)
    except ValueError as exc:
        raise SecurityError(
            "Acesso bloqueado: o caminho solicitado está fora do diretório permitido.",
            details={"base_dir": str(resolved_base), "target_path": str(resolved_target)},
        ) from exc
    return resolved_target


def sanitize_filename(name: str) -> str:
    """Remove caracteres inseguros de nomes de arquivo preservando legibilidade."""
    cleaned = Path(name).name
    allowed = []
    for ch in cleaned:
        if ch.isalnum() or ch in ("-", "_", ".", " "):
            allowed.append(ch)
        else:
            allowed.append("_")
    result = "".join(allowed).strip(" .")
    return result or "arquivo"


def resolve_non_overwriting_path(target_path: Path) -> Path:
    """Retorna caminho único caso o destino já exista (nunca sobrescreve)."""
    if not target_path.exists():
        return target_path
    stem = target_path.stem
    suffix = target_path.suffix
    parent = target_path.parent
    counter = 2
    while True:
        candidate = parent / f"{stem}_v{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1
