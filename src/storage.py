from __future__ import annotations

import csv
import json
from pathlib import Path
from urllib.parse import urlparse, urlunparse

from src.models import JobRecord


def normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, "", parsed.query, ""))


CSV_HEADERS = [
    "Data Trovato",
    "Stato",
    "Score",
    "Ruolo",
    "Azienda",
    "Contratto",
    "Modalita",
    "Area",
    "Luogo",
    "Seniority",
    "Software",
    "Compenso",
    "Sintesi",
    "Link",
    "Fonte",
]


class LocalStorage:
    """Gestisce cache URL già visti, ultimo run JSON e storico CSV apribile in Excel."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.seen_file = self.data_dir / "seen_urls.json"
        self.last_run_file = self.data_dir / "last_run.json"
        self.csv_file = self.data_dir / "offerte.csv"

    def load_seen_urls(self) -> set[str]:
        if not self.seen_file.exists():
            return set()
        try:
            data = json.loads(self.seen_file.read_text(encoding="utf-8"))
            return {normalize_url(u) for u in data if isinstance(u, str)}
        except Exception:
            return set()

    def save_seen_urls(self, urls: set[str]) -> None:
        self.seen_file.write_text(
            json.dumps(sorted(urls), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def save_last_run(self, records: list[JobRecord]) -> None:
        payload = [r.model_dump() for r in records]
        self.last_run_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def append_csv(self, records: list[JobRecord]) -> None:
        if not records:
            return
        file_exists = self.csv_file.exists()
        with self.csv_file.open("a", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(CSV_HEADERS)
            for rec in records:
                a = rec.analysis
                writer.writerow(
                    [
                        rec.found_at,
                        "Nuovo",
                        a.score,
                        a.role,
                        a.company,
                        a.contract_type,
                        a.work_mode,
                        a.area,
                        a.location,
                        a.seniority,
                        a.software_stack,
                        a.compensation,
                        a.summary,
                        rec.url,
                        rec.source_name,
                    ]
                )
