"""Empacotamento do PADRONIZA para Windows (PyInstaller, modo pasta, offline).

Uso (no Windows, com o ambiente virtual ativo):

    pip install -e ".[ui,ocr,build]"
    python scripts/build_windows.py

O resultado fica em ``dist/PADRONIZA/``. O OCR usa o Tesseract instalado no
computador (https://github.com/UB-Mannheim/tesseract/wiki, com o idioma
português); sem ele o aplicativo funciona normalmente e só a importação de
imagens/PDFs escaneados fica indisponível, com mensagem explicativa.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _version() -> str:
    text = (ROOT / "src" / "padroniza" / "__init__.py").read_text(encoding="utf-8")
    import re

    match = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    return match.group(1) if match else "0.0.0"


def _version_file() -> Path:
    """Informações de versão do .exe (nome do produto no Gerenciador de Tarefas,
    nas propriedades do arquivo e nos atalhos)."""
    version = _version()
    parts = [int(p) for p in version.split(".")[:3] if p.isdigit()]
    parts += [0] * (4 - len(parts))
    nums = ", ".join(str(n) for n in parts)
    target = ROOT / "build" / "version_info.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({nums}), prodvers=({nums}), mask=0x3f, flags=0x0,
    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041604B0', [
      StringStruct('CompanyName', 'PADRONIZA'),
      StringStruct('FileDescription', 'PADRONIZA - Padronização Documental'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', 'PADRONIZA'),
      StringStruct('OriginalFilename', 'PADRONIZA.exe'),
      StringStruct('ProductName', 'PADRONIZA'),
      StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [1046, 1200])])
  ]
)
""",
        encoding="utf-8",
    )
    return target


def main() -> int:
    try:
        from PyInstaller.__main__ import run
    except ImportError:
        print('PyInstaller não instalado. Rode: pip install -e ".[build]"')
        return 1

    opts = [
        str(ROOT / "src" / "padroniza" / "main.py"),
        "--name=PADRONIZA",
        "--noconsole",
        "--clean",
        "--noconfirm",
        "--onedir",
        f"--paths={ROOT / 'src'}",
        "--collect-all=padroniza",
        # O Alembic lê as migrações (.py) do disco: precisam ir como arquivos de dados.
        f"--add-data={ROOT / 'src' / 'padroniza' / 'data' / 'migrations'}"
        f"{os.pathsep}padroniza/data/migrations",
        # Manual, ícones e demais recursos da interface.
        f"--add-data={ROOT / 'src' / 'padroniza' / 'ui' / 'assets'}{os.pathsep}padroniza/ui/assets",
        # Ícone do executável (atalhos, barra de tarefas, Explorer).
        f"--icon={ROOT / 'src' / 'padroniza' / 'ui' / 'assets' / 'padroniza.ico'}",
        f"--version-file={_version_file()}",
        "--collect-all=pikepdf",
        # PySide6 é tratado pelos hooks do PyInstaller (só os módulos Qt usados).
        "--collect-all=sqlalchemy",
        "--collect-all=alembic",
        "--collect-all=reportlab",
        "--collect-all=pymupdf",
        "--collect-all=pdfplumber",
        # python-docx e openpyxl leem modelos XML internos do disco.
        "--collect-all=docx",
        "--collect-all=openpyxl",
        "--hidden-import=pytesseract",
        "--hidden-import=cv2",
        # Módulos pesados que não são usados pelo PADRONIZA.
        "--exclude-module=onnxruntime",
        "--exclude-module=tkinter",
        "--exclude-module=matplotlib",
        "--exclude-module=PySide6.QtWebEngineCore",
        "--exclude-module=PySide6.QtWebEngineWidgets",
        "--exclude-module=PySide6.Qt3DCore",
        "--exclude-module=PySide6.QtQuick",
        "--exclude-module=PySide6.QtQml",
        "--exclude-module=PySide6.QtMultimedia",
    ]
    print("Empacotando o PADRONIZA com PyInstaller...")
    run(opts)
    print("Concluído: dist/PADRONIZA/PADRONIZA.exe")
    print("Teste: dist\\PADRONIZA\\PADRONIZA.exe --smoke-test --smoke-output autoteste.txt")
    print("Instalador: iscc installer\\padroniza.iss (Inno Setup 6)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
