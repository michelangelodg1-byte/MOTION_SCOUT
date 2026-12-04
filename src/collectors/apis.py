from __future__ import annotations

import logging
import re
from typing import Iterable

import httpx

from src.models import RawJobCandidate

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def _strip_html(raw: str) -> str:
    return re.sub(r"<[^>]+>", " ", raw or "")


def _matches_keywords(text: str, keywords: Iterable[str]) -> bool:
    if not keywords:
        return True
    lowered = text.lower()
    return any(kw.lower() in lowered for kw in keywords)


def collect_remote_apis(
    apis: list[dict],
    keywords: list[str] | None = None,
    timeout: float = 15.0,
) -> list[RawJobCandidate]:
    """Interroga API JSON pubbliche e gratuite di job board remote (es. Remotive, Arbeitnow)."""
    candidates: list[RawJobCandidate] = []
    keywords = keywords or []

    with httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
        follow_redirects=True,
    ) as client:
        for api_cfg in apis:
            if not api_cfg.get("enabled", True):
                continue

            name = api_cfg.get("name", api_cfg["url"])
            api_type = api_cfg.get("type", "").lower()
            url = api_cfg["url"]

            try:
                resp = client.get(url)
                resp.raise_for_status()
                payload = resp.json()
            except Exception as exc:
                logger.warning("Errore API '%s': %s", name, exc)
                continue

            items = []
            if api_type == "remotive":
                items = payload.get("jobs", [])
            elif api_type == "arbeitnow":
                items = payload.get("data", [])
            elif isinstance(payload, list):
                items = payload

            added = 0
            for item in items:
                job_url = (item.get("url") or "").strip()
                title = (item.get("title") or "").strip()
                company = (item.get("company_name") or item.get("company") or "").strip()
                desc = " ".join(_strip_html(item.get("description") or "").split())
                location = (
                    item.get("candidate_required_location")
                    or item.get("location")
                    or ""
                ).strip()

                if not job_url or not title:
                    continue

                # Pre-filtro su titolo + tag + prime 300 char di descrizione
                tags = " ".join(item.get("tags") or []) if isinstance(item.get("tags"), list) else ""
                check_text = f"{title} {tags}"
                if keywords and not _matches_keywords(check_text, keywords):
                    continue

                snippet = f"Azienda: {company} | Luogo: {location}\n{desc[:2500]}"
                candidates.append(
                    RawJobCandidate(
                        url=job_url,
                        title=title,
                        company=company,
                        snippet=snippet,
                        source_name=f"API: {name}",
                        source_type="api",
                    )
                )
                added += 1

            logger.info("API '%s': %d offerte candidate raccolte", name, added)

    return candidates
