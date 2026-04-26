import requests
from bs4 import BeautifulSoup
import time
import json
from typing import List, Dict

class CompanyScraper:
    def __init__(self, base_url: str, delay: float = 1.0):
        self.base_url = base_url
        self.delay = delay
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })

    def scrape_company_list(self, pages: int = 10) -> List[Dict]:
        companies = []
        for page in range(1, pages + 1):
            url = f"{self.base_url}?page={page}"
            try:
                response = self.session.get(url)
                response.raise_for_status()
                soup = BeautifulSoup(response.content, 'html.parser')
                
                # Parse company data (customize based on site structure)
                company_elements = soup.find_all('div', class_='company-item')
                for elem in company_elements:
                    name = elem.find('h3').text.strip() if elem.find('h3') else ''
                    description = elem.find('p').text.strip() if elem.find('p') else ''
                    companies.append({
                        'name': name,
                        'description': description,
                        'source': url
                    })
                
                time.sleep(self.delay)
            except Exception as e:
                print(f"Error scraping page {page}: {e}")
                continue
        
        return companies

# Example usage for German Handelsregister
if __name__ == "__main__":
    scraper = CompanyScraper("https://www.handelsregister.de/")
    companies = scraper.scrape_company_list(pages=5)
    with open('data/companies_germany.json', 'w', encoding='utf-8') as f:
        json.dump(companies, f, ensure_ascii=False, indent=2)