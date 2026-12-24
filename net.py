"""One shared HTTP session for everything PCTX fetches.

Reuses connections (much faster when one game needs a dozen requests to the
same hosts) and retries the failures that are usually gone a second later:
dropped connections, timeouts while connecting, and 429/5xx answers, with a
short back-off that respects Retry-After. Only GET/HEAD are retried, never a
POST, so nothing is ever submitted twice."""
import threading

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = "PCTX (PCSX2 companion app; github.com/DahSidiAbdallah/PCTX)"
DEFAULT_TIMEOUT = 20

_local = threading.local()


def _retry() -> Retry:
    return Retry(total=3, connect=3, read=2, status=3, backoff_factor=0.6,
                 status_forcelist=(429, 500, 502, 503, 504), allowed_methods=frozenset({"GET", "HEAD"}),
                 respect_retry_after_header=True, raise_on_status=False)


def session() -> requests.Session:
    """A session per thread (requests' sessions aren't guaranteed thread-safe)."""
    s = getattr(_local, "session", None)
    if s is None:
        s = requests.Session()
        adapter = HTTPAdapter(max_retries=_retry(), pool_connections=8, pool_maxsize=8)
        s.mount("https://", adapter)
        s.mount("http://", adapter)
        s.headers["User-Agent"] = USER_AGENT
        _local.session = s
    return s


def get(url: str, **kw) -> requests.Response:
    kw.setdefault("timeout", DEFAULT_TIMEOUT)
    return session().get(url, **kw)


def head(url: str, **kw) -> requests.Response:
    kw.setdefault("timeout", DEFAULT_TIMEOUT)
    return session().head(url, **kw)
