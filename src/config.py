import os
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent

def _load_config() -> dict:
    cfg_path = ROOT / 'config' / 'config.json'
    if cfg_path.exists():
        with open(cfg_path) as f:
            return json.load(f)
    return {}

_cfg = _load_config()


def get(key: str, default=None):
    """Dot-notation key lookup: get('database.url')"""
    parts = key.split('.')
    node = _cfg
    for p in parts:
        if not isinstance(node, dict):
            return default
        node = node.get(p, default)
    return node if node is not None else default


DB_URL = (
    os.getenv('DATABASE_URL')
    or get('database.url')
    or 'postgresql://datamaster:password@localhost/companydb'
)

REDIS_URL = (
    os.getenv('REDIS_URL')
    or get('redis.url')
    or 'redis://localhost:6379/0'
)

OLLAMA_HOST = (
    os.getenv('OLLAMA_HOST')
    or get('ai.host')
    or 'http://localhost:11434'
)

OLLAMA_MODEL = (
    os.getenv('OLLAMA_MODEL')
    or get('ai.model')
    or 'llama3'
)

SCRAPER_DELAY = float(
    os.getenv('SCRAPER_DELAY')
    or get('scraper.delay', 1.5)
)

SCRAPER_MAX_PAGES = int(
    os.getenv('SCRAPER_MAX_PAGES')
    or get('scraper.max_pages', 1000)
)

USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/120.0.0.0 Safari/537.36'
)
