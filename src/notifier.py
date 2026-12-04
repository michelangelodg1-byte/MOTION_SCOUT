from __future__ import annotations

import html
import logging
import time

import httpx

from src.models import JobRecord

logger = logging.getLogger(__name__)

AREA_EMOJI = {
    "Italia": "🇮🇹",
    "Europa": "🇪🇺",
    "Worldwide Remote": "🌍",
    "Extra-EU": "🌐",
}


class TelegramNotifier:
    """Invia le offerte di lavoro Motion Design formattate su Telegram."""

    def __init__(self, bot_token: str, chat_id: str) -> None:
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.api_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"

    @staticmethod
    def format_record(record: JobRecord) -> str:
        a = record.analysis
        flag = AREA_EMOJI.get(a.area, "💼")
        return (
            f"{flag} <b>{html.escape(a.role)}</b>\n"
            f"🏢 <b>Azienda:</b> {html.escape(a.company)}\n"
            f"⭐ <b>Match:</b> {a.score}/10 | 💼 {html.escape(a.contract_type)} | 🏠 {html.escape(a.work_mode)}\n"
            f"📍 <b>Luogo:</b> {html.escape(a.location)} | 🎯 <b>Livello:</b> {html.escape(a.seniority)}\n"
            f"🛠️ <b>Software:</b> {html.escape(a.software_stack)}\n"
            f"💰 <b>Compenso:</b> {html.escape(a.compensation)}\n\n"
            f"📝 {html.escape(a.summary)}\n\n"
            f"🔗 <a href=\"{html.escape(record.url, quote=True)}\">Apri offerta / candidati</a>"
        )

    def send_jobs(self, records: list[JobRecord]) -> int:
        if not records:
            return 0

        sent = 0
        with httpx.Client(timeout=15.0) as client:
            for rec in records:
                text = self.format_record(rec)
                try:
                    resp = client.post(
                        self.api_url,
                        json={
                            "chat_id": self.chat_id,
                            "text": text,
                            "parse_mode": "HTML",
                            "disable_web_page_preview": True,
                        },
                    )
                    resp.raise_for_status()
                    sent += 1
                    time.sleep(0.5)
                except Exception as exc:
                    logger.warning("Errore invio Telegram per %s: %s", rec.url, exc)

        logger.info("Inviate %d notifiche su Telegram.", sent)
        return sent
