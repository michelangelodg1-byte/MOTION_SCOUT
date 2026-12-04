from __future__ import annotations

import json
import logging
from pathlib import Path

import gspread
from google.oauth2.service_account import Credentials

from src.models import JobRecord
from src.storage import normalize_url

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

HEADERS = [
    "Data Trovato",
    "Stato",
    "Match",
    "Ruolo",
    "Azienda",
    "Contratto",
    "Modalità",
    "Area",
    "Luogo",
    "Livello",
    "Software",
    "Compenso",
    "Sintesi",
    "Link",
    "Fonte",
    "Note",
]


class GoogleSheetsClient:
    """Gestisce lettura (deduplicazione) e scrittura delle offerte Motion Design su Google Sheets."""

    def __init__(
        self,
        sheet_id: str,
        worksheet_name: str = "Offerte",
        service_account_json: str | None = None,
        service_account_file: str | None = None,
    ) -> None:
        creds = self._build_credentials(service_account_json, service_account_file)
        gc = gspread.authorize(creds)
        self.spreadsheet = gc.open_by_key(sheet_id)
        self.worksheet = self._get_or_create_worksheet(worksheet_name)

    @staticmethod
    def _build_credentials(
        service_account_json: str | None,
        service_account_file: str | None,
    ) -> Credentials:
        if service_account_json and service_account_json.strip():
            info = json.loads(service_account_json)
            return Credentials.from_service_account_info(info, scopes=SCOPES)
        if service_account_file and Path(service_account_file).exists():
            return Credentials.from_service_account_file(service_account_file, scopes=SCOPES)
        raise ValueError(
            "Credenziali Google Sheets mancanti: imposta GOOGLE_SERVICE_ACCOUNT_FILE o GOOGLE_SERVICE_ACCOUNT_JSON."
        )

    def _get_or_create_worksheet(self, name: str) -> gspread.Worksheet:
        try:
            ws = self.spreadsheet.worksheet(name)
        except gspread.WorksheetNotFound:
            ws = self.spreadsheet.add_worksheet(title=name, rows=1000, cols=len(HEADERS))
            ws.append_row(HEADERS, value_input_option="USER_ENTERED")
            return ws

        existing_headers = ws.row_values(1)
        if not existing_headers:
            ws.append_row(HEADERS, value_input_option="USER_ENTERED")
        return ws

    def get_existing_urls(self) -> set[str]:
        """Restituisce gli URL già presenti nella colonna 'Link' per evitare duplicati."""
        try:
            link_col_index = HEADERS.index("Link") + 1
            values = self.worksheet.col_values(link_col_index)
            return {normalize_url(v) for v in values[1:] if v and v.startswith("http")}
        except Exception as exc:
            logger.warning("Impossibile leggere gli URL da Google Sheets: %s", exc)
            return set()

    def append_jobs(self, records: list[JobRecord]) -> int:
        if not records:
            return 0

        rows = []
        for rec in records:
            a = rec.analysis
            rows.append(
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
                    "",
                ]
            )

        self.worksheet.append_rows(rows, value_input_option="USER_ENTERED")
        logger.info("Aggiunte %d righe su Google Sheets.", len(rows))
        return len(rows)
