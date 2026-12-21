"""Resolução de fontes e medição de texto para o motor de layout (Camada C).

O motor de layout precisa medir a largura real do texto para quebrar linhas e
calcular a altura de cada linha de tabela. A medição usa as mesmas fontes que o
exportador PDF incorpora, garantindo que o layout calculado seja o desenhado.

Cada família pedida (ex.: "Calibri") é procurada pelo arquivo original e, se
ausente, por um equivalente métrico livre (Calibri → Carlito, Arial →
Liberation Sans), que ocupa exatamente o mesmo espaço na página.

Regra de integridade: se a fonte escolhida não tiver um glifo necessário, o
problema é sinalizado (``missing_glyphs``) em vez de o caractere ser trocado ou
omitido silenciosamente.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# Arquivos (regular, negrito, itálico, negrito-itálico) por família, em ordem de
# preferência. Os itálicos são opcionais.
_FAMILY_FILES: dict[str, tuple[tuple[str, str, str | None, str | None], ...]] = {
    "calibri": (
        ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
        ("Carlito-Regular.ttf", "Carlito-Bold.ttf", "Carlito-Italic.ttf", "Carlito-BoldItalic.ttf"),
    ),
    "arial": (
        ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
        (
            "LiberationSans-Regular.ttf",
            "LiberationSans-Bold.ttf",
            "LiberationSans-Italic.ttf",
            "LiberationSans-BoldItalic.ttf",
        ),
    ),
    "dejavu sans": (("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf", None),),
}
_FALLBACK_ORDER = ("arial", "dejavu sans", "calibri")

_FONT_DIRS: tuple[str, ...] = (
    "C:/Windows/Fonts",
    "/usr/share/fonts/truetype/crosextra",
    "/usr/share/fonts/truetype/liberation",
    "/usr/share/fonts/truetype/liberation2",
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/TTF",
    "/usr/share/fonts/truetype/carlito",
    "/Library/Fonts",
    "/System/Library/Fonts/Supplemental",
)


@dataclass(frozen=True, slots=True)
class FontSet:
    """Fontes registradas no ReportLab para uma família."""

    family: str
    regular: str
    bold: str
    italic: str
    bold_italic: str
    is_embedded_ttf: bool
    files: tuple[str, ...] = ()

    def name(self, *, bold: bool = False, italic: bool = False) -> str:
        if bold and italic:
            return self.bold_italic
        if bold:
            return self.bold
        if italic:
            return self.italic
        return self.regular

    def width(self, text: str, size: float, *, bold: bool = False, italic: bool = False) -> float:
        """Largura do texto em pontos tipográficos."""
        return float(pdfmetrics.stringWidth(text, self.name(bold=bold, italic=italic), size))

    def ascent(self, size: float) -> float:
        """Altura acima da linha de base, em pontos."""
        ascent, _descent = pdfmetrics.getAscentDescent(self.regular, size)
        return float(ascent)

    def missing_glyphs(self, text: str) -> set[str]:
        """Caracteres do texto que a fonte não consegue desenhar."""
        chars = {ch for ch in text if ch not in "\n\r\t"}
        if not chars:
            return set()
        if self.is_embedded_ttf:
            missing: set[str] = set()
            for font_name in {self.regular, self.bold, self.italic, self.bold_italic}:
                face = pdfmetrics.getFont(font_name).face
                char_map: dict[int, int] = face.charToGlyph
                missing |= {ch for ch in chars if ord(ch) not in char_map}
            return missing
        # Fontes Type 1 padrão usam codificação WinAnsi (cp1252).
        bad: set[str] = set()
        for ch in chars:
            try:
                ch.encode("cp1252")
            except UnicodeEncodeError:
                bad.add(ch)
        return bad


def _search_dirs(extra_dirs: Iterable[Path]) -> list[Path]:
    dirs = [*extra_dirs, *(Path(d) for d in _FONT_DIRS)]
    windir = os.environ.get("WINDIR")
    if windir:
        dirs.insert(0, Path(windir) / "Fonts")
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs.insert(1, Path(local) / "Microsoft" / "Windows" / "Fonts")
    return dirs


def _find(file_name: str | None, dirs: list[Path]) -> Path | None:
    if file_name is None:
        return None
    for directory in dirs:
        for candidate in (directory / file_name, directory / file_name.lower()):
            if candidate.is_file():
                return candidate
    return None


def _register(name: str, path: Path) -> None:
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, str(path)))


def _try_family(key: str, dirs: list[Path]) -> FontSet | None:
    for files in _FAMILY_FILES.get(key, ()):
        regular_file, bold_file, italic_file, bold_italic_file = files
        regular = _find(regular_file, dirs)
        bold = _find(bold_file, dirs)
        if regular is None or bold is None:
            continue
        italic = _find(italic_file, dirs)
        bold_italic = _find(bold_italic_file, dirs)
        tag = "".join(ch for ch in regular.stem if ch.isalnum())
        names = {
            "regular": f"Pz{tag}-R",
            "bold": f"Pz{tag}-B",
            "italic": f"Pz{tag}-I" if italic else f"Pz{tag}-R",
            "bold_italic": f"Pz{tag}-BI" if bold_italic else f"Pz{tag}-B",
        }
        try:
            _register(names["regular"], regular)
            _register(names["bold"], bold)
            if italic:
                _register(names["italic"], italic)
            if bold_italic:
                _register(names["bold_italic"], bold_italic)
        except Exception:
            continue
        used = tuple(str(p) for p in (regular, bold, italic, bold_italic) if p is not None)
        return FontSet(
            family=key,
            regular=names["regular"],
            bold=names["bold"],
            italic=names["italic"],
            bold_italic=names["bold_italic"],
            is_embedded_ttf=True,
            files=used,
        )
    return None


@lru_cache(maxsize=16)
def _resolve_cached(family: str, extra_dirs: tuple[Path, ...]) -> FontSet:
    dirs = _search_dirs(extra_dirs)
    wanted = family.strip().lower()
    for key in (wanted, *[k for k in _FALLBACK_ORDER if k != wanted]):
        found = _try_family(key, dirs)
        if found is not None:
            return found
    return FontSet(
        family="helvetica",
        regular="Helvetica",
        bold="Helvetica-Bold",
        italic="Helvetica-Oblique",
        bold_italic="Helvetica-BoldOblique",
        is_embedded_ttf=False,
    )


def resolve_fonts(family: str = "Arial", extra_dirs: Iterable[Path] = ()) -> FontSet:
    """Retorna a família pedida (ou a melhor substituta disponível nesta máquina)."""
    return _resolve_cached(family, tuple(extra_dirs))


__all__ = ["FontSet", "resolve_fonts"]
