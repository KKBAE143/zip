#!/usr/bin/env python3
"""
pdf_to_clean_docx.py

Convert a large PDF into cleaned DOCX manuscript parts with minimal rewriting.

Features
--------
- Page-by-page extraction using PyMuPDF
- Minimal cleaning: removes chat/UI artifacts while preserving content
- Multi-part DOCX output (safer for very large books)
- Page markers + manifest JSON for traceability
- Simple heading detection heuristics
- Optional hard filters for obvious chat/instruction lines

Install
-------
pip install pymupdf python-docx

Usage
-----
python pdf_to_clean_docx.py \
  --input "tab-1.pdf" \
  --output-dir "output_book" \
  --pages-per-docx 250

Optional:
  --start-page 1
  --end-page 2919
  --keep-page-markers
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Tuple, cast

import fitz  # PyMuPDF
from docx import Document
from docx.styles.style import ParagraphStyle
from docx.shared import Pt


HARD_REMOVE_PATTERNS = [
    r"^\s*Would you like me to.*$",
    r"^\s*Before I generate.*$",
    r"^\s*Just confirm.*$",
    r"^\s*Once you reply.*$",
    r"^\s*Perfect.*$",
    r"^\s*Excellent.*$",
    r"^\s*Outstanding.*$",
    r"^\s*Done.*$",
    r"^\s*Your wish.*$",
    r"^\s*As your wish.*$",
    r"^\s*If you want, I can.*$",
    r"^\s*Here's what I'll do next.*$",
    r"^\s*Here is what I'll do next.*$",
    r"^\s*Shall I.*$",
    r"^\s*Yess+\s*!*\s*$",
    r"^\s*yes+\s*!*\s*$",
    r"^\s*No worries.*$",
    r"^\s*Buddy.*$",
    r"^\s*Dt\. Kaladhar.*$",
    r"^\s*GPT.*$",
    r"^\s*ChatGPT.*$",
    r"^\s*Sources\s*$",
    r"^\s*Visible:\s*\d+%.*$",
    r"^\s*<<?ImageDisplayed>>?\s*$",
    r"^\s*Page \d+ of \d+\s*$",
    r"^\s*Sound good, buddy\??\s*$",
    r"^\s*If yes, I'll proceed.*$",
    r"^\s*Here's the plan for the next output.*$",
    r"^\s*It will include:\s*$",
    r"^\s*Before I start writing, please confirm.*$",
    r"^\s*Would you like this section titled\s*$",
    r"^\s*Both are professional.*$",
    r"^\s*Which one should I go with\??\s*$",
    r"^\s*Now I'll start building it step-by-step with:\s*$",
    r"^\s*Now, everything is ready for final Word formatting\.?\s*$",
    r"^\s*It'll include:\s*$",
    r"^\s*Elegant section dividers\s*$",
    r"^\s*Indexed headers.*$",
    r"^\s*Color-accented boxes.*$",
    r"^\s*The 'Summary & Quick Recall Sheet' at the end\s*$",
    r"^\s*Word\):\s*$",
    r"^\s*Should it be:\s*$",
    r"^\s*or shorter like:\s*$",
    r"^\s*Which one should I lock in.*$",
    r"^\s*Here's what happens next:\s*$",
    r"^\s*Before I start the compilation pass:\s*$",
    r"^\s*So the next step:.*$",
    r"^\s*Final Professional Sign-off\s*$",
    r"^\s*Preface\s*$",
    r"^\s*Liver & Renal Sections\s*$",
    r"^\s*Summary \+ Quick-Recall Sheet\s*$",
    r"^\s*Next Module Preview\s*$",
    r"^\s*Clinical Nutritionist & (Culinary )?Nutrition Expert\s*$",
    r"^\s*NutriRevive Wellness Studio\s*\|.*$",
    r"^\s*Would you like a dedication page.*$",
    r"^\s*\d+\. I'll merge all confirmed content.*$",
    r"^\s*\d+\. I'll generate both \.docx and \.pdf outputs.*$",
    r"^\s*\d+\. You'll receive a version.*$",
    r"^\s*Shall we begin.*$",
    r"^\s*or simply\s*$",
    r"^\s*everyday dietitians\.\s*$",
    r"^\s*complete on its own\??\s*$",
    r"^\s*and practitioner-friendly nutrition modules ever written!?\s*$",
    r"^\s*Next Module Preview\s*-.*$",
    r"^\s*Final Tagline\s*$",
    r"^\s*Now, I'll start compiling the Word version.*$",
    r"^\s*[^A-Za-z0-9]*Dt\. Kaladhar.*$",
    r"^\s*Next Module:\s*\d+.*$",
    r"^\s*Integration\s*$",
    r"^\s*and structure intact\.\s*$",
    r"^\s*digital release\.\s*$",
    r'^\s*Health Through Food Wisdom\."\s*$',
]

SOFT_REMOVE_CONTAINS = [
    "emoji",
    "ui fragments",
    "conversational confirmations",
    "chat interface",
    "output limit",
    "strict preservation extraction",
    "source preservation check",
    "continuity note",
]

EXTRA_CONVERSATIONAL_HINTS = [
    "or simply",
    "which one should i go with",
    "your wish",
    "perfect",
    "outstanding",
    "here's how the final ending block",
    "next module preview",
    "everything is now locked in",
    "so the next step",
    "would you like a dedication page",
    "before i hit finalize",
    "before i start the compilation pass",
    "i'll generate both .docx and .pdf",
    "you'll receive a version",
    "shall we begin",
    "we're now entering",
    "this chapter is where clinical accuracy meets patient practicality",
    "benchmark for practical clinical nutrition handbooks",
    "clinical nutritionist & culinary nutrition expert",
    "nutrirevive wellness studio",
    "publication-ready",
    "ready-to-publish",
    "ready-to-print",
]

EXTRA_DROP_REGEX = [
    re.compile(r'^\s*".*Diet Therapy.*"\??\s*$', re.I),
    re.compile(r'^\s*".*Management.*"\s*$', re.I),
    re.compile(r'^\s*\d+\.\s+Clinical Overview.*$', re.I),
    re.compile(r'^\s*\d+\.\s+Nutritional Assessment Table.*$', re.I),
    re.compile(r'^\s*\d+\.\s+Dietary Goals.*$', re.I),
    re.compile(r'^\s*\d+\.\s+Step-by-Step Modification Logic.*$', re.I),
    re.compile(r'^\s*\d+\.\s+Counseling Dialogue Examples.*$', re.I),
    re.compile(r'^\s*\d+\.\s+Follow-Up.*$', re.I),
    re.compile(r'^\s*complete on its own\??\s*$', re.I),
    re.compile(r'^\s*everyday dietitians\.\s*$', re.I),
    re.compile(r"^\s*it's complete, polished, and publication-ready.*$", re.I),
    re.compile(r'^\s*clinical nutritionist & culinary nutrition expert\s*$', re.I),
    re.compile(r'^\s*nutrirevive wellness studio.*$', re.I),
    re.compile(r'^\s*\d+\.\s+Quick Reference Summary.*$', re.I),
    re.compile(r'^\s*concise clinical intro.*$', re.I),
    re.compile(r'^\s*dietary goals,\s*$', re.I),
    re.compile(r'^\s*focus nutrients,\s*$', re.I),
    re.compile(r'^\s*food grouping.*$', re.I),
    re.compile(r'^\s*Integration\s*$', re.I),
    re.compile(r'^\s*Every section combines clinical MNT tables.*$', re.I),
    re.compile(r'^\s*"Knowledge becomes power only when applied with purpose\."\s*$', re.I),
    re.compile(r'^\s*and structure intact\.\s*$', re.I),
    re.compile(r'^\s*digital release\.\s*$', re.I),
    re.compile(r'^\s*Health Through Food Wisdom\."\s*$', re.I),
    re.compile(r'^\s*Complications\)\s*$', re.I),
    re.compile(r'^\s*glycemic index, carb exchange, meal spacing.*$', re.I),
    re.compile(r'^\s*dietitian and nutritionist - the Diabetes Mellitus.*$', re.I),
    re.compile(r'^\s*Closing Note\s*$', re.I),
    re.compile(r'^\s*\d+\.\s+Vegetarian \+ Non-Vegetarian Sample Menus.*$', re.I),
    re.compile(r'^\s*\d+\.\s+Encourage meal structuring:.*$', re.I),
    re.compile(r'^\s*\d+\.\s+Highlight visible results:.*$', re.I),
    re.compile(r'^\s*\d+\.\s+Reinforce hydration control.*$', re.I),
    re.compile(r'^\s*\d+\.\s+End each session with one actionable takeaway.*$', re.I),
    re.compile(r'^\s*therapy alignment - making nutrition science instantly usable.*$', re.I),
    re.compile(r'^\s*Hypertension \(DASH approach\) - balancing sodium, potassium, and functional heart\s*$', re.I),
    re.compile(r'^\s*Diabetes Mellitus \(DM\) - carb counting, glycemic index mastery, and food synergy for\s*$', re.I),
    re.compile(r'^\s*Thyroid & PCOD Nutrition - endocrine-metabolic crossover and culinary interventions\s*$', re.I),
    re.compile(r'^\s*foods\s*$', re.I),
    re.compile(r'^\s*insulin response\s*$', re.I),
    re.compile(r'^\s*for hormonal balance\s*$', re.I),
    re.compile(r'^\s*"Case\s+\d+\s*-.*"\??\s*$', re.I),
    re.compile(r'^\s*follow diet\.\s*$', re.I),
    re.compile(r'^\s*cucumber slices"\)\.\s*$', re.I),
    re.compile(r'^\s*classroom\.\s*$', re.I),
]

LIKELY_NONCONTENT_CONTAINS = [
    "would you like me to create that file version",
    "once you confirm",
    "i'll now build this into the full file structure",
    "before i generate the word file",
    "just confirm these 3 details",
    "do you prefer the document layout",
    "sound good, buddy",
    "if yes, i'll proceed with the full formatted",
    "here's the plan for the next output",
    "before i start writing, please confirm one small thing",
    "would you like this section titled",
    "which one should i go with",
    "now i'll start building it step-by-step",
    "everything is ready for final word formatting",
    "copy it directly into word",
    "hard copy set",
    "signature manual",
    "same professional-educational, clinic-ready format",
    "this title gives it a clinical touch",
    "the first one emphasizes scientific depth",
    "the second one looks cleaner for clinic use",
    "upcoming cardio-endocrine disorders module",
    "color-accented boxes",
    "indexed headers",
    "most premium and practitioner-friendly nutrition modules ever written",
    "ready-to-print, ready-to-publish version",
    "just confirm one tiny detail for the footer line",
    "the first looks more professional for publication",
    "it's complete, polished, and publication-ready",
    "here's what happens next",
    "before i start the compilation pass",
    "dedication page",
    "i'll merge all confirmed content",
    "i'll generate both .docx and .pdf outputs",
    "you'll receive a version you can open directly in word",
    "final ending block + preview",
    "everything is now locked in",
    "final professional sign-off",
    "professionally formatted word layout",
    "professional, motivating, and reader-engaging",
    "coming up next in the advanced diet modification manual",
    "this upcoming module explores the interlinked pathways",
    "reader message",
    "table of contents",
    "full sections",
    "appendices",
    "acknowledgments",
    "summary & quick recall sheet",
    "endocrine health, connecting:",
    "it's the most essential and applied module",
    "dietitian and nutritionist - the diabetes mellitus",
    "shall we begin",
    "we're now entering the most crucial and career-defining module",
    "this chapter is where clinical accuracy meets patient practicality",
    "you'll learn not only how to plan diets",
    "the skill that sets top clinical dietitians apart",
]

EMOJI_RE = re.compile(
    "[" "\U0001F300-\U0001FAFF" "\u2600-\u27BF" "]+",
    flags=re.UNICODE,
)
WEIRD_BULLETS_RE = re.compile(r"[•●◦▪■◆◇▶►▸▹➤➜➔]+")
MULTISPACE_RE = re.compile(r"[ \t]{2,}")
MULTIBLANK_RE = re.compile(r"\n{3,}")

HEADING_PATTERNS = [
    re.compile(r"^\s*SECTION\s+\d+[:\-\s].*$", re.I),
    re.compile(r"^\s*CHAPTER\s+\d+[:\-\s].*$", re.I),
    re.compile(r"^\s*\d+(\.\d+)+\s+.+$"),
    re.compile(r"^\s*[A-Z][A-Z0-9 ,&/\-\(\)]{8,}$"),
]


@dataclass
class PageRecord:
    source_page: int
    cleaned_char_count: int
    kept: bool
    part_number: int | None = None


def normalize_line(line: str) -> str:
    line = line.replace("\u00a0", " ")
    line = line.replace("\u2018", "'")
    line = line.replace("\u2019", "'")
    line = line.replace("\u201c", '"')
    line = line.replace("\u201d", '"')
    line = line.replace("\u2013", "-")
    line = line.replace("\u2014", "-")
    line = line.replace("\ufe0f", "")
    line = line.replace("\u200d", "")
    line = line.replace("\ufffe", "")
    line = line.replace("\ufffd", "")
    line = EMOJI_RE.sub("", line)
    line = WEIRD_BULLETS_RE.sub("-", line)
    line = MULTISPACE_RE.sub(" ", line).strip()
    return line


def should_drop_line(line: str) -> bool:
    if not line.strip():
        return False

    lower = line.lower().strip()

    for pat in HARD_REMOVE_PATTERNS:
        if re.match(pat, line, flags=re.I):
            return True

    for token in SOFT_REMOVE_CONTAINS:
        if token in lower:
            return True

    for token in EXTRA_CONVERSATIONAL_HINTS:
        if token in lower:
            return True

    for token in LIKELY_NONCONTENT_CONTAINS:
        if token in lower:
            return True

    for pat in EXTRA_DROP_REGEX:
        if pat.match(line):
            return True

    if lower in {"yes", "yess", "perfect", "excellent", "done"}:
        return True

    return False


def is_heading(line: str) -> bool:
    if len(line) > 140:
        return False
    for pat in HEADING_PATTERNS:
        if pat.match(line):
            return True
    return False


def clean_page_text(text: str) -> str:
    raw_lines = text.splitlines()
    kept_lines: List[str] = []

    for raw in raw_lines:
        line = normalize_line(raw)

        if not line:
            kept_lines.append("")
            continue

        if should_drop_line(line):
            continue

        kept_lines.append(line)

    text = "\n".join(kept_lines)
    text = MULTIBLANK_RE.sub("\n\n", text).strip()

    filtered_blocks: List[str] = []
    for block in text.split("\n\n"):
        joined = " ".join(part.strip() for part in block.splitlines() if part.strip())
        if re.match(r'^"Case\s+\d+\s*-.*"\??\s*$', joined, flags=re.I):
            continue
        filtered_blocks.append(block)

    text = "\n\n".join(filtered_blocks).strip()
    return text


def extract_pdf_text(pdf_path: Path, start_page: int, end_page: int) -> List[Tuple[int, str]]:
    doc = fitz.open(pdf_path)
    total_pages = len(doc)

    start_idx = max(0, start_page - 1)
    end_idx = min(total_pages - 1, end_page - 1)

    results: List[Tuple[int, str]] = []
    for i in range(start_idx, end_idx + 1):
        page = doc[i]
        text = page.get_text("text")
        results.append((i + 1, text))
    doc.close()
    return results


def build_docx_part(
    part_number: int,
    part_pages: List[Tuple[int, str]],
    output_path: Path,
    keep_page_markers: bool = False,
) -> None:
    doc = Document()

    style = cast(ParagraphStyle, doc.styles["Normal"])
    style.font.name = "Times New Roman"
    style.font.size = Pt(11)

    title = doc.add_paragraph()
    run = title.add_run(f"Cleaned Manuscript Part {part_number:02d}")
    run.bold = True
    run.font.size = Pt(14)

    doc.add_paragraph("")

    for source_page, text in part_pages:
        if keep_page_markers:
            p = doc.add_paragraph()
            r = p.add_run(f"[SOURCE PAGE {source_page}]")
            r.bold = True

        for block in text.split("\n\n"):
            block = block.strip()
            if not block:
                continue

            lines = block.splitlines()

            if len(lines) == 1 and is_heading(lines[0]):
                p = doc.add_paragraph()
                r = p.add_run(lines[0])
                r.bold = True
                r.font.size = Pt(12)
            else:
                if sum(1 for ln in lines if "|" in ln) >= 1:
                    p = doc.add_paragraph()
                    p.add_run("\n".join(lines))
                else:
                    doc.add_paragraph(" ".join(lines))

        doc.add_page_break()

    doc.save(str(output_path))


def chunk_pages(pages: List[Tuple[int, str]], pages_per_docx: int) -> List[List[Tuple[int, str]]]:
    parts: List[List[Tuple[int, str]]] = []
    for i in range(0, len(pages), pages_per_docx):
        parts.append(pages[i : i + pages_per_docx])
    return parts


def write_manifest(
    records: List[PageRecord],
    output_dir: Path,
    input_pdf: str,
    start_page: int,
    end_page: int,
    pages_per_docx: int,
) -> None:
    manifest = {
        "input_pdf": input_pdf,
        "start_page": start_page,
        "end_page": end_page,
        "pages_per_docx": pages_per_docx,
        "page_records": [asdict(r) for r in records],
    }
    with (output_dir / "manifest.json").open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="Path to input PDF")
    parser.add_argument("--output-dir", required=True, help="Directory for DOCX outputs")
    parser.add_argument(
        "--pages-per-docx",
        type=int,
        default=250,
        help="Source pages per DOCX part",
    )
    parser.add_argument("--start-page", type=int, default=1, help="1-based start page")
    parser.add_argument("--end-page", type=int, default=10_000, help="1-based end page")
    parser.add_argument(
        "--keep-page-markers",
        action="store_true",
        help="Insert [SOURCE PAGE X] markers",
    )
    args = parser.parse_args()

    input_pdf = Path(args.input)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    extracted = extract_pdf_text(input_pdf, args.start_page, args.end_page)

    cleaned_pages: List[Tuple[int, str]] = []
    records: List[PageRecord] = []

    for source_page, raw_text in extracted:
        cleaned = clean_page_text(raw_text)
        keep = bool(cleaned.strip())

        records.append(
            PageRecord(
                source_page=source_page,
                cleaned_char_count=len(cleaned),
                kept=keep,
            )
        )

        if keep:
            cleaned_pages.append((source_page, cleaned))

    parts = chunk_pages(cleaned_pages, args.pages_per_docx)

    for part_number, part_pages in enumerate(parts, start=1):
        for page_num, _ in part_pages:
            for rec in records:
                if rec.source_page == page_num:
                    rec.part_number = part_number
                    break

        output_path = output_dir / f"textbook_part_{part_number:02d}.docx"
        build_docx_part(
            part_number=part_number,
            part_pages=part_pages,
            output_path=output_path,
            keep_page_markers=args.keep_page_markers,
        )

    write_manifest(
        records=records,
        output_dir=output_dir,
        input_pdf=str(input_pdf),
        start_page=args.start_page,
        end_page=min(args.end_page, extracted[-1][0] if extracted else args.start_page),
        pages_per_docx=args.pages_per_docx,
    )

    print(f"Done. Wrote {len(parts)} DOCX part(s) to: {output_dir}")


if __name__ == "__main__":
    main()
