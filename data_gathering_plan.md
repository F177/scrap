# Data Gathering Plan for Company Dataset

## Overview
This plan outlines the process to build a comprehensive dataset of company information including names, descriptions, and financial data (e.g., operating expenses). The dataset will be gathered from public sources only, starting with Germany and expanding to other countries. We'll use a local AI setup to automate enrichment and data extraction to minimize costs.

## Scope
- **Target Data Fields**:
  - Company name
  - Description/business overview
  - Financial information (operating expenses, revenue, etc., found on their annual reports, we should be able to like their annual reports too)
  - Website URL
  - Industry/sector
  - Location (country, city)
  - Registration details
  - Patents/copyrights (if available)

- **Geographic Focus**: Start with Germany, then expand to EU countries, US, and globally.
- **Volume Goal**: Maximize coverage of registered companies.
- **Timeline**: Weeks to months, running 24/7 on Hetzner infrastructure.

## Data Sources by Country

### Germany (Starting Point)
1. **Government/Public Registries**:
   - **Bundesanzeiger**: Official gazette for company announcements, registrations, and financial publications.
   - **Handelsregister**: Commercial register with company details (some data free, some requires access).
   - **Unternehmensregister**: Central company register portal.

2. **Financial Information**:
   - **Bundesanzeiger**: Annual reports and financial statements for GmbHs, AGs.
   - **Deutsche Börse/Frankfurt Stock Exchange**: Financial data for listed companies.
   - Company annual reports (available on company websites or public databases).

3. **Patent and Intellectual Property**:
   - **DPMA (German Patent Office)**: Patent database for company innovations.
   - **EUIPO**: EU trademark database.

4. **Other Sources**:
   - **Stock Market Data**: Xetra, Deutsche Börse APIs (free tiers available).
   - **Company Websites**: Direct scraping for descriptions and reports.
   - **Legal Databases**: Court records, insolvency registers.

## Methodology

### Phase 1: Data Collection (Company Lists)
1. **Scrape Public Registries**:
   - Use web scraping tools to collect company names and basic info from government sites.
   - Handle pagination, rate limiting, and data export formats (XML, CSV, PDF).

2. **Stock Exchange Data**:
   - Download company lists from exchanges.
   - Use APIs where available for financial data.

3. **Patent Registry Integration**:
   - Cross-reference companies with patent holders.

### Phase 2: Data Enrichment with Local AI
1. **Local AI Setup**:
   - Deploy Ollama or similar on Hetzner server.
   - Use models like Llama 3, Mistral for text processing and extraction.
   - Run 24/7 for continuous processing.

2. **AI Tasks**:
   - **Website Discovery**: Search for company websites using web search APIs or local crawling.
   - **Description Extraction**: Scrape and summarize company descriptions from websites.
   - **Financial Data Extraction**: Process annual reports (PDF/text) to extract financial metrics.
   - **Data Validation**: Cross-check and clean extracted data.

3. **Automation Pipeline**:
   - Queue system (e.g., Redis/Celery) for processing companies.
   - Batch processing to handle large volumes.

### Phase 3: Data Storage and API
1. **Database**: PostgreSQL or MongoDB for structured storage.
2. **Data Format**: JSON/CSV tables with standardized fields.
3. **API Access**: Build a simple API (Flask/FastAPI) for dataset access.

## Infrastructure Setup
- **Hetzner Server**: Dedicated server with high CPU/RAM for AI processing.
- **Storage**: Large SSD for data and models.
- **Tools**:
  - Python ecosystem: Scrapy, BeautifulSoup, Selenium for scraping.
  - AI: Ollama, LangChain for automation.
  - Database: PostgreSQL.
  - Monitoring: Docker, logging for 24/7 operation.

## Challenges and Solutions
- **Rate Limiting**: Use proxies, delays, and distributed scraping.
- **Data Quality**: AI validation and manual spot-checks.
- **Legal Compliance**: Ensure public data usage, respect robots.txt.
- **Scalability**: Start small, scale up processing power as needed.

## Next Steps
1. Set up Hetzner server and basic infrastructure.
2. Develop initial scraping scripts for German registries.
3. Deploy local AI and test extraction on sample data.
4. Begin data collection pipeline.
5. Monitor and iterate on data quality.

## Expansion Plan
- After Germany: Austria, Netherlands, France (EU focus).
- Global: US (SEC EDGAR), UK (Companies House), etc.
- Integrate additional sources as discovered.