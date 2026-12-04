from __future__ import annotations

import logging
import time
from datetime import date

from google import genai
from google.genai import types

from src.models import JobAnalysis, RawJobCandidate

logger = logging.getLogger(__name__)


class GeminiJobAnalyzer:
    """Analizza annunci di lavoro/freelance per Motion Designer usando Gemini API."""

    def __init__(
        self,
        api_key: str,
        profile_text: str,
        model: str = "gemini-3.5-flash-lite",
        request_delay: float = 4.5,
    ) -> None:
        self.client = genai.Client(api_key=api_key)
        self.profile_text = profile_text
        self.model = model
        self.request_delay = request_delay

    def analyze(self, candidate: RawJobCandidate, page_text: str) -> JobAnalysis | None:
        today_str = date.today().isoformat()
        content = page_text.strip() or f"{candidate.title}\n{candidate.snippet}".strip()
        if len(content) < 40:
            return None

        prompt = f"""Data di oggi: {today_str}

PROFILO DEL CANDIDATO:
{self.profile_text}

ANNUNCIO DA ANALIZZARE:
URL: {candidate.url}
Fonte: {candidate.source_name}
Titolo iniziale: {candidate.title}
Azienda iniziale: {candidate.company or 'Non indicata'}
Contenuto:
\"\"\"
{content}
\"\"\"

ISTRUZIONI:
1. Valuta se questa pagina è una reale offerta di lavoro, collaborazione freelance/P.IVA, contratto a progetto o call attiva pertinente a un Motion Designer (2D/3D, animazione, video/visual design).
2. Scarta (is_relevant=false, score=0) se:
   - è un articolo di blog, guida, corso a pagamento o elenco generico senza una posizione/call concreta;
   - l'annuncio è chiaramente chiuso/scaduto;
   - la posizione è riservata esclusivamente a residenti/lavoratori fuori Europa (es. US-only, Canada-only, Australia-only onsite);
   - non c'entra col motion design / animazione / video (es. solo web developer, solo UI statico senza motion, solo print).
3. Assegna score alto (7-10) alle migliori opportunità per Motion Designer in Italia, Europa o Worldwide Remote.
4. Compila tutti i campi in italiano in modo chiaro, sintetico e operativo.
"""

        for attempt in range(1, 4):
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=JobAnalysis,
                        temperature=0.1,
                    ),
                )
                if self.request_delay > 0:
                    time.sleep(self.request_delay)

                if response.parsed is not None:
                    return response.parsed  # type: ignore[return-value]
                if response.text:
                    return JobAnalysis.model_validate_json(response.text)
                return None
            except Exception as exc:
                msg = str(exc)
                if any(code in msg for code in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE")):
                    wait = 10 * attempt
                    logger.warning(
                        "Gemini temporaneamente occupato (tentativo %d/3), attendo %ds...",
                        attempt,
                        wait,
                    )
                    time.sleep(wait)
                else:
                    logger.warning("Errore Gemini per %s: %s", candidate.url, exc)
                    return None

        return None
