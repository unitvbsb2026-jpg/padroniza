"""Conversão isolada de formatos legados via LibreOffice em modo headless."""

from __future__ import annotations

import subprocess
from pathlib import Path

from padroniza.config import detect_libreoffice_path
from padroniza.core.exceptions import ImportFileError


def convert_with_libreoffice(
    source_path: Path,
    target_dir: Path,
    *,
    target_format: str,
    libreoffice_path: Path | None = None,
    timeout_seconds: int = 90,
) -> Path:
    """Converte ``source_path`` para ``target_format`` em ``target_dir`` isolado.

    Jamais altera ou sobrescreve o arquivo original.
    """
    exe = libreoffice_path or detect_libreoffice_path()
    if exe is None or not exe.is_file():
        raise ImportFileError("LibreOffice não está disponível para converter este formato legado.")

    target_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(exe),
        "--headless",
        "--norestore",
        "--convert-to",
        target_format,
        "--outdir",
        str(target_dir),
        str(source_path),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ImportFileError(
            f"Conversão via LibreOffice excedeu o tempo limite ({timeout_seconds}s)."
        ) from exc
    except OSError as exc:
        raise ImportFileError(f"Falha ao executar LibreOffice: {exc}") from exc

    if proc.returncode != 0:
        raise ImportFileError(
            f"LibreOffice falhou ao converter '{source_path.name}'.",
            details={"stderr": proc.stderr.strip(), "stdout": proc.stdout.strip()},
        )

    expected_ext = target_format.split(":", 1)[0].lstrip(".")
    output_path = target_dir / f"{source_path.stem}.{expected_ext}"
    if not output_path.is_file():
        raise ImportFileError(
            f"Arquivo convertido não encontrado após execução do LibreOffice: {output_path.name}"
        )
    return output_path
