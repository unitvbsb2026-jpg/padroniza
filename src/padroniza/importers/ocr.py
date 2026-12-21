"""OCR local de tabelas (imagens e PDFs escaneados) com Tesseract.

Estratégia:
1. Pré-processamento leve (tons de cinza, ampliação de imagens pequenas).
2. Uma única chamada ao Tesseract por página (``image_to_data``, idioma ``por``),
   obtendo cada palavra com posição e confiança.
3. Reconstrução da tabela:
   - com grade (tabela com bordas): as linhas horizontais e verticais são
     detectadas com OpenCV e cada palavra é encaixada na célula que contém o
     seu centro;
   - sem grade: as palavras são agrupadas em linhas pela posição vertical e em
     colunas pelos espaços horizontais largos.
4. Cada célula recebe ``extraction_confidence`` (menor confiança entre suas
   palavras). A importação sempre exige revisão humana: OCR nunca é tratado
   como fonte infalível.

Tudo acontece localmente; nenhuma imagem sai do computador.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
from typing import Any

from padroniza.config import detect_tesseract_path
from padroniza.core.contracts import (
    AuditSeverity,
    CancellationToken,
    CellValue,
    ImportedDataset,
    ImportedTable,
    ImportIssue,
    ImportOptions,
)
from padroniza.core.exceptions import ImportFileError
from padroniza.importers.helpers import build_imported_table

LOW_CONFIDENCE = 0.80
_TARGET_MIN_WIDTH = 2000


@dataclass(frozen=True, slots=True)
class OcrWord:
    text: str
    left: int
    top: int
    width: int
    height: int
    confidence: float  # 0..1

    @property
    def cx(self) -> float:
        return self.left + self.width / 2

    @property
    def cy(self) -> float:
        return self.top + self.height / 2


@dataclass(slots=True)
class OcrPageResult:
    rows: list[list[tuple[str | None, float | None]]]
    used_grid: bool
    words: int
    mean_confidence: float | None
    issues: list[ImportIssue] = field(default_factory=list)
    # Caixa (esquerda, topo, direita, base) de cada célula na imagem ``image_path``.
    boxes: list[list[tuple[int, int, int, int] | None]] = field(default_factory=list)
    image_path: str | None = None


def ocr_status() -> tuple[bool, str]:
    """(disponível, mensagem) — verifica Tesseract, idioma português e pytesseract."""
    exe = detect_tesseract_path()
    if exe is None:
        return False, (
            "Tesseract OCR não está instalado neste computador. Instale o Tesseract "
            "(com o idioma português) para importar imagens e PDFs escaneados."
        )
    try:
        import pytesseract
    except ImportError:
        return False, (
            f"Tesseract encontrado em '{exe}', mas o pacote 'pytesseract' não está instalado. "
            'Instale com: pip install -e ".[ocr]".'
        )
    pytesseract.pytesseract.tesseract_cmd = str(exe)
    bundled_data = exe.parent / "tessdata"
    if bundled_data.is_dir() and (bundled_data / "por.traineddata").is_file():
        os.environ.setdefault("TESSDATA_PREFIX", str(bundled_data))
    try:
        langs = set(pytesseract.get_languages(config=""))
    except Exception as exc:
        return False, f"Não foi possível executar o Tesseract: {exc}"
    if "por" not in langs:
        return False, (
            "O Tesseract está instalado sem o idioma português ('por'). Instale o pacote de "
            "idioma para preservar acentos corretamente."
        )
    return True, f"Tesseract disponível em '{exe}'."


def _require_ocr() -> Any:
    ok, message = ocr_status()
    if not ok:
        raise ImportFileError(message)
    import pytesseract

    return pytesseract


def _prepare(image: Any) -> tuple[Any, float]:
    """Converte para tons de cinza e amplia imagens pequenas; retorna (imagem, escala)."""
    from PIL import Image

    gray = image.convert("L")
    scale = 1.0
    if gray.width < _TARGET_MIN_WIDTH:
        scale = _TARGET_MIN_WIDTH / gray.width
        gray = gray.resize(
            (int(gray.width * scale), int(gray.height * scale)), Image.Resampling.LANCZOS
        )
    return gray, scale


def _read_words(pytesseract: Any, image: Any) -> list[OcrWord]:
    data = pytesseract.image_to_data(
        image,
        lang="por",
        config="--oem 1 --psm 11 -c preserve_interword_spaces=1",
        output_type=pytesseract.Output.DICT,
    )
    words: list[OcrWord] = []
    for i, text in enumerate(data["text"]):
        if not text or not text.strip():
            continue
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1.0
        words.append(
            OcrWord(
                text=text,
                left=int(data["left"][i]),
                top=int(data["top"][i]),
                width=int(data["width"][i]),
                height=int(data["height"][i]),
                confidence=max(conf, 0.0) / 100.0,
            )
        )
    return words


def _fix_dash_glyphs(words: list[OcrWord]) -> list[OcrWord]:
    """Traços isolados ("-") são pequenos demais para o Tesseract e costumam virar
    letras. Um glifo único, achatado e baixo (altura < 30% da altura típica e
    largura >= 2x a altura) é lido como "-" — sempre com confiança baixa, para
    que a célula seja conferida na revisão."""
    if not words:
        return words
    typical = (
        median(w.height for w in words if len(w.text) > 1)
        if any(len(w.text) > 1 for w in words)
        else median(w.height for w in words)
    )
    fixed: list[OcrWord] = []
    for w in words:
        if len(w.text.strip()) == 1 and w.height < typical * 0.3 and w.width >= w.height * 2:
            fixed.append(OcrWord("-", w.left, w.top, w.width, w.height, min(w.confidence, 0.6)))
        else:
            fixed.append(w)
    return fixed


def _merge_positions(values: list[int], tolerance: int) -> list[int]:
    merged: list[int] = []
    for v in sorted(values):
        if merged and v - merged[-1] <= tolerance:
            merged[-1] = (merged[-1] + v) // 2
        else:
            merged.append(v)
    return merged


def _detect_grid(image: Any) -> tuple[list[int], list[int]] | None:
    """Detecta a grade da tabela principal. Retorna (ys, xs) ou ``None``.

    Só aceita linhas verticais longas (maiores que uma linha de texto) que
    atravessam a maior parte da tabela, para que traços de letras como "I" ou
    "1" e réguas decorativas do cabeçalho não sejam confundidos com bordas.
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None
    arr = np.array(image)
    binary = cv2.adaptiveThreshold(
        255 - arr, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 15, -2
    )
    h, w = binary.shape
    horiz = cv2.morphologyEx(
        binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(w // 25, 10), 1))
    )
    vert = cv2.morphologyEx(
        binary,
        cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(h // 40, 30))),
    )
    col_profile = vert.sum(axis=0) / 255
    candidates = _merge_positions([int(x) for x in np.where(col_profile > h * 0.02)[0]], 4)
    extents: list[tuple[int, int, int]] = []
    for x in candidates:
        band = vert[:, max(x - 2, 0) : x + 3].max(axis=1)
        rows = np.where(band > 0)[0]
        if rows.size:
            extents.append((x, int(rows[0]), int(rows[-1])))
    if len(extents) < 3:
        return None
    top = int(np.median([e[1] for e in extents]))
    bottom = int(np.median([e[2] for e in extents]))
    span = bottom - top
    if span <= 0:
        return None
    xs = [x for x, y0, y1 in extents if min(y1, bottom) - max(y0, top) >= span * 0.6]
    row_profile = horiz[:, min(xs, default=0) : max(xs, default=w) + 1].sum(axis=1) / 255
    table_w = (max(xs) - min(xs)) if len(xs) >= 2 else w
    ys = [int(y) for y in np.where(row_profile > table_w * 0.5)[0] if top - 4 <= y <= bottom + 4]
    ys = _merge_positions(ys, 4)
    if len(ys) < 3 or len(xs) < 3:
        return None
    # Cabeçalho com fundo escuro: a borda superior some no preenchimento. A faixa
    # escura logo acima da primeira linha detectada vira uma linha da tabela.
    region = arr[:, min(xs) : max(xs) + 1]
    dark = (region < 110).mean(axis=1)
    y = ys[0] - 2
    while y > 0 and dark[y] > 0.6:
        y -= 1
    if ys[0] - y > 10:
        ys.insert(0, y + 1)
    return ys, xs


def _strip_border_bars(words: list[OcrWord], box: tuple[int, int, int, int]) -> list[OcrWord]:
    """Remove "|" lidos a partir da própria borda da célula (não é conteúdo)."""
    left, _top, right, _bottom = box
    margin = 12
    result: list[OcrWord] = []
    for w in words:
        text = w.text
        conf = w.confidence
        if text.startswith("|") and w.left - left <= margin:
            text, conf = text[1:], min(conf, 0.75)
        if text.endswith("|") and right - (w.left + w.width) <= margin:
            text, conf = text[:-1], min(conf, 0.75)
        if text:
            result.append(OcrWord(text, w.left, w.top, w.width, w.height, conf))
    return result


def _reread_cell(pytesseract: Any, image: Any, box: tuple[int, int, int, int]) -> OcrWord | None:
    """Relê uma célula isolada (útil para conteúdos curtos como "-" ou "1º")."""
    import numpy as np

    left, top, right, bottom = box
    # Margem interna generosa para não confundir a borda da célula com conteúdo.
    inset = max(4, min(right - left, bottom - top) // 10)
    crop = image.crop((left + inset, top + inset, right - inset, bottom - inset))
    if crop.width < 4 or crop.height < 4:
        return None
    arr = np.array(crop)
    ink = arr < 100  # texto escuro; bordas cinza (#808080) ficam de fora
    if int(ink.sum()) < 8:
        return None  # célula realmente vazia (sem tinta)
    rows_with_ink = np.where(ink.any(axis=1))[0]
    cols_with_ink = np.where(ink.any(axis=0))[0]
    ink_h = int(rows_with_ink[-1]) - int(rows_with_ink[0]) + 1
    ink_w = int(cols_with_ink[-1]) - int(cols_with_ink[0]) + 1
    if ink_h <= max(crop.height * 0.15, 2) and ink_w >= ink_h * 2 and ink_w < crop.width * 0.5:
        # Único traço horizontal curto: "-" (confiança baixa para revisão).
        return OcrWord("-", left, top, right - left, bottom - top, 0.6)
    from PIL import ImageOps

    padded = ImageOps.expand(crop, border=12, fill=255)
    data = pytesseract.image_to_data(
        padded, lang="por", config="--oem 1 --psm 7", output_type=pytesseract.Output.DICT
    )
    texts: list[str] = []
    confs: list[float] = []
    for text, conf in zip(data["text"], data["conf"], strict=False):
        if text and text.strip():
            texts.append(text)
            try:
                confs.append(max(float(conf), 0.0) / 100)
            except (TypeError, ValueError):
                confs.append(0.0)
    if not texts:
        # Tinta sem texto reconhecível: sinaliza em vez de tratar como vazia.
        return OcrWord("?", left, top, right - left, bottom - top, 0.0)
    return OcrWord(" ".join(texts), left, top, right - left, bottom - top, min(confs))


def _cells_from_grid(
    words: list[OcrWord], ys: list[int], xs: list[int]
) -> list[list[list[OcrWord]]]:
    import bisect

    grid: list[list[list[OcrWord]]] = [[[] for _ in xs[:-1]] for _ in ys[:-1]]
    for word in words:
        r = bisect.bisect_right(ys, word.cy) - 1
        c = bisect.bisect_right(xs, word.cx) - 1
        if 0 <= r < len(ys) - 1 and 0 <= c < len(xs) - 1:
            grid[r][c].append(word)
    return grid


def _cells_without_grid(words: list[OcrWord]) -> list[list[list[OcrWord]]]:
    if not words:
        return []
    line_h = median(w.height for w in words)
    ordered = sorted(words, key=lambda w: (w.cy, w.left))
    lines: list[list[OcrWord]] = []
    for word in ordered:
        if lines and abs(word.cy - median(x.cy for x in lines[-1])) <= line_h * 0.6:
            lines[-1].append(word)
        else:
            lines.append([word])
    gap_limit = line_h * 1.2
    line_cells: list[list[list[OcrWord]]] = []
    starts: list[float] = []
    for line in lines:
        line.sort(key=lambda w: w.left)
        cells: list[list[OcrWord]] = [[line[0]]]
        for word in line[1:]:
            prev = cells[-1][-1]
            if word.left - (prev.left + prev.width) > gap_limit:
                cells.append([word])
            else:
                cells[-1].append(word)
        line_cells.append(cells)
        starts.extend(cell[0].left for cell in cells)
    columns = _merge_positions([int(s) for s in starts], int(line_h * 1.5))
    table: list[list[list[OcrWord]]] = []
    for cells in line_cells:
        row: list[list[OcrWord]] = [[] for _ in columns]
        for cell in cells:
            idx = min(range(len(columns)), key=lambda i: abs(columns[i] - cell[0].left))
            row[idx].extend(cell)
        table.append(row)
    return table


def _cell_text(words: list[OcrWord]) -> tuple[str | None, float | None]:
    if not words:
        return None, None
    line_h = median(w.height for w in words)
    ordered = sorted(words, key=lambda w: (w.cy, w.left))
    lines: list[list[OcrWord]] = []
    for word in ordered:
        if lines and abs(word.cy - lines[-1][0].cy) <= line_h * 0.6:
            lines[-1].append(word)
        else:
            lines.append([word])
    # Linhas visuais da mesma célula são unidas por espaço (quebra de linha do layout).
    text = " ".join(" ".join(w.text for w in sorted(ln, key=lambda w: w.left)) for ln in lines)
    return text, min(w.confidence for w in words)


def ocr_page(image: Any, cancel_token: CancellationToken | None = None) -> OcrPageResult:
    """Reconhece a tabela de uma página/imagem (objeto PIL)."""
    pytesseract = _require_ocr()
    prepared, _scale = _prepare(image)
    if cancel_token:
        cancel_token.raise_if_cancelled()
    words = _fix_dash_glyphs(_read_words(pytesseract, prepared))
    grid = _detect_grid(prepared)
    used_grid = grid is not None
    if grid:
        ys, xs = grid
        cells = _cells_from_grid(words, ys, xs)
        for r, row_cells in enumerate(cells):
            for c, cell_words in enumerate(row_cells):
                box = (xs[c], ys[r], xs[c + 1], ys[r + 1])
                cleaned = _strip_border_bars(cell_words, box)
                cell_words[:] = cleaned
                doubtful = (
                    len(cell_words) == 1
                    and len(cell_words[0].text) <= 2
                    and cell_words[0].confidence < 0.9
                )
                if cell_words and not doubtful:
                    continue
                if cancel_token:
                    cancel_token.raise_if_cancelled()
                word = _reread_cell(pytesseract, prepared, box)
                if word is not None:
                    cell_words[:] = [word]
                elif doubtful:
                    cell_words[:] = []
    else:
        cells = _cells_without_grid(words)
    rows: list[list[tuple[str | None, float | None]]] = []
    boxes: list[list[tuple[int, int, int, int] | None]] = []
    for r, row in enumerate(cells):
        values = [_cell_text(c) for c in row]
        if not any(v is not None for v, _ in values):
            continue
        rows.append(values)
        row_boxes: list[tuple[int, int, int, int] | None] = []
        for c, cell_words in enumerate(row):
            if grid:
                ys, xs = grid
                row_boxes.append((xs[c], ys[r], xs[c + 1], ys[r + 1]))
            elif cell_words:
                row_boxes.append(
                    (
                        min(w.left for w in cell_words) - 4,
                        min(w.top for w in cell_words) - 4,
                        max(w.left + w.width for w in cell_words) + 4,
                        max(w.top + w.height for w in cell_words) + 4,
                    )
                )
            else:
                row_boxes.append(None)
        boxes.append(row_boxes)
    confidences = [w.confidence for w in words]
    image_path = _save_review_image(prepared)
    return OcrPageResult(
        rows=rows,
        used_grid=used_grid,
        words=len(words),
        mean_confidence=sum(confidences) / len(confidences) if confidences else None,
        boxes=boxes,
        image_path=image_path,
    )


def _save_review_image(image: Any) -> str | None:
    """Guarda a imagem analisada (temporária) para a tela de revisão mostrar os recortes."""
    import tempfile

    try:
        folder = Path(tempfile.gettempdir()) / "padroniza-ocr"
        folder.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(  # noqa: SIM115 - arquivo precisa persistir
            dir=folder, suffix=".png", delete=False
        )
        handle.close()
        image.save(handle.name)
        return handle.name
    except OSError:
        return None


def page_to_table(
    result: OcrPageResult, source_name: str, options: ImportOptions, ref_prefix: str
) -> ImportedTable | None:
    """Converte o resultado do OCR em ``ImportedTable`` com confiança por célula."""
    if not result.rows:
        return None
    width = max(len(r) for r in result.rows)
    matrix: list[list[CellValue]] = []
    low = 0
    for r_idx, row in enumerate(result.rows, start=1):
        cells: list[CellValue] = []
        for c_idx in range(width):
            text, conf = row[c_idx] if c_idx < len(row) else (None, None)
            ref = f"{ref_prefix}:r{r_idx}:c{c_idx + 1}"
            if text is None:
                cells.append(CellValue.empty(ref))
            else:
                if conf is not None and conf < LOW_CONFIDENCE:
                    low += 1
                cells.append(
                    CellValue.from_raw_text(text, source_ref=ref, extraction_confidence=conf)
                )
        matrix.append(cells)
    issues = [
        ImportIssue(
            severity=AuditSeverity.WARNING,
            code="OCR_REVIEW_REQUIRED",
            message=(
                f"{source_name}: dados obtidos por OCR "
                f"({'grade detectada' if result.used_grid else 'sem grade; colunas estimadas'}, "
                f"confiança média {result.mean_confidence or 0:.0%}). Revisão humana obrigatória "
                "antes de usar em documentos oficiais."
            ),
            location=source_name,
        )
    ]
    if low:
        issues.append(
            ImportIssue(
                severity=AuditSeverity.WARNING,
                code="OCR_LOW_CONFIDENCE",
                message=(
                    f"{source_name}: {low} célula(s) com confiança abaixo de "
                    f"{LOW_CONFIDENCE:.0%}. Confira-as com atenção."
                ),
                location=source_name,
            )
        )
    return build_imported_table(
        source_name,
        matrix,
        options,
        issues=issues,
        metadata={
            "ocr": True,
            "ocr_grid": result.used_grid,
            "ocr_mean_confidence": result.mean_confidence,
            "ocr_low_confidence_cells": low,
            "ocr_image": result.image_path,
            # Linha 0 = cabeçalho (quando houver); depois, as linhas de dados.
            "ocr_boxes": [
                [list(b) if b is not None else None for b in row] for row in result.boxes
            ],
        },
    )


def apply_ocr_corrections(
    dataset: ImportedDataset, corrections: list[dict[str, Any]]
) -> ImportedDataset:
    """Aplica as correções feitas na revisão humana do OCR.

    ``corrections``: itens com ``table`` (índice), ``row`` (-1 = cabeçalho), ``col``,
    ``old`` e ``new``. A célula corrigida recebe confiança 1,0 (conferida por pessoa)
    e mantém a mesma referência de origem; nada mais é alterado.
    """
    tables = list(dataset.tables)
    for fix in corrections:
        t_idx, row, col = int(fix["table"]), int(fix["row"]), int(fix["col"])
        new = fix.get("new")
        table = tables[t_idx]
        if row < 0:
            headers = list(table.headers)
            headers[col] = "" if new is None else str(new)
            tables[t_idx] = table.model_copy(update={"headers": headers})
            continue
        rows = [list(r) for r in table.rows]
        cell = rows[row][col]
        rows[row][col] = (
            CellValue.empty(cell.source_ref)
            if new is None or new == ""
            else CellValue.from_raw_text(
                str(new), source_ref=cell.source_ref, extraction_confidence=1.0
            )
        )
        tables[t_idx] = table.model_copy(update={"rows": rows})
    params = dict(dataset.parameters_used)
    params["ocr_reviewed"] = True
    params["ocr_corrections"] = len(corrections)
    return dataset.model_copy(update={"tables": tables, "parameters_used": params})


__all__ = [
    "LOW_CONFIDENCE",
    "OcrPageResult",
    "OcrWord",
    "apply_ocr_corrections",
    "ocr_page",
    "ocr_status",
    "page_to_table",
]
