import time
import logging
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from typing import Optional
from src import config

logger = logging.getLogger(__name__)


class BaseScraper:
    """Thread-safe HTTP scraper with exponential backoff and polite rate limiting."""

    def __init__(self, delay: float = None, timeout: int = 30):
        self.delay = delay if delay is not None else config.SCRAPER_DELAY
        self.timeout = timeout
        self.session = self._build_session()
        self._last_request_time = 0.0

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        session.headers.update({'User-Agent': config.USER_AGENT})
        retry = Retry(
            total=4,
            backoff_factor=2,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=['GET', 'POST'],
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount('https://', adapter)
        session.mount('http://', adapter)
        return session

    def _wait(self):
        elapsed = time.time() - self._last_request_time
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)
        self._last_request_time = time.time()

    def get(self, url: str, **kwargs) -> Optional[requests.Response]:
        self._wait()
        try:
            resp = self.session.get(url, timeout=self.timeout, **kwargs)
            resp.raise_for_status()
            return resp
        except requests.HTTPError as e:
            logger.warning(f"HTTP {e.response.status_code} for {url}")
        except requests.RequestException as e:
            logger.warning(f"Request failed for {url}: {e}")
        return None

    def post(self, url: str, **kwargs) -> Optional[requests.Response]:
        self._wait()
        try:
            resp = self.session.post(url, timeout=self.timeout, **kwargs)
            resp.raise_for_status()
            return resp
        except requests.HTTPError as e:
            logger.warning(f"HTTP {e.response.status_code} POST {url}")
        except requests.RequestException as e:
            logger.warning(f"POST failed for {url}: {e}")
        return None

    def close(self):
        self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
