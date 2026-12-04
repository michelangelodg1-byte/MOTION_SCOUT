from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field


class RawJobCandidate(BaseModel):
    """Un annuncio candidato trovato da uno dei collector prima dell'analisi AI."""

    url: str
    title: str = ""
    company: str = ""
    snippet: str = ""
    source_name: str = ""
    source_type: Literal["api", "rss", "search", "web", "email"] = "web"


class JobAnalysis(BaseModel):
    """Output strutturato restituito da Gemini per ogni offerta di lavoro/progetto."""

    is_relevant: bool = Field(
        description="True solo se è una reale offerta di lavoro, collaborazione freelance/contract o call attiva pertinente al profilo Motion Designer."
    )
    score: int = Field(
        ge=0,
        le=10,
        description="Punteggio di match da 0 a 10 rispetto al profilo (0 = irrilevante/scaduto/US-only, 10 = perfetto match per Motion Designer in Italia/EU/Remote).",
    )
    role: str = Field(description="Titolo chiaro del ruolo (es. 'Senior Motion Designer 2D/3D').")
    company: str = Field(description="Nome dell'azienda, studio creativo o agenzia (o 'Non indicata').")
    contract_type: Literal[
        "Freelance / P.IVA",
        "Contract / Progetto",
        "Full-time",
        "Part-time",
        "Altro",
    ] = Field(description="Tipologia di contratto o collaborazione.")
    work_mode: Literal["Full Remote", "Ibrido", "In sede", "Non specificata"] = Field(
        description="Modalità di lavoro."
    )
    area: Literal["Italia", "Europa", "Worldwide Remote", "Extra-EU"] = Field(
        description="Area geografica o eleggibilità."
    )
    location: str = Field(
        description="Città/Paese o fuso orario richiesto (es. 'Remote (EU)', 'Milano, Italia', 'Remote Worldwide')."
    )
    seniority: str = Field(
        description="Livello richiesto (es. 'Mid', 'Senior', 'Mid/Senior', 'Freelance', 'Non indicato')."
    )
    software_stack: str = Field(
        description="Software principali citati (es. 'After Effects, Cinema 4D, Blender' oppure 'Non specificati')."
    )
    compensation: str = Field(
        description="RAL, day rate o budget se presente (es. '€ 45k-55k', '€ 350/giorno', 'Non indicato')."
    )
    summary: str = Field(
        description="Sintesi operativa in italiano (max 2-3 frasi): cosa cerca l'azienda, progetto/team e perché è interessante."
    )
    reason_if_rejected: str = Field(
        default="",
        description="Se is_relevant è False, spiega brevemente il motivo (es. 'Solo residenti USA', 'Solo grafica statica', 'Annuncio chiuso').",
    )


class JobRecord(BaseModel):
    """Offerta validata pronta per essere salvata e inviata su Telegram."""

    found_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    )
    url: str
    source_name: str
    analysis: JobAnalysis
