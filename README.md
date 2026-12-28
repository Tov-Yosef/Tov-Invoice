# Tov-Invoice

Lightweight local Flask + SQLite invoicing, client management, and printable job-ticket app with **configurable terminology presets** and **optional CRM Pipeline & Scoreboard modules**.

## Features
- Searchable invoices, clients, and archives with printable 8.5×11 invoices and job tickets
- **Configurable Job-Spec Labels:** Switch seamlessly in **Settings** between:
  - **Generic** (*Materials*, *Source*, *Scope / Size*, *Setup / Prep*, *Finishing / Delivery*, *Production Notes*)
  - **Print Shop** (*Paper Stock*, *Paper Source*, *Paper / Finish Size*, *PrePress*, *Bindery / Inks*, *Press Notes*)
  - **Tech / Agency** (*Stack / Platform*, *Repository / Host*, *Scope / Deliverables*, *Discovery / Setup*, *QA / Deployment*, *Project Notes*)
  - Or customize each field label individually
- **Optional Modules:** Toggle **Sales Pipeline (`/funnel`)** and **Tasks & Scoreboard (`/scoreboard`)** on or off in **Settings** (hidden from navigation when disabled).
- **Ready-to-run Sample Database:** Ships with `data/example.db` populated exclusively with fictional businesses and invoices (zero real client data).

## Quick Start
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp shop_settings.example.json shop_settings.json
python3 app.py
```
Open `http://localhost:5000`.

## License
All rights reserved — see [LICENSE](LICENSE).
