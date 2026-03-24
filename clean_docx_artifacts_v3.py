#!/usr/bin/env python3

import re
from pathlib import Path

from docx import Document
from docx.document import Document as DocxDocumentType
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

INPUT_FOLDER = Path("output_book_markers_200_cleaned")
OUTPUT_FOLDER = Path("clean_manuscript_v3")
TARGET_FILES = [
    "textbook_part_01.docx",
    "textbook_part_12.docx",
    "textbook_part_15.docx",
]

PART01_SENTENCE_DROP_PATTERNS = [
    re.compile(r"\badd another section\b", re.I),
    re.compile(r"\bwe can structure\b", re.I),
    re.compile(r"\blet'?s design\b", re.I),
    re.compile(r"\bonce we finalize\b", re.I),
    re.compile(r"\bfollowing your design\b", re.I),
    re.compile(r"\bi will generate\b", re.I),
    re.compile(r"\bi will create\b", re.I),
    re.compile(r"\bi will prepare\b", re.I),
    re.compile(r"\bbefore i generate\b", re.I),
    re.compile(r"\bwould you like\b", re.I),
    re.compile(r"\bonce you confirm\b", re.I),
    re.compile(r"\blayout option\b", re.I),
    re.compile(r"\bformat choice\b", re.I),
    re.compile(r"\bcover page\b", re.I),
    re.compile(r"\bfront page\b", re.I),
    re.compile(r"\btitle page\b", re.I),
    re.compile(r"\bemail placeholder\b", re.I),
    re.compile(r"\bphone placeholder\b", re.I),
    re.compile(r"\bclinic branding\b", re.I),
    re.compile(r"\bemail\s*:\s*\S+@\S+", re.I),
    re.compile(r"\bph\.?no\s*[:;]\s*\+?\d+", re.I),
    re.compile(r"\bphone\s*[:;]\s*\+?\d+", re.I),
    re.compile(r"\bclinical nutrition practice accelerator\b", re.I),
    re.compile(r"\bmanual structure\b", re.I),
    re.compile(r"\bplanned structure\b", re.I),
    re.compile(r"\bsection\s+\w+\s+will contain\b", re.I),
    re.compile(r"\bi read the manual\b", re.I),
    re.compile(r"\bfrom my end\b", re.I),
    re.compile(r"\blet'?s design this upgrade\b", re.I),
]

OUTPUT_FOLDER.mkdir(exist_ok=True)

INLINE_ARTIFACT_PATTERNS = [
    r"\byess please!?\b.*",
    r"\bbuddy!?\b.*",
    r"\bA BIG YESS!?\b.*",
    r"\bWould you like\b.*",
    r"\bIf you want\b.*",
    r"\bI'll now\b.*",
    r"\bI will now\b.*",
    r"\bI'll prepare\b.*",
    r"\bI'll generate\b.*",
    r"\bI'll create\b.*Word file.*",
    r"\bLet's build\b.*",
    r"\bOnce you reply\b.*",
    r"\bOnce you pick\b.*",
    r"\bWhich do you prefer\b.*",
    r"\bHere'?s what we'll do step-by-step\b.*",
    r"\bconfirm this structure before I create\b.*",
    r"\bIf this final structure is confirmed\b.*",
    r"\bThat seals it beautifully\b.*",
    r"\bSubstitution Charts next\?.*",
    r"\bHow to Use These Templates\b.*",
    r"\bfull examples\) next\?.*",
    r"\bFast Choice Builder\) next\?.*",
    r"\bTables next\?.*",
    r"\bCase Study .* next\?.*",
    r"\bReady for the next\b.*",
    r"\bStart Disorder\b.*",
    r"\bSure buddy\b.*",
    r"\bProceed to Disorder\s+\d+\b.*",
    r"\bJust say\s+[\"']?Proceed[\"']?\b.*",
    r"\bSay\s+[\"']?Proceed[\"']?\s+when ready\b.*",
    r"\bContinuing in the same Platinum Manual\b.*",
    r"\bContinuing in the same Platinum Manual \|.*",
    r"\bContinuing seamlessly\b.*",
    r"\bReady when you are\b.*",
    r"\bWe now continue\b.*",
    r"\bWe now move into\b.*",
    r"\bThis module includes\b.*",
    r"\bsame premium quality\b.*",
    r"\bWord export feature\b.*",
    r"\bfinalize this\b.*",
    r"\bfull manual\b.*Word.*",
    r"\bbuild the full Word version\b.*",
    r"\bit'?ll look like\b.*",
    r"\bonce i create\b.*",
    r"\bonce we create\b.*",
    r"\bi'?ll immediately generate\b.*",
    r"\bthis section will appear\b.*",
    r"\bbelow is the continuation\b.*",
    r"\bfinalized structure\b.*",
    r"\bplanned structure inside the file\b.*",
    r"\bfinal structure\b.*",
    r"\bi read the manual\b.*",
    r"\bfrom my end i want\b.*",
    r"\byes and finally\b.*",
    r"\bthat'?s exactly the mindset\b.*",
    r"\blet'?s design this upgrade\b.*",
    r"\bthis will be your professional toolbook\b.*",
    r"\bpersonal clinic-ready\b.*",
    r"\bso your Word file\b.*",
    r"\bfor title i like\b.*",
    r"\bwhat clinic name\b.*",
    r"\bword file\b.*",
    r"\bgenerate the word\b.*",
    r"\bexport\b.*",
    r"\bcompile\b.*",
    r"\blayout selection\b.*",
    r"\bformatting choice\b.*",
    r"\btitle page\b.*",
    r"\bfront page\b.*",
    r"\bcover page\b.*",
    r"\bemail placeholder\b.*",
    r"\bphone placeholder\b.*",
    r"\bclinic branding\b.*",
    r"\btagline\b.*",
    r"\blayout preference\b.*",
    r"\bplanned structure inside the file\b.*",
    r"\bsection\s+\d+\s+will contain\b.*",
    r"\blayout selection option\b.*",
    r"\bhere'?s the plan\b.*",
    r"\bhere'?s the start of your next chapter draft\b.*",
    r"\bthis is the section that makes your counseling lightning-fast\b.*",
    r"\bthis section will make you\b.*",
    r"\bclinical nutrition matrix\b.*one-glance reference\b.*",
    r"\bcover page\b.*",
    r"\bfront page\b.*",
    r"\btitle page\b.*",
    r"\beducational highlight layout\b.*",
    r"\bprofessional minimal\b.*",
    r"\blayout choice\b.*",
    r"\bclinic name\b.*",
    r"\bprofessional name/title\b.*",
    r"\bformat plan\b.*",
    r"\bplacement order\b.*",
    r"\bYes gpt we can proceed\b.*",
    r"\bfor my satisfaction\b.*",
    r"\bYou're absolutely right to pause and cross-check\b.*",
    r"\bLet me give you a clear, calm, one-screen confirmation\b.*",
    r"\bSO, TO YOUR QUESTION\b.*",
    r"\bANSWER: YES - PLEASE SEND IT\b.*",
    r"\bJust list what each tab roughly contains\b.*",
    r"\bOnce you send that\b.*",
    r"\bWhenever you're ready- Send the tab list\b.*",
    r"\bI'm aligned with you\b.*",
    r"\bChalo gpt\b.*",
    r"\bOkay i understand it now\b.*",
    r"\bExactly - you've understood it 100% correctly\b.*",
    r"\bYou don't need to remember\b.*",
    r"\bI'll mentally index everything\b.*",
    r"\bFuture content will auto-align\b.*",
    r"\bCompilation becomes clean Word file generation becomes\b.*",
    r"\bDisorder\s+\d+\s+COMPLETE\b.*",
    r"\bDISORDER\s+\d+\s+COMPLETE\b.*",
    r"^NEXT$",
    r"\bNEXT\b.*",
]

DROP_EXACT = {
    "page?",
    "3.",
    "next",
}

INLINE_ARTIFACT_REGEXES = [re.compile(pattern, re.IGNORECASE) for pattern in INLINE_ARTIFACT_PATTERNS]

FRAGMENT_SPLIT_RE = re.compile(
    r"\n+"
    r"|(?<=[.!?])\s+"
    r"|(?=\bSECTION\s+\d+)"
    r"|(?=\bDISORDER\s+\d+)"
    r"|(?=\bMODULE\s+\d+)"
    r"|(?=\bNEXT\b)"
    r"|(?=\bProceed to Disorder\s+\d+)"
    r"|(?=\bSay\s+[\"']?Proceed[\"']?)"
    r"|(?=\bJust say\s+[\"']?Proceed[\"']?)"
    r"|(?=\b(?:Preamble|Overview|Purpose|Theme|Sample Menu|Case Study|Clinical Insight|Counseling|Dietary Guidelines|Nutritional Goals|Memory Code|Practical Revision Notes|Author's Note|From the Desk|Early Morning|Breakfast|Mid-Morning|Lunch|Snack|Dinner|Bedtime|INDEX|COVER PAGE|Title|Final Design|FOLLOW-UP|INTRODUCTION)\b)"
)


def iter_blocks(doc: DocxDocumentType):
    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, doc)
        elif isinstance(child, CT_Tbl):
            yield Table(child, doc)


def normalize_fragment(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def is_artifact_fragment(text: str) -> bool:
    candidate = normalize_fragment(text)
    if not candidate:
        return False
    if candidate.lower() in DROP_EXACT:
        return True

    for regex in INLINE_ARTIFACT_REGEXES:
        if regex.search(candidate):
            return True
    return False


def should_drop_part01_sentence(text: str) -> bool:
    candidate = normalize_fragment(text)
    if not candidate:
        return False
    for pattern in PART01_SENTENCE_DROP_PATTERNS:
        if pattern.search(candidate):
            return True
    return False


def clean_text_block(text: str, is_part01: bool = False) -> str:
    raw_fragments = [frag for frag in FRAGMENT_SPLIT_RE.split(text) if frag and frag.strip()]
    kept_fragments = []

    for fragment in raw_fragments:
        cleaned = normalize_fragment(fragment)
        if not cleaned or is_artifact_fragment(cleaned):
            continue
        if is_part01:
            sentence_bits = [bit for bit in re.split(r"(?<=[.!?])\s+", cleaned) if bit.strip()]
            sentence_bits = [bit for bit in sentence_bits if not should_drop_part01_sentence(bit)]
            cleaned = " ".join(sentence_bits).strip()
            if not cleaned:
                continue
        kept_fragments.append(cleaned)

    return "\n".join(kept_fragments)


def add_clean_paragraph(dst: DocxDocumentType, text: str, is_part01: bool = False) -> None:
    cleaned = clean_text_block(text, is_part01=is_part01)
    if cleaned:
        dst.add_paragraph(cleaned)


def add_clean_table(dst: DocxDocumentType, table: Table, is_part01: bool = False) -> None:
    cleaned_rows = []
    for row in table.rows:
        cleaned_cells = [clean_text_block(cell.text, is_part01=is_part01) for cell in row.cells]
        if any(cell.strip() for cell in cleaned_cells):
            cleaned_rows.append(cleaned_cells)

    if not cleaned_rows:
        return

    new_table = dst.add_table(rows=0, cols=len(cleaned_rows[0]))
    for row_values in cleaned_rows:
        row = new_table.add_row().cells
        for idx, value in enumerate(row_values):
            row[idx].text = value


def clean_file(input_path: Path, output_path: Path) -> None:
    src = Document(str(input_path))
    dst = Document()
    is_part01 = input_path.name == "textbook_part_01.docx"

    for block in iter_blocks(src):
        if isinstance(block, Paragraph):
            add_clean_paragraph(dst, block.text, is_part01=is_part01)
        elif isinstance(block, Table):
            add_clean_table(dst, block, is_part01=is_part01)

    dst.save(str(output_path))


def main() -> None:
    for file_name in TARGET_FILES:
        clean_file(INPUT_FOLDER / file_name, OUTPUT_FOLDER / file_name)

    print("Surgical v3 cleaning complete.")


if __name__ == "__main__":
    main()
