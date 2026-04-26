"""
FastAPI — REST API for querying the company dataset.
Run: uvicorn src.api:app --host 0.0.0.0 --port 8000 --reload
"""
from datetime import datetime
from typing import Optional, List
from fastapi import FastAPI, HTTPException, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src import config
from src.database import DatabaseManager

# Pipeline tasks — only available when Celery/Redis are running
try:
    from src.pipeline import (
        scrape_handelsregister,
        enrich_pending_batch,
        enrich_company as enrich_company_task,
        scrape_bundesanzeiger,
    )
    CELERY_AVAILABLE = True
except Exception:
    CELERY_AVAILABLE = False

app = FastAPI(
    title='Datamaster Company API',
    description='Company data from German public registries with AI-enriched financials.',
    version='1.0.0',
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_methods=['*'],
    allow_headers=['*'],
)


def get_db() -> DatabaseManager:
    return DatabaseManager(config.DB_URL)


# ─── Response Models ───────────────────────────────────────────────────────────

class CompanyBrief(BaseModel):
    id: int
    name: str
    legal_form: Optional[str]
    city: Optional[str]
    country: Optional[str]
    industry: Optional[str]
    website: Optional[str]
    enrichment_status: Optional[str]

    class Config:
        from_attributes = True


class CompanyDetail(CompanyBrief):
    description: Optional[str]
    sector: Optional[str]
    registration_number: Optional[str]
    registration_court: Optional[str]
    source_url: Optional[str]
    reports: List[dict] = []
    patents: List[dict] = []
    created_at: Optional[datetime]
    updated_at: Optional[datetime]


class TriggerResponse(BaseModel):
    task_id: str
    message: str


# ─── Company Endpoints ─────────────────────────────────────────────────────────

@app.get('/companies', response_model=List[CompanyBrief])
def list_companies(
    country: Optional[str] = Query(None, description='Filter by country code (e.g. DE)'),
    limit: int = Query(50, le=500),
    offset: int = Query(0, ge=0),
):
    db = get_db()
    return db.get_companies(country=country, limit=limit, offset=offset)


@app.get('/companies/{company_id}', response_model=CompanyDetail)
def get_company(company_id: int):
    db = get_db()
    company = db.get_company(company_id)
    if not company:
        raise HTTPException(status_code=404, detail='Company not found')
    return company


@app.get('/companies/search/{query}')
def search_companies(
    query: str,
    country: Optional[str] = None,
    limit: int = Query(20, le=100),
):
    """Simple name search — uses DB ILIKE. For full-text, add Elasticsearch later."""
    from src.database import Company

    db = get_db()
    with db.session_scope() as session:
        q = session.query(Company).filter(Company.name.ilike(f'%{query}%'))
        if country:
            q = q.filter(Company.country == country)
        results = q.limit(limit).all()
        return [DatabaseManager._company_to_dict(c) for c in results]


# ─── Stats Endpoint ────────────────────────────────────────────────────────────

@app.get('/stats')
def get_stats():
    db = get_db()
    return db.get_stats()


# ─── Pipeline Trigger Endpoints ────────────────────────────────────────────────

def _require_celery():
    if not CELERY_AVAILABLE:
        raise HTTPException(status_code=503, detail='Celery/Redis not available in local mode. Run with Docker for full pipeline.')


@app.post('/pipeline/scrape/handelsregister', response_model=TriggerResponse)
def trigger_handelsregister_scrape(
    legal_forms: List[str] = Query(['GmbH', 'AG']),
    max_per_court: int = Query(500, le=2000),
):
    _require_celery()
    result = scrape_handelsregister.delay(legal_forms, max_per_court)
    return TriggerResponse(task_id=result.id, message='Handelsregister scrape started')


@app.post('/pipeline/scrape/bundesanzeiger', response_model=TriggerResponse)
def trigger_bundesanzeiger_scrape(max_pages: int = Query(20, le=100)):
    _require_celery()
    result = scrape_bundesanzeiger.delay(max_pages)
    return TriggerResponse(task_id=result.id, message='Bundesanzeiger scrape started')


@app.post('/pipeline/enrich', response_model=TriggerResponse)
def trigger_enrichment(batch_size: int = Query(50, le=200)):
    _require_celery()
    result = enrich_pending_batch.delay(batch_size)
    return TriggerResponse(task_id=result.id, message=f'Enriching up to {batch_size} companies')


@app.post('/pipeline/enrich/{company_id}', response_model=TriggerResponse)
def trigger_single_enrichment(company_id: int):
    _require_celery()
    result = enrich_company_task.delay(company_id)
    return TriggerResponse(task_id=result.id, message=f'Enrichment started for company {company_id}')


@app.get('/pipeline/task/{task_id}')
def get_task_status(task_id: str):
    _require_celery()
    from celery.result import AsyncResult
    from src.pipeline import app as celery_app
    result = AsyncResult(task_id, app=celery_app)
    return {
        'task_id': task_id,
        'status': result.status,
        'result': result.result if result.ready() else None,
    }


# ─── Health ────────────────────────────────────────────────────────────────────

@app.get('/health')
def health():
    try:
        db = get_db()
        stats = db.get_stats()
        return {'status': 'ok', 'db': 'connected', 'companies': stats['total_companies']}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f'DB unavailable: {e}')


if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='0.0.0.0', port=8000)
