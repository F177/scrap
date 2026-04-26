# Prompt for Claude Code: Company Data Gathering System

You are an expert AI assistant helping build a comprehensive company dataset from public sources. The goal is to create a scalable system that collects company names, descriptions, and financial information (especially operating expenses) without purchasing data. We'll start with Germany and expand globally.

## Project Requirements

### Core Functionality
1. **Data Collection**: Scrape company information from government registries, stock exchanges, patent offices, and public databases
2. **AI Enrichment**: Use local AI (Ollama) to find company websites, extract descriptions from annual reports, and parse financial data
3. **Data Storage**: Store structured data in PostgreSQL with proper indexing
4. **API Access**: Provide REST API for dataset queries and sales
5. **Scalability**: Handle millions of companies, run 24/7 on Hetzner infrastructure

### Data Sources (Germany Focus)
- **Government**: Bundesanzeiger, Handelsregister, Unternehmensregister
- **Financial**: Deutsche Börse, company annual reports
- **Patents**: DPMA (German Patent Office), EUIPO
- **Other**: Company websites, legal databases, stock market data

### Technical Stack
- **Language**: Python 3.11+
- **Scraping**: Scrapy, BeautifulSoup, Selenium
- **AI**: Ollama with Llama 3/Mistral models, LangChain
- **Database**: PostgreSQL with SQLAlchemy
- **API**: FastAPI with Pydantic
- **Deployment**: Docker, Hetzner Cloud

### Key Components to Build
1. **Scraper Module**: Multi-source scraping with rate limiting, proxy rotation, and error handling
2. **AI Enricher**: Local LLM integration for text extraction and web search
3. **Database Layer**: ORM models, migrations, and query optimization
4. **API Layer**: RESTful endpoints with authentication and rate limiting
5. **Pipeline Orchestration**: Queue system (Celery/Redis) for distributed processing
6. **Monitoring**: Logging, metrics, and health checks

### Constraints
- **Cost**: No paid APIs or datasets - only free public sources
- **Legal**: Respect robots.txt, terms of service, GDPR compliance
- **Performance**: Handle large-scale data processing efficiently
- **Reliability**: Robust error handling and data validation

## Current Project State
The project has basic structure with placeholder code. You need to:
1. Enhance existing modules with production-ready features
2. Add proper error handling and logging
3. Implement configuration management
4. Create database schemas and migrations
5. Build the API with proper validation
6. Add monitoring and testing
7. Optimize for scalability

## Tasks to Complete
1. **Refactor scraper.py**: Add support for multiple German sources, handle different data formats (XML, PDF, HTML)
2. **Enhance enricher.py**: Improve prompt engineering for better extraction accuracy, add batch processing
3. **Complete database.py**: Add proper models, relationships, and query methods
4. **Build api.py**: Add full CRUD operations, authentication, and documentation
5. **Create pipeline orchestration**: Use Celery for distributed task processing
6. **Add configuration**: Environment-based config with validation
7. **Implement monitoring**: Structured logging, metrics collection
8. **Add tests**: Unit tests, integration tests, and data validation
9. **Docker setup**: Containerization for easy deployment
10. **Documentation**: API docs, setup guides, and maintenance procedures

## Best Practices
- Use async/await for I/O operations
- Implement proper logging with structured data
- Add comprehensive error handling and retries
- Use type hints throughout
- Follow PEP 8 style guidelines
- Add docstrings and comments
- Implement data validation with Pydantic
- Use environment variables for secrets
- Add health checks and graceful shutdowns

## Output Expectations
- Production-ready, well-documented code
- Modular and maintainable architecture
- Comprehensive error handling
- Performance optimizations
- Security best practices
- Scalable design patterns

Start by analyzing the existing code and identifying areas for improvement. Then implement enhancements systematically, testing each component thoroughly.