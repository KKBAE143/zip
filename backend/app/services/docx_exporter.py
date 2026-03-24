import os
import tempfile
from pathlib import Path
from typing import List, Optional

from docx import Document as DocxDocument
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


def _add_page_break(doc: DocxDocument) -> None:
    para = doc.add_paragraph()
    run = para.add_run()
    br = OxmlElement("w:br")
    br.set(qn("w:type"), "page")
    run._r.append(br)


def _add_toc_field(doc: DocxDocument) -> None:
    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = para.add_run()
    fldChar_begin = OxmlElement("w:fldChar")
    fldChar_begin.set(qn("w:fldCharType"), "begin")
    run._r.append(fldChar_begin)

    instrText = OxmlElement("w:instrText")
    instrText.set(qn("xml:space"), "preserve")
    instrText.text = r' TOC \o "1-3" \h \z \u '
    run._r.append(instrText)

    fldChar_end = OxmlElement("w:fldChar")
    fldChar_end.set(qn("w:fldCharType"), "end")
    run._r.append(fldChar_end)


def _set_page_size(doc: DocxDocument, page_size: str, profile) -> None:
    section = doc.sections[0]
    if page_size == "A4":
        section.page_width = Cm(21)
        section.page_height = Cm(29.7)
    elif page_size == "US Letter":
        section.page_width = Cm(21.59)
        section.page_height = Cm(27.94)
    section.top_margin = Cm(profile.margin_top_cm or 2.54)
    section.bottom_margin = Cm(profile.margin_bottom_cm or 2.54)
    section.left_margin = Cm(profile.margin_left_cm or 2.54)
    section.right_margin = Cm(profile.margin_right_cm or 2.54)


def _add_title_page(doc: DocxDocument, profile) -> None:
    title = profile.book_title or "Untitled Manuscript"
    subtitle = profile.subtitle or ""
    author = profile.author or ""
    institution = profile.institution or ""

    doc.add_paragraph()
    doc.add_paragraph()
    doc.add_paragraph()

    title_para = doc.add_paragraph()
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title_para.add_run(title)
    title_run.bold = True
    title_run.font.size = Pt(28)

    if subtitle:
        sub_para = doc.add_paragraph()
        sub_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        sub_run = sub_para.add_run(subtitle)
        sub_run.font.size = Pt(16)
        sub_run.italic = True

    doc.add_paragraph()

    if author:
        author_para = doc.add_paragraph()
        author_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        author_run = author_para.add_run(author)
        author_run.font.size = Pt(14)

    if institution:
        inst_para = doc.add_paragraph()
        inst_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        inst_run = inst_para.add_run(institution)
        inst_run.font.size = Pt(12)

    _add_page_break(doc)


def _add_front_matter_section(doc: DocxDocument, title: str, content: str) -> None:
    heading = doc.add_heading(title, level=1)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if content and content.strip():
        for para_text in content.split("\n\n"):
            p = doc.add_paragraph(para_text.strip())
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    _add_page_break(doc)


def _map_heading_style(line: str, heading_mapping: dict) -> Optional[str]:
    line_upper = line.strip().upper()
    if line_upper.startswith("CHAPTER ") or (len(line_upper) < 80 and line_upper.isupper() and len(line_upper) > 3):
        mapped = heading_mapping.get("H1", "Heading 1")
        return mapped
    return None


def _add_section_content(doc: DocxDocument, content: str, heading_mapping: Optional[dict]) -> None:
    if not content:
        return
    mapping = heading_mapping or {"H1": "Heading 1", "H2": "Heading 2", "H3": "Heading 3"}
    lines = content.splitlines()

    for line in lines:
        stripped = line.strip()
        if not stripped:
            doc.add_paragraph()
            continue

        heading_style = _map_heading_style(stripped, mapping)
        if heading_style:
            try:
                doc.add_heading(stripped, level=1)
            except Exception:
                p = doc.add_paragraph(stripped)
                p.runs[0].bold = True if p.runs else None
        else:
            doc.add_paragraph(stripped)


def export_manuscript_docx(
    document,
    draft,
    profile,
    section_order: Optional[List[str]] = None,
) -> str:
    doc = DocxDocument()

    _set_page_size(doc, profile.page_size or "A4", profile)

    _add_title_page(doc, profile)

    front_matter_sections = profile.front_matter_sections or {}

    if front_matter_sections.get("copyright", True) and profile.copyright_text:
        _add_front_matter_section(doc, "Copyright", profile.copyright_text)

    if front_matter_sections.get("disclaimer", False) and profile.disclaimer:
        _add_front_matter_section(doc, "Disclaimer", profile.disclaimer)

    if front_matter_sections.get("dedication", False) and profile.dedication:
        _add_front_matter_section(doc, "Dedication", profile.dedication)

    if front_matter_sections.get("preface", False) and profile.preface:
        _add_front_matter_section(doc, "Preface", profile.preface)

    if front_matter_sections.get("acknowledgements", False) and profile.acknowledgements:
        _add_front_matter_section(doc, "Acknowledgements", profile.acknowledgements)

    if profile.include_toc:
        toc_heading = doc.add_heading("Table of Contents", level=1)
        toc_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _add_toc_field(doc)
        _add_page_break(doc)

    sections = sorted(draft.sections, key=lambda s: s.section_order)
    if section_order:
        order_map = {sid: idx for idx, sid in enumerate(section_order)}
        sections = sorted(sections, key=lambda s: order_map.get(s.id, s.section_order))

    for section in sections:
        current = section.current_version
        if not current:
            continue
        content = current.content or ""

        if section.section_type == "front_matter":
            continue

        _add_section_content(doc, content, profile.heading_mapping)
        _add_page_break(doc)

    storage_root = getattr(document, "storage_root", None) or os.path.join(
        os.path.dirname(document.local_storage_path), "exports"
    )
    export_dir = Path(storage_root) / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)

    safe_title = (profile.book_title or document.filename or "manuscript").replace(" ", "_")[:50]
    output_path = export_dir / f"{safe_title}_final.docx"

    doc.save(str(output_path))
    return str(output_path)
