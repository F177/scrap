"""
AI enrichment layer using local Ollama.
Handles: financial text extraction, industry classification,
description summarization, and data validation.
Falls back to regex extraction when AI is unavailable.
"""
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional

import requests

from src import config
from src.extractors.pdf_extractor import extract_from_pdf_url, extract_from_text
from src.extractors.website_extractor import find_and_extract

logger = logging.getLogger(__name__)

# Prompts are tightly scoped per task to minimise token usage.
# Financial/industry prompts use format="json" so the model is constrained
# to valid JSON — no regex fallback needed on the output.

# Qwen3 thinking mode:
#   /no_think  →  fast, deterministic  — classification, summaries
#   /think     →  slower but reasons through the problem — financial extraction
# The tag must be the very first token in the prompt.

INDUSTRY_PROMPT = """You are a company classifier. Output JSON only.
{{"industry": "<specific>", "sector": "<broad>"}}
Industries: Automotive, Software, Pharmaceuticals, Real Estate, Banking, Retail, Manufacturing, Logistics, Energy, Telecom, Media, Construction, Food, Insurance, Consulting
Sectors: Technology, Financials, Healthcare, Consumer, Industrials, Energy, Materials, Utilities, Communication

Company: {name}
Hint: {description}"""

FINANCIALS_PROMPT = """Extract financial figures from this annual report. Output JSON only.
Keys (use null if not found):
  revenue, operating_expenses, net_income, total_assets, equity  <- raw numbers as they appear
  employees (integer), year (integer), currency (e.g. EUR, SEK, USD), unit (1, 1000, or 1000000)
  confidence (0.0-1.0)

Detect the unit from context (TEUR/Tausend=1000, Mio/M/millions=1000000, else 1).
Do NOT convert currencies. Extract as-is.

Report:
{text}"""

DESCRIPTION_PROMPT = """Summarize in 2 sentences what this company does. Be factual. No filler phrases.

Company: {name}
Source text: {text}"""


# Per-task options — Qwen3 thinking mode changes num_predict needs
_OPTS_JSON_SMALL = {           # classification — no_think, short output
    'temperature': 0.0,
    'num_predict': 60,
    'num_ctx': 512,
}
_OPTS_JSON_MEDIUM = {          # financials — no thinking, just extract numbers
    'temperature': 0.0,
    'num_predict': 300,
    'num_ctx': 6144,
}
_OPTS_TEXT = {                 # summary — no_think, plain prose
    'temperature': 0.2,
    'num_predict': 120,
    'num_ctx': 3072,
}


class OllamaClient:
    def __init__(self, host: str = None, model: str = None):
        self.host = (host or config.OLLAMA_HOST).rstrip('/')
        self.model = model or config.OLLAMA_MODEL

    def _call(self, prompt: str, options: dict,
              use_json_format: bool = False, think: bool = False) -> Optional[str]:
        payload = {
            'model': self.model,
            'prompt': prompt,
            'stream': False,
            'keep_alive': -1,
            'think': think,        # Qwen3.5 native thinking parameter
            'options': options,
        }
        if use_json_format:
            payload['format'] = 'json'
        try:
            resp = requests.post(
                f'{self.host}/api/generate',
                json=payload,
                timeout=120,
            )
            resp.raise_for_status()
            data = resp.json()
            # Qwen3.5 returns reasoning in 'thinking', answer in 'response'
            return data.get('response', '').strip()
        except Exception as e:
            logger.warning(f"Ollama error: {e}")
            return None

    def is_available(self) -> bool:
        try:
            resp = requests.get(f'{self.host}/api/tags', timeout=5)
            return resp.status_code == 200
        except Exception:
            return False

    @staticmethod
    def _strip_thinking(raw: str) -> str:
        """Remove Qwen3 <think>…</think> block before parsing the actual answer."""
        if not raw:
            return ''
        # Strip everything up to and including the closing </think> tag
        stripped = re.sub(r'<think>.*?</think>', '', raw, flags=re.DOTALL).strip()
        return stripped if stripped else raw

    def classify_industry(self, name: str, description: str) -> Dict:
        prompt = INDUSTRY_PROMPT.format(name=name, description=description[:300])
        raw = self._call(prompt, _OPTS_JSON_SMALL, use_json_format=True, think=False)
        try:
            return json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return {}

    @staticmethod
    def _sanitize(text: str) -> str:
        """Replace characters that cause Ollama 500 errors (non-Latin-1 symbols)."""
        return text.encode('latin-1', errors='replace').decode('latin-1')

    def extract_financials(self, text: str) -> Dict:
        prompt = FINANCIALS_PROMPT.format(text=self._sanitize(text[:5000]))
        raw = self._call(prompt, _OPTS_JSON_MEDIUM, use_json_format=True, think=False)
        match = re.search(r'\{.*\}', raw or '', re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        return {}

    def summarize_description(self, name: str, text: str) -> str:
        prompt = DESCRIPTION_PROMPT.format(name=name, text=text[:2000])
        return (self._call(prompt, _OPTS_TEXT, think=False) or '').strip()

    def warmup(self):
        """Load the model into RAM before batch processing starts."""
        logger.info(f"Warming up {self.model}...")
        self._call('Hi', {'num_predict': 5, 'num_ctx': 64}, False, think=False)
        logger.info("Model warm.")


class DataEnricher:
    def __init__(self):
        self.ai = OllamaClient()
        self._ai_available = None  # lazy check

    def _ai_ok(self) -> bool:
        if self._ai_available is None:
            self._ai_available = self.ai.is_available()
            if not self._ai_available:
                logger.warning("Ollama not available — using regex-only extraction")
        return self._ai_available

    def enrich_company(self, company: Dict) -> Dict:
        """
        Full enrichment for a single company dict.
        Mutates and returns the dict with added fields.
        """
        name = company.get('name', '')
        logger.info(f"Enriching: {name}")

        # 1. Find website + description
        if not company.get('website'):
            web_data = find_and_extract(name, company.get('country', 'DE'))
            company['website'] = web_data.get('website')
            if web_data.get('description') and not company.get('description'):
                raw_desc = web_data['description']
                if self._ai_ok() and len(raw_desc) > 100:
                    company['description'] = self.ai.summarize_description(name, raw_desc)
                else:
                    company['description'] = raw_desc[:500]
            company['website_found'] = bool(company.get('website'))

        # 2. Industry classification
        if not company.get('industry') and self._ai_ok():
            cls = self.ai.classify_industry(name, company.get('description', ''))
            company['industry'] = cls.get('industry', '')
            company['sector'] = cls.get('sector', '')

        company['description_extracted'] = bool(company.get('description'))
        return company

    def enrich_financial_report(self, report_url: str, company_name: str = '',
                                company_id: int = 0, fiscal_year: int = 0) -> Dict:
        """
        Download a PDF annual report and extract financial metrics.
        Returns a dict matching Financials columns including traceability fields.
        Saves the PDF locally at data/pdfs/{company_id}/{fiscal_year}.pdf when
        company_id and fiscal_year are provided.
        """
        save_path = None
        if company_id and fiscal_year:
            save_path = f'data/pdfs/{company_id}/{fiscal_year}.pdf'

        # First try regex extraction from PDF
        result = extract_from_pdf_url(report_url, save_path=save_path)

        # If regex confidence is low and AI is available, use AI on the text
        if self._ai_ok() and result.get('raw_text') and result.get('extraction_confidence', 0) < 0.5:
            ai_result = self.ai.extract_financials(result['raw_text'])
            for key in ['revenue', 'operating_expenses', 'net_income', 'total_assets', 'equity', 'employees']:
                if ai_result.get(key) is not None and result.get(key) is None:
                    result[key] = ai_result[key]
            if ai_result.get('confidence'):
                result['extraction_confidence'] = max(
                    result.get('extraction_confidence', 0),
                    float(ai_result['confidence'])
                )

        result['report_url'] = report_url
        return result

    def enrich_batch(self, companies: List[Dict], db=None,
                     max_workers: int = 5) -> List[Dict]:
        """
        Enrich a list of companies in parallel (I/O-bound: website fetch + PDF download).
        Ollama calls inside each worker serialize naturally at the Ollama server.
        Warms up the model before the pool so the first request isn't slow.
        """
        if self._ai_ok():
            self.ai.warmup()

        def _enrich_one(company: Dict) -> Dict:
            company_id = company.get('id')
            try:
                result = self.enrich_company(company)
                result['enrichment_status'] = 'done'
                if db and company_id:
                    db.mark_enrichment_status(company_id, 'done')
                return result
            except Exception as e:
                logger.error(f"Enrichment failed for {company.get('name')}: {e}")
                if db and company_id:
                    db.mark_enrichment_status(company_id, 'failed')
                return {**company, 'enrichment_status': 'failed'}

        enriched = []
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(_enrich_one, c): c for c in companies}
            for future in as_completed(futures):
                enriched.append(future.result())
        return enriched
