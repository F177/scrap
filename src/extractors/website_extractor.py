"""
Website extractor — discovers company websites and extracts business descriptions.
Uses DuckDuckGo search (no API key) to find company URLs,
then scrapes the homepage and About page for description text.
"""
import re
import logging
from typing import Optional, Dict
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/120.0.0.0 Safari/537.36'
    )
}

ABOUT_SLUGS = [
    '/about', '/about-us', '/ueber-uns', '/unternehmen',
    '/company', '/wir', '/wer-wir-sind',
]


def _get(url: str, timeout: int = 10) -> Optional[requests.Response]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        resp.raise_for_status()
        return resp
    except Exception as e:
        logger.debug(f"GET {url} failed: {e}")
        return None


def find_website(company_name: str, country: str = 'DE') -> Optional[str]:
    """
    Search DuckDuckGo for the official company website.
    Returns the best URL candidate or None.
    """
    lang = 'de-de' if country == 'DE' else 'en-us'
    query = f'{company_name} official website'
    search_url = 'https://html.duckduckgo.com/html/'

    try:
        resp = requests.post(
            search_url,
            data={'q': query, 'kl': lang},
            headers=HEADERS,
            timeout=15,
        )
        if not resp or resp.status_code != 200:
            return None

        soup = BeautifulSoup(resp.text, 'html.parser')
        # DuckDuckGo HTML results
        for result in soup.select('.result__url'):
            url = result.get_text(strip=True)
            if not url.startswith('http'):
                url = 'https://' + url
            # Skip aggregators and registries
            skip = ['wikipedia', 'xing', 'linkedin', 'kununu', 'bundesanzeiger',
                    'handelsregister', 'glassdoor', 'facebook', 'instagram']
            if any(s in url.lower() for s in skip):
                continue
            return url

        # Fallback: parse redirect links
        for a in soup.select('.result__a'):
            href = a.get('href', '')
            if 'uddg=' in href:
                from urllib.parse import unquote, parse_qs, urlparse
                qs = parse_qs(urlparse(href).query)
                if 'uddg' in qs:
                    return unquote(qs['uddg'][0])
    except Exception as e:
        logger.debug(f"Website search failed for {company_name}: {e}")

    return None


def extract_description(url: str, max_chars: int = 1500) -> Dict:
    """
    Scrape a company website and return a business description.
    Tries homepage meta tags first, then About page.
    """
    result = {'website': url, 'description': '', 'description_source': ''}

    # 1. Try meta description on homepage
    resp = _get(url)
    if not resp:
        return result

    soup = BeautifulSoup(resp.text, 'html.parser')
    base_domain = f"{urlparse(url).scheme}://{urlparse(url).netloc}"

    # Meta description
    meta = soup.find('meta', attrs={'name': re.compile(r'description', re.I)})
    if meta and meta.get('content', '').strip():
        result['description'] = meta['content'].strip()[:max_chars]
        result['description_source'] = 'meta'

    # 2. Try to find About page link
    about_url = None
    for a in soup.find_all('a', href=True):
        href = a['href'].lower()
        if any(slug in href for slug in ABOUT_SLUGS):
            about_url = urljoin(base_domain, a['href'])
            break

    # Also try known slugs directly
    if not about_url:
        for slug in ABOUT_SLUGS:
            candidate = base_domain + slug
            probe = _get(candidate)
            if probe and probe.status_code == 200:
                about_url = candidate
                break

    if about_url:
        about_resp = _get(about_url)
        if about_resp:
            about_soup = BeautifulSoup(about_resp.text, 'html.parser')
            # Remove nav/footer noise
            for tag in about_soup(['nav', 'footer', 'header', 'script', 'style']):
                tag.decompose()
            main = about_soup.find('main') or about_soup.find('article') or about_soup.body
            if main:
                text = main.get_text(separator=' ', strip=True)
                text = re.sub(r'\s+', ' ', text).strip()
                if len(text) > len(result.get('description', '')):
                    result['description'] = text[:max_chars]
                    result['description_source'] = 'about_page'

    return result


def find_and_extract(company_name: str, country: str = 'DE') -> Dict:
    """Full pipeline: find website then extract description."""
    url = find_website(company_name, country)
    if not url:
        return {'company_name': company_name, 'website': None, 'description': ''}
    result = extract_description(url)
    result['company_name'] = company_name
    return result


if __name__ == '__main__':
    import json, sys
    name = sys.argv[1] if len(sys.argv) > 1 else 'SAP SE'
    print(json.dumps(find_and_extract(name), indent=2))
