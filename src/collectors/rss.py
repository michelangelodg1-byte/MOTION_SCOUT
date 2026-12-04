from __future__ import annotations

import logging
from typing import Iterable

import feedparser
import httpx

from src.models import RawJobCandidate

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def _matches_keywords(text: str, keywords: Iterable[str]) -> bool:
    if not keywords:
        return True
    lowered = text.lower()
    return any(kw.lower() in lowered for kw in keywords)


def collect_rss(
    feeds: list[dict],
    keywords: list[str] | None = None,
    timeout: float = 15.0,
) -> list[RawJobCandidate]:
    """Legge feed RSS di job board creative e remote."""
    candidates: list[RawJobCandidate] = []
    keywords = keywords or []

    with httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
        follow_redirects=True,
    ) as client:
        for feed_cfg in feeds:
            if not feed_cfg.get("enabled", True):
                continue

            name = feed_cfg.get("name", feed_cfg["url"])
            url = feed_cfg["url"]
            max_items = int(feed_cfg.get("max_items", 20))

            try:
                resp = client.get(url)
                resp.raise_for_status()
                parsed = feedparser.parse(resp.text)
            except Exception as exc:
                logger.warning("Errore RSS '%s': %s", name, exc)
                continue

            added = 0
            for entry in parsed.entries[:max_items]:
                link = getattr(entry, "link", "").strip()
                title = getattr(entry, "title", "").strip()
                summary = getattr(entry, "summary", "").strip()

                if not link:
                    continue

                if keywords and not _matches_keywords(f"{title} {summary[:400]}", keywords):
                    continue

                candidates.append(
                    RawJobCandidate(
                        url=link,
                        title=title,
                        snippet=summary[:1500],
                        source_name=f"RSS: {name}",
                        source_type="rss",
                    )
                )
                added += 1

            logger.info("RSS '%s': %d offerte candidate raccolte", name, added)

    return candidates
