from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

from src.analyzer import GeminiJobAnalyzer
from src.collectors import (
    collect_linkedin_emails,
    collect_remote_apis,
    collect_rss,
    collect_search,
    collect_web_pages,
    fetch_page_text,
)
from src.models import JobRecord, RawJobCandidate
from src.notifier import TelegramNotifier
from src.sheets import GoogleSheetsClient
from src.storage import LocalStorage, normalize_url

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )
    for noisy in ("httpx", "httpcore", "primp", "ddgs"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def load_sources(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def deduplicate_candidates(
    candidates: list[RawJobCandidate], seen_urls: set[str]
) -> list[RawJobCandidate]:
    unique: list[RawJobCandidate] = []
    batch_seen: set[str] = set()
    for c in candidates:
        norm = normalize_url(c.url)
        if norm in seen_urls or norm in batch_seen:
            continue
        batch_seen.add(norm)
        unique.append(c)
    return unique


def run(args: argparse.Namespace) -> None:
    load_dotenv(ROOT_DIR / ".env")
    setup_logging(verbose=args.verbose)
    logger = logging.getLogger("motion_scout")

    sources = load_sources(CONFIG_DIR / "sources.yaml")
    profile_text = (CONFIG_DIR / "my_profile.txt").read_text(encoding="utf-8").strip()
    keywords = sources.get("pre_filter_keywords", [])

    storage = LocalStorage(DATA_DIR)
    seen_urls = storage.load_seen_urls()

    # Inizializza Google Sheets se configurato
    sheets_client: GoogleSheetsClient | None = None
    sheet_id = os.getenv("GOOGLE_SHEET_ID", "").strip()
    if sheet_id and not args.dry_run and not args.collect_only:
        try:
            sheets_client = GoogleSheetsClient(
                sheet_id=sheet_id,
                worksheet_name=os.getenv("GOOGLE_SHEET_WORKSHEET", "Offerte"),
                service_account_json=os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON"),
                service_account_file=os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE"),
            )
            sheet_urls = sheets_client.get_existing_urls()
            seen_urls.update(sheet_urls)
            logger.info("Google Sheets connesso (%d URL già in archivio).", len(sheet_urls))
        except Exception as exc:
            logger.warning("Google Sheets non disponibile, proseguo senza: %s", exc)

    # 1. RACCOLTA CANDIDATI
    logger.info("=== FASE 1: Raccolta offerte Motion Design ===")
    raw_candidates: list[RawJobCandidate] = []
    if not args.skip_email:
        imap_email = os.getenv("LINKEDIN_IMAP_EMAIL", "").strip()
        imap_pass = os.getenv("LINKEDIN_IMAP_PASSWORD", "").strip()
        imap_host = os.getenv("LINKEDIN_IMAP_HOST", "imap.gmail.com").strip()
        imap_days = int(os.getenv("LINKEDIN_IMAP_DAYS", "3"))
        if imap_email and imap_pass:
            raw_candidates.extend(
                collect_linkedin_emails(
                    imap_host=imap_host,
                    email_address=imap_email,
                    app_password=imap_pass,
                    days_back=imap_days,
                )
            )
    if not args.skip_apis:
        raw_candidates.extend(
            collect_remote_apis(sources.get("remote_apis", []), keywords=keywords)
        )
    if not args.skip_rss:
        raw_candidates.extend(collect_rss(sources.get("rss_feeds", []), keywords=keywords))
    if not args.skip_search:
        raw_candidates.extend(collect_search(sources.get("search_queries", [])))
    if not args.skip_web:
        raw_candidates.extend(
            collect_web_pages(sources.get("web_pages", []), keywords=keywords)
        )

    candidates = deduplicate_candidates(raw_candidates, seen_urls)
    logger.info(
        "Totale offerte trovate: %d | Nuove da analizzare: %d",
        len(raw_candidates),
        len(candidates),
    )

    if args.collect_only:
        print("\n--- ANTEPRIMA OFFERTE RACCOLTE (--collect-only) ---")
        limit = args.limit or 20
        for i, c in enumerate(candidates[:limit], start=1):
            comp = f" ({c.company})" if c.company else ""
            print(f"{i:2d}. [{c.source_name}] {c.title}{comp}\n    {c.url}")
        return

    # 2. ANALISI AI CON GEMINI
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        logger.error("GEMINI_API_KEY mancante! Impostala nel file .env.")
        return

    max_items = args.limit or int(os.getenv("MAX_ITEMS_PER_RUN", "25"))
    min_score = int(os.getenv("MIN_SCORE", "6"))
    model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    analyzer = GeminiJobAnalyzer(
        api_key=gemini_key,
        profile_text=profile_text,
        model=model_name,
    )

    logger.info(
        "=== FASE 2: Analisi AI con %s (max %d offerte, soglia score >= %d) ===",
        model_name,
        max_items,
        min_score,
    )
    accepted: list[JobRecord] = []

    for idx, candidate in enumerate(candidates[:max_items], start=1):
        logger.info("[%d/%d] Analizzo: %s", idx, min(len(candidates), max_items), candidate.url)
        # Se arriva da API JSON o da email LinkedIn ha già i dettagli puliti, evita scraping inutile
        if candidate.source_type in ("api", "email") and len(candidate.snippet) > 60:
            page_text = candidate.snippet
        else:
            page_text = fetch_page_text(candidate.url)

        analysis = analyzer.analyze(candidate, page_text)
        seen_urls.add(normalize_url(candidate.url))

        if analysis is None:
            logger.info("   -> Saltato (contenuto insufficiente o errore AI)")
            continue

        if analysis.is_relevant and analysis.score >= min_score:
            logger.info(
                "   -> APPROVATO [%d/10] (%s | %s) %s @ %s",
                analysis.score,
                analysis.contract_type,
                analysis.work_mode,
                analysis.role,
                analysis.company,
            )
            accepted.append(
                JobRecord(
                    url=candidate.url,
                    source_name=candidate.source_name,
                    analysis=analysis,
                )
            )
        else:
            logger.info(
                "   -> Scartato [%d/10]: %s",
                analysis.score,
                analysis.reason_if_rejected or "Punteggio sotto soglia",
            )

    accepted.sort(key=lambda r: r.analysis.score, reverse=True)
    storage.save_last_run(accepted)
    if not args.dry_run:
        storage.save_seen_urls(seen_urls)
        storage.append_csv(accepted)

    logger.info("=== FASE 3: Salvataggio e Notifiche (%d offerte trovate) ===", len(accepted))

    if args.dry_run:
        print("\n--- RISULTATI (--dry-run, nessun invio effettuato) ---")
        for rec in accepted:
            a = rec.analysis
            print(
                f"- [{a.score}/10] [{a.contract_type} | {a.work_mode}] {a.role} @ {a.company}\n"
                f"  Luogo: {a.location} | Software: {a.software_stack} | Compenso: {a.compensation}\n"
                f"  {a.summary}\n  {rec.url}\n"
            )
        return

    if sheets_client and accepted:
        sheets_client.append_jobs(accepted)

    tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if tg_token and tg_chat and accepted:
        notifier = TelegramNotifier(bot_token=tg_token, chat_id=tg_chat)
        notifier.send_jobs(accepted)
    elif accepted:
        logger.info("Telegram non configurato: trovi le offerte in data/last_run.json e data/offerte.csv.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="MOTION_SCOUT - Scanner automatico di offerte di lavoro e freelance per Motion Designer"
    )
    parser.add_argument("--collect-only", action="store_true", help="Raccoglie solo i link senza usare AI.")
    parser.add_argument("--dry-run", action="store_true", help="Analizza con AI ma non invia su Telegram.")
    parser.add_argument("--limit", type=int, default=0, help="Limita il numero di offerte analizzate.")
    parser.add_argument("--skip-email", action="store_true", help="Salta la lettura delle email LinkedIn Job Alerts.")
    parser.add_argument("--skip-apis", action="store_true", help="Salta le API job board remote.")
    parser.add_argument("--skip-rss", action="store_true", help="Salta i feed RSS.")
    parser.add_argument("--skip-search", action="store_true", help="Salta le ricerche web/ATS.")
    parser.add_argument("--skip-web", action="store_true", help="Salta le pagine web dirette.")
    parser.add_argument("--verbose", action="store_true", help="Log dettagliati.")
    return parser.parse_args()


if __name__ == "__main__":
    run(parse_args())
