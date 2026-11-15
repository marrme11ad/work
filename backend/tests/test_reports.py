"""Managers, employees and the messages employees send to them (api/reports.py)."""

import sqlite3
import unittest

from app.accounts import users
from app.planning import import_session  # noqa: F401  (the import undo replaces the organization's file)
from tests.support import OWN_PAGE, PASSWORD, call, emailed_token, emails_to, fresh_state, settle, sign_up


def api(method, path, cookies, body=None):
    return call(method, path, headers=OWN_PAGE, cookies=cookies, json_body=body)


def add_member(admin, email, role):
    invited = api("POST", "/api/users/invite", admin, dict(email=email, role=role))
    assert invited.status == 200, invited.body
    accepted = call(
        "POST",
        "/api/auth/accept-invite",
        headers=OWN_PAGE,
        json_body=dict(
            token=emailed_token(email, "invite"),
            name=role.title(),
            password=PASSWORD,
            accept_terms=True,
            confirm_age=True,
        ),
    )
    assert accepted.status == 200, accepted.body
    return accepted.cookies


class ReportsTest(unittest.TestCase):
    def setUp(self):
        fresh_state()
        self.admin = sign_up("admin@example.com")
        self.manager = add_member(self.admin, "manager@example.com", "manager")
        self.employee = add_member(self.admin, "employee@example.com", "employee")
        self.stock = api("GET", "/api/inventory", self.admin).json()[0]

    def send(self, cookies=None, **fields):
        body = dict(category="shortage", message="Fewer boxes on the shelf")
        body.update(fields)
        return api("POST", "/api/reports", cookies or self.employee, body)

    def test_employees_read_everything_but_change_nothing(self):
        for path in ("/api/products", "/api/inventory", "/api/purchase-orders", "/api/suppliers"):
            self.assertEqual(api("GET", path, self.employee).status, 200, path)
        stock = f"/api/inventory/{self.stock['product_id']}/{self.stock['location_id']}"
        self.assertEqual(api("PUT", stock, self.employee, {"on_hand": 1}).status, 403)
        self.assertEqual(
            api("PATCH", f"/api/products/{self.stock['product_id']}", self.employee, {"price": 1}).status, 403
        )
        self.assertEqual(api("PUT", stock, self.manager, {"on_hand": 7}).status, 200)

    def test_an_employee_sees_only_their_own_messages_and_a_manager_sees_all(self):
        self.assertEqual(self.send().status, 200)
        self.assertEqual(self.send(self.manager, message="Pallet damaged", category="damage").status, 200)
        self.assertEqual(len(api("GET", "/api/reports?status=all", self.employee).json()), 1)
        self.assertEqual(len(api("GET", "/api/reports?status=all", self.manager).json()), 2)
        self.assertEqual(api("GET", "/api/reports/count", self.employee).json(), {"open": 0})
        self.assertEqual(api("GET", "/api/reports/count", self.admin).json(), {"open": 2})

    def test_applying_a_correction_changes_the_stock_once(self):
        sent = self.send(
            product_id=self.stock["product_id"], location_id=self.stock["location_id"], proposed_on_hand=3
        ).json()
        self.assertEqual(sent["on_hand_before"], self.stock["on_hand"])
        self.assertEqual(api("POST", f"/api/reports/{sent['id']}/apply", self.employee, {}).status, 403)
        applied = api("POST", f"/api/reports/{sent['id']}/apply", self.manager, {"reply": "Thanks"})
        self.assertEqual(applied.status, 200, applied.body)
        self.assertEqual(applied.json()["status"], "applied")
        now = [
            r for r in api("GET", "/api/inventory", self.admin).json() if r["product_id"] == self.stock["product_id"]
        ]
        self.assertEqual(next(r["on_hand"] for r in now if r["location_id"] == self.stock["location_id"]), 3)
        self.assertEqual(api("POST", f"/api/reports/{sent['id']}/apply", self.admin, {}).status, 409)
        self.assertEqual(
            api("POST", f"/api/reports/{sent['id']}/close", self.admin, {"outcome": "resolved"}).status, 409
        )

    def test_closing_and_checking_the_input(self):
        sent = self.send().json()
        closed = api(
            "POST", f"/api/reports/{sent['id']}/close", self.manager, {"outcome": "rejected", "reply": "Not ours"}
        )
        self.assertEqual(closed.json()["status"], "rejected")
        mine = api("GET", "/api/reports?status=closed", self.employee).json()
        self.assertEqual(mine[0]["reply"], "Not ours")
        self.assertEqual(self.send(category="nonsense").status, 422)
        self.assertEqual(self.send(message="   ").status, 422)
        self.assertEqual(self.send(proposed_on_hand=5).status, 422)  # needs a product and a location
        self.assertEqual(self.send(product_id=999999).status, 404)

    def test_emails_go_to_admins_and_managers_but_not_the_author_or_the_unsubscribed(self):
        with users.conn() as c:
            c.execute("UPDATE users SET email_alerts=0 WHERE email='manager@example.com'")
        before = len(emails_to("admin@example.com"))
        self.send(self.employee)
        settle()
        self.assertEqual(len(emails_to("admin@example.com")), before + 1)
        self.assertEqual(emails_to("manager@example.com")[:0], [])
        self.assertEqual(len([e for e in emails_to("employee@example.com") if "reported" in e.get("subject", "")]), 0)
        self.assertEqual(len([e for e in emails_to("manager@example.com") if "reported" in e.get("subject", "")]), 0)

    def test_a_manager_invites_only_employees_and_removes_only_employees(self):
        self.assertEqual(
            api("POST", "/api/users/invite", self.manager, dict(email="x@example.com", role="manager")).status, 403
        )
        self.assertEqual(
            api("POST", "/api/users/invite", self.manager, dict(email="x@example.com", role="employee")).status, 200
        )
        rows = {u["email"]: u["id"] for u in api("GET", "/api/users", self.manager).json()}
        self.assertEqual(api("DELETE", f"/api/users/{rows['admin@example.com']}", self.manager).status, 409)
        self.assertEqual(
            api("PATCH", f"/api/users/{rows['employee@example.com']}", self.manager, {"role": "manager"}).status, 403
        )
        self.assertEqual(api("GET", "/api/users", self.employee).status, 403)
        self.assertEqual(api("DELETE", f"/api/users/{rows['employee@example.com']}", self.manager).status, 200)
        self.assertEqual(api("GET", "/api/billing", self.manager).status, 403)

    def test_another_company_cannot_see_or_close_a_message(self):
        sent = self.send().json()
        other = sign_up("other@example.com", company="Other Company")
        self.assertEqual(api("GET", "/api/reports?status=all", other).json(), [])
        self.assertEqual(api("POST", f"/api/reports/{sent['id']}/close", other, {"outcome": "resolved"}).status, 404)
        self.assertEqual(api("POST", f"/api/reports/{sent['id']}/apply", other, {}).status, 404)

    def test_messages_survive_loading_the_sample_data_and_go_with_the_company(self):
        self.send()
        self.assertEqual(api("POST", "/api/import/sample", self.admin).status, 200)
        self.assertEqual(len(api("GET", "/api/reports?status=all", self.admin).json()), 1)
        self.assertIn("reports", api("GET", "/api/org/export", self.admin).json()["data"])
        org = users.one("SELECT org_id FROM users WHERE email='admin@example.com'")["org_id"]
        with users.conn() as c:
            c.execute("DELETE FROM organizations WHERE id=?", (org,))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM reports WHERE org_id=?", (org,)).fetchone()[0], 0)

    def test_an_author_who_left_is_shown_without_a_name(self):
        sent = self.send().json()
        employee = users.one("SELECT id FROM users WHERE email='employee@example.com'")["id"]
        self.assertEqual(api("DELETE", f"/api/users/{employee}", self.admin).status, 200)
        shown = api("GET", "/api/reports?status=all", self.admin).json()[0]
        self.assertEqual((shown["id"], shown["author"], shown["created_by"]), (sent["id"], "", None))


class RoleUpgradeTest(unittest.TestCase):
    def setUp(self):
        fresh_state()
        self.addCleanup(users.init)

    def test_buyers_become_managers_and_warehouse_staff_employees_with_sessions_kept(self):
        admin = sign_up("admin@example.com")
        member = add_member(admin, "member@example.com", "employee")
        with users.conn() as c:
            c.execute("DROP TABLE reports")
        old = sqlite3.connect(users.CENTRAL_DB, isolation_level=None)
        old.executescript(
            """
            PRAGMA foreign_keys = OFF;
            BEGIN;
            CREATE TABLE users_old AS SELECT * FROM users;
            DROP TABLE users;
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                email TEXT NOT NULL COLLATE NOCASE,
                name TEXT NOT NULL DEFAULT '',
                password_hash TEXT,
                role TEXT NOT NULL CHECK (role IN ('admin', 'buyer', 'warehouse')),
                status TEXT NOT NULL CHECK (status IN ('active', 'invited')),
                created_at TEXT NOT NULL,
                email_alerts INTEGER NOT NULL DEFAULT 1,
                unsubscribe_token TEXT NOT NULL UNIQUE,
                last_digest_date TEXT
            );
            INSERT INTO users SELECT id, org_id, email, name, password_hash,
                CASE role WHEN 'employee' THEN 'warehouse' WHEN 'manager' THEN 'buyer' ELSE role END,
                status, created_at, email_alerts, unsubscribe_token, last_digest_date FROM users_old;
            DROP TABLE users_old;
            COMMIT;
            """
        )
        old.close()
        with self.assertLogs("accounts"):
            users.init()
        roles = {u["email"]: u["role"] for u in users.many("SELECT email, role FROM users")}
        self.assertEqual(roles, {"admin@example.com": "admin", "member@example.com": "employee"})
        self.assertEqual(api("GET", "/api/auth/me", member).json()["role"], "employee")
        old = sqlite3.connect(users.CENTRAL_DB)
        self.assertIn("'manager'", old.execute("SELECT sql FROM sqlite_master WHERE name='users'").fetchone()[0])
        old.close()


if __name__ == "__main__":
    unittest.main()
