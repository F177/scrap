"""
Validates regex and AI extraction against known sample texts.
Run:  python tests/test_extraction.py
      python tests/test_extraction.py --ai      # also tests Ollama
"""
import os, sys, json, argparse
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ.setdefault('DATABASE_URL', 'sqlite:///./data/companies_local.db')

from src.extractors.pdf_extractor import extract_from_text
from src.enricher import OllamaClient

# ─── Test cases ───────────────────────────────────────────────────────────────
# Each case: (label, raw_text, expected_values)
# expected_values keys must match FinancialReport columns exactly.
# Use None for fields not present in the sample.

FINANCIALS_CASES = [
    (
        "Standard GmbH report (EUR, German labels)",
        """
        Jahresabschluss 2023 – Mustermann GmbH
        Gewinn- und Verlustrechnung
        Umsatzerlöse                  5.234.567,00 EUR
        Betriebsausgaben              3.890.123,00 EUR
        Jahresüberschuss                450.000,00 EUR
        Bilanzsumme                  12.500.000,00 EUR
        Eigenkapital                  4.200.000,00 EUR
        Mitarbeiter: 87
        """,
        {
            'revenue':            5_234_567,
            'operating_expenses': 3_890_123,
            'net_income':           450_000,
            'total_assets':      12_500_000,
            'equity':             4_200_000,
            'employees':                 87,
        },
    ),
    (
        "TEUR report (values in thousands)",
        """
        Konzernabschluss 2022 – Tech Solutions AG
        Angaben in TEUR
        Umsatz                          12.450
        Gesamtkosten                     8.200
        Jahresüberschuss                 1.100
        Bilanzsumme                     45.000
        Eigenkapital                    18.500
        Anzahl Mitarbeiter: 312
        """,
        {
            'revenue':           12_450_000,
            'operating_expenses': 8_200_000,
            'net_income':         1_100_000,
            'total_assets':      45_000_000,
            'equity':            18_500_000,
            'employees':                312,
        },
    ),
    (
        "Mio. EUR report (values in millions)",
        """
        Geschäftsbericht 2023 – Industrie AG
        in Mio. EUR
        Umsatzerlöse       3.450
        Aufwendungen       2.900
        Jahresüberschuss     210
        Bilanzsumme        9.800
        Eigenkapital       2.100
        Mitarbeiter: 14.200
        """,
        {
            'revenue':          3_450_000_000,
            'operating_expenses': 2_900_000_000,
            'net_income':           210_000_000,
            'total_assets':       9_800_000_000,
            'equity':             2_100_000_000,
            'employees':                 14_200,
        },
    ),
    (
        "Net loss (Jahresfehlbetrag)",
        """
        Jahresabschluss 2023 – Startup GmbH
        Umsatzerlöse             890.000,00 EUR
        Betriebsausgaben       1.200.000,00 EUR
        Jahresfehlbetrag         310.000,00 EUR
        Bilanzsumme            2.100.000,00 EUR
        """,
        {
            'revenue':        890_000,
            'operating_expenses': 1_200_000,
            'total_assets':   2_100_000,
        },
    ),
    (
        "English-language report",
        """
        Annual Report 2023 – GlobalCorp GmbH
        Revenue                 EUR 7,890,000
        Operating expenses      EUR 5,200,000
        Net income              EUR   980,000
        Total assets           EUR 22,000,000
        Equity                  EUR 8,500,000
        Employees: 145
        """,
        {
            'revenue':          7_890_000,
            'operating_expenses': 5_200_000,
            'net_income':           980_000,
            'total_assets':      22_000_000,
            'equity':             8_500_000,
            'employees':                145,
        },
    ),
]

INDUSTRY_CASES = [
    ('SAP SE',            'Enterprise software, ERP, cloud platform',
     {'industry': 'Software',      'sector': 'Technology'}),
    ('BMW AG',            'Automobiles, motorcycles, financial services',
     {'industry': 'Automotive',    'sector': 'Industrials'}),
    ('Deutsche Bank AG',  'Retail and investment banking, asset management',
     {'industry': 'Banking',       'sector': 'Financials'}),
    ('Bayer AG',          'Pharmaceuticals, life sciences, crop science',
     {'industry': 'Pharmaceuticals', 'sector': 'Healthcare'}),
    ('Deutsche Telekom',  'Telecommunications, mobile, broadband',
     {'industry': 'Telecom',       'sector': 'Communication'}),
]


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _pct_error(got, expected):
    if expected == 0:
        return 0.0
    return abs(got - expected) / abs(expected) * 100


def _field_ok(got, expected, tolerance_pct=1.0):
    """Numeric fields: within tolerance. String fields: case-insensitive equal."""
    if expected is None:
        return True
    if isinstance(expected, str):
        return (got or '').lower() == expected.lower()
    if isinstance(expected, int) and abs(expected) < 10_000:
        return got == expected          # employees — exact
    return got is not None and _pct_error(got, expected) <= tolerance_pct


PASS = '\033[92mPASS\033[0m'
FAIL = '\033[91mFAIL\033[0m'
WARN = '\033[93mWARN\033[0m'


def _fmt(v):
    if isinstance(v, float) and v > 1000:
        return f'{v:>15,.0f}'
    if isinstance(v, float):
        return f'{v:>15.2f}'
    return f'{str(v):>15}'


# ─── Financial extraction test ────────────────────────────────────────────────

def run_financial_tests(run_ai: bool):
    print('\n\033[1m=== Financial Extraction ===\033[0m')
    ai = OllamaClient() if run_ai else None
    ai_available = run_ai and ai.is_available()
    if run_ai and not ai_available:
        print('  [AI] Ollama not running — skipping AI column\n')

    total_fields = total_pass_regex = total_pass_ai = 0

    for label, text, expected in FINANCIALS_CASES:
        print(f'\n  Case: {label}')
        regex_result = extract_from_text(text)
        ai_result = ai.extract_financials(text) if ai_available else {}

        print(f"  {'Field':<22} {'Expected':>15} {'Regex':>15} {'AI':>15}  Status")
        print(f"  {'-'*22} {'-'*15} {'-'*15} {'-'*15}  ------")

        for field, exp_val in expected.items():
            regex_val = regex_result.get(field)
            ai_val = ai_result.get(field)

            r_ok = _field_ok(regex_val, exp_val)
            a_ok = _field_ok(ai_val, exp_val) if ai_available else None

            status = PASS if r_ok else FAIL
            total_fields += 1
            if r_ok:
                total_pass_regex += 1
            if ai_available and a_ok:
                total_pass_ai += 1

            ai_col = _fmt(ai_val) if ai_available else f"{'skipped':>15}"
            print(f"  {field:<22} {_fmt(exp_val)} {_fmt(regex_val)} {ai_col}  {status}")

        print(f"  confidence(regex)={regex_result.get('extraction_confidence', 0):.0%}", end='')
        if ai_available and 'confidence' in ai_result:
            print(f"  confidence(ai)={float(ai_result['confidence']):.0%}", end='')
        print()

    print(f'\n  Regex:  {total_pass_regex}/{total_fields} fields correct')
    if ai_available:
        print(f'  AI:     {total_pass_ai}/{total_fields} fields correct')
    return total_pass_regex, total_fields


# ─── Industry classification test ─────────────────────────────────────────────

def run_industry_tests(run_ai: bool):
    print('\n\033[1m=== Industry Classification (AI only) ===\033[0m')
    ai = OllamaClient() if run_ai else None
    ai_available = run_ai and ai.is_available()

    if not ai_available:
        print('  Skipped — Ollama not running (pass --ai flag and start Ollama)\n')
        return

    ai.warmup()
    passed = 0
    for name, hint, expected in INDUSTRY_CASES:
        result = ai.classify_industry(name, hint)
        ind_ok = _field_ok(result.get('industry'), expected['industry'])
        sec_ok = _field_ok(result.get('sector'), expected['sector'])
        ok = ind_ok and sec_ok
        status = PASS if ok else (WARN if ind_ok or sec_ok else FAIL)
        if ok:
            passed += 1
        print(f"  {name:<25} industry={result.get('industry','?'):<18} sector={result.get('sector','?'):<16} {status}")

    print(f'\n  AI: {passed}/{len(INDUSTRY_CASES)} correct')


# ─── Main ──────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--ai', action='store_true', help='Also test Ollama AI extraction')
    args = parser.parse_args()

    regex_pass, total = run_financial_tests(args.ai)
    run_industry_tests(args.ai)

    print()
    regex_pct = regex_pass / total * 100 if total else 0
    print(f'\033[1mRegex accuracy: {regex_pass}/{total} ({regex_pct:.0f}%)\033[0m')
    if regex_pct < 80:
        print('  -> Consider adding new patterns to src/extractors/pdf_extractor.py')
    sys.exit(0 if regex_pct == 100 else 1)
