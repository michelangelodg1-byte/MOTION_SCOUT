from __future__ import annotations

import logging
import time

from ddgs import DDGS

from src.models import RawJobCandidate

logger = logging.getLogger(__name__)


def collect_search(queries: list[dict], delay_seconds: float = 1.5) -> list[RawJobCandidate]:
    """Esegue ricerche web e ATS gratuite tramite ddgs."""
    candidates: list[RawJobCandidate] = []

    for q_cfg in queries:
        if not q_cfg.get("enabled", True):
            continue

        name = q_cfg.get("name", q_cfg["query"])
        query = q_cfg["query"]
        region = q_cfg.get("region", "uk-en")
        timelimit = q_cfg.get("timelimit", "m")
        max_results = int(q_cfg.get("max_results", 8))

        try:
            with DDGS() as ddgs:
                results = list(
                    ddgs.text(
                        query,
                        region=region,
                        timelimit=timelimit,
                        max_results=max_results,
                    )
                )
        except Exception as exc:
            logger.warning("Errore ricerca '%s': %s", name, exc)
            continue

        added = 0
        for item in results:
            url = (item.get("href") or item.get("link") or "").strip()
            title = (item.get("title") or "").strip()
            snippet = (item.get("body") or item.get("snippet") or "").strip()
            if not url:
                continue

            candidates.append(
                RawJobCandidate(
                    url=url,
                    title=title,
                    snippet=snippet[:600],
                    source_name=f"Search: {name}",
                    source_type="search",
                )
            )
            added += 1

        logger.info("Search '%s': %d candidati raccolti", name, added)
        if delay_seconds > 0:
            time.sleep(delay_seconds)

    return candidates
