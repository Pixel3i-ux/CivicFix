# CivicFix

AI-assisted civic complaint platform (Flask + SQLite + scikit-learn + Leaflet + optional Gemini).

## Run locally (Windows PowerShell)
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

Optional photo analysis: copy `.env.example` to `.env` and paste your own free Gemini key from https://aistudio.google.com. Never commit `.env`.

## Structure
- `app.py` routes · `db.py` database · `config.py` settings
- `ai/` classifier, priority, duplicates, vision (Gemini)
- `data/training_data.csv` training examples (add rows to improve the AI)
- `templates/`, `static/` interface
