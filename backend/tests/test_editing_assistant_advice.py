"""Editing data by hand, the Assistant's AI answers and its consent switch, the import's data checks, and the demo
being able to try an import."""

import unittest
from unittest import mock

from app.accounts import users
from app.planning import assistant_ai, import_advice
from tests.support import OWN_PAGE, call, fresh_state, sign_up
from tests.test_data_import import ALL_FILES, MASTER, STOCK, Org

JSON = {**OWN_PAGE, "Content-Type": "application/json"}


class EditingTest(unittest.TestCase):
    def setUp(self):
        fresh_state()
        self.cookies = sign_up()

    def api(self, method, path, body=None, cookies=None):
        return call(method, path, headers=JSON, json_body=body, cookies=cookies or self.cookies)

    def test_a_product_can_be_changed_and_the_plan_uses_it(self):
        product = self.api("GET", "/api/products").json()[0]
        reply = self.api("PATCH", f"/api/products/{product['id']}", {"name": "  Renamed   product ", "price": 12.5})
        self.assertEqual(reply.status, 200, reply.body)
        self.assertEqual(reply.json()["name"], "Renamed product")
        self.assertEqual(reply.json()["price"], 12.5)
        names = {p["name"] for p in self.api("GET", "/api/products").json()}
        self.assertIn("Renamed product", names)

    def test_a_stock_count_correction_shows_in_inventory(self):
        rec = self.api("GET", "/api/inventory").json()[0]
        reply = self.api("PUT", f"/api/inventory/{rec['product_id']}/{rec['location_id']}", {"on_hand": 4321})
        self.assertEqual(reply.status, 200, reply.body)
        after = next(
            r
            for r in self.api("GET", "/api/inventory").json()
            if r["product_id"] == rec["product_id"] and r["location_id"] == rec["location_id"]
        )
        self.assertEqual(after["on_hand"], 4321)

    def test_a_supplier_and_a_cost_can_be_changed(self):
        supplier = self.api("GET", "/api/suppliers").json()[0]
        reply = self.api("PATCH", f"/api/suppliers/{supplier['id']}", {"quoted_lead_days": 21, "contact_email": ""})
        self.assertEqual(reply.status, 200, reply.body)
        self.assertEqual(reply.json()["quoted_lead_days"], 21)
        product = self.api("GET", "/api/products").json()[0]
        reply = self.api("PUT", f"/api/products/{product['id']}/costs/{supplier['id']}", {"unit_cost": 3.25})
        self.assertEqual(reply.status, 200, reply.body)

    def test_bad_values_and_unknown_rows_are_refused(self):
        product = self.api("GET", "/api/products").json()[0]
        self.assertEqual(self.api("PATCH", f"/api/products/{product['id']}", {"price": -1}).status, 422)
        self.assertEqual(self.api("PATCH", f"/api/products/{product['id']}", {"name": "   "}).status, 422)
        self.assertEqual(
            self.api("PATCH", f"/api/products/{product['id']}", {"primary_supplier_id": 999999}).status, 422
        )
        self.assertEqual(self.api("PATCH", "/api/products/999999", {"price": 1}).status, 404)
        supplier = self.api("GET", "/api/suppliers").json()[0]
        self.assertEqual(
            self.api("PATCH", f"/api/suppliers/{supplier['id']}", {"contact_email": "not an email"}).status, 422
        )

    def test_warehouse_staff_may_correct_stock_but_not_products(self):
        users_row = users.one("SELECT org_id FROM users WHERE email=?", ("owner@example.com",))
        with users.conn() as c:
            c.execute("UPDATE users SET role='warehouse' WHERE org_id=?", (users_row["org_id"],))
        rec = self.api("GET", "/api/inventory").json()[0]
        self.assertEqual(
            self.api("PUT", f"/api/inventory/{rec['product_id']}/{rec['location_id']}", {"on_hand": 1}).status, 200
        )
        self.assertEqual(self.api("PATCH", f"/api/products/{rec['product_id']}", {"price": 1}).status, 403)

    def test_changes_need_a_signed_in_user(self):
        reply = call("PATCH", "/api/products/1", headers=JSON, json_body={"price": 1})
        self.assertEqual(reply.status, 401)


class AssistantTest(unittest.TestCase):
    def setUp(self):
        fresh_state()
        self.cookies = sign_up()

    def ask(self, message, history=None):
        reply = call(
            "POST",
            "/api/assistant",
            headers=JSON,
            json_body={"message": message, "history": history or []},
            cookies=self.cookies,
        )
        self.assertEqual(reply.status, 200, reply.body)
        return reply.json()

    def test_without_an_api_key_the_rules_answer(self):
        self.assertEqual(self.ask("what will run out in the next 7 days?")["source"], "rules")
        status = call("GET", "/api/assistant/status", headers=JSON, cookies=self.cookies).json()
        self.assertEqual(status, {"ai": False, "available": False, "can_enable": True})

    def test_ai_answers_only_after_an_admin_turns_it_on(self):
        ai_reply = {"answer": "From AI", "table": None, "suggestions": [], "source": "ai"}
        with (
            mock.patch.object(assistant_ai, "available", return_value=True),
            mock.patch.object(assistant_ai, "answer", return_value=ai_reply) as asked,
        ):
            self.assertEqual(self.ask("which warehouse is worst?")["source"], "rules")  # off by default
            asked.assert_not_called()
            switched = call(
                "PUT", "/api/org/ai-assistant", headers=JSON, json_body={"enabled": True}, cookies=self.cookies
            )
            self.assertEqual(switched.status, 200, switched.body)
            self.assertEqual(
                self.ask("which warehouse is worst?", [{"role": "user", "text": "hi"}])["answer"], "From AI"
            )
            self.assertEqual(self.ask("hello")["source"], "rules")  # greetings never go to the model

    def test_a_failed_ai_call_falls_back_to_the_rules(self):
        with (
            mock.patch.object(assistant_ai, "available", return_value=True),
            mock.patch.object(assistant_ai, "answer", return_value=None),
        ):
            call("PUT", "/api/org/ai-assistant", headers=JSON, json_body={"enabled": True}, cookies=self.cookies)
            self.assertEqual(self.ask("what should I order today?")["source"], "rules")

    def test_the_data_summary_leaves_out_contact_emails(self):
        org_id = users.one("SELECT org_id FROM users WHERE email=?", ("owner@example.com",))["org_id"]
        from app.database import use_org

        use_org(org_id)
        text = str(assistant_ai.snapshot("what runs out?"))
        self.assertNotIn("@", text)

    def test_the_ai_reply_is_trimmed_to_the_expected_shape(self):
        cleaned = assistant_ai._clean(
            {
                "answer": "x" * 9000,
                "table": {"columns": ["a"], "rows": [[1, 2, 3]] * 99},
                "suggestions": ["q"] * 9,
                "extra": 1,
            }
        )
        self.assertEqual(len(cleaned["answer"]), 4000)
        self.assertEqual(len(cleaned["table"]["rows"]), assistant_ai.MAX_TABLE_ROWS)
        self.assertEqual(cleaned["table"]["rows"][0], [1])
        self.assertEqual(len(cleaned["suggestions"]), 3)
        self.assertNotIn("extra", cleaned)


class DataChecksTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_missing_sales_history_is_named_with_a_fix(self):
        report = Org().import_all(MASTER, STOCK)
        items = report["advice"]["items"]
        missing = [i for i in items if i["level"] == "missing"]
        self.assertTrue(any("sales" in i["title"].lower() for i in missing), items)
        self.assertTrue(all(i["fix"] for i in missing))
        self.assertEqual(report["advice"]["summary_by"], "rules")
        self.assertIn("isn't ready", report["advice"]["summary"])

    def test_complete_files_have_no_missing_items(self):
        report = Org().import_all(*ALL_FILES)
        self.assertFalse([i for i in report["advice"]["items"] if i["level"] == "missing"], report["advice"])

    def test_the_rules_summary_reads_well(self):
        self.assertIn(
            "everything", import_advice.rules_summary([{"level": "ok", "title": "x", "detail": "", "fix": ""}])
        )


class ForecastModelsTest(unittest.TestCase):
    def test_linear_regression_finds_trend_and_weekday_pattern(self):
        from app.planning import forecasting

        weekday = [10, 12, 11, 13, 20, 25, 9]
        y = [weekday[t % 7] + 0.05 * t for t in range(140)]
        model = forecasting.LinearModel().fit(y)
        self.assertAlmostEqual(model.coef[1], 0.05, places=3)
        self.assertAlmostEqual(model.predict(1)[0], weekday[140 % 7] + 0.05 * 140, places=2)

    def test_every_model_gets_wape_mae_and_rmse_and_the_best_is_used(self):
        from app.planning import forecasting

        y = [20 + 5 * ((t % 7) in (4, 5)) + 0.1 * t for t in range(120)]
        fc = forecasting.forecast_series(y)
        self.assertEqual(set(fc.metrics), {"holt_winters", "linear_regression", "seasonal_naive"})
        for errors in fc.metrics.values():
            self.assertEqual(set(errors), {"wape", "mae", "rmse"})
            self.assertGreaterEqual(errors["rmse"], errors["mae"])  # always true: RMSE weights big misses more
        best = min(("holt_winters", "linear_regression"), key=lambda n: fc.metrics[n]["wape"])
        self.assertEqual(fc.model, best)
        self.assertEqual(fc.wape, fc.metrics[best]["wape"])

    def test_error_measures(self):
        from app.planning import forecasting

        self.assertAlmostEqual(forecasting.mae([1, 2, 3], [2, 2, 5]), 1.0)
        self.assertAlmostEqual(forecasting.rmse([1, 2, 3], [2, 2, 5]), (5 / 3) ** 0.5)
        self.assertAlmostEqual(forecasting.wape([1, 2, 3], [2, 2, 5]), 0.5)

    def test_the_api_reports_the_model_and_its_errors(self):
        fresh_state()
        cookies = sign_up()
        product = call("GET", "/api/products", headers=JSON, cookies=cookies).json()[0]
        self.assertIn(product["model"], ("holt_winters", "linear_regression", "average"))
        self.assertIn("mae", product)
        self.assertIn("rmse", product)
        detail = call("GET", f"/api/forecast/{product['id']}", headers=JSON, cookies=cookies).json()
        self.assertEqual(detail["model"], product["model"])


class DemoImportTest(unittest.TestCase):
    def setUp(self):
        fresh_state()

    def test_a_demo_can_try_an_import_but_not_ai_help(self):
        demo = call("POST", "/api/auth/demo", headers=JSON)
        self.assertEqual(demo.status, 200, demo.body)
        state = call("GET", "/api/import/current", headers=JSON, cookies=demo.cookies)
        self.assertEqual(state.status, 200, state.body)
        self.assertFalse(state.json()["ai"]["available"])
        switched = call("PUT", "/api/import/ai", headers=JSON, json_body={"enabled": True}, cookies=demo.cookies)
        self.assertEqual(switched.status, 403)


if __name__ == "__main__":
    unittest.main()
