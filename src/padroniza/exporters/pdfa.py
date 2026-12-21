"""Conversão do PDF gerado para PDF/A-2b (arquivamento de longo prazo).

O PDF do PADRONIZA já incorpora as fontes TrueType usadas; aqui são adicionados
os elementos exigidos pela norma ISO 19005-2 (nível B): perfil de cor sRGB como
*OutputIntent* e metadados XMP com a identificação PDF/A e os dados do edital.
"""

from __future__ import annotations

from io import BytesIO

from padroniza.core.exceptions import ExportFileError


def _srgb_profile() -> bytes:
    from PIL import ImageCms

    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
    return bytes(profile.tobytes())


def convert_to_pdfa(
    content: bytes,
    *,
    title: str,
    author: str,
    subject: str = "",
    keywords: str = "",
) -> bytes:
    """Retorna o mesmo documento como PDF/A-2b (o conteúdo visual não muda)."""
    try:
        import pikepdf
    except ImportError as exc:  # pragma: no cover - dependência do núcleo
        raise ExportFileError("PDF/A indisponível: pacote 'pikepdf' não instalado.") from exc

    try:
        with pikepdf.open(BytesIO(content)) as pdf:
            icc = pikepdf.Stream(pdf, _srgb_profile())
            icc["/N"] = 3
            intent = pikepdf.Dictionary(
                Type=pikepdf.Name.OutputIntent,
                S=pikepdf.Name.GTS_PDFA1,
                OutputConditionIdentifier="sRGB IEC61966-2.1",
                Info="sRGB IEC61966-2.1",
                DestOutputProfile=icc,
            )
            pdf.Root.OutputIntents = pikepdf.Array([intent])
            with pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
                meta["pdfaid:part"] = "2"
                meta["pdfaid:conformance"] = "B"
                meta["dc:title"] = title
                meta["dc:creator"] = [author]
                if subject:
                    meta["dc:description"] = subject
                if keywords:
                    meta["pdf:Keywords"] = keywords
                meta["pdf:Producer"] = "PADRONIZA"
                meta["xmp:CreatorTool"] = "PADRONIZA"
            out = BytesIO()
            pdf.save(out, fix_metadata_version=True, deterministic_id=False)
            return out.getvalue()
    except ExportFileError:
        raise
    except Exception as exc:
        raise ExportFileError(f"Não foi possível gerar o PDF/A: {exc}") from exc


__all__ = ["convert_to_pdfa"]
