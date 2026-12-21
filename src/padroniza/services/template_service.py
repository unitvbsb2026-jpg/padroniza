"""Serviço da biblioteca de modelos: criar documentos a partir de modelos,
salvar documentos como modelos e gerenciar logotipos.

Logotipos são copiados para ``storage/templates/assets/`` com nome derivado do
SHA-256 (nunca sobrescreve, deduplica) e validados como imagem antes do uso.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections.abc import Mapping, Sequence
from io import BytesIO
from pathlib import Path
from typing import Any

from padroniza.bootstrap import ApplicationContext
from padroniza.core.contracts import (
    BlockType,
    DataLayer,
    DocumentCreateInput,
    DocumentDTO,
    DocumentUpdateInput,
    HeaderLayout,
    HeaderLineDTO,
)
from padroniza.core.exceptions import PersistenceError, SecurityError
from padroniza.data import UnitOfWork
from padroniza.templates import (
    TABLE_PLACEHOLDER,
    DocumentTemplateDTO,
    OrgProfileDTO,
    ProfileRegistry,
    TemplateBlock,
    TemplateRegistry,
    load_template_file,
    make_profile_id,
    render_content,
    render_placeholders,
)

_MAX_LOGO_BYTES = 10 * 1024 * 1024
_IMAGE_FORMATS = {"PNG": ".png", "JPEG": ".jpg", "GIF": ".gif", "BMP": ".bmp", "TIFF": ".tif"}
_MAX_IMAGE_PIXELS = 40_000_000


def _validate_image_bytes(content: bytes, name: str) -> str:
    """Confere que os bytes são realmente uma imagem suportada; retorna a extensão."""
    from PIL import Image

    if len(content) > _MAX_LOGO_BYTES:
        raise SecurityError(f"O logotipo '{name}' excede 10 MB.")
    try:
        with Image.open(BytesIO(content)) as img:
            fmt = img.format or ""
            if img.width * img.height > _MAX_IMAGE_PIXELS:
                raise SecurityError(f"O logotipo '{name}' tem resolução grande demais.")
            img.verify()
    except SecurityError:
        raise
    except Exception as exc:
        raise SecurityError(f"'{name}' não é uma imagem válida.") from exc
    ext = _IMAGE_FORMATS.get(fmt)
    if ext is None:
        raise SecurityError(f"Formato de imagem não suportado para logotipo: {fmt or name}.")
    return ext


class TemplateService:
    """Regras de aplicação da biblioteca de modelos."""

    def __init__(self, context: ApplicationContext) -> None:
        self._ctx = context
        self._registry = TemplateRegistry(context.paths.templates_dir)
        self._profiles = ProfileRegistry(context.paths.templates_dir / "perfis")

    def _uow(self) -> UnitOfWork:
        return UnitOfWork(self._ctx.session_factory)

    @property
    def assets_dir(self) -> Path:
        path = self._ctx.paths.templates_dir / "assets"
        path.mkdir(parents=True, exist_ok=True)
        return path

    # ----------------------------------------------------------- catalogue

    def list_templates(self) -> list[DocumentTemplateDTO]:
        return self._registry.list_templates()

    def get_template(self, template_id: str) -> DocumentTemplateDTO:
        template = self._registry.get(template_id)
        if template is None:
            raise PersistenceError(f"Modelo não encontrado: {template_id}")
        return template

    def default_values(self, template_id: str, project_id: str) -> dict[str, str]:
        """Valores iniciais das variáveis, usando os dados do projeto quando houver."""
        template = self.get_template(template_id)
        with self._uow() as uow:
            project = uow.projects.get_dto(project_id)
        if project is None:
            raise PersistenceError(f"Projeto não encontrado: {project_id}")
        values: dict[str, str] = {}
        for var in template.variables:
            value = var.default
            if var.project_field:
                from_project = getattr(project, var.project_field, "")
                if isinstance(from_project, str) and from_project.strip():
                    value = from_project.strip()
            values[var.key] = value
        return values

    # ------------------------------------------------------------- logos

    def store_logo(self, source: Path) -> Path:
        """Valida e copia um logotipo para a pasta de recursos; retorna o caminho final."""
        if not source.is_file():
            raise PersistenceError(f"Arquivo de logotipo não encontrado: {source}")
        content = source.read_bytes()
        return self._store_logo_bytes(content, source.name)

    def _store_logo_bytes(self, content: bytes, name: str) -> Path:
        ext = _validate_image_bytes(content, name)
        digest = hashlib.sha256(content).hexdigest()
        target = self.assets_dir / f"{digest[:24]}{ext}"
        if not target.exists():
            tmp = target.with_suffix(target.suffix + ".tmp")
            tmp.write_bytes(content)
            tmp.replace(target)
        return target

    def extract_logos_from_docx(self, docx_path: Path) -> list[Path]:
        """Extrai, na ordem em que aparecem, as imagens do cabeçalho de um DOCX.

        Útil para reaproveitar os logotipos oficiais de um documento de referência
        sem precisar procurá-los em outro lugar. O DOCX não é modificado.
        """
        import docx

        try:
            document = docx.Document(str(docx_path))
        except Exception as exc:
            raise PersistenceError(f"Não foi possível abrir '{docx_path.name}'.") from exc
        extracted: list[Path] = []
        seen: set[str] = set()
        for section in document.sections:
            header = section.header
            part = header.part
            xml = header._element.xml
            for rel_id in re.findall(r'r:embed="([^"]+)"', xml):
                if rel_id in seen or rel_id not in part.rels:
                    continue
                seen.add(rel_id)
                rel = part.rels[rel_id]
                if "image" not in rel.reltype:
                    continue
                blob: bytes = rel.target_part.blob
                extracted.append(self._store_logo_bytes(blob, f"{docx_path.name}:{rel_id}"))
        if not extracted:
            raise PersistenceError(f"Nenhuma imagem encontrada no cabeçalho de '{docx_path.name}'.")
        return extracted

    def extract_logos_from_pdf(self, pdf_path: Path) -> list[Path]:
        """Imagens do cabeçalho da 1ª página de um PDF publicado, da esquerda para a direita."""
        import pymupdf

        try:
            document = pymupdf.open(pdf_path)
        except Exception as exc:
            raise PersistenceError(f"Não foi possível abrir '{pdf_path.name}'.") from exc
        found: list[tuple[float, Path]] = []
        with document:
            page = document[0]
            limit = page.rect.height * 0.2
            seen: set[int] = set()
            for info in page.get_images(full=True):
                xref = info[0]
                if xref in seen:
                    continue
                seen.add(xref)
                rects = [r for r in page.get_image_rects(xref) if r.y0 < limit]
                if not rects:
                    continue
                rect = rects[0]
                # Faixas que ocupam a página inteira (fundos) não são logotipos.
                if rect.width > page.rect.width * 0.9 and rect.height > page.rect.height * 0.5:
                    continue
                pix = pymupdf.Pixmap(document, xref)
                if pix.n - pix.alpha >= 4:  # CMYK → RGB
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                found.append(
                    (rect.x0, self._store_logo_bytes(pix.tobytes("png"), f"{pdf_path.name}:{xref}"))
                )
        if not found:
            raise PersistenceError(f"Nenhuma imagem encontrada no cabeçalho de '{pdf_path.name}'.")
        return [path for _x, path in sorted(found, key=lambda item: item[0])]

    def extract_logos_from_reference(self, path: Path) -> list[Path]:
        """Logotipos de um DOCX ou PDF já publicado (na ordem da esquerda para a direita)."""
        if path.suffix.lower() == ".pdf":
            return self.extract_logos_from_pdf(path)
        return self.extract_logos_from_docx(path)

    # ---------------------------------------------------------- profiles

    def list_profiles(self) -> list[OrgProfileDTO]:
        return self._profiles.list_profiles()

    def get_profile(self, profile_id: str) -> OrgProfileDTO:
        profile = self._profiles.get(profile_id)
        if profile is None:
            raise PersistenceError(f"Perfil não encontrado: {profile_id}")
        return profile

    def save_profile(
        self, profile: OrgProfileDTO, *, logos: Mapping[str, Path | None] | None = None
    ) -> OrgProfileDTO:
        """Salva o perfil; logotipos informados são validados e copiados."""
        updates: dict[str, Any] = {}
        for slot, path in (logos or {}).items():
            key = f"{slot}_logo_path"
            if key not in OrgProfileDTO.model_fields:
                raise PersistenceError(f"Posição de logotipo inválida: {slot}")
            updates[key] = str(self.store_logo(Path(path))) if path is not None else None
        saved = profile.model_copy(update=updates) if updates else profile
        OrgProfileDTO.model_validate(saved.model_dump())
        self._profiles.save(saved)
        with self._uow() as uow:
            uow.audit.record(
                action="ORG_PROFILE_SAVED",
                entity_type="org_profile",
                entity_id=saved.profile_id,
                reason=f"Perfil '{saved.name}' salvo.",
                new_value={"profile_id": saved.profile_id, "name": saved.name},
            )
            uow.commit()
        return saved

    def delete_profile(self, profile_id: str) -> bool:
        return self._profiles.delete(profile_id)

    def profile_from_reference(self, path: Path, name: str | None = None) -> OrgProfileDTO:
        """Perfil a partir de um DOCX ou de um PDF publicado."""
        if path.suffix.lower() == ".pdf":
            return self.profile_from_pdf(path, name)
        return self.profile_from_docx(path, name)

    def profile_from_pdf(self, pdf_path: Path, name: str | None = None) -> OrgProfileDTO:
        """Monta um perfil a partir de um PDF publicado: logotipos, linhas do cabeçalho
        (tamanho, negrito), formato, cor da linha divisória, rodapé e fonte."""
        import collections

        import pymupdf

        try:
            document = pymupdf.open(pdf_path)
        except Exception as exc:
            raise PersistenceError(f"Não foi possível abrir '{pdf_path.name}'.") from exc
        with document:
            page = document[0]
            height, width = page.rect.height, page.rect.width
            image_rects = []
            for info in page.get_images(full=True):
                for rect in page.get_image_rects(info[0]):
                    if rect.y0 < height * 0.2 and rect.width < width * 0.9:
                        image_rects.append(rect)
            header_bottom = max((r.y1 for r in image_rects), default=height * 0.1) + 6
            spans_by_line: list[tuple[float, float, str, float, bool, bool]] = []
            fonts: collections.Counter[str] = collections.Counter()
            footer: list[str] = []
            for block in page.get_text("dict")["blocks"]:
                if block["type"] != 0:
                    continue
                for line in block["lines"]:
                    text = "".join(s["text"] for s in line["spans"]).strip()
                    if not text or not line["spans"]:
                        continue
                    span = line["spans"][0]
                    y = line["bbox"][1]
                    fonts[span["font"]] += len(text)
                    if y > height * 0.93:
                        if not re.fullmatch(r"(P[áa]gina\s*)?\d+\s*(de|/)\s*\d+", text):
                            footer.append(text)
                    elif y < header_bottom:
                        flags = int(span.get("flags", 0))
                        spans_by_line.append(
                            (
                                y,
                                line["bbox"][0],
                                text,
                                float(span["size"]),
                                bool(flags & 16) or "bold" in span["font"].lower(),
                                bool(flags & 2) or "italic" in span["font"].lower(),
                            )
                        )
            # Linha divisória do cabeçalho: a mais alta entre as largas (a do título é menor).
            rule_color = None
            candidates = []
            for drawing in page.get_drawings():
                rect = drawing["rect"]
                color = drawing.get("color") or drawing.get("fill")
                near = header_bottom - 30 < rect.y0 < header_bottom + 40
                if color and rect.width > width * 0.7 and rect.height < 3 and near:
                    candidates.append((rect.y0, color))
            if candidates:
                color = sorted(candidates, key=lambda c: c[0])[0][1]
                rule_color = "#{:02X}{:02X}{:02X}".format(*(round(c * 255) for c in color[:3]))
        lines = [
            HeaderLineDTO(
                text=t, font_size_pt=min(max(round(s * 2) / 2, 5.0), 40.0), bold=b, italic=i
            )
            for _y, _x, t, s, b, i in sorted(spans_by_line)
        ]
        try:
            logos = self.extract_logos_from_pdf(pdf_path)
        except PersistenceError:
            logos = []
        centered = (
            bool(image_rects)
            and abs((image_rects[0].x0 + image_rects[0].x1) / 2 - width / 2) < width * 0.08
        )
        if len(logos) >= 2:
            layout = HeaderLayout.SIDES
        elif len(logos) == 1:
            layout = HeaderLayout.CENTER_STACK if centered else HeaderLayout.LEFT
        else:
            layout = HeaderLayout.TEXT_ONLY
        main_font = fonts.most_common(1)[0][0].lower() if fonts else ""
        family = (
            "Calibri"
            if ("calibri" in main_font or "carlito" in main_font)
            else "Times New Roman"
            if "times" in main_font
            else "Arial"
            if ("arial" in main_font or "helvetica" in main_font or "liberationsans" in main_font)
            else None
        )
        sizes = [line.font_size_pt for line in lines]
        profile_name = name or (lines[0].text.title() if lines else pdf_path.stem)
        return OrgProfileDTO(
            profile_id=make_profile_id(profile_name),
            name=profile_name[:200],
            header_layout=layout,
            header_lines=lines,
            left_logo_path=str(logos[0])
            if layout in (HeaderLayout.SIDES, HeaderLayout.LEFT)
            else None,
            right_logo_path=str(logos[-1]) if layout == HeaderLayout.SIDES else None,
            center_logo_path=str(logos[0]) if layout == HeaderLayout.CENTER_STACK else None,
            logo_max_height_mm=min(
                max(max((r.height for r in image_rects), default=50) / 2.835 + 1, 8.0), 80.0
            ),
            logo_max_width_mm=min(
                max(max((r.width for r in image_rects), default=110) / 2.835 + 1, 10.0), 150.0
            ),
            show_rule_line=rule_color is not None,
            rule_color=rule_color or "#000000",
            rule_width_pt=1.5 if rule_color else 0.8,
            footer_left=" ".join(footer)[:300],
            font_family=family,
            values={"instituicao": lines[0].text} if lines and max(sizes or [0]) < 20 else {},
        )

    def profile_from_docx(self, docx_path: Path, name: str | None = None) -> OrgProfileDTO:
        """Monta um perfil a partir de um DOCX publicado: logotipos, linhas do
        cabeçalho (com tamanho e negrito), formato do cabeçalho, rodapé e fonte.

        O perfil é devolvido para revisão (não é salvo aqui). O DOCX não é alterado.
        """
        import docx
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml.ns import qn

        try:
            document = docx.Document(str(docx_path))
        except Exception as exc:
            raise PersistenceError(f"Não foi possível abrir '{docx_path.name}'.") from exc
        section = document.sections[0]
        header = section.header
        try:
            logos = self.extract_logos_from_docx(docx_path)
        except PersistenceError:
            logos = []

        lines: list[HeaderLineDTO] = []
        image_alignments: list[Any] = []
        default_size = 11.0
        normal = document.styles["Normal"].font
        if normal.size is not None:
            default_size = normal.size.pt
        for p_el in header._element.iter(qn("w:p")):
            from docx.text.paragraph import Paragraph

            paragraph = Paragraph(p_el, header)
            if p_el.findall(".//" + qn("w:drawing")):
                image_alignments.append(paragraph.alignment)
            text = paragraph.text.strip()
            if not text:
                continue
            runs = [r for r in paragraph.runs if r.text.strip()]
            sizes = [r.font.size.pt for r in runs if r.font.size is not None]
            bold = bool(runs) and all(bool(r.bold) for r in runs)
            italic = bool(runs) and all(bool(r.italic) for r in runs)
            lines.append(
                HeaderLineDTO(
                    text=text,
                    font_size_pt=min(max(max(sizes) if sizes else default_size, 5.0), 40.0),
                    bold=bold,
                    italic=italic,
                )
            )
        if len(logos) >= 2:
            layout = HeaderLayout.SIDES
        elif len(logos) == 1:
            centered = image_alignments and image_alignments[0] == WD_ALIGN_PARAGRAPH.CENTER
            layout = HeaderLayout.CENTER_STACK if centered else HeaderLayout.LEFT
        else:
            layout = HeaderLayout.TEXT_ONLY
        footer_text = " ".join(p.text.strip() for p in section.footer.paragraphs if p.text.strip())
        font = normal.name or None
        profile_name = name or (lines[0].text.title() if lines else docx_path.stem)
        return OrgProfileDTO(
            profile_id=make_profile_id(profile_name),
            name=profile_name[:200],
            header_layout=layout,
            header_lines=lines,
            left_logo_path=str(logos[0])
            if layout in (HeaderLayout.SIDES, HeaderLayout.LEFT)
            else None,
            right_logo_path=str(logos[-1]) if layout == HeaderLayout.SIDES else None,
            center_logo_path=str(logos[0]) if layout == HeaderLayout.CENTER_STACK else None,
            show_rule_line=False,
            footer_center=footer_text[:300],
            font_family=font,
            values={"instituicao": lines[0].text} if lines else {},
        )

    # --------------------------------------------------------- instantiate

    @staticmethod
    def _resolve_values(values: Mapping[str, str]) -> dict[str, str]:
        """Resolve variáveis que citam outras (ex.: introdução que usa {cargo})."""
        resolved = dict(values)
        for _ in range(4):
            changed = False
            for key, value in resolved.items():
                new = render_placeholders(value, resolved)
                if new != value:
                    resolved[key] = new
                    changed = True
            if not changed:
                break
        return resolved

    def create_document(
        self,
        project_id: str,
        template_id: str,
        *,
        table_ids: list[str],
        title: str,
        values: Mapping[str, str] | None = None,
        logos: Mapping[str, Path | None] | None = None,
        table_options: Sequence[Mapping[str, Any]] | None = None,
        sections: Sequence[str] | None = None,
        group_column: int | None = None,
        group_variable: str = "cargo",
        profile_id: str | None = None,
    ) -> DocumentDTO:
        """Cria um documento a partir do modelo, já vinculado às tabelas da Camada B.

        Com ``profile_id``, o cabeçalho, o rodapé, a fonte e os valores padrão vêm
        do perfil do órgão (os valores digitados continuam valendo mais).

        Com ``sections`` (valores da coluna ``group_column``), o trecho do modelo
        formado pela tabela e pelos títulos presos a ela (``keep_with_next``) é
        repetido uma vez por valor — por exemplo, um anexo por cargo — cada cópia
        mostrando só as linhas daquele valor.
        """
        template = self.get_template(template_id)
        expected = template.table_block_count
        if expected and len(table_ids) != expected:
            raise PersistenceError(
                f"O modelo usa {expected} tabela(s); foram informadas {len(table_ids)}."
            )
        with self._uow() as uow:
            for table_id in table_ids:
                layer, owner = uow.datasets.get_table_ownership(table_id)
                if owner != project_id:
                    raise PersistenceError("A tabela escolhida pertence a outro projeto.")
                if layer != DataLayer.WORKING:
                    raise PersistenceError("Escolha uma tabela de trabalho (Camada B).")

        profile = self.get_profile(profile_id) if profile_id else None
        merged = self.default_values(template_id, project_id)
        if profile is not None:
            merged.update({k: v for k, v in profile.values.items() if v})
        merged.update(values or {})
        resolved = self._resolve_values(merged)

        stored_logos: dict[str, str] = {}
        for slot, path in (logos or {}).items():
            if path is not None:
                stored_logos[slot] = str(self.store_logo(Path(path)))

        if sections is not None and (expected != 1 or group_column is None or not sections):
            raise PersistenceError(
                "Para gerar anexos por grupo, o modelo deve ter uma única tabela e uma "
                "coluna de agrupamento deve ser escolhida."
            )
        base_options = dict((table_options or [{}])[0]) if table_options else {}

        def table_content(raw: dict[str, Any], table_id: str, options: Mapping[str, Any]) -> None:
            raw["table_id"] = table_id
            for key in ("visible_columns", "column_labels", "row_filter", "caption"):
                if key in options and options[key] is not None:
                    raw[key] = options[key]

        def render(tb: TemplateBlock, values_map: Mapping[str, str]) -> dict[str, Any]:
            raw: dict[str, Any] = dict(tb.content)
            if profile is not None and tb.block_type == BlockType.HEADER:
                raw = {**raw, **profile.header_content()}
            content: dict[str, Any] = render_content(raw, values_map)
            if tb.block_type == BlockType.HEADER:
                for slot in ("left", "right", "center"):
                    if slot in stored_logos:
                        content[f"{slot}_logo_path"] = stored_logos[slot]
            elif tb.block_type == BlockType.FOOTER and profile is not None:
                if profile.footer_left:
                    content["institution_name"] = render_placeholders(
                        profile.footer_left, values_map
                    )
                if profile.footer_center:
                    content["center_text"] = render_placeholders(profile.footer_center, values_map)
            elif tb.block_type == BlockType.TABLE and profile is not None:
                if profile.accent_color:
                    content["header_background"] = profile.accent_color
                    content["header_text_color"] = "#FFFFFF"
            elif tb.block_type == BlockType.TEXT:
                content["text"] = str(content.get("text", "")).rstrip("\n ")
            return content

        rendered: list[tuple[TemplateBlock, dict[str, Any]]] = []
        if sections is None:
            tables_iter = iter(table_ids)
            table_index = 0
            for tb in template.blocks:
                content = render(tb, resolved)
                if tb.block_type == BlockType.TABLE:
                    options = (
                        (table_options or [])[table_index]
                        if table_index < len(table_options or [])
                        else {}
                    )
                    table_index += 1
                    table_content(content, next(tables_iter), options)
                rendered.append((tb, content))
        else:
            assert group_column is not None
            table_pos = next(
                i for i, b in enumerate(template.blocks) if b.block_type == BlockType.TABLE
            )
            unit_start = table_pos
            while unit_start > 0:
                previous = template.blocks[unit_start - 1]
                if previous.block_type == BlockType.TEXT and previous.content.get(
                    "keep_with_next", True
                ):
                    unit_start -= 1
                else:
                    break
            for tb in template.blocks[:unit_start]:
                rendered.append((tb, render(tb, resolved)))
            for number, value in enumerate(sections, start=1):
                group_values = self._resolve_values(
                    {**merged, group_variable: value, "anexo": f"ANEXO {_roman(number)}"}
                )
                for tb in template.blocks[unit_start : table_pos + 1]:
                    content = render(tb, group_values)
                    if tb.block_type == BlockType.TABLE:
                        options = {
                            **base_options,
                            "row_filter": {"column": group_column, "values": [value]},
                        }
                        table_content(content, table_ids[0], options)
                    rendered.append((tb, content))
            for tb in template.blocks[table_pos + 1 :]:
                rendered.append((tb, render(tb, resolved)))

        blocks: list[dict[str, Any]] = [
            {
                "block_type": tb.block_type,
                "content": content,
                "order": order,
                "is_visible": tb.is_visible,
            }
            for order, (tb, content) in enumerate(rendered)
        ]

        with self._uow() as uow:
            snapshot_id = self._template_snapshot(uow, template)
            page_config = template.page_config
            if profile is not None and profile.font_family:
                page_config = page_config.model_copy(update={"font_family": profile.font_family})
            model = uow.documents.add_document(
                project_id=project_id,
                title=DocumentCreateInput(title=title).title,
                template_id=snapshot_id,
                header_config_id=None,
                footer_config_id=None,
                page_config=page_config,
                blocks=[],
            )
            uow.documents.update_document(
                model.id,
                DocumentUpdateInput(),
                blocks=[
                    {
                        "id": str(uuid.uuid4()),
                        "block_type": b["block_type"].value,
                        "order": b["order"],
                        "content": b["content"],
                        "is_visible": b["is_visible"],
                    }
                    for b in blocks
                ],
            )
            uow.audit.record(
                action="DOCUMENT_CREATED_FROM_TEMPLATE",
                entity_type="document",
                entity_id=model.id,
                project_id=project_id,
                reason=f"Documento '{title}' criado a partir do modelo {template.template_id}.",
                new_value={
                    "template_id": template.template_id,
                    "template_version": template.version,
                    "tables": list(table_ids),
                    "sections": list(sections) if sections is not None else None,
                    "profile_id": profile_id,
                },
            )
            dto = uow.documents.get_document_dto(model.id)
            uow.commit()
        assert dto is not None
        return dto

    # ------------------------------------------------------------- groups

    def group_values(self, table_id: str, column: int) -> list[tuple[str, int]]:
        """Valores distintos da coluna (na ordem em que aparecem) e quantas linhas cada um tem."""
        with self._uow() as uow:
            _name, headers, rows = uow.datasets.load_full_table(table_id)
        if column < 0 or column >= len(headers):
            raise PersistenceError("Coluna de agrupamento inexistente.")
        counts: dict[str, int] = {}
        for row in rows:
            cell = row[column] if column < len(row) else None
            value = cell.display_text if cell is not None else ""
            counts[value] = counts.get(value, 0) + 1
        return list(counts.items())

    def create_documents_by_group(
        self,
        project_id: str,
        template_id: str,
        *,
        table_id: str,
        group_column: int,
        groups: Sequence[str],
        title: str,
        values: Mapping[str, str] | None = None,
        logos: Mapping[str, Path | None] | None = None,
        table_options: Mapping[str, Any] | None = None,
        group_variable: str = "cargo",
        profile_id: str | None = None,
    ) -> list[DocumentDTO]:
        """Um documento por valor da coluna (ex.: um resultado por cargo)."""
        if not groups:
            raise PersistenceError("Escolha ao menos um valor para gerar os documentos.")
        created: list[DocumentDTO] = []
        for value in groups:
            options = {
                **dict(table_options or {}),
                "row_filter": {"column": group_column, "values": [value]},
            }
            created.append(
                self.create_document(
                    project_id,
                    template_id,
                    table_ids=[table_id],
                    title=f"{title} - {value}" if value else f"{title} - (vazio)",
                    values={**dict(values or {}), group_variable: value},
                    logos=logos,
                    table_options=[options],
                    profile_id=profile_id,
                )
            )
        return created

    @staticmethod
    def _template_snapshot(uow: UnitOfWork, template: DocumentTemplateDTO) -> str:
        """Guarda no banco a definição exata da versão usada (rastreabilidade)."""
        from sqlalchemy import select

        from padroniza.data.models import TemplateModel

        session = uow._session
        assert session is not None
        version = str(template.version)
        existing = session.scalar(
            select(TemplateModel).where(
                TemplateModel.code == template.template_id, TemplateModel.version == version
            )
        )
        definition = template.model_dump(mode="json")
        if existing is not None:
            if existing.definition_json != definition:
                raise PersistenceError(
                    f"O modelo {template.template_id} v{version} foi alterado sem mudar de "
                    "versão. Salve-o novamente para gerar uma nova versão."
                )
            return existing.id
        snapshot = TemplateModel(
            code=template.template_id,
            name=template.name,
            version=version,
            template_type="COMPLETO",
            definition_json=definition,
            is_builtin=template.is_builtin,
        )
        session.add(snapshot)
        session.flush()
        return snapshot.id

    # ------------------------------------------------------ save / share

    def save_document_as_template(
        self,
        document_id: str,
        *,
        template_id: str,
        name: str,
        description: str = "",
    ) -> DocumentTemplateDTO:
        """Transforma a aparência de um documento em modelo reutilizável.

        As tabelas viram marcadores (``{tabela}``); nenhum dado é copiado.
        """
        with self._uow() as uow:
            document = uow.documents.get_document_dto(document_id)
        if document is None:
            raise PersistenceError(f"Documento não encontrado: {document_id}")
        blocks: list[TemplateBlock] = []
        for block in sorted(document.blocks, key=lambda b: b.order):
            content = dict(block.content)
            if block.block_type == BlockType.TABLE:
                content["table_id"] = TABLE_PLACEHOLDER
            blocks.append(
                TemplateBlock(
                    block_type=block.block_type, content=content, is_visible=block.is_visible
                )
            )
        template = DocumentTemplateDTO(
            template_id=template_id,
            name=name,
            description=description,
            page_config=document.page_config,
            blocks=blocks,
        )
        self._registry.save(template)
        saved = self._registry.get(template_id)
        assert saved is not None
        return saved

    def export_template(self, template_id: str, destination: Path) -> Path:
        template = self.get_template(template_id)
        destination.parent.mkdir(parents=True, exist_ok=True)
        data = template.model_dump(mode="json")
        data["is_builtin"] = False
        destination.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return destination

    def import_template(self, source: Path) -> DocumentTemplateDTO:
        template = load_template_file(source)
        self._registry.save(template)
        saved = self._registry.get(template.template_id)
        assert saved is not None
        return saved

    def delete_template(self, template_id: str) -> bool:
        return self._registry.delete(template_id)


def _roman(number: int) -> str:
    from padroniza.rendering.text_model import roman

    return roman(number)


__all__ = ["TemplateService"]
