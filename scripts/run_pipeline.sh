#!/bin/bash
# Run the full pipeline locally (without Docker)
# Usage: ./scripts/run_pipeline.sh [scrape|enrich|all]

set -e
ACTION=${1:-all}

echo "=== Datamaster Pipeline ==="

if [[ "$ACTION" == "scrape" || "$ACTION" == "all" ]]; then
    echo "[1/3] Scraping Handelsregister..."
    python3 -c "
from src.scrapers.handelsregister import HandelsregisterScraper
from src.database import DatabaseManager
from src import config
db = DatabaseManager(config.DB_URL)
with HandelsregisterScraper() as s:
    companies = s.bulk_scrape_by_court('München', ['GmbH', 'AG'], max_per_form=100)
saved = db.save_companies(companies)
print(f'Saved {saved} companies')
"
fi

if [[ "$ACTION" == "enrich" || "$ACTION" == "all" ]]; then
    echo "[2/3] Enriching pending companies..."
    python3 -c "
from src.database import DatabaseManager
from src.enricher import DataEnricher
from src import config
db = DatabaseManager(config.DB_URL)
enricher = DataEnricher()
pending = db.get_companies_pending_enrichment(limit=20)
print(f'Enriching {len(pending)} companies...')
enriched = enricher.enrich_batch(pending, db)
print(f'Done: {len(enriched)} enriched')
"
fi

echo "[3/3] Stats:"
python3 -c "
from src.database import DatabaseManager
from src import config
db = DatabaseManager(config.DB_URL)
import json; print(json.dumps(db.get_stats(), indent=2))
"

echo "=== Pipeline complete ==="
