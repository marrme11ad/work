"""The development-only UI notes endpoint (app/api/ui_notes.py) must not exist on a real deployment or for
anyone but the person at this computer. tests/__init__.py points it at a throw-away notes file."""

import json
import unittest
from unittest import mock

from tests.support import OWN_PAGE, call, fresh_state

NOTES = "/api/dev/ui-notes"
THIS_COMPUTER = "127.0.0.1"
NOTE = {"id": "a1b2c3d4", "status": "open", "route": "/dashboard", "quick": ["Too big"], "comment": "smaller"}


class UiNotesTest(unittest.TestCase):
    def setUp(self):
        fresh_state()
        from app.api import ui_notes

        ui_notes.NOTES_FILE.unlink(missing_ok=True)

    def test_hidden_from_other_computers(self):
        for client in ("203.0.113.10", "10.0.0.5", "192.168.1.20"):
            with self.subTest(client=client):
                self.assertEqual(call("GET", NOTES, client=client).status, 404)
                self.assertEqual(call("PUT", NOTES, headers=OWN_PAGE, json_body=[NOTE], client=client).status, 404)
                self.assertFalse(call("GET", "/api/site", client=client).json()["ui_notes"])

    def test_hidden_when_the_site_is_not_running_locally(self):
        with mock.patch("app.api.ui_notes.is_local_development", return_value=False):
            self.assertEqual(call("GET", NOTES, client=THIS_COMPUTER).status, 404)
            self.assertEqual(call("PUT", NOTES, headers=OWN_PAGE, json_body=[NOTE], client=THIS_COMPUTER).status, 404)
            self.assertFalse(call("GET", "/api/site", client=THIS_COMPUTER).json()["ui_notes"])

    def test_saves_and_returns_notes_on_this_computer(self):
        from app.api import ui_notes

        self.assertTrue(call("GET", "/api/site", client=THIS_COMPUTER).json()["ui_notes"])
        self.assertEqual(call("GET", NOTES, client=THIS_COMPUTER).json(), [])
        saved = call("PUT", NOTES, headers=OWN_PAGE, json_body=[NOTE], client=THIS_COMPUTER)
        self.assertEqual(saved.status, 200)
        self.assertEqual(call("GET", NOTES, client=THIS_COMPUTER).json(), [NOTE])
        self.assertEqual(json.loads(ui_notes.NOTES_FILE.read_text()), [NOTE])

    def test_needs_our_pages_header_like_every_other_change(self):
        self.assertEqual(call("PUT", NOTES, json_body=[NOTE], client=THIS_COMPUTER).status, 403)

    def test_refuses_anything_but_a_short_list_of_notes(self):
        for body in ({"id": "x"}, ["text"], [{"no_id": 1}], [{"id": "x" * 41}], [{"id": str(i)} for i in range(301)]):
            with self.subTest(body=str(body)[:40]):
                reply = call("PUT", NOTES, headers=OWN_PAGE, json_body=body, client=THIS_COMPUTER)
                self.assertEqual(reply.status, 400)
        not_json = call("PUT", NOTES, headers=OWN_PAGE, body=b"{", client=THIS_COMPUTER)
        self.assertEqual(not_json.status, 400)


if __name__ == "__main__":
    unittest.main()
