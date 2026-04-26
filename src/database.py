from sqlalchemy import (
    create_engine, Column, Integer, String, Text, JSON,
    Float, Boolean, DateTime, Date, ForeignKey, Numeric, Index
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
from contextlib import contextmanager

Base = declarative_base()


# ─── Company ──────────────────────────────────────────────────────────────────

class Company(Base):
    __tablename__ = 'companies'

    id                       = Column(Integer, primary_key=True)
    name                     = Column(String(500), nullable=False, index=True)
    legal_form               = Column(String(100))           # GmbH, AG, SE, UG …
    description              = Column(Text)
    founded_year             = Column(Integer)
    fiscal_year_end          = Column(String(5))             # "12-31"
    ownership_type           = Column(String(50))            # private / public / subsidiary / state

    # Location
    country                  = Column(String(10), index=True, default='DE')
    city                     = Column(String(200))
    postal_code              = Column(String(20))
    address                  = Column(Text)

    # Industry
    industry                 = Column(String(200))
    sector                   = Column(String(200))
    nace_code                = Column(String(10))            # EU standard industry code
    naics_code               = Column(String(10))            # US equivalent

    # Registration
    registration_number      = Column(String(200), index=True)
    registration_court       = Column(String(200))
    vat_number               = Column(String(100))

    # Digital presence
    website                  = Column(String(500))
    linkedin_url             = Column(String(500))
    email_domain             = Column(String(200))
    phone                    = Column(String(100))

    # Listed companies
    ticker_symbol            = Column(String(20))
    stock_exchange           = Column(String(100))

    # Source IDs
    handelsregister_id       = Column(String(200), unique=True)
    bundesanzeiger_id        = Column(String(200))
    unternehmensregister_id  = Column(String(200))
    opencorporates_id        = Column(String(200))
    source_url               = Column(String(500))

    # Enrichment state
    enrichment_status        = Column(String(50), default='pending', index=True)
    website_found            = Column(Boolean, default=False)
    description_extracted    = Column(Boolean, default=False)
    financials_extracted     = Column(Boolean, default=False)
    people_extracted         = Column(Boolean, default=False)
    ownership_extracted      = Column(Boolean, default=False)

    created_at               = Column(DateTime, default=datetime.utcnow)
    updated_at               = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    financials               = relationship('Financials',           back_populates='company', cascade='all, delete-orphan')
    shareholders             = relationship('Shareholder',          back_populates='company', cascade='all, delete-orphan', foreign_keys='Shareholder.company_id')
    corporate_relationships  = relationship('CorporateRelationship',back_populates='company', cascade='all, delete-orphan', foreign_keys='CorporateRelationship.company_id')
    key_people               = relationship('KeyPerson',            back_populates='company', cascade='all, delete-orphan')
    hiring_signals           = relationship('HiringSignal',         back_populates='company', cascade='all, delete-orphan')
    news_events              = relationship('NewsEvent',            back_populates='company', cascade='all, delete-orphan')
    patents                  = relationship('Patent',               back_populates='company', cascade='all, delete-orphan')


# ─── Financials ───────────────────────────────────────────────────────────────

class Financials(Base):
    """
    One row per company per fiscal year.
    Covers income statement, balance sheet, cash flow, and derived ratios.
    All monetary values stored in the original currency (see currency + unit fields).
    """
    __tablename__ = 'financials'
    __table_args__ = (
        Index('ix_financials_company_year', 'company_id', 'fiscal_year'),
    )

    id                       = Column(Integer, primary_key=True)
    company_id               = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    fiscal_year              = Column(Integer, nullable=False)
    period_end               = Column(Date)                  # e.g. 2023-12-31
    report_type              = Column(String(50), default='annual')  # annual / interim / consolidated
    currency                 = Column(String(10), default='EUR')
    unit                     = Column(Integer, default=1)    # 1, 1000 (TEUR), 1000000 (Mio.)
    report_url               = Column(String(500))
    report_source            = Column(String(100))           # bundesanzeiger / company_website / sec_edgar

    # ── Income Statement ──────────────────────────────────────────────────────
    revenue                  = Column(Float)   # Net sales / Umsatzerlöse
    cost_of_goods_sold       = Column(Float)   # COGS / Herstellungskosten
    gross_profit             = Column(Float)
    gross_margin_pct         = Column(Float)   # gross_profit / revenue × 100

    selling_expenses         = Column(Float)   # Vertriebskosten
    admin_expenses           = Column(Float)   # Verwaltungskosten
    rd_expenses              = Column(Float)   # Forschung & Entwicklung
    other_operating_expenses = Column(Float)

    ebit                     = Column(Float)   # Operating income / Betriebsergebnis
    ebit_margin_pct          = Column(Float)
    depreciation             = Column(Float)
    amortization             = Column(Float)
    ebitda                   = Column(Float)   # ebit + D&A
    ebitda_margin_pct        = Column(Float)

    interest_income          = Column(Float)
    interest_expense         = Column(Float)
    other_financial_items    = Column(Float)
    ebt                      = Column(Float)   # Earnings before tax
    tax_expense              = Column(Float)
    net_income               = Column(Float)   # Jahresüberschuss / -fehlbetrag
    net_margin_pct           = Column(Float)

    # ── Balance Sheet ─────────────────────────────────────────────────────────
    cash                     = Column(Float)
    accounts_receivable      = Column(Float)
    inventory                = Column(Float)
    other_current_assets     = Column(Float)
    total_current_assets     = Column(Float)

    ppe                      = Column(Float)   # Property, plant & equipment
    intangibles              = Column(Float)
    goodwill                 = Column(Float)
    other_non_current_assets = Column(Float)
    total_assets             = Column(Float)   # Bilanzsumme

    accounts_payable         = Column(Float)
    short_term_debt          = Column(Float)
    other_current_liabilities= Column(Float)
    total_current_liabilities= Column(Float)

    long_term_debt           = Column(Float)
    other_non_current_liabilities = Column(Float)
    total_liabilities        = Column(Float)

    share_capital            = Column(Float)   # Stammkapital
    retained_earnings        = Column(Float)
    total_equity             = Column(Float)   # Eigenkapital

    # ── Cash Flow ─────────────────────────────────────────────────────────────
    operating_cash_flow      = Column(Float)
    capex                    = Column(Float)   # Capital expenditure
    free_cash_flow           = Column(Float)   # operating_cash_flow - capex
    dividends_paid           = Column(Float)
    investing_activities     = Column(Float)
    financing_activities     = Column(Float)

    # ── Key Ratios (useful for TP benchmarking and M&A screening) ────────────
    employees                = Column(Integer)
    revenue_per_employee     = Column(Float)   # revenue / employees
    revenue_growth_pct       = Column(Float)   # YoY growth vs prior year
    roe                      = Column(Float)   # Return on equity
    roa                      = Column(Float)   # Return on assets
    roce                     = Column(Float)   # Return on capital employed
    debt_to_equity           = Column(Float)
    debt_to_ebitda           = Column(Float)
    net_debt                 = Column(Float)   # total_debt - cash
    current_ratio            = Column(Float)   # current_assets / current_liabilities
    enterprise_value         = Column(Float)   # market cap + net debt (listed only)
    ev_to_ebitda             = Column(Float)

    # ── Extraction metadata ───────────────────────────────────────────────────
    extraction_method        = Column(String(20))  # regex / ai / manual
    extraction_confidence    = Column(Float)
    extracted_at             = Column(DateTime, default=datetime.utcnow)
    raw_data                 = Column(JSON)    # full raw AI response for audit

    # ── Source traceability ───────────────────────────────────────────────────
    pdf_local_path           = Column(String(1000))  # data/pdfs/{company_id}/{year}.pdf
    source_pages             = Column(JSON)   # {"revenue": 42, "net_income": 43}
    source_snippets          = Column(JSON)   # {"revenue": "Umsatzerlöse  5.234.567,00"}

    company                  = relationship('Company', back_populates='financials')


# ─── Shareholder ──────────────────────────────────────────────────────────────

class Shareholder(Base):
    """Who owns this company and what %."""
    __tablename__ = 'shareholders'

    id                       = Column(Integer, primary_key=True)
    company_id               = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    name                     = Column(String(500), nullable=False)
    ownership_pct            = Column(Float)
    share_class              = Column(String(50))            # ordinary / preferred
    shareholder_type         = Column(String(50))            # individual / corporate / fund / state
    country_of_domicile      = Column(String(10))
    parent_company_id        = Column(Integer, ForeignKey('companies.id'), nullable=True)
    as_of_year               = Column(Integer)
    source_url               = Column(String(500))
    created_at               = Column(DateTime, default=datetime.utcnow)

    company                  = relationship('Company', back_populates='shareholders', foreign_keys=[company_id])


# ─── CorporateRelationship ────────────────────────────────────────────────────

class CorporateRelationship(Base):
    """
    Parent/subsidiary/JV links between companies.
    Critical for transfer pricing (which entities are related parties).
    """
    __tablename__ = 'corporate_relationships'

    id                       = Column(Integer, primary_key=True)
    company_id               = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    related_company_id       = Column(Integer, ForeignKey('companies.id'), nullable=True)
    related_company_name     = Column(String(500))           # fallback if not in DB
    relationship_type        = Column(String(50))            # parent / subsidiary / joint_venture / associated
    ownership_pct            = Column(Float)
    country                  = Column(String(10))
    effective_from           = Column(Date)
    effective_to             = Column(Date)
    source_url               = Column(String(500))
    created_at               = Column(DateTime, default=datetime.utcnow)

    company                  = relationship('Company', back_populates='corporate_relationships', foreign_keys=[company_id])


# ─── KeyPerson ────────────────────────────────────────────────────────────────

class KeyPerson(Base):
    """
    Management team and board members.
    Useful for M&A (who to approach) and marketing (decision makers).
    """
    __tablename__ = 'key_people'

    id                       = Column(Integer, primary_key=True)
    company_id               = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    name                     = Column(String(300), nullable=False)
    title                    = Column(String(300))
    role_type                = Column(String(50))   # ceo / cfo / coo / board / managing_director
    linkedin_url             = Column(String(500))
    email                    = Column(String(300))
    nationality              = Column(String(10))
    start_date               = Column(Date)
    end_date                 = Column(Date)          # null = currently active
    source_url               = Column(String(500))
    created_at               = Column(DateTime, default=datetime.utcnow)

    company                  = relationship('Company', back_populates='key_people')


# ─── HiringSignal ─────────────────────────────────────────────────────────────

class HiringSignal(Base):
    """
    Scraped job postings snapshot — growth/decline indicator and tech stack signal.
    Useful for marketing (who has budget) and M&A (operational health).
    """
    __tablename__ = 'hiring_signals'

    id                       = Column(Integer, primary_key=True)
    company_id               = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    scraped_at               = Column(DateTime, default=datetime.utcnow, index=True)
    open_positions           = Column(Integer)
    top_departments          = Column(JSON)   # {"Engineering": 12, "Sales": 5, ...}
    tech_keywords            = Column(JSON)   # ["Python", "SAP", "AWS", ...]
    locations                = Column(JSON)   # ["Berlin", "Munich", ...]
    growth_signal            = Column(String(20))   # hiring / stable / shrinking
    source                   = Column(String(100))  # indeed / linkedin / stepstone / company_website

    company                  = relationship('Company', back_populates='hiring_signals')


# ─── NewsEvent ────────────────────────────────────────────────────────────────

class NewsEvent(Base):
    """
    Significant events scraped from news — M&A signals, funding, restructuring.
    """
    __tablename__ = 'news_events'

    id                       = Column(Integer, primary_key=True)
    company_id               = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    event_date               = Column(Date, index=True)
    event_type               = Column(String(50), index=True)
    # acquisition / merger / funding / ipo / bankruptcy / restructuring / expansion / leadership_change
    headline                 = Column(Text)
    summary                  = Column(Text)
    source_url               = Column(String(500))
    source_name              = Column(String(200))
    sentiment                = Column(String(20))   # positive / negative / neutral
    created_at               = Column(DateTime, default=datetime.utcnow)

    company                  = relationship('Company', back_populates='news_events')


# ─── Patent ───────────────────────────────────────────────────────────────────

class Patent(Base):
    __tablename__ = 'patents'

    id                       = Column(Integer, primary_key=True)
    company_id               = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    patent_number            = Column(String(200), index=True)
    title                    = Column(Text)
    abstract                 = Column(Text)
    technology_area          = Column(String(200))
    ipc_classification       = Column(String(100))   # International Patent Classification
    filing_date              = Column(Date)
    grant_date               = Column(Date)
    expiry_date              = Column(Date)
    status                   = Column(String(100))   # pending / granted / expired / withdrawn
    source                   = Column(String(50))    # DPMA / EUIPO / EPO
    source_url               = Column(String(500))
    created_at               = Column(DateTime, default=datetime.utcnow)

    company                  = relationship('Company', back_populates='patents')


# ─── DatabaseManager ──────────────────────────────────────────────────────────

class DatabaseManager:
    def __init__(self, db_url: str):
        self.engine = create_engine(db_url, pool_pre_ping=True)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)

    @contextmanager
    def session_scope(self):
        session = self.Session()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # ── Company ───────────────────────────────────────────────────────────────

    def upsert_company(self, data: dict) -> int:
        with self.session_scope() as session:
            company = None
            if data.get('handelsregister_id'):
                company = session.query(Company).filter_by(
                    handelsregister_id=data['handelsregister_id']
                ).first()
            if not company and data.get('opencorporates_id'):
                company = session.query(Company).filter_by(
                    opencorporates_id=data['opencorporates_id']
                ).first()
            if not company:
                company = session.query(Company).filter_by(name=data['name']).first()
            if company:
                for k, v in data.items():
                    if v is not None and hasattr(Company, k):
                        setattr(company, k, v)
                company.updated_at = datetime.utcnow()
            else:
                company = Company(**{k: v for k, v in data.items() if hasattr(Company, k)})
                session.add(company)
            session.flush()
            return company.id

    def save_companies(self, companies: list) -> int:
        saved = 0
        for c in companies:
            try:
                self.upsert_company(c)
                saved += 1
            except Exception as e:
                print(f"Error saving {c.get('name')}: {e}")
        return saved

    def get_company(self, company_id: int) -> dict:
        with self.session_scope() as session:
            c = session.query(Company).filter_by(id=company_id).first()
            if not c:
                return None
            result = self._row_to_dict(c)
            result['financials']   = [self._row_to_dict(f) for f in c.financials]
            result['shareholders'] = [self._row_to_dict(s) for s in c.shareholders]
            result['key_people']   = [self._row_to_dict(p) for p in c.key_people]
            result['news_events']  = [self._row_to_dict(n) for n in c.news_events]
            result['patents']      = [self._row_to_dict(p) for p in c.patents]
            result['hiring']       = [self._row_to_dict(h) for h in c.hiring_signals]
            return result

    def get_companies(self, country: str = None, limit: int = 100, offset: int = 0) -> list:
        with self.session_scope() as session:
            q = session.query(Company)
            if country:
                q = q.filter(Company.country == country)
            rows = q.order_by(Company.id).offset(offset).limit(limit).all()
            return [self._row_to_dict(c) for c in rows]

    def get_companies_pending_enrichment(self, limit: int = 100) -> list:
        with self.session_scope() as session:
            rows = session.query(Company).filter(
                Company.enrichment_status == 'pending'
            ).limit(limit).all()
            return [self._row_to_dict(c) for c in rows]

    def mark_enrichment_status(self, company_id: int, status: str):
        with self.session_scope() as session:
            session.query(Company).filter_by(id=company_id).update(
                {'enrichment_status': status, 'updated_at': datetime.utcnow()}
            )

    # ── Financials ────────────────────────────────────────────────────────────

    def upsert_financials(self, company_id: int, fiscal_year: int, data: dict):
        """Insert or update a financial record. Computes derived ratios automatically."""
        data = self._compute_ratios(data)
        with self.session_scope() as session:
            row = session.query(Financials).filter_by(
                company_id=company_id, fiscal_year=fiscal_year
            ).first()
            if row:
                for k, v in data.items():
                    if v is not None and hasattr(Financials, k):
                        setattr(row, k, v)
            else:
                row = Financials(
                    company_id=company_id, fiscal_year=fiscal_year,
                    **{k: v for k, v in data.items() if hasattr(Financials, k)}
                )
                session.add(row)

    @staticmethod
    def _compute_ratios(d: dict) -> dict:
        """Fill in derived ratio fields from raw inputs where possible."""
        def safe_div(a, b):
            return round(a / b, 4) if a and b and b != 0 else None

        rev = d.get('revenue')
        ni  = d.get('net_income')
        eq  = d.get('total_equity')
        ta  = d.get('total_assets')
        gp  = d.get('gross_profit') or (
            (rev - d['cost_of_goods_sold']) if rev and d.get('cost_of_goods_sold') else None
        )
        ebit    = d.get('ebit')
        dep_am  = (d.get('depreciation') or 0) + (d.get('amortization') or 0)
        ebitda  = d.get('ebitda') or ((ebit + dep_am) if ebit and dep_am else None)
        emp     = d.get('employees')
        ltd     = d.get('long_term_debt') or 0
        std     = d.get('short_term_debt') or 0
        cash    = d.get('cash') or 0
        net_debt = (ltd + std - cash) if (ltd or std) else None

        updates = {
            'gross_profit':        gp,
            'gross_margin_pct':    safe_div(gp, rev) and round(gp / rev * 100, 2) if gp and rev else None,
            'ebitda':              ebitda,
            'ebitda_margin_pct':   round(ebitda / rev * 100, 2) if ebitda and rev else None,
            'ebit_margin_pct':     round(ebit / rev * 100, 2) if ebit and rev else None,
            'net_margin_pct':      round(ni / rev * 100, 2) if ni and rev else None,
            'revenue_per_employee':round(rev / emp, 0) if rev and emp else None,
            'roe':                 round(ni / eq * 100, 2) if ni and eq else None,
            'roa':                 round(ni / ta * 100, 2) if ni and ta else None,
            'debt_to_equity':      safe_div(ltd + std, eq) if eq else None,
            'debt_to_ebitda':      safe_div(ltd + std, ebitda) if ebitda else None,
            'net_debt':            net_debt,
            'free_cash_flow': (
                d['operating_cash_flow'] - d['capex']
                if d.get('operating_cash_flow') and d.get('capex') else None
            ),
        }
        return {**d, **{k: v for k, v in updates.items() if v is not None}}

    # ── People / Ownership / Events ───────────────────────────────────────────

    def upsert_person(self, company_id: int, data: dict):
        with self.session_scope() as session:
            row = session.query(KeyPerson).filter_by(
                company_id=company_id, name=data['name']
            ).first()
            if row:
                for k, v in data.items():
                    if v is not None and hasattr(KeyPerson, k):
                        setattr(row, k, v)
            else:
                session.add(KeyPerson(
                    company_id=company_id,
                    **{k: v for k, v in data.items() if hasattr(KeyPerson, k)}
                ))

    def upsert_shareholder(self, company_id: int, data: dict):
        with self.session_scope() as session:
            row = session.query(Shareholder).filter_by(
                company_id=company_id, name=data['name']
            ).first()
            if row:
                for k, v in data.items():
                    if v is not None and hasattr(Shareholder, k):
                        setattr(row, k, v)
            else:
                session.add(Shareholder(
                    company_id=company_id,
                    **{k: v for k, v in data.items() if hasattr(Shareholder, k)}
                ))

    def add_news_event(self, company_id: int, data: dict):
        with self.session_scope() as session:
            session.add(NewsEvent(
                company_id=company_id,
                **{k: v for k, v in data.items() if hasattr(NewsEvent, k)}
            ))

    def upsert_hiring_signal(self, company_id: int, data: dict):
        with self.session_scope() as session:
            session.add(HiringSignal(
                company_id=company_id,
                **{k: v for k, v in data.items() if hasattr(HiringSignal, k)}
            ))

    def add_corporate_relationship(self, company_id: int, data: dict):
        with self.session_scope() as session:
            session.add(CorporateRelationship(
                company_id=company_id,
                **{k: v for k, v in data.items() if hasattr(CorporateRelationship, k)}
            ))

    # ── Stats ─────────────────────────────────────────────────────────────────

    def get_stats(self) -> dict:
        with self.session_scope() as session:
            return {
                'total_companies':   session.query(Company).count(),
                'enriched':          session.query(Company).filter_by(enrichment_status='done').count(),
                'pending':           session.query(Company).filter_by(enrichment_status='pending').count(),
                'with_financials':   session.query(Financials).distinct(Financials.company_id).count(),
                'total_financials':  session.query(Financials).count(),
                'total_people':      session.query(KeyPerson).count(),
                'total_shareholders':session.query(Shareholder).count(),
                'total_events':      session.query(NewsEvent).count(),
                'total_patents':     session.query(Patent).count(),
                'hiring_signals':    session.query(HiringSignal).count(),
            }

    # ── Legacy compat ─────────────────────────────────────────────────────────

    def upsert_report(self, company_id: int, year: int, data: dict):
        """Alias kept for backward compatibility with old pipeline code."""
        self.upsert_financials(company_id, year, data)

    # ── Internal ──────────────────────────────────────────────────────────────

    @staticmethod
    def _row_to_dict(row) -> dict:
        return {col.name: getattr(row, col.name) for col in row.__table__.columns}
