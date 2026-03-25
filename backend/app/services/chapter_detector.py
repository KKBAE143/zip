import re
from dataclasses import dataclass
from typing import List, Tuple

import fitz

CHAPTER_PATTERNS = [
    re.compile(r"^\s*CHAPTER\s+\d+", re.I),
    re.compile(r"^\s*SECTION\s+\d+", re.I),
    re.compile(r"^\s*MODULE\s+\d+", re.I),
    re.compile(r"^\s*UNIT\s+\d+", re.I),
    re.compile(r"^\s*PART\s+(?:[IVXLCDM]+|\d+)\b", re.I),
]


@dataclass
class ChapterBoundary:
    page: int
    title: str
    confidence: float


def _get_median_body_size(page) -> float:
    sizes = []
    try:
        blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
        for block in blocks:
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    size = span.get("size", 0)
                    text = span.get("text", "").strip()
                    if size > 0 and len(text) > 3:
                        sizes.append(size)
    except Exception:
        pass
    if not sizes:
        return 12.0
    sizes.sort()
    return sizes[len(sizes) // 2]


def _is_heading_span(text: str, size: float, body_size: float, y_rel: float):
    if not text.strip():
        return False, 0.0

    size_ratio = size / body_size if body_size > 0 else 1.0
    pattern_match = any(p.match(text.strip()) for p in CHAPTER_PATTERNS)
    if pattern_match:
        return True, 0.95
    if y_rel < 0.4 and size_ratio >= 1.3:
        return True, 0.7
    if y_rel < 0.2 and size_ratio >= 1.5:
        return True, 0.65
    return False, 0.0


def detect_chapter_boundaries(pdf, start_page: int, end_page: int, max_pages: int = None) -> List[ChapterBoundary]:
    total_to_scan = end_page - start_page + 1
    step = 1
    if max_pages and total_to_scan > max_pages:
        step = max(1, total_to_scan // max_pages)

    pages_to_scan = list(range(start_page, end_page + 1, step))

    sample_pages = pages_to_scan[:: max(1, len(pages_to_scan) // 20)][:20]
    body_sizes = []
    for pg_num in sample_pages:
        if 1 <= pg_num <= len(pdf):
            s = _get_median_body_size(pdf[pg_num - 1])
            if s > 0:
                body_sizes.append(s)
    body_size = sorted(body_sizes)[len(body_sizes) // 2] if body_sizes else 12.0

    boundaries: List[ChapterBoundary] = []

    for pg_num in pages_to_scan:
        if not (1 <= pg_num <= len(pdf)):
            continue
        page = pdf[pg_num - 1]
        page_height = page.rect.height or 1.0

        try:
            blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
        except Exception:
            continue

        best_title = None
        best_conf = 0.0

        for block in blocks:
            block_y = block.get("bbox", [0, 0, 0, 0])[1]
            y_rel = block_y / page_height

            for line in block.get("lines", []):
                line_text = " ".join(span.get("text", "") for span in line.get("spans", [])).strip()
                if not line_text:
                    continue
                for span in line.get("spans", []):
                    size = span.get("size", body_size)
                    is_h, conf = _is_heading_span(line_text, size, body_size, y_rel)
                    if is_h and conf > best_conf:
                        best_conf = conf
                        best_title = line_text[:120]

        if best_title and best_conf >= 0.6:
            if not boundaries or boundaries[-1].page != pg_num:
                boundaries.append(ChapterBoundary(page=pg_num, title=best_title, confidence=best_conf))

    return sorted(boundaries, key=lambda b: b.page)


def group_chapters_into_chunks(
    boundaries: List[ChapterBoundary],
    start_page: int,
    end_page: int,
    max_pages: int,
) -> List[Tuple[int, int, str]]:
    if not boundaries:
        ranges = []
        cursor = start_page
        while cursor <= end_page:
            chunk_end = min(end_page, cursor + max_pages - 1)
            ranges.append((cursor, chunk_end, ""))
            cursor = chunk_end + 1
        return ranges

    chapters = []
    for i, b in enumerate(boundaries):
        ch_start = max(b.page, start_page)
        ch_end = min(boundaries[i + 1].page - 1 if i + 1 < len(boundaries) else end_page, end_page)
        if ch_start <= ch_end:
            chapters.append((ch_start, ch_end, b.title))

    if chapters and chapters[0][0] > start_page:
        chapters.insert(0, (start_page, chapters[0][0] - 1, "Preamble"))
    elif not chapters:
        chapters = [(start_page, end_page, "")]

    result = []
    cur_start = None
    cur_end = None
    cur_first_title = None
    cur_last_title = None
    cur_size = 0

    for ch_start, ch_end, title in chapters:
        ch_size = ch_end - ch_start + 1
        if cur_start is None:
            cur_start, cur_end = ch_start, ch_end
            cur_first_title, cur_last_title = title, title
            cur_size = ch_size
        elif cur_size + ch_size <= max_pages:
            cur_end = ch_end
            cur_last_title = title
            cur_size += ch_size
        else:
            first = cur_first_title or ""
            last = cur_last_title or ""
            label = f"{first} \u2013 {last}" if first != last and first and last else (first or last)
            result.append((cur_start, cur_end, label))
            cur_start, cur_end = ch_start, ch_end
            cur_first_title, cur_last_title = title, title
            cur_size = ch_size

    if cur_start is not None:
        first = cur_first_title or ""
        last = cur_last_title or ""
        label = f"{first} \u2013 {last}" if first != last and first and last else (first or last)
        result.append((cur_start, cur_end, label))

    final = []
    for s, e, t in result:
        size = e - s + 1
        if size <= max_pages:
            final.append((s, e, t))
        else:
            cursor = s
            first_chunk = True
            while cursor <= e:
                chunk_end = min(e, cursor + max_pages - 1)
                final.append((cursor, chunk_end, t if first_chunk else f"{t} (continued)"))
                cursor = chunk_end + 1
                first_chunk = False

    return final


def _page_starts_with_table_continuation(pdf, page_num: int) -> bool:
    """Return True if page_num (1-based) starts with a table that appears to
    continue from the previous page (table top is within the top 10% of the
    page AND the previous page also ends with a table)."""
    if page_num < 2 or page_num > len(pdf):
        return False
    try:
        prev_page = pdf[page_num - 2]
        curr_page = pdf[page_num - 1]
        tables_curr = curr_page.find_tables()
        if not tables_curr:
            return False
        tables_prev = prev_page.find_tables()
        if not tables_prev:
            return False
        first_table = tables_curr[0]
        if hasattr(first_table, "bbox"):
            table_top = first_table.bbox[1] / (curr_page.rect.height or 1.0)
        else:
            table_top = first_table.rect.y0 / (curr_page.rect.height or 1.0)
        return table_top < 0.1
    except Exception:
        return False


def check_table_safety(
    pdf,
    split_pages: List[int],
    chapter_boundary_pages: set = None,
) -> List[int]:
    """Advance each split boundary past any table-continuation pages.

    Nudging stops at a chapter boundary page so we never cross into the
    next chapter during the adjustment loop.  The chapter boundary itself
    is still checked for table continuations; if it is one we leave the
    split at the boundary rather than crossing it (the alternative of
    merging chunks is handled at a higher level).
    """
    if chapter_boundary_pages is None:
        chapter_boundary_pages = set()
    adjusted = []
    for sp in split_pages:
        safe_page = sp
        candidate = sp
        while _page_starts_with_table_continuation(pdf, candidate):
            next_candidate = min(candidate + 1, len(pdf))
            if next_candidate == candidate:
                break
            if next_candidate in chapter_boundary_pages:
                break
            candidate = next_candidate
        safe_page = candidate
        adjusted.append(safe_page)
    return adjusted
