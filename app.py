#!/usr/bin/env python3
"""Small Business CRM — a dependency-free web app for tracking clients,
leads, follow-ups and invoices. Built with Python's standard library only
(http.server + sqlite3), so it runs anywhere Python 3.10+ is installed.

Usage:
    python3 app.py            # serves http://127.0.0.1:8000
    python3 app.py --port 9000 --db mydata.db
"""
import argparse
import html
import json
import sqlite3
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

STATUSES = ["new", "contacted", "replied", "meeting", "won", "lost"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    business TEXT DEFAULT '',
    email TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    country TEXT DEFAULT '',
    status TEXT DEFAULT 'new',
    notes TEXT DEFAULT '',
    created_at TEXT DEFAULT (date('now'))
);
CREATE TABLE IF NOT EXISTS followups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    due_date TEXT NOT NULL,
    note TEXT DEFAULT '',
    done INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    description TEXT DEFAULT '',
    amount REAL NOT NULL DEFAULT 0,
    currency TEXT DEFAULT 'USD',
    paid INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (date('now'))
);
"""


def connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


# ---------- data layer (kept separate so it is easy to test) ----------

def add_client(conn, name, business="", email="", phone="", country="", status="new", notes=""):
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    cur = conn.execute(
        "INSERT INTO clients (name,business,email,phone,country,status,notes) VALUES (?,?,?,?,?,?,?)",
        (name.strip(), business, email, phone, country, status, notes),
    )
    conn.commit()
    return cur.lastrowid


def list_clients(conn, status=None, search=""):
    q = "SELECT * FROM clients WHERE 1=1"
    args = []
    if status:
        q += " AND status=?"
        args.append(status)
    if search:
        q += " AND (name LIKE ? OR business LIKE ? OR email LIKE ?)"
        like = f"%{search}%"
        args += [like, like, like]
    q += " ORDER BY id DESC"
    return [dict(r) for r in conn.execute(q, args)]


def set_status(conn, client_id, status):
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    conn.execute("UPDATE clients SET status=? WHERE id=?", (status, client_id))
    conn.commit()


def add_followup(conn, client_id, due_date, note=""):
    cur = conn.execute(
        "INSERT INTO followups (client_id,due_date,note) VALUES (?,?,?)",
        (client_id, due_date, note),
    )
    conn.commit()
    return cur.lastrowid


def due_followups(conn, today=None):
    today = today or date.today().isoformat()
    rows = conn.execute(
        """SELECT f.*, c.name, c.business FROM followups f
           JOIN clients c ON c.id=f.client_id
           WHERE f.done=0 AND f.due_date<=? ORDER BY f.due_date""",
        (today,),
    )
    return [dict(r) for r in rows]


def add_invoice(conn, client_id, description, amount, currency="USD"):
    if amount < 0:
        raise ValueError("amount cannot be negative")
    cur = conn.execute(
        "INSERT INTO invoices (client_id,description,amount,currency) VALUES (?,?,?,?)",
        (client_id, description, float(amount), currency),
    )
    conn.commit()
    return cur.lastrowid


def dashboard(conn):
    by_status = {s: 0 for s in STATUSES}
    for row in conn.execute("SELECT status, COUNT(*) n FROM clients GROUP BY status"):
        by_status[row["status"]] = row["n"]
    totals = conn.execute(
        "SELECT COALESCE(SUM(amount),0) billed, COALESCE(SUM(CASE WHEN paid=1 THEN amount ELSE 0 END),0) paid FROM invoices"
    ).fetchone()
    return {
        "clients_by_status": by_status,
        "total_clients": sum(by_status.values()),
        "billed": totals["billed"],
        "paid": totals["paid"],
        "outstanding": round(totals["billed"] - totals["paid"], 2),
        "followups_due": len(due_followups(conn)),
    }


# ---------- web layer ----------

def page(title, body):
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} — Small Business CRM</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem auto;max-width:900px;padding:0 1rem;color:#1a1a2e}}
nav a{{margin-right:1rem}}table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ddd;padding:.4rem .6rem;text-align:left}}
.card{{display:inline-block;border:1px solid #ddd;border-radius:8px;padding:1rem;margin:.3rem;min-width:140px}}
input,select,textarea{{padding:.4rem;margin:.2rem 0}}button{{padding:.45rem 1rem;cursor:pointer}}</style></head>
<body><nav><a href="/">Dashboard</a><a href="/clients">Clients</a><a href="/followups">Follow-ups</a></nav>
<h1>{html.escape(title)}</h1>{body}</body></html>"""


def make_handler(db_path):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_html(self, content, code=200):
            data = content.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def redirect(self, to):
            self.send_response(303)
            self.send_header("Location", to)
            self.end_headers()

        def do_GET(self):
            conn = connect(db_path)
            parsed = urlparse(self.path)
            params = parse_qs(parsed.query)
            if parsed.path == "/":
                d = dashboard(conn)
                cards = "".join(
                    f'<div class="card"><strong>{v}</strong><br>{k}</div>'
                    for k, v in d["clients_by_status"].items()
                )
                body = (cards + f"<p>Total clients: <strong>{d['total_clients']}</strong> · "
                        f"Billed: <strong>{d['billed']:.2f}</strong> · Paid: <strong>{d['paid']:.2f}</strong> · "
                        f"Outstanding: <strong>{d['outstanding']:.2f}</strong> · "
                        f"Follow-ups due: <strong>{d['followups_due']}</strong></p>")
                self.send_html(page("Dashboard", body))
            elif parsed.path == "/clients":
                status = params.get("status", [None])[0]
                search = params.get("q", [""])[0]
                rows = "".join(
                    f"<tr><td>{html.escape(c['name'])}</td><td>{html.escape(c['business'])}</td>"
                    f"<td>{html.escape(c['email'])}</td><td>{html.escape(c['country'])}</td>"
                    f"<td>{html.escape(c['status'])}</td></tr>"
                    for c in list_clients(conn, status, search)
                )
                options = "".join(f'<option value="{s}">{s}</option>' for s in STATUSES)
                body = f"""<form method="get"><input name="q" placeholder="Search name, business, email" value="{html.escape(search)}">
                <select name="status"><option value="">all statuses</option>{options}</select><button>Filter</button></form>
                <table><tr><th>Name</th><th>Business</th><th>Email</th><th>Country</th><th>Status</th></tr>{rows}</table>
                <h2>Add client</h2><form method="post" action="/clients">
                <input name="name" placeholder="Name" required> <input name="business" placeholder="Business">
                <input name="email" placeholder="Email"> <input name="phone" placeholder="Phone">
                <input name="country" placeholder="Country">
                <select name="status">{options}</select><br>
                <textarea name="notes" placeholder="Notes" rows="2" cols="60"></textarea><br>
                <button>Add client</button></form>"""
                self.send_html(page("Clients", body))
            elif parsed.path == "/followups":
                rows = "".join(
                    f"<tr><td>{html.escape(f['due_date'])}</td><td>{html.escape(f['name'])}</td>"
                    f"<td>{html.escape(f['business'])}</td><td>{html.escape(f['note'])}</td></tr>"
                    for f in due_followups(conn)
                )
                body = f"<table><tr><th>Due</th><th>Client</th><th>Business</th><th>Note</th></tr>{rows}</table>"
                self.send_html(page("Follow-ups due", body))
            elif parsed.path == "/api/dashboard":
                data = json.dumps(dashboard(conn)).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_html(page("Not found", "<p>Page not found.</p>"), 404)
            conn.close()

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            form = parse_qs(self.rfile.read(length).decode())
            get = lambda k: form.get(k, [""])[0]
            conn = connect(db_path)
            if self.path == "/clients":
                add_client(conn, get("name"), get("business"), get("email"),
                           get("phone"), get("country"), get("status") or "new", get("notes"))
                self.redirect("/clients")
            else:
                self.send_html(page("Not found", "<p>Page not found.</p>"), 404)
            conn.close()

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Small Business CRM")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default="crm.db")
    args = parser.parse_args()
    connect(args.db).close()
    server = HTTPServer(("127.0.0.1", args.port), make_handler(args.db))
    print(f"Small Business CRM running at http://127.0.0.1:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
