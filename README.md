# Small Business CRM

A lightweight customer relationship manager for freelancers and small
software houses: track clients and leads, schedule follow-ups, and keep an
eye on invoices — without paying for a SaaS subscription.

Built with **Python's standard library only** (`http.server` + `sqlite3`).
No `pip install`, no build step: if Python 3.10+ is on the machine, it runs.

## Features

- **Client pipeline** — statuses from `new` → `contacted` → `replied` →
  `meeting` → `won` / `lost`, with search and status filtering
- **Follow-ups** — due-date reminders so no lead goes cold
- **Invoices** — billed vs. paid vs. outstanding totals on the dashboard
- **Dashboard** — pipeline counts and money summary at a glance
- **JSON API** — `GET /api/dashboard` for integrations
- **Safe by default** — parameterised SQL everywhere, HTML-escaped output

## Run it

```bash
python3 app.py                 # http://127.0.0.1:8000
python3 app.py --port 9000 --db mydata.db
```

Data is stored in a single SQLite file (`crm.db` by default), created
automatically on first run.

## Project layout

```
app.py              # data layer + web layer (kept separate for testing)
tests/test_crm.py   # unit tests for the data layer
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Roadmap

- Email reminders for due follow-ups
- CSV import/export of clients
- Multi-user login

## Author

Malik Abdul Rehman — Software Engineer (Web, App & AI Development)
