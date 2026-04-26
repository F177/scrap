"""
Local validation script — tests each component without PostgreSQL, Redis, or Ollama.
Uses SQLite. Run from project root:  python validate_local.py
"""
import os, sys, json, time, textwrap

# Point config at SQLite before any src imports
os.environ['DATABASE_URL'] = 'sqlite:///./data/companies_local.db'

# Make sure data dir exists
os.makedirs('data', exist_ok=True)

PASS = '\033[92m PASS\033[0m'
FAIL = '\033[91m FAIL\033[0m'
SKIP = '\033[93m SKIP\033[0m'
HEAD = '\033[1m'
END  = '\033[0m'

results = []
_state = {}   # shared state between related checks

def check(name, fn):
    print(f"  {name}...", end=' ', flush=True)
    try:
        detail = fn()
        print(PASS + (f' — {detail}' if detail else ''))
        results.append((name, True, ''))
    except Exception as e:
        print(FAIL + f' — {e}')
        results.append((name, False, str(e)))

# ─── 1. Database ──────────────────────────────────────────────────────────────
print(f"\n{HEAD}[1] Database (SQLite){END}")

def test_db_init():
    from src.database import DatabaseManager
    db = DatabaseManager('sqlite:///./data/companies_local.db')
    return 'tables created'

def test_db_upsert():
    from src.database import DatabaseManager
    db = DatabaseManager('sqlite:///./data/companies_local.db')
    cid = db.upsert_company({
        'name': 'Test GmbH',
        'legal_form': 'GmbH',
        'city': 'Munchen',
        'country': 'DE',
        'registration_number': 'HRB 12345',
    })
    assert isinstance(cid, int) and cid > 0
    _state['test_company_id'] = cid
    return f'company_id={cid}'

def test_db_report():
    from src.database import DatabaseManager
    db = DatabaseManager('sqlite:///./data/companies_local.db')
    cid = _state.get('test_company_id', 1)
    db.upsert_report(cid, 2023, {
        'revenue': 1_500_000,
        'operating_expenses': 900_000,
        'net_income': 120_000,
        'report_url': 'https://example.com/report.pdf',
        'extraction_confidence': 0.85,
    })
    return 'report saved'

def test_db_get():
    from src.database import DatabaseManager
    db = DatabaseManager('sqlite:///./data/companies_local.db')
    cid = _state.get('test_company_id', 1)
    company = db.get_company(cid)
    assert company['name'] == 'Test GmbH'
    assert len(company['financials']) >= 1
    return f"name={company['name']}, financials={len(company['financials'])}"

def test_db_stats():
    from src.database import DatabaseManager
    db = DatabaseManager('sqlite:///./data/companies_local.db')
    stats = db.get_stats()
    return f"companies={stats['total_companies']}, financials={stats['total_financials']}"

check('Init DB + create tables', test_db_init)
check('Upsert company', test_db_upsert)
check('Save financial report', test_db_report)
check('Get company with reports', test_db_get)
check('Stats query', test_db_stats)

# ─── 2. PDF Extractor ─────────────────────────────────────────────────────────
print(f"\n{HEAD}[2] PDF Extractor{END}")

SAMPLE_REPORT = textwrap.dedent("""
    Jahresabschluss 2023 - Mustermann GmbH

    Gewinn- und Verlustrechnung
    Umsatzerlöse                    5.234.567,00 EUR
    Gesamtkosten                    3.890.123,00 EUR
    Jahresüberschuss                  450.000,00 EUR

    Bilanz
    Bilanzsumme                    12.500.000,00 EUR
    Eigenkapital                    4.200.000,00 EUR

    Mitarbeiter: 87
""")

def test_pdf_text_extraction():
    from src.extractors.pdf_extractor import extract_from_text
    result = extract_from_text(SAMPLE_REPORT)
    assert result.get('revenue', 0) > 0, f"revenue not extracted: {result}"
    assert result.get('net_income', 0) > 0
    return (
        f"revenue={result['revenue']:,.0f} "
        f"net_income={result['net_income']:,.0f} "
        f"confidence={result['extraction_confidence']:.0%}"
    )

def test_pdf_unit_detection():
    from src.extractors.pdf_extractor import _detect_unit_multiplier
    assert _detect_unit_multiplier('Angaben in TEUR') == 1_000
    assert _detect_unit_multiplier('in Mio. EUR') == 1_000_000
    assert _detect_unit_multiplier('EUR') == 1
    return 'TEUR/Mio./EUR correctly detected'

check('Extract financials from text', test_pdf_text_extraction)
check('Detect TEUR/Mio. unit multiplier', test_pdf_unit_detection)

# ─── 3. Website Extractor ─────────────────────────────────────────────────────
print(f"\n{HEAD}[3] Website Extractor{END}")

def test_website_find():
    from src.extractors.website_extractor import find_website
    url = find_website('SAP SE', 'DE')
    if not url:
        time.sleep(2)
        url = find_website('SAP SE', 'DE')
    if not url:
        raise Exception('no URL returned after retry (DuckDuckGo blocked or network issue)')
    assert 'http' in url
    return url

def test_website_description():
    from src.extractors.website_extractor import extract_description
    # Use a static, non-JS-rendered site for reliable testing
    result = extract_description('https://example.com')
    assert result.get('website')
    # example.com has no meta description but should return without error
    return f"{len(result.get('description',''))} chars, no crash"

check('Find company website (SAP SE)', test_website_find)
check('Extract description from website', test_website_description)

# ─── 4. Handelsregister Scraper ───────────────────────────────────────────────
print(f"\n{HEAD}[4] Handelsregister Scraper{END}")

def test_handelsregister_search():
    from src.scrapers.handelsregister import HandelsregisterScraper
    # Uses offenesregister.de open API — accessible from any IP
    with HandelsregisterScraper(delay=1.0) as s:
        results = s.search(query='Software GmbH', max_results=5)
    if not isinstance(results, list):
        raise Exception('expected list response')
    return f"{len(results)} companies found via offenesregister.de"

check('Search Handelsregister (offenesregister.de API)', test_handelsregister_search)

# ─── 5. Bundesanzeiger Scraper ────────────────────────────────────────────────
print(f"\n{HEAD}[5] Bundesanzeiger Scraper{END}")

def test_bundesanzeiger_search():
    from src.scrapers.bundesanzeiger import BundesanzeigerScraper
    with BundesanzeigerScraper(delay=2.0) as s:
        results = s.search_company('BMW AG')
    return f"{len(results)} publications found (0 is ok if site structure changed)"

check('Search Bundesanzeiger', test_bundesanzeiger_search)

# ─── 6. Enricher (no Ollama needed) ──────────────────────────────────────────
print(f"\n{HEAD}[6] Enricher (regex-only, Ollama optional){END}")

def test_enricher_no_ollama():
    from src.enricher import DataEnricher
    enricher = DataEnricher()
    available = enricher._ai_ok()
    company = {
        'id': 1,
        'name': 'SAP SE',
        'country': 'DE',
        'description': '',
        'website': None,
    }
    result = enricher.enrich_company(company)
    assert 'website_found' in result
    ollama_status = 'Ollama available' if available else 'Ollama offline (regex fallback active)'
    return f"website={result.get('website')}, {ollama_status}"

check('Enrich company (website discovery)', test_enricher_no_ollama)

# ─── 7. API startup ───────────────────────────────────────────────────────────
print(f"\n{HEAD}[7] FastAPI (import + route registration){END}")

def test_api_import():
    from src.api import app
    routes = [r.path for r in app.routes]
    assert '/companies' in routes
    assert '/health' in routes
    return f"{len(routes)} routes registered"

def test_api_health():
    import threading, urllib.request
    from src.api import app
    import uvicorn
    config = uvicorn.Config(app, host='127.0.0.1', port=18765, log_level='error')
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    time.sleep(1.5)
    try:
        resp = urllib.request.urlopen('http://127.0.0.1:18765/health', timeout=5)
        data = json.loads(resp.read())
        assert data['status'] == 'ok'
        return f"status={data['status']}, companies={data.get('companies', '?')}"
    finally:
        server.should_exit = True

check('Import app + route check', test_api_import)
check('Health endpoint (live server)', test_api_health)

# ─── Summary ──────────────────────────────────────────────────────────────────
print(f"\n{HEAD}============== Results =============={END}")
passed = sum(1 for _, ok, _ in results if ok)
failed = [(n, e) for n, ok, e in results if not ok]
print(f"  {passed}/{len(results)} checks passed")
if failed:
    print(f"\n  Failed:")
    for name, err in failed:
        print(f"    x {name}: {err}")
print()
sys.exit(0 if not failed else 1)
