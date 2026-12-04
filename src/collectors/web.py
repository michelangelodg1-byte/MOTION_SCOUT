from __future__ import annotations

import logging
from urllib.parse import urljoin, urlparse

import httpx
import trafilatura
from bs4 import BeautifulSoup

from src.models import RawJobCandidate

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

SKIP_EXTENSIONS = (
    ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp",
    ".mp4", ".mp3", ".zip", ".css", ".js",
)


def _is_valid_http_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False
    return not any(parsed.path.lower().endswith(ext) for ext in SKIP_EXTENSIONS)


def collect_web_pages(
    pages: list[dict],
    keywords: list[str] | None = None,
    timeout: float = 15.0,
) -> list[RawJobCandidate]:
    """Visita pagine Careers di studi creativi / job board ed estrae i link rilevanti."""
    candidates: list[RawJobCandidate] = []
    keywords = [k.lower() for k in (keywords or [])]

    with httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
        follow_redirects=True,
    ) as client:
        for page_cfg in pages:
            if not page_cfg.get("enabled", True):
                continue

            name = page_cfg.get("name", page_cfg["url"])
            base_url = page_cfg["url"]
            max_links = int(page_cfg.get("max_links", 10))

            try:
                resp = client.get(base_url)
                resp.raise_for_status()
            except Exception as exc:
                logger.warning("Errore pagina web '%s': %s", name, exc)
                continue

            soup = BeautifulSoup(resp.text, "html.parser")
            seen_on_page: set[str] = set()
            added = 0

            for anchor in soup.find_all("a", href=True):
                raw_href = anchor["href"].strip()
                if not raw_href or raw_href.startswith(("#", "mailto:", "tel:", "javascript:")):
                    continue

                full_url = urljoin(base_url, raw_href).split("#")[0]
                if not _is_valid_http_url(full_url) or full_url in seen_on_page:
                    continue

                anchor_text = " ".join(anchor.get_text(" ", strip=True).split())
                combined = f"{anchor_text} {full_url}".lower()
                if keywords and not any(kw in combined for kw in keywords):
                    continue

                seen_on_page.add(full_url)
                candidates.append(
                    RawJobCandidate(
                        url=full_url,
                        title=anchor_text[:200] or name,
                        source_name=f"Web: {name}",
                        source_type="web",
                    )
                )
                added += 1
                if added >= max_links:
                    break

            logger.info("Web '%s': %d link candidati estratti", name, added)

    return candidates


def fetch_page_text(url: str, timeout: float = 15.0, max_chars: int = 8000) -> str:
    """Scarica la pagina dell'offerta ed estrae il testo pulito."""
    try:
        with httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            follow_redirects=True,
        ) as client:
            resp = client.get(url)
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "").lower()
            if "text/html" not in content_type and "application/xhtml" not in content_type:
                return ""
            html = resp.text
    except Exception as exc:
        logger.debug("Impossibile scaricare %s: %s", url, exc)
        return ""

    extracted = trafilatura.extract(html, include_comments=False, include_tables=True, no_fallback=False)
    if extracted and len(extracted.strip()) > 120:
        return extracted.strip()[:max_chars]

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
        tag.decompose()
    return " ".join(soup.get_text(" ", strip=True).split())[:max_chars]
