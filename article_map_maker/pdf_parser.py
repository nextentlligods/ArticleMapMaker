from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Tuple

import pdfplumber

from .models import ExtractedSeed, RawReference

_DOI_REGEX = re.compile(r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/[^\s\"<>]+)", re.IGNORECASE)
_ARXIV_REGEX = re.compile(
    r"(?:arxiv:\s*|arxiv\.org/(?:abs|pdf)/)(\d{4}\.\d{4,5}(?:v\d+)?|[a-z\-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)",
    re.IGNORECASE,
)
_YEAR_REGEX = re.compile(r"\b(19\d{2}|20\d{2})\b")

_REF_HEADING_REGEX = re.compile(
    r"^\s*(?:[IVXLCDM]+\.?\s+|\d+(?:\.\d+)*\.?\s+)?(?:references|bibliography|works\s+cited|literature\s+cited)\s*:?\s*$",
    re.IGNORECASE,
)
_POST_REF_HEADING_REGEX = re.compile(
    r"^\s*(?:[A-Z]\.?\s+|\d+(?:\.\d+)*\.?\s+)?"
    r"(?:appendix(?:\s+[A-Z0-9])?|supplementary(?:\s+(?:information|material|materials|data))?|"
    r"supporting\s+information|acknowledg(?:e)?ments?|author\s+contributions?|"
    r"competing\s+interests?|data\s+availability|funding)\b.*$",
    re.IGNORECASE,
)


def clean_doi(raw_doi: Optional[str]) -> Optional[str]:
    if not raw_doi:
        return None
    m = _DOI_REGEX.search(raw_doi.strip())
    if not m:
        return None
    doi = m.group(1).strip().rstrip(".,;:) ]}>")
    return doi.lower() if doi else None


def extract_doi(text: str) -> Optional[str]:
    return clean_doi(text)


def extract_arxiv_id(text: str) -> Optional[str]:
    if not text:
        return None
    m = _ARXIV_REGEX.search(text)
    if not m:
        return None
    return m.group(1).strip().rstrip(".,;:) ]}>")


def _clean_text_block(text: str) -> str:
    text = re.sub(r"(\w+)-\s*\n\s*(\w+)", r"\1\2", text)
    text = re.sub(r"(\w+)-\s+(\w+)", r"\1\2", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _strip_page_artifacts(lines: List[str]) -> List[str]:
    cleaned: List[str] = []
    for line in lines:
        s = line.strip()
        if not s:
            cleaned.append("")
            continue
        # Skip standalone page numbers (e.g., "38", "- 12 -", "Page 4 of 12")
        if re.match(r"^(?:-\s*)?\d{1,3}(?:\s*-)?$", s):
            continue
        if re.match(r"^page\s+\d+(?:\s+of\s+\d+)?$", s, re.IGNORECASE):
            continue
        cleaned.append(line)
    return cleaned


def extract_reference_section_from_pages(pages_text: List[str]) -> str:
    """Locate and extract the reference/bibliography text span from page texts.

    Scans backward from the end of the document to locate the References/Bibliography
    heading and terminates before post-reference sections (e.g., Appendix/Supplementary).
    """
    if not pages_text:
        return ""

    heading_page_idx: Optional[int] = None
    heading_line_idx: Optional[int] = None

    # Scan backward to find the final References/Bibliography heading
    for p_idx in range(len(pages_text) - 1, -1, -1):
        lines = (pages_text[p_idx] or "").splitlines()
        for l_idx in range(len(lines) - 1, -1, -1):
            if _REF_HEADING_REGEX.match(lines[l_idx]):
                heading_page_idx = p_idx
                heading_line_idx = l_idx
                break
        if heading_page_idx is not None:
            break

    # Secondary check: inline heading like "References [1] ..." on a line
    if heading_page_idx is None:
        for p_idx in range(len(pages_text) - 1, -1, -1):
            lines = (pages_text[p_idx] or "").splitlines()
            for l_idx, line in enumerate(lines):
                if re.match(r"^\s*(?:references|bibliography)\b", line, re.IGNORECASE):
                    heading_page_idx = p_idx
                    heading_line_idx = l_idx
                    break
            if heading_page_idx is not None:
                break

    collected_lines: List[str] = []
    if heading_page_idx is not None and heading_line_idx is not None:
        for p_idx in range(heading_page_idx, len(pages_text)):
            lines = (pages_text[p_idx] or "").splitlines()
            start = heading_line_idx + 1 if p_idx == heading_page_idx else 0
            # Include remainder of heading line if references start inline (e.g. "References [1] ...")
            if p_idx == heading_page_idx:
                inline_rest = re.sub(
                    r"^\s*(?:[IVXLCDM]+\.?\s+|\d+(?:\.\d+)*\.?\s+)?(?:references|bibliography|works\s+cited|literature\s+cited)\s*:?\s*",
                    "",
                    lines[heading_line_idx],
                    flags=re.IGNORECASE,
                ).strip()
                if inline_rest:
                    collected_lines.append(inline_rest)

            stop = False
            for line in lines[start:]:
                if collected_lines and _POST_REF_HEADING_REGEX.match(line):
                    stop = True
                    break
                collected_lines.append(line)
            if stop:
                break
    else:
        # Fallback: scan tail 30% of pages (minimum 2 pages)
        tail_count = max(2, int(len(pages_text) * 0.3) + 1)
        start_idx = max(0, len(pages_text) - tail_count)
        for p_idx in range(start_idx, len(pages_text)):
            collected_lines.extend((pages_text[p_idx] or "").splitlines())

    cleaned = _strip_page_artifacts(collected_lines)
    return "\n".join(cleaned).strip()


def _parse_single_reference_body(ref_id: int, raw_body: str) -> Optional[RawReference]:
    body = _clean_text_block(raw_body)
    if len(body) < 12:
        return None

    doi = extract_doi(body)
    arxiv_id = extract_arxiv_id(body)

    year: Optional[int] = None
    year_match = _YEAR_REGEX.search(body)
    if year_match:
        year = int(year_match.group(1))

    vol_issue = re.search(r"(\d+)(?:\(([^)]+)\))?:(\d+(?:[-–]\d+)?)", body)
    volume = vol_issue.group(1) if vol_issue else None
    issue = vol_issue.group(2) if vol_issue else None
    pages = vol_issue.group(3) if vol_issue else None

    authors = ""
    title = ""
    venue = ""

    # Pattern A: Author(s) (Year). Title. Venue...
    ay_match = re.match(r"^(.+?)\s*\(((?:19|20)\d{2}[a-z]?)\)\.?\s*(.+)$", body)
    if ay_match:
        authors = ay_match.group(1).strip().rstrip(".,;")
        rest = ay_match.group(3).strip()
        rest_parts = [p.strip() for p in re.split(r"\.\s+", rest) if p.strip()]
        title = rest_parts[0] if len(rest_parts) > 0 else rest
        venue = rest_parts[1] if len(rest_parts) > 1 else ""
    else:
        # Pattern B: Quoted title — Authors, "Title," Venue, Year
        quote_match = re.match(r"^(.+?)[,\.]\s*[\"\u201c]([^\"\u201d]+)[\"\u201d][,\.]?\s*(.*)$", body)
        if quote_match:
            authors = quote_match.group(1).strip().rstrip(".,;")
            title = quote_match.group(2).strip().rstrip(".,;")
            venue = quote_match.group(3).strip().split(",")[0].strip()
        else:
            # Pattern C: Standard sentence-split — Authors. Title. Venue. Year...
            parts = [p.strip() for p in re.split(r"\.\s+", body) if p.strip()]
            authors = parts[0] if len(parts) > 0 else ""
            title = parts[1] if len(parts) > 1 else ""
            venue = parts[2] if len(parts) > 2 else ""

    if not title:
        title = body[:140]

    return RawReference(
        ref_id=ref_id,
        raw_text=body,
        authors=authors,
        title=title,
        venue=venue,
        year=year,
        volume=volume,
        issue=issue,
        pages=pages,
        doi=doi,
        arxiv_id=arxiv_id,
    )


def _split_numbered_lines(lines: List[str], marker_pattern: re.Pattern[str]) -> List[Tuple[int, str]]:
    entries: List[Tuple[int, str]] = []
    current_id: Optional[int] = None
    current_chunks: List[str] = []

    for line in lines:
        s = line.strip()
        if not s:
            continue
        m = marker_pattern.match(s)
        if m:
            candidate_id = int(m.group(1))
            # Guard against standalone years like "2018. Journal..." being mistaken for entry #2018
            if 1 <= candidate_id <= 1500 and (current_id is None or candidate_id <= current_id + 25 or candidate_id < 1900):
                if current_id is not None and current_chunks:
                    entries.append((current_id, "\n".join(current_chunks)))
                current_id = candidate_id
                current_chunks = [m.group(2).strip()]
                continue
        if current_id is not None:
            current_chunks.append(s)

    if current_id is not None and current_chunks:
        entries.append((current_id, "\n".join(current_chunks)))
    return entries


def _split_author_year_entries(section_text: str) -> List[Tuple[int, str]]:
    # First try splitting by blank lines
    blocks = [b.strip() for b in re.split(r"\n\s*\n+", section_text) if b.strip()]
    if len(blocks) >= 2:
        valid_blocks = [b for b in blocks if _YEAR_REGEX.search(b) and len(b) >= 20]
        if len(valid_blocks) >= 2:
            return [(idx, blk) for idx, blk in enumerate(valid_blocks, 1)]

    # Otherwise detect line-start author-year patterns (e.g., "Smith, J. (2020)..." or "Smith, J., & Doe, A. 2020.")
    lines = [ln.strip() for ln in section_text.splitlines() if ln.strip()]
    author_start = re.compile(
        r"^[A-Z][A-Za-z'\-]+,\s+[A-Z]\.(?:.*?(?:\((?:19|20)\d{2}[a-z]?\)|\b(?:19|20)\d{2}\b))?"
    )
    entries: List[Tuple[int, str]] = []
    buf: List[str] = []
    for line in lines:
        if author_start.match(line) and buf and _YEAR_REGEX.search(" ".join(buf)):
            entries.append((len(entries) + 1, "\n".join(buf)))
            buf = [line]
        else:
            buf.append(line)
    if buf and _YEAR_REGEX.search(" ".join(buf)):
        entries.append((len(entries) + 1, "\n".join(buf)))
    return entries


def parse_reference_entries(section_text: str) -> List[RawReference]:
    """Parse multi-format reference entries from an extracted references section."""
    if not section_text or not section_text.strip():
        return []

    lines = section_text.splitlines()

    # Format 1: Bracket-numbered `[1] ...`
    bracket_pattern = re.compile(r"^\[(\d+)\]\s*(.+)$")
    bracket_count = sum(1 for ln in lines if bracket_pattern.match(ln.strip()))

    # Format 2: Dot or parenthesis numbered `1. ...` or `1) ...`
    num_pattern = re.compile(r"^(\d{1,4})[\.\)]\s+(.+)$")
    num_count = sum(
        1
        for ln in lines
        if (m := num_pattern.match(ln.strip())) is not None and 1 <= int(m.group(1)) <= 1500
    )

    raw_pairs: List[Tuple[int, str]] = []
    if bracket_count >= 2 or (bracket_count >= 1 and bracket_count >= num_count):
        raw_pairs = _split_numbered_lines(lines, bracket_pattern)
    elif num_count >= 2:
        raw_pairs = _split_numbered_lines(lines, num_pattern)
    else:
        raw_pairs = _split_author_year_entries(section_text)

    parsed_by_id: Dict[int, RawReference] = {}
    for ref_id, body in raw_pairs:
        parsed = _parse_single_reference_body(ref_id, body)
        if parsed is not None:
            parsed_by_id[ref_id] = parsed

    return [parsed_by_id[k] for k in sorted(parsed_by_id.keys())]


def _looks_like_noise_header(line: str) -> bool:
    s = line.strip()
    if len(s) < 6:
        return True
    lower = s.lower()
    noise_prefixes = (
        "arxiv:",
        "preprint",
        "published ",
        "accepted ",
        "available online",
        "journal of",
        "proceedings of",
        "doi:",
        "http://",
        "https://",
        "copyright",
        "©",
        "article",
        "research article",
        "open access",
    )
    return any(lower.startswith(p) for p in noise_prefixes)


def extract_seed_metadata_from_text(
    first_page_text: str,
    pdf_metadata: Optional[Dict[str, Any]] = None,
    fallback_name: str = "",
) -> Dict[str, Any]:
    """Extract seed paper metadata (title, authors, year, doi, arxiv_id) heuristically."""
    meta = pdf_metadata or {}
    doi = extract_doi(first_page_text) or clean_doi(str(meta.get("Subject") or ""))
    arxiv_id = extract_arxiv_id(first_page_text)

    lines = [ln.strip() for ln in (first_page_text or "").splitlines() if ln.strip()]

    # Title from PDF metadata if it looks genuinely informative
    raw_meta_title = str(meta.get("Title") or "").strip()
    title = ""
    if (
        len(raw_meta_title) >= 12
        and not raw_meta_title.lower().endswith(".pdf")
        and not raw_meta_title.lower().startswith(("microsoft word", "untitled", "latex"))
    ):
        title = re.sub(r"\s+", " ", raw_meta_title)

    title_end_idx = 0
    if not title:
        title_lines: List[str] = []
        for idx, line in enumerate(lines[:15]):
            if re.match(r"^(?:abstract|introduction|keywords?)\b", line, re.IGNORECASE):
                break
            if _looks_like_noise_header(line):
                continue
            title_lines.append(line)
            title_end_idx = idx + 1
            # Usually title spans 1-3 lines; stop if line ends with period or looks like author list
            if len(title_lines) >= 2 and ("," in line or "@" in line):
                title_lines.pop()
                title_end_idx = idx
                break
            if len(title_lines) >= 3:
                break
        title = re.sub(r"\s+", " ", " ".join(title_lines)).strip()

    if not title:
        title = os.path.splitext(os.path.basename(fallback_name))[0] if fallback_name else "Untitled Paper"

    # Authors from PDF metadata or lines following title before Abstract
    raw_meta_author = str(meta.get("Author") or "").strip()
    authors: List[str] = []
    if raw_meta_author and raw_meta_author.lower() not in {"unknown", "administrator", "user"}:
        authors = [a.strip() for a in re.split(r"[;,]|\band\b", raw_meta_author) if a.strip()]
    else:
        for line in lines[title_end_idx : title_end_idx + 6]:
            if re.match(r"^(?:abstract|introduction|keywords?|1\.?\s+introduction)\b", line, re.IGNORECASE):
                break
            if "@" in line or re.search(r"\b(?:university|institute|department|laboratory|school)\b", line, re.IGNORECASE):
                continue
            if "," in line or " and " in line.lower():
                candidates = [
                    re.sub(r"[\d\*†‡§]+$", "", c).strip()
                    for c in re.split(r",|\band\b|;", line)
                ]
                authors = [c for c in candidates if 2 <= len(c) <= 60]
                if authors:
                    break

    # Publication year heuristic
    year: Optional[int] = None
    creation_date = str(meta.get("CreationDate") or "")
    m_date = re.search(r"D:((?:19|20)\d{2})", creation_date)
    if m_date:
        year = int(m_date.group(1))
    else:
        header_sample = "\n".join(lines[:25])
        years_found = [int(y) for y in _YEAR_REGEX.findall(header_sample)]
        if years_found:
            year = max(years_found)

    return {
        "title": title,
        "authors": authors,
        "authors_text": ", ".join(authors),
        "year": year,
        "doi": doi,
        "arxiv_id": arxiv_id,
        "venue": "",
    }


def extract_seed_from_pdf(pdf_path: str) -> ExtractedSeed:
    """Extract seed paper metadata and parsed references from any academic PDF."""
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    pages_text: List[str] = []
    pdf_meta: Dict[str, Any] = {}

    with pdfplumber.open(pdf_path) as pdf:
        pdf_meta = dict(pdf.metadata or {})
        for page in pdf.pages:
            pages_text.append(page.extract_text() or "")

    first_page_text = pages_text[0] if pages_text else ""
    seed_meta = extract_seed_metadata_from_text(
        first_page_text=first_page_text,
        pdf_metadata=pdf_meta,
        fallback_name=pdf_path,
    )

    ref_section = extract_reference_section_from_pages(pages_text)
    references = parse_reference_entries(ref_section)

    return ExtractedSeed(
        source=pdf_path,
        kind="pdf",
        title=seed_meta["title"],
        authors=seed_meta["authors"],
        authors_text=seed_meta["authors_text"],
        year=seed_meta["year"],
        venue=seed_meta["venue"],
        doi=seed_meta["doi"],
        arxiv_id=seed_meta["arxiv_id"],
        references=references,
    )
