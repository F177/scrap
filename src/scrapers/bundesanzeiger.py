"""
Bundesanzeiger scraper — official gazette for company announcements.
Companies (GmbH, AG) are legally required to publish annual financial
statements here. This scraper collects publication metadata and report URLs.
"""
import logging
import re
from typing import List, Dict, Optional
from bs4 import BeautifulSoup
from .base import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = 'https://www.bundesanzeiger.de'
SEARCH_URL = f'{BASE_URL}/pub/de/start?0-2.-top~content~contentheader~leftcolumn~searchform'
RESULTS_URL = f'{BASE_URL}/pub/de/start'


class BundesanzeigerScraper(BaseScraper):
    """
    Scrapes the Bundesanzeiger for company financial publications.
    Uses the public search interface — no login required for metadata.
    """

    def search_company(self, company_name: str) -> List[Dict]:
        """Search for a company and return list of publication records."""
        resp = self.post(RESULTS_URL, data={
            'fulltext': company_name,
            'category': 'Jahresabschlüsse',  # Annual financial statements
        })
        if not resp:
            return []
        return self._parse_search_results(resp.text, company_name)

    def get_recent_publications(self, max_pages: int = 10) -> List[Dict]:
        """
        Retrieve recent financial statement publications across all companies.
        Useful for bulk discovery of new filings.
        """
        all_results = []
        for page in range(1, max_pages + 1):
            resp = self.get(
                RESULTS_URL,
                params={
                    'category': 'Jahresabschlüsse',
                    'page': page,
                }
            )
            if not resp:
                break
            results = self._parse_search_results(resp.text)
            if not results:
                break
            all_results.extend(results)
            logger.info(f"Bundesanzeiger page {page}: {len(results)} results")
        return all_results

    def get_publication_detail(self, pub_url: str) -> Dict:
        """Fetch a single publication page and extract metadata + PDF link."""
        if not pub_url.startswith('http'):
            pub_url = BASE_URL + pub_url
        resp = self.get(pub_url)
        if not resp:
            return {}
        return self._parse_publication_detail(resp.text, pub_url)

    def _parse_search_results(self, html: str, query: str = '') -> List[Dict]:
        soup = BeautifulSoup(html, 'html.parser')
        results = []

        # The Bundesanzeiger results are in table rows or result divs
        for row in soup.select('table.result tr'):
            cells = row.find_all('td')
            if len(cells) < 3:
                continue
            try:
                link = cells[0].find('a')
                name = cells[0].get_text(strip=True)
                pub_type = cells[1].get_text(strip=True)
                date_str = cells[2].get_text(strip=True)
                href = link['href'] if link else ''
                results.append({
                    'company_name': name,
                    'publication_type': pub_type,
                    'publication_date': date_str,
                    'detail_url': href if href.startswith('http') else BASE_URL + href,
                    'source': 'bundesanzeiger',
                })
            except Exception:
                continue

        # Fallback: div-based results
        if not results:
            for item in soup.select('.result_container .entry'):
                try:
                    link = item.find('a')
                    name_el = item.select_one('.company_name') or item.find('strong')
                    date_el = item.select_one('.date')
                    name = name_el.get_text(strip=True) if name_el else (link.get_text(strip=True) if link else '')
                    href = link['href'] if link else ''
                    results.append({
                        'company_name': name,
                        'publication_date': date_el.get_text(strip=True) if date_el else '',
                        'detail_url': href if href.startswith('http') else BASE_URL + href,
                        'source': 'bundesanzeiger',
                    })
                except Exception:
                    continue

        return results

    def _parse_publication_detail(self, html: str, url: str) -> Dict:
        soup = BeautifulSoup(html, 'html.parser')
        result = {'detail_url': url, 'source': 'bundesanzeiger'}

        # Company name
        title = soup.find('h1') or soup.find('h2')
        if title:
            result['company_name'] = title.get_text(strip=True)

        # PDF download link
        pdf_link = soup.find('a', href=re.compile(r'\.pdf', re.I))
        if pdf_link:
            href = pdf_link['href']
            result['report_pdf_url'] = href if href.startswith('http') else BASE_URL + href

        # Year from content
        year_match = re.search(r'\b(20\d{2})\b', html)
        if year_match:
            result['report_year'] = int(year_match.group(1))

        # Full text for AI extraction later
        content_div = soup.select_one('.publication_content') or soup.find('article')
        if content_div:
            result['raw_text'] = content_div.get_text(separator='\n', strip=True)[:5000]

        return result


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    with BundesanzeigerScraper() as scraper:
        results = scraper.search_company('BMW AG')
        for r in results[:3]:
            print(r)
