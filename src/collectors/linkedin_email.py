from __future__ import annotations

import email
import imaplib
import logging
import re
from datetime import date, timedelta
from email.header import decode_header

from bs4 import BeautifulSoup

from src.models import RawJobCandidate

logger = logging.getLogger(__name__)

LINKEDIN_JOB_ID_RE = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(\d+)", re.IGNORECASE)


def _decode_mime(value: str | None) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    decoded: list[str] = []
    for chunk, charset in parts:
        if isinstance(chunk, bytes):
            decoded.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(chunk)
    return "".join(decoded)


def _extract_html_from_message(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace")
    else:
        if msg.get_content_type() == "text/html":
            payload = msg.get_payload(decode=True)
            if payload:
                charset = msg.get_content_charset() or "utf-8"
                return payload.decode(charset, errors="replace")
    return ""


def _parse_linkedin_alert_html(html: str, subject: str) -> list[RawJobCandidate]:
    """Estrae i singoli annunci di lavoro da una mail di LinkedIn Job Alerts."""
    soup = BeautifulSoup(html, "html.parser")
    by_job_id: dict[str, dict[str, str]] = {}

    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        match = LINKEDIN_JOB_ID_RE.search(href)
        if not match:
            continue

        job_id = match.group(1)
        clean_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
        anchor_text = " ".join(anchor.get_text(" ", strip=True).split())

        # Cerca il blocco contenitore (<tr> o <td>) per recuperare azienda, luogo e dettagli
        container = anchor.find_parent("tr") or anchor.find_parent("td") or anchor.parent
        card_text = (
            " ".join(container.get_text(" | ", strip=True).split())
            if container is not None
            else anchor_text
        )

        entry = by_job_id.setdefault(
            job_id,
            {"url": clean_url, "title": "", "card_text": ""},
        )
        # Preferisci il testo link più descrittivo come titolo (evita bottoni tipo "Visualizza offerta")
        if (
            anchor_text
            and len(anchor_text) > len(entry["title"])
            and anchor_text.lower() not in ("view job", "apply", "apply now", "visualizza offerta", "candidati")
        ):
            entry["title"] = anchor_text[:180]
        if len(card_text) > len(entry["card_text"]):
            entry["card_text"] = card_text[:900]

    candidates: list[RawJobCandidate] = []
    for info in by_job_id.values():
        title = info["title"] or "Offerta LinkedIn"
        snippet = (
            f"Oggetto alert LinkedIn: {subject}\n"
            f"Dettagli estratti dalla mail LinkedIn Job Alert:\n{info['card_text']}"
        )
        candidates.append(
            RawJobCandidate(
                url=info["url"],
                title=title,
                company="",
                snippet=snippet,
                source_name="LinkedIn Job Alert (Email)",
                source_type="email",
            )
        )
    return candidates


def collect_linkedin_emails(
    imap_host: str,
    email_address: str,
    app_password: str,
    days_back: int = 3,
    folder: str = "INBOX",
) -> list[RawJobCandidate]:
    """Legge via IMAP le email recenti di LinkedIn Job Alerts ed estrae le offerte."""
    if not email_address or not app_password:
        return []

    candidates: list[RawJobCandidate] = []
    since_date = (date.today() - timedelta(days=days_back)).strftime("%d-%b-%Y")

    try:
        with imaplib.IMAP4_SSL(imap_host) as mail:
            mail.login(email_address, app_password)
            mail.select(folder, readonly=True)

            # Cerca email da LinkedIn Job Alerts negli ultimi N giorni
            status, data = mail.search(
                None,
                f'(SINCE "{since_date}" FROM "linkedin.com")',
            )
            if status != "OK" or not data or not data[0]:
                logger.info("LinkedIn Email: nessuna mail trovata negli ultimi %d giorni.", days_back)
                return []

            msg_ids = data[0].split()
            logger.info("LinkedIn Email: trovate %d email da LinkedIn da controllare.", len(msg_ids))

            for msg_id in reversed(msg_ids[-20:]):
                st, msg_data = mail.fetch(msg_id, "(RFC822)")
                if st != "OK" or not msg_data:
                    continue
                raw_bytes = msg_data[0][1]
                if not isinstance(raw_bytes, bytes):
                    continue

                msg = email.message_from_bytes(raw_bytes)
                sender = _decode_mime(msg.get("From", "")).lower()
                subject = _decode_mime(msg.get("Subject", ""))

                # Filtra solo le email di Job Alerts (ignora messaggi privati, inviti, news)
                if not any(
                    k in sender
                    for k in ("jobalerts-noreply@linkedin.com", "jobs-noreply@linkedin.com", "jobs-listings@linkedin.com")
                ):
                    continue

                html = _extract_html_from_message(msg)
                if not html:
                    continue

                extracted = _parse_linkedin_alert_html(html, subject)
                candidates.extend(extracted)

        logger.info("LinkedIn Email: %d offerte estratte dalle mail Job Alerts.", len(candidates))
    except Exception as exc:
        logger.warning("Errore lettura LinkedIn Email (IMAP): %s", exc)

    return candidates
