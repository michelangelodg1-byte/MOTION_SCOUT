# MOTION_SCOUT 🎬📡

Scanner automatico **100% gratuito** di offerte di lavoro, collaborazioni freelance/P.IVA e progetti per **Motion Designer (2D/3D)**.

Combina:
- **API pubbliche di job board remote** (*Remotive*, *Arbeitnow*)
- **Feed RSS creative/remote** (*We Work Remotely*, *Motionographer Jobs*)
- **Ricerche ATS dirette** (*Greenhouse*, *Lever*, *Ashby*, *Workable*) + ricerche Italia/Europa
- **Pagine Careers di studi creativi** personalizzabili in `config/sources.yaml`
- **Filtro e Match Score AI (1–10)** con `gemini-3.5-flash-lite` basato su `config/my_profile.txt`
- **Notifiche Telegram** + storico locale `data/offerte.csv` (apribile in Excel) + **GitHub Actions** giornaliero con cache.

## Comandi rapidi in locale

```powershell
cd E:\MOTION_SCOUT
# Solo raccolta link (senza AI)
.\.venv\Scripts\python.exe -m src.main --collect-only --limit 20
# Test completo con Gemini senza inviare su Telegram
.\.venv\Scripts\python.exe -m src.main --dry-run --limit 6
# Scansione reale (invia su Telegram + aggiorna data/offerte.csv)
.\.venv\Scripts\python.exe -m src.main
```
