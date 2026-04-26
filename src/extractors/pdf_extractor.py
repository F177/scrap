"""
PDF financial extractor.
Downloads annual report PDFs and extracts key financial metrics
using pdfplumber (text layer) with regex patterns and Ollama AI fallback.
"""
import io
import re
import logging
from typing import Dict, List, Optional, Tuple
from pathlib import Path

import pdfplumber
import requests

logger = logging.getLogger(__name__)

# Each pattern group lists alternatives in priority order.
# Rules:
#   - [^0-9\n]{0,60}  matches label separators (": ", " ", whitespace) but NOT newlines
#     — prevents patterns from jumping to a number on the next line.
#   - [\d.,]+ captures numbers in both German (1.234,56) and English (1,234.56) format.
#   - Employee patterns use [^\S\n]+ (space/tab but no newline) for the same reason.

_NUM     = r'([\d][\d.,]*)'            # any number (employees, year)
_NUM_BIG = r'([\d][\d.,]{2,})'        # monetary: 4+ chars total — skips footnote refs like "2"

PATTERNS = {
    'revenue': [
        r'Umsatzerlöse[^0-9\n]{0,60}'        + _NUM_BIG,
        r'(?<!\w)Umsatz[^0-9\n]{0,60}'       + _NUM_BIG,
        r'Gesamtleistung[^0-9\n]{0,60}'      + _NUM_BIG,
        r'Net sales,?[^0-9\n]{0,60}'         + _NUM_BIG,
        r'Net revenue[^0-9\n]{0,60}'         + _NUM_BIG,
        r'Total net sales[^0-9\n]{0,60}'     + _NUM_BIG,
        r'(?<!\w)Revenue[^0-9\n]{0,60}'      + _NUM_BIG,
        r'Revenues[^0-9\n]{0,60}'            + _NUM_BIG,
    ],
    'operating_expenses': [
        r'Betriebsausgaben[^0-9\n]{0,60}'    + _NUM_BIG,
        r'Gesamtkosten[^0-9\n]{0,60}'        + _NUM_BIG,
        r'Aufwendungen[^0-9\n]{0,60}'        + _NUM_BIG,
        r'Operating expenses[^0-9\n]{0,60}'  + _NUM_BIG,
        r'Total expenses[^0-9\n]{0,60}'      + _NUM_BIG,
        # "Cost of sales" only if followed immediately by a big number (skip footnote refs)
        r'Cost of sales[^0-9\n]{0,5}'        + _NUM_BIG,
    ],
    'net_income': [
        r'Jahresüberschuss[^0-9\n]{0,60}'    + _NUM_BIG,
        r'Jahresfehlbetrag[^0-9\n]{0,60}'    + _NUM_BIG,
        r'Ergebnis nach Steuern[^0-9\n]{0,60}' + _NUM_BIG,
        r'Income for the period[^0-9\n]{0,60}' + _NUM_BIG,
        r'Profit for the year[^0-9\n]{0,60}' + _NUM_BIG,
        r'Net income[^0-9\n]{0,60}'          + _NUM_BIG,
        r'Net profit[^0-9\n]{0,60}'          + _NUM_BIG,
    ],
    'total_assets': [
        r'Bilanzsumme[^0-9\n]{0,60}'         + _NUM_BIG,
        r'Gesamtvermögen[^0-9\n]{0,60}'      + _NUM_BIG,
        r'Total assets[^0-9\n]{0,60}'        + _NUM_BIG,
    ],
    'equity': [
        r'Eigenkapital[^0-9\n]{0,60}'                   + _NUM_BIG,
        r'(?:Total|Shareholders[\'\s]+)[Ee]quity[^0-9\n]{0,60}' + _NUM_BIG,
        r'Stockholders[\'\s]+equity[^0-9\n]{0,60}'      + _NUM_BIG,
    ],
    'employees': [
        r'(?:Anzahl\s+)?Mitarbeiter[^0-9\n]{0,10}'  + _NUM,
        r'([\d][\d.]*)[^\S\n]+Mitarbeiter\b',
        r'Arbeitnehmer[^0-9\n]{0,10}'               + _NUM,
        r'Total number of employees[^0-9\n]{0,10}'  + _NUM,
        r'(?:Number of\s+)?[Ee]mployees[^0-9\n]{0,10}' + _NUM,
        r'([\d][\d,]*)[^\S\n]+[Ee]mployees\b',
    ],
}


def _parse_number(s: str) -> Optional[float]:
    """
    Parse both German (1.234.567,89) and English (1,234,567.89) number formats.
    Also handles plain integers and decimals.
    """
    if not s:
        return None
    s = s.strip().replace(' ', '')
    # German: dots as thousands sep, optional comma decimal  →  1.234.567,89
    if re.match(r'^\d{1,3}(\.\d{3})+(,\d+)?$', s):
        return float(s.replace('.', '').replace(',', '.'))
    # English: commas as thousands sep, optional dot decimal  →  1,234,567.89
    if re.match(r'^\d{1,3}(,\d{3})+(\.\d+)?$', s):
        return float(s.replace(',', ''))
    # Plain number (may have a trailing comma/dot from sloppy OCR)
    s = s.rstrip('.,').replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return None


# Keep old name as alias so other modules don't break
_parse_german_number = _parse_number


def _detect_unit_multiplier(text: str) -> float:
    """Detect if figures are in thousands or millions."""
    if re.search(r'\bTEUR\b|\bin Tausend\b|\bthousands\b', text, re.I):
        return 1_000
    if re.search(
        r'\bMio\.?\b|\bMillionen\b|\bmillions\b'
        r'|(?:SEK|EUR|USD|GBP|CHF|DKK|NOK)\s*M\b'   # "SEK M", "EUR M", etc.
        r'|\bSEK\s*bn\b|\bin\s*(?:SEK|EUR|USD)\s*M\b',
        text, re.I
    ):
        return 1_000_000
    return 1


def extract_from_text(text: str,
                      pages: Optional[List[Tuple[int, str]]] = None) -> Dict:
    """
    Run regex patterns over extracted PDF text to find financial figures.

    pages: list of (page_num, page_text) — when provided, each match is traced
    back to the page it came from and the matched snippet is stored.

    Returns dict with keys matching Financials columns plus:
      source_pages    — {field: page_num (1-based)}
      source_snippets — {field: matched_text_around_number}
    """
    multiplier = _detect_unit_multiplier(text[:3000])
    result: Dict = {}
    source_pages: Dict[str, int] = {}
    source_snippets: Dict[str, str] = {}
    confidence_hits = 0

    for field, patterns in PATTERNS.items():
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                raw = match.group(1)
                value = _parse_number(raw)
                if value is not None:
                    if field != 'employees':
                        value *= multiplier
                    result[field] = value
                    confidence_hits += 1

                    # Record the matched snippet (up to 120 chars centred on match)
                    start = max(0, match.start() - 20)
                    snippet = text[start: match.end() + 20].replace('\n', ' ').strip()
                    source_snippets[field] = snippet[:120]

                    # Find which page this match came from
                    if pages:
                        for page_num, page_text in pages:
                            if re.search(pattern, page_text, re.IGNORECASE | re.MULTILINE):
                                source_pages[field] = page_num + 1  # 1-based
                                break
                    break

    total_fields = len(PATTERNS)
    result['extraction_confidence'] = round(confidence_hits / total_fields, 2)
    result['source_pages'] = source_pages
    result['source_snippets'] = source_snippets
    return result


_FINANCIAL_KEYWORDS = [
    'revenue', 'net sales', 'umsatz', 'operating income', 'net income',
    'income for the period', 'profit for the year', 'jahresüberschuss',
    'total assets', 'bilanzsumme', 'equity', 'eigenkapital',
    'employees', 'mitarbeiter', 'SEK M', 'EUR M', 'TEUR', 'Mio.',
    'operating expenses', 'betriebsausgaben', 'cost of sales',
]

def _score_page(text: str) -> int:
    """Count how many financial keywords appear on this page."""
    t = text.lower()
    return sum(1 for kw in _FINANCIAL_KEYWORDS if kw.lower() in t)

def _best_financial_pages(pdf, max_pages: int = 5) -> List[Tuple[int, str]]:
    """Return (page_num, text) for the pages most likely to have financial tables."""
    scored = []
    for i, page in enumerate(pdf.pages):
        text = page.extract_text() or ''
        score = _score_page(text)
        if score > 0:
            scored.append((score, i, text))
    scored.sort(reverse=True)
    top = scored[:max_pages]
    top.sort(key=lambda x: x[1])  # restore page order
    return [(page_num, text) for _, page_num, text in top]

def extract_from_pdf_bytes(pdf_bytes: bytes) -> Dict:
    """Extract financial data from raw PDF bytes."""
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            pages = _best_financial_pages(pdf)
    except Exception as e:
        logger.warning(f"pdfplumber error: {e}")
        return {}

    combined_text = '\n\n'.join(text for _, text in pages)
    if not combined_text.strip():
        logger.warning("PDF has no extractable text layer (scanned image?)")
        return {'raw_text': '', 'extraction_confidence': 0.0}

    result = extract_from_text(combined_text, pages=pages)
    result['raw_text'] = combined_text[:8000]
    return result


def download_pdf(url: str, save_path: str, timeout: int = 30) -> str:
    """
    Download a PDF from url and save it to save_path.
    Creates parent directories as needed.
    Returns the local path on success, raises on failure.
    """
    path = Path(save_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    resp = requests.get(url, timeout=timeout, headers={
        'User-Agent': 'Mozilla/5.0 (compatible; DatamasterBot/1.0)'
    })
    resp.raise_for_status()
    path.write_bytes(resp.content)
    logger.info(f"PDF saved: {path} ({len(resp.content) // 1024} KB)")
    return str(path)


def extract_from_pdf_url(url: str, save_path: Optional[str] = None,
                         timeout: int = 30) -> Dict:
    """
    Download a PDF from URL and extract financial data.
    If save_path is given, the file is also persisted locally and
    result['pdf_local_path'] is set.
    """
    try:
        resp = requests.get(url, timeout=timeout, headers={
            'User-Agent': 'Mozilla/5.0 (compatible; DatamasterBot/1.0)'
        })
        resp.raise_for_status()
        if 'pdf' not in resp.headers.get('Content-Type', '').lower() and not url.lower().endswith('.pdf'):
            logger.warning(f"URL may not be a PDF: {url}")
        if save_path:
            path = Path(save_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(resp.content)
            logger.info(f"PDF saved: {path} ({len(resp.content) // 1024} KB)")
        result = extract_from_pdf_bytes(resp.content)
        result['report_url'] = url
        if save_path:
            result['pdf_local_path'] = str(save_path)
        return result
    except requests.RequestException as e:
        logger.warning(f"Failed to download PDF {url}: {e}")
        return {}


def extract_from_pdf_file(path: str) -> Dict:
    """Extract financial data from a local PDF file."""
    data = Path(path).read_bytes()
    return extract_from_pdf_bytes(data)


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1:
        result = extract_from_pdf_file(sys.argv[1])
        import json
        print(json.dumps(result, indent=2, default=str))
