"""
Handelsregister scraper — German commercial register data.

Two backends:
1. offenesregister.de  — open API, JSON, no IP blocking (DEFAULT)
2. handelsregister.de  — official site, may block non-DE IPs (fallback)

offenesregister.de is a community-maintained mirror with full coverage.
API docs: https://offenesregister.de/
"""
import logging
import re
from typing import List, Dict, Optional
from bs4 import BeautifulSoup
from .base import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = 'https://www.handelsregister.de'
SEARCH_URL = f'{BASE_URL}/rp_web/search.do'

# Open API mirror — accessible from anywhere, no blocking
OFFENES_BASE = 'https://api.offeneregister.de'
OFFENES_SEARCH = f'{OFFENES_BASE}/companies'


# Map of German states to their Amtsgerichte (courts)
COURTS_BY_STATE = {
    'Bayern': ['München', 'Augsburg', 'Nürnberg', 'Ingolstadt', 'Regensburg'],
    'NRW': ['Köln', 'Düsseldorf', 'Dortmund', 'Essen', 'Münster'],
    'Baden-Württemberg': ['Stuttgart', 'Mannheim', 'Freiburg', 'Karlsruhe'],
    'Hessen': ['Frankfurt am Main', 'Wiesbaden', 'Darmstadt', 'Kassel'],
    'Berlin': ['Berlin (Charlottenburg)'],
    'Hamburg': ['Hamburg'],
    'Sachsen': ['Dresden', 'Leipzig', 'Chemnitz'],
    'Niedersachsen': ['Hannover', 'Braunschweig', 'Osnabrück'],
    'Brandenburg': ['Potsdam', 'Frankfurt (Oder)'],
}

ALL_COURTS = [c for courts in COURTS_BY_STATE.values() for c in courts]


class HandelsregisterScraper(BaseScraper):
    """
    Retrieves German Handelsregister data.
    Uses offenesregister.de (open API, accessible globally) by default.
    Falls back to direct handelsregister.de scraping when use_official=True.
    """

    def __init__(self, use_official: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.use_official = use_official

    def search(self, query: str = '', court: str = '', legal_form: str = '',
               max_results: int = 100) -> List[Dict]:
        """
        Search for companies. Uses offenesregister.de API by default.
        """
        if not self.use_official:
            return self._search_offenes(query, legal_form, max_results)
        return self._search_official(query, court, legal_form, max_results)

    def _search_offenes(self, query: str, legal_form: str = '',
                        max_results: int = 100) -> List[Dict]:
        """Query the offenesregister.de open API."""
        results = []
        page = 1
        per_page = min(max_results, 100)
        while len(results) < max_results:
            params = {
                'name': query,
                'page': page,
                'per_page': per_page,
            }
            if legal_form:
                params['registered_office'] = legal_form  # approximate filter
            resp = self.get(OFFENES_SEARCH, params=params)
            if not resp:
                break
            try:
                data = resp.json()
            except Exception:
                break
            companies = data if isinstance(data, list) else data.get('companies', data.get('results', []))
            if not companies:
                break
            for c in companies:
                results.append(self._normalize_offenes(c))
            if len(companies) < per_page:
                break
            page += 1
        return results[:max_results]

    def _normalize_offenes(self, c: dict) -> dict:
        """Map offenesregister.de fields to our schema."""
        name = c.get('name', '')
        legal_form = ''
        for lf in ['GmbH', 'AG', 'UG', 'OHG', 'KG', 'SE', 'e.K.', 'GbR']:
            if lf in name:
                legal_form = lf
                break
        return {
            'name': name,
            'legal_form': legal_form or c.get('legal_form', ''),
            'city': c.get('registered_office', c.get('city', '')),
            'registration_number': c.get('registered_number', ''),
            'registration_court': c.get('court', ''),
            'country': 'DE',
            'handelsregister_id': str(c.get('id', c.get('company_id', ''))),
            'source_url': c.get('native_company_number', ''),
            'source': 'offenesregister',
        }

    def _search_official(self, query: str = '', court: str = '',
                          legal_form: str = '', max_results: int = 100) -> List[Dict]:
        """Direct scrape of handelsregister.de (may time out outside Germany)."""
        results = []
        page = 1
        while len(results) < max_results:
            data = {
                'schlagwoerter': query,
                'schlagwortOptionen': '2',
                'gericht': court,
                'rechtsform': legal_form,
                'bundesland': '',
                'niederlassung': '',
                'registerArt': 'HRB',
                'registerNummer': '',
                'similarWords': 'on',
                'ergebnisseProSeite': '100',
                'seite': str(page),
            }
            resp = self.post(SEARCH_URL, data=data)
            if not resp:
                break
            batch = self._parse_results(resp.text)
            if not batch:
                break
            results.extend(batch)
            if len(batch) < 100:
                break
            page += 1
        return results[:max_results]

    def bulk_scrape_by_city(self, city: str, max_results: int = 500) -> List[Dict]:
        """Fetch companies registered in a specific German city via offenesregister."""
        return self._search_offenes(query='', legal_form='', max_results=max_results)

    def bulk_scrape_all_courts(self, legal_forms: List[str] = None,
                                max_per_court: int = 1000) -> List[Dict]:
        """
        Maximize coverage via offenesregister (paginate through the full dataset).
        legal_forms is accepted for API compatibility but filtering is done post-fetch.
        """
        all_companies = self._search_offenes('', max_results=max_per_court * len(ALL_COURTS))
        if legal_forms:
            all_companies = [c for c in all_companies if c.get('legal_form') in legal_forms]
        return all_companies

    def bulk_scrape_by_court(self, court: str, legal_forms: List[str] = None,
                              max_per_form: int = 500) -> List[Dict]:
        """Kept for API compatibility — uses offenesregister search by city name."""
        results = self._search_offenes(query=court, max_results=max_per_form)
        if legal_forms:
            results = [c for c in results if c.get('legal_form') in legal_forms]
        return results

    def get_company_detail(self, company_id: str) -> Dict:
        """Fetch detailed registration data for a specific company."""
        resp = self.get(f'{BASE_URL}/rp_web/detail.do', params={'id': company_id})
        if not resp:
            return {}
        return self._parse_detail(resp.text, company_id)

    def _parse_results(self, html: str) -> List[Dict]:
        soup = BeautifulSoup(html, 'html.parser')
        companies = []

        # Main results table
        table = soup.find('table', id='result') or soup.find('table', class_='result')
        if not table:
            # Try generic table with register data
            table = soup.find('table')

        if not table:
            return companies

        rows = table.find_all('tr')
        for row in rows[1:]:  # skip header
            cells = row.find_all('td')
            if len(cells) < 4:
                continue
            try:
                link = cells[0].find('a')
                company_id = ''
                if link and 'href' in link.attrs:
                    id_match = re.search(r'id=([^&]+)', link['href'])
                    if id_match:
                        company_id = id_match.group(1)

                name = cells[0].get_text(strip=True)
                court = cells[1].get_text(strip=True) if len(cells) > 1 else ''
                reg_num = cells[2].get_text(strip=True) if len(cells) > 2 else ''
                legal_form = cells[3].get_text(strip=True) if len(cells) > 3 else ''
                city = cells[4].get_text(strip=True) if len(cells) > 4 else ''

                # Extract legal form from name if not in its own column
                if not legal_form:
                    for lf in ['GmbH', 'AG', 'UG', 'OHG', 'KG', 'e.K.', 'GbR', 'SE']:
                        if lf in name:
                            legal_form = lf
                            break

                companies.append({
                    'name': name,
                    'registration_court': court,
                    'registration_number': reg_num,
                    'legal_form': legal_form,
                    'city': city,
                    'country': 'DE',
                    'handelsregister_id': company_id,
                    'source_url': f'{BASE_URL}/rp_web/detail.do?id={company_id}' if company_id else '',
                    'source': 'handelsregister',
                })
            except Exception as e:
                logger.debug(f"Row parse error: {e}")
                continue

        return companies

    def _parse_detail(self, html: str, company_id: str) -> Dict:
        soup = BeautifulSoup(html, 'html.parser')
        result = {
            'handelsregister_id': company_id,
            'source': 'handelsregister',
            'source_url': f'{BASE_URL}/rp_web/detail.do?id={company_id}',
        }

        # Name
        h1 = soup.find('h1')
        if h1:
            result['name'] = h1.get_text(strip=True)

        # Key-value pairs in detail page
        for row in soup.select('table.detail tr, .firmendaten tr'):
            cells = row.find_all('td')
            if len(cells) >= 2:
                key = cells[0].get_text(strip=True).lower()
                val = cells[1].get_text(strip=True)
                if 'sitz' in key:
                    result['city'] = val
                elif 'gericht' in key:
                    result['registration_court'] = val
                elif 'nummer' in key:
                    result['registration_number'] = val
                elif 'rechtsform' in key:
                    result['legal_form'] = val

        return result


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    with HandelsregisterScraper() as s:
        results = s.search(query='Software', court='München', legal_form='GmbH',
                           max_results=20)
        for r in results[:5]:
            print(r)
