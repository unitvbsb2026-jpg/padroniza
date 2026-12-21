"""Ponto de entrada do PADRONIZA."""

from __future__ import annotations

import argparse
import contextlib
import multiprocessing
from collections.abc import Sequence
from pathlib import Path

from padroniza import __app_name__, __version__
from padroniza.bootstrap import bootstrap


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="padroniza",
        description=(
            f"{__app_name__} v{__version__} — Sistema de Editoração e Padronização Documental"
        ),
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Executa apenas o diagnóstico local em linha de comando (sem abrir janela gráfica).",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Autoteste ponta a ponta em pasta temporária (importa, exporta e audita).",
    )
    parser.add_argument(
        "--require-ocr",
        action="store_true",
        help="No autoteste, falha se o OCR (Tesseract com português) não estiver disponível.",
    )
    parser.add_argument(
        "--smoke-output",
        type=Path,
        default=None,
        help="Arquivo onde gravar o resultado do autoteste (útil no executável sem console).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Inicializa o contexto base e abre a interface desktop (ou modo CLI)."""
    # Necessário no executável Windows para a extração de PDFs em paralelo.
    multiprocessing.freeze_support()
    args = _parse_args(argv)
    if args.smoke_test:
        from padroniza.diagnostics import run_smoke_test

        lines: list[str] = []

        def log(message: str) -> None:
            lines.append(message)
            # Executável sem console: não há onde imprimir, o arquivo de saída basta.
            with contextlib.suppress(OSError, ValueError, AttributeError):
                print(message, flush=True)

        ok = run_smoke_test(log, require_ocr=args.require_ocr)
        if args.smoke_output is not None:
            args.smoke_output.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return 0 if ok else 1

    ctx = bootstrap()

    if args.cli:
        libreoffice = "disponível" if ctx.settings.has_libreoffice else "não encontrado"
        tesseract = "disponível" if ctx.settings.has_tesseract else "não encontrado (opcional)"
        print(f"{__app_name__} v{__version__} — Sistema de Editoração e Padronização Documental")
        print(f"Diretório de armazenamento: {ctx.paths.storage_dir}")
        print(f"LibreOffice: {libreoffice}")
        print(f"Tesseract OCR: {tesseract}")
        return 0

    from padroniza.ui.app import run_desktop_app

    return run_desktop_app(ctx)


if __name__ == "__main__":
    raise SystemExit(main())
