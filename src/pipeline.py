"""
Celery pipeline — orchestrates scraping, enrichment, and database persistence.
Workers run 24/7 on Hetzner; Redis is the message broker.

Start worker:   celery -A src.pipeline worker --loglevel=info --concurrency=4
Start beat:     celery -A src.pipeline beat --loglevel=info
"""
import logging
from celery import Celery
from celery.schedules import crontab

from src import config
from src.database import DatabaseManager
from src.scrapers.handelsregister import HandelsregisterScraper
from src.scrapers.bundesanzeiger import BundesanzeigerScraper
from src.scrapers.unternehmensregister import UnternehmensregisterScraper
from src.enricher import DataEnricher
from src.extractors.pdf_extractor import extract_from_pdf_url

logger = logging.getLogger(__name__)

app = Celery('datamaster', broker=config.REDIS_URL, backend=config.REDIS_URL)

app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_expires=3600,
    timezone='Europe/Berlin',
    worker_prefetch_multiplier=1,   # fair dispatch for long tasks
    task_acks_late=True,            # re-queue on worker crash
)

# Scheduled tasks
app.conf.beat_schedule = {
    'scrape-handelsregister-daily': {
        'task': 'src.pipeline.scrape_handelsregister',
        'schedule': crontab(hour=2, minute=0),  # 2 AM daily
        'args': (['GmbH', 'AG'], 500),
    },
    'enrich-pending-companies-hourly': {
        'task': 'src.pipeline.enrich_pending_batch',
        'schedule': crontab(minute=0),          # every hour
        'args': (50,),
    },
    'scrape-bundesanzeiger-daily': {
        'task': 'src.pipeline.scrape_bundesanzeiger',
        'schedule': crontab(hour=3, minute=0),
        'args': (20,),
    },
}


def _get_db() -> DatabaseManager:
    return DatabaseManager(config.DB_URL)


# ─── Scraping tasks ────────────────────────────────────────────────────────────

@app.task(bind=True, max_retries=3, default_retry_delay=300)
def scrape_handelsregister(self, legal_forms=None, max_per_court=500):
    """Bulk-scrape Handelsregister across all major German courts."""
    if legal_forms is None:
        legal_forms = ['GmbH', 'AG']
    try:
        db = _get_db()
        with HandelsregisterScraper() as scraper:
            companies = scraper.bulk_scrape_all_courts(legal_forms, max_per_court)
        saved = db.save_companies(companies)
        logger.info(f"Handelsregister: {len(companies)} found, {saved} saved")
        # Queue enrichment for newly saved companies
        enrich_pending_batch.delay(100)
        return {'companies_found': len(companies), 'saved': saved}
    except Exception as exc:
        raise self.retry(exc=exc)


@app.task(bind=True, max_retries=3, default_retry_delay=300)
def scrape_bundesanzeiger(self, max_pages=20):
    """Scrape recent Bundesanzeiger publications and queue PDF extraction."""
    try:
        with BundesanzeigerScraper() as scraper:
            publications = scraper.get_recent_publications(max_pages=max_pages)
        db = _get_db()
        queued = 0
        for pub in publications:
            company_name = pub.get('company_name', '')
            if not company_name:
                continue
            # Save company stub
            company_id = db.upsert_company({
                'name': company_name,
                'country': 'DE',
                'source': 'bundesanzeiger',
                'bundesanzeiger_id': pub.get('detail_url', ''),
            })
            # Queue PDF extraction if available
            if pub.get('report_pdf_url') and pub.get('report_year'):
                extract_financial_report.delay(
                    company_id,
                    pub['report_pdf_url'],
                    pub['report_year']
                )
                queued += 1
        logger.info(f"Bundesanzeiger: {len(publications)} pubs, {queued} PDFs queued")
        return {'publications': len(publications), 'pdfs_queued': queued}
    except Exception as exc:
        raise self.retry(exc=exc)


@app.task(bind=True, max_retries=2, default_retry_delay=60)
def scrape_company_documents(self, company_id: int, company_name: str):
    """Find and queue annual report PDFs for a specific company."""
    try:
        with UnternehmensregisterScraper() as scraper:
            docs = scraper.search_and_get_documents(company_name)
        for doc in docs:
            if doc.get('doc_url') and doc.get('year'):
                extract_financial_report.delay(company_id, doc['doc_url'], doc['year'])
        return {'documents_found': len(docs)}
    except Exception as exc:
        raise self.retry(exc=exc)


# ─── Enrichment tasks ──────────────────────────────────────────────────────────

@app.task(bind=True, max_retries=2, default_retry_delay=120)
def enrich_company(self, company_id: int):
    """Enrich a single company: find website, description, industry."""
    try:
        db = _get_db()
        db.mark_enrichment_status(company_id, 'in_progress')
        company = db.get_company(company_id)
        if not company:
            return {'error': 'company not found'}
        enricher = DataEnricher()
        enriched = enricher.enrich_company(company)
        db.upsert_company(enriched)
        db.mark_enrichment_status(company_id, 'done')
        # After enrichment, try to find annual reports
        scrape_company_documents.delay(company_id, company['name'])
        return {'company_id': company_id, 'status': 'done'}
    except Exception as exc:
        db = _get_db()
        db.mark_enrichment_status(company_id, 'failed')
        raise self.retry(exc=exc)


@app.task
def enrich_pending_batch(batch_size: int = 50):
    """Pick up pending companies and dispatch enrichment tasks."""
    db = _get_db()
    pending = db.get_companies_pending_enrichment(limit=batch_size)
    for company in pending:
        enrich_company.delay(company['id'])
    return {'dispatched': len(pending)}


@app.task(bind=True, max_retries=2, default_retry_delay=60)
def extract_financial_report(self, company_id: int, pdf_url: str, year: int):
    """Download and extract financials from a PDF annual report."""
    try:
        enricher = DataEnricher()
        result = enricher.enrich_financial_report(
            pdf_url, company_id=company_id, fiscal_year=year
        )
        if result:
            db = _get_db()
            db.upsert_financials(company_id, year, result)
        return {'company_id': company_id, 'year': year, 'success': bool(result)}
    except Exception as exc:
        raise self.retry(exc=exc)
