import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import app


class CrmTest(unittest.TestCase):
    def setUp(self):
        self.conn = app.connect(":memory:")

    def tearDown(self):
        self.conn.close()

    def test_add_and_list_client(self):
        cid = app.add_client(self.conn, "Sara", business="Bakery", email="s@example.com")
        clients = app.list_clients(self.conn)
        self.assertEqual(len(clients), 1)
        self.assertEqual(clients[0]["id"], cid)
        self.assertEqual(clients[0]["status"], "new")

    def test_invalid_status_rejected(self):
        with self.assertRaises(ValueError):
            app.add_client(self.conn, "X", status="banana")

    def test_search_and_filter(self):
        app.add_client(self.conn, "Sara", business="Bakery", status="won")
        app.add_client(self.conn, "Omar", business="Garage", status="new")
        self.assertEqual(len(app.list_clients(self.conn, search="bake")), 1)
        self.assertEqual(len(app.list_clients(self.conn, status="won")), 1)

    def test_followups_due(self):
        cid = app.add_client(self.conn, "Sara")
        app.add_followup(self.conn, cid, "2026-01-01", "Send mockup")
        app.add_followup(self.conn, cid, "2999-01-01", "Far future")
        due = app.due_followups(self.conn, today="2026-06-01")
        self.assertEqual(len(due), 1)
        self.assertEqual(due[0]["note"], "Send mockup")

    def test_dashboard_totals(self):
        cid = app.add_client(self.conn, "Sara", status="won")
        app.add_invoice(self.conn, cid, "Website", 500)
        app.add_invoice(self.conn, cid, "Hosting", 100)
        self.conn.execute("UPDATE invoices SET paid=1 WHERE description='Website'")
        self.conn.commit()
        d = app.dashboard(self.conn)
        self.assertEqual(d["total_clients"], 1)
        self.assertEqual(d["billed"], 600)
        self.assertEqual(d["paid"], 500)
        self.assertEqual(d["outstanding"], 100)


if __name__ == "__main__":
    unittest.main()
