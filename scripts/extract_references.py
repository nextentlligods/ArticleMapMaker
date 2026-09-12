import re
import os
import json
from typing import List, Dict, Any, Optional
import pdfplumber

def parse_reference_entry(entry_text: str) -> Optional[Dict[str, Any]]:
    entry_text = entry_text.strip()
    match = re.match(r"^\[(\d+)\]\s*(.*)$", entry_text, re.DOTALL)
    if not match:
        return None
    ref_id = int(match.group(1))
    body = match.group(2).strip()
    # Normalize broken hyphenated words and whitespace
    body = re.sub(r"(\w+)-\s+(\w+)", r"\1\2", body)
    body = re.sub(r"\s+", " ", body)

    # Standard pattern: Authors. Title. Venue. Year;Vol(Issue):Pages.
    parts = body.split(". ")
    authors = parts[0].strip() if len(parts) > 0 else ""
    title = parts[1].strip() if len(parts) > 1 else ""
    venue = parts[2].strip() if len(parts) > 2 else ""

    year = None
    year_match = re.search(r"\b(19\d{2}|20\d{2})\b", body)
    if year_match:
        year = int(year_match.group(1))

    vol_issue = re.search(r"(\d+)(?:\(([^)]+)\))?:(\d+(?:-\d+)?)", body)
    volume = vol_issue.group(1) if vol_issue else None
    issue = vol_issue.group(2) if vol_issue else None
    pages = vol_issue.group(3) if vol_issue else None

    # DOI extraction if present
    doi_match = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", body)
    doi = doi_match.group(1) if doi_match else None

    return {
        "ref_id": ref_id,
        "raw_text": body,
        "authors": authors,
        "title": title,
        "venue": venue,
        "year": year,
        "volume": volume,
        "issue": issue,
        "pages": pages,
        "doi": doi
    }

def extract_references_from_pdf(pdf_path: str) -> List[Dict[str, Any]]:
    full_text = ""
    with pdfplumber.open(pdf_path) as pdf:
        # References section is located between page 38 and 43 (0-indexed: 37 to 43)
        for page_idx in range(37, min(44, len(pdf.pages))):
            page_text = pdf.pages[page_idx].extract_text() or ""
            full_text += "\n" + page_text

    # Locate 'References' start
    ref_start = re.search(r"\bReferences\b", full_text, re.IGNORECASE)
    if ref_start:
        full_text = full_text[ref_start.start():]

    # Split by reference marker `[N]`
    raw_entries = re.split(r"\n(?=\[\d+\])", full_text)
    references = []
    for raw in raw_entries:
        parsed = parse_reference_entry(raw)
        if parsed and 1 <= parsed["ref_id"] <= 79:
            references.append(parsed)

    # Sort and deduplicate by ref_id
    dedup = {r["ref_id"]: r for r in references}
    result = [dedup[k] for k in sorted(dedup.keys())]
    return result

def main(pdf_path: Optional[str] = None):
    if not pdf_path:
        default_name = "A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals.pdf"
        if os.path.exists(default_name):
            pdf_path = default_name
        elif os.path.exists(os.path.join("..", "任务", "A - Strongly Relative", default_name)):
            pdf_path = os.path.join("..", "任务", "A - Strongly Relative", default_name)
        else:
            pdf_path = default_name

    os.makedirs("data", exist_ok=True)
    out_file = "data/references.json"
    refs = extract_references_from_pdf(pdf_path)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(refs, f, indent=2, ensure_ascii=False)
    print(f"Successfully extracted {len(refs)} references to {out_file}")

if __name__ == "__main__":
    main()
