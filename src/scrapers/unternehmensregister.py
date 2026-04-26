"""
Unternehmensregister scraper — central German company register portal.
Aggregates data from Handelsregister, Bundesanzeiger, and other sources.
Useful for discovering annual report documents linked to a company.
"""
import logging
import re
from typing import List, Dict
from bs4 import BeautifulSoup
from .base import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = 'https://www.unternehmensregister.de'
SEARCH_URL = f'{BASE_URL}/ureg/search.do'


class UnternehmensregisterScraper(BaseScraper):
    """
    Searches the Unternehmensregister for companies and their filed documents.
    Particularly useful for finding annual report PDF links.
    """

    def search_company(self, name: str) -> List[Dict]:
        """Search by company name and return matching entries."""
        resp = self.post(SEARCH_URL, data={
            'Firmenname': name,
            'Ort': '',
            'Rechtsform': '',
            'searchType': 'company',
        })
        if not resp:
            return []
        return self._parse_company_results(resp.text)

    def get_company_documents(self, company_id: str) -> List[Dict]:
        """
        Retrieve list of filed documents (annual reports, etc.) for a company.
        Returns document metadata with download URLs.
        """
        resp = self.get(f'{BASE_URL}/ureg/company.do', params={'id': company_id})
        if not resp:
            return []
        return self._parse_documents(resp.text, company_id)

    def search_and_get_documents(self, name: str) -> List[Dict]:
        """Convenience: search for a company and immediately fetch its documents."""
        companies = self.search_company(name)
        documents = []
        for company in companies[:3]:  # top 3 matches
            if company.get('company_id'):
                docs = self.get_company_documents(company['company_id'])
                for doc in docs:
                    doc.update({
                        'company_name': company.get('name', name),
                        'company_id': company['company_id'],
                    })
                    documents.append(doc)
        return documents

    def _parse_company_results(self, html: str) -> List[Dict]:
        soup = BeautifulSoup(html, 'html.parser')
        results = []

        for row in soup.select('table.searchresult tr, #resultTable tr'):
            cells = row.find_all('td')
            if not cells:
                continue
            try:
                link = cells[0].find('a')
                href = link['href'] if link else ''
                company_id = ''
                if href:
                    id_match = re.search(r'id=([^&]+)', href)
                    if id_match:
                        company_id = id_match.group(1)

                name = cells[0].get_text(strip=True)
                city = cells[1].get_text(strip=True) if len(cells) > 1 else ''
                legal_form = cells[2].get_text(strip=True) if len(cells) > 2 else ''
                reg_number = cells[3].get_text(strip=True) if len(cells) > 3 else ''

                if not name:
                    continue

                results.append({
                    'name': name,
                    'city': city,
                    'legal_form': legal_form,
                    'registration_number': reg_number,
                    'company_id': company_id,
                    'country': 'DE',
                    'source': 'unternehmensregister',
                    'source_url': BASE_URL + href if href else '',
                })
            except Exception as e:
                logger.debug(f"Parse error: {e}")
                continue

        return results

    def _parse_documents(self, html: str, company_id: str) -> List[Dict]:
        soup = BeautifulSoup(html, 'html.parser')
        documents = []

        for row in soup.select('table.documents tr, .dokumentenliste tr'):
            cells = row.find_all('td')
            if len(cells) < 2:
                continue
            try:
                doc_type = cells[0].get_text(strip=True)
                year_text = cells[1].get_text(strip=True)
                year_match = re.search(r'\b(20\d{2})\b', year_text)
                year = int(year_match.group(1)) if year_match else None

                link = row.find('a', href=re.compile(r'\.(pdf|xml)', re.I))
                doc_url = ''
                if link:
                    href = link['href']
                    doc_url = href if href.startswith('http') else BASE_URL + href

                if doc_url:
                    documents.append({
                        'document_type': doc_type,
                        'year': year,
                        'doc_url': doc_url,
                        'source': 'unternehmensregister',
                    })
            except Exception as e:
                logger.debug(f"Doc parse error: {e}")
                continue

        return documents


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    with UnternehmensregisterScraper() as s:
        docs = s.search_and_get_documents('Siemens AG')
        for d in docs[:5]:
            print(d)
