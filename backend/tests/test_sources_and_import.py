"""Signal data sources (what users type can't redirect a request; API keys never reach the cache) and
the data import (limits on what an uploaded file may contain)."""

import base64
import io
import unittest
import zipfile
from unittest import mock

from app.planning import import_reading
from app.security import credentials, outbound_http
from app.signals import source_cache, sources
from tests.support import API_KEY

EMPTY_JSON = outbound_http.Response(200, b"{}")


def _upload(name: str, content: bytes) -> dict:
    return dict(name=name, content_base64=base64.b64encode(content).decode())


class SourceRequestTest(unittest.TestCase):
    def setUp(self):
        with source_cache.connection() as c:
            c.execute("DELETE FROM http_cache")

    def test_typed_text_is_only_ever_a_search_term(self):
        nasty = "x&apikey=1#@evil.example/../../admin?"
        with mock.patch.object(outbound_http, "request", return_value=EMPTY_JSON) as send:
            sources.geocode(nasty, "US")
        method, host, path = send.call_args.args
        self.assertEqual((method, host, path), ("GET", "geocoding-api.open-meteo.com", ("v1", "search")))
        self.assertEqual(send.call_args.kwargs["query"]["name"], nasty)
        self.assertIn(host, outbound_http.ALLOWED_HOSTS)
        url = outbound_http.build_url(host, path, send.call_args.kwargs["query"])
        self.assertTrue(url.startswith("https://geocoding-api.open-meteo.com/v1/search?name=x%26apikey%3D1%23%40evil"))

    def test_values_from_outside_are_checked_before_they_are_used(self):
        with mock.patch.object(outbound_http, "request", return_value=EMPTY_JSON) as send:
            self.assertEqual(sources.holidays(2026, "../../admin"), [])
            self.assertEqual(sources.holidays(2026, "us"), [])
            self.assertEqual(sources.holidays(999999, "US"), [])
            self.assertEqual(sources.fx_series("USD", ["../etc", "XXX"]), {})
            for call_with_bad_input in (
                lambda: sources.fred_series("../../etc/passwd"),
                lambda: sources.nws_alerts(float("nan"), 0.0),
                lambda: sources.nws_alerts(91.0, 0.0),
                lambda: sources.open_meteo_daily(0.0, float("inf")),
            ):
                with self.assertRaises(sources.SourceError):
                    call_with_bad_input()
        send.assert_not_called()

    def test_every_source_uses_an_allowed_host(self):
        with mock.patch.object(outbound_http, "request", return_value=EMPTY_JSON) as send:
            sources.nws_alerts(40.7357, -74.1724)
            sources.open_meteo_daily(52.52, 13.405)
            sources.geocode("Berlin")
            sources.holidays(2026, "DE")
            sources.fx_series("USD", ["EUR", "CNY"])
            sources.gdelt_daily_volume('"Germany" (strike OR port)')
            try:
                sources.fred_series(sources.FRED_US_DIESEL)
            except sources.SourceError:
                pass
        hosts = {sent.args[1] for sent in send.call_args_list}
        self.assertEqual(len(hosts), 7)
        self.assertLessEqual(hosts, outbound_http.ALLOWED_HOSTS)

    def test_an_api_key_is_sent_but_never_stored_in_the_cache(self):
        secret = API_KEY
        credentials.forget()
        credentials.store("OPEN_METEO_API_KEY", secret)
        self.addCleanup(credentials.forget)
        self.addCleanup(lambda: credentials.secrets_file().unlink(missing_ok=True))
        with mock.patch.object(outbound_http, "request", return_value=EMPTY_JSON) as send:
            sources.open_meteo_daily(52.52, 13.405)
            sources.geocode("Berlin")
        self.assertEqual(
            {sent.args[1] for sent in send.call_args_list},
            {"customer-api.open-meteo.com", "customer-geocoding-api.open-meteo.com"},
        )
        self.assertTrue(all(sent.kwargs["query"]["apikey"] == secret for sent in send.call_args_list))
        with source_cache.connection() as c:
            cached = [r["url"] for r in c.execute("SELECT url FROM http_cache")]
        self.assertEqual(len(cached), 2)
        self.assertFalse(any(secret in url or "apikey" in url for url in cached))

    def test_a_failure_is_reported_without_the_request_details(self):
        blocked = outbound_http.OutboundRequestFailed("The request to api.weather.gov didn't complete (TimeoutError)")
        with (
            mock.patch.object(outbound_http, "request", side_effect=blocked),
            self.assertRaises(sources.SourceError) as raised,
        ):
            sources.nws_alerts(40.7357, -74.1724)
        self.assertNotIn("40.7357", str(raised.exception))


class ImportLimitTest(unittest.TestCase):
    def _errors(self, files) -> list[str]:
        with self.assertRaises(import_reading.ImportErrors) as raised:
            import_reading.read_files(files)
        return raised.exception.errors

    def test_only_csv_and_xlsx_files_are_read(self):
        for name in ("run.sh", "data.xls", "sales.csv.exe", "../../etc/passwd"):
            with self.subTest(name=name):
                self.assertTrue(self._errors([_upload(name, b"a,b\n1,2\n")]))

    def test_damaged_uploads_are_refused(self):
        self.assertIn(
            "didn't upload correctly", self._errors([dict(name="sales.csv", content_base64="not base64!!")])[0]
        )
        self.assertIn("valid .xlsx", self._errors([_upload("book.xlsx", b"this is not a zip archive")])[0])
        self.assertIn("isn't a text file", self._errors([_upload("sales.csv", b"a,b\n\x00\x01\x02")])[0])
        self.assertIn("valid CSV", self._errors([_upload("sales.csv", b"date,sku\n" + b"x" * 200_000)])[0])

    def test_too_many_files_or_rows_are_refused(self):
        many = [_upload("sales.csv", b"date,sku,location,qty\n")] * (import_reading.MAX_FILES + 1)
        self.assertIn("at most", self._errors(many)[0])
        with mock.patch.object(import_reading, "MAX_ROWS_PER_TABLE", 3):
            rows = b"date,sku,location,qty\n" + b"2026-01-01,A,East,1\n" * 5
            self.assertIn("rows", self._errors([_upload("sales.csv", rows)])[0])

    def test_a_workbook_that_unpacks_to_an_enormous_size_is_refused_before_it_is_opened(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("xl/worksheets/sheet1.xml", b"0" * 5_000_000)  # 5 MB of zeros packs down to a few kB
        self.assertLess(len(archive.getvalue()), 50_000)
        with (
            mock.patch.object(import_reading, "MAX_UNPACKED_BYTES", 1_000_000),
            mock.patch.object(import_reading, "load_workbook") as opened,
        ):
            self.assertIn("too large", self._errors([_upload("bomb.xlsx", archive.getvalue())])[0])
        opened.assert_not_called()

    def test_windows_text_is_read(self):
        zurich = "Z\N{LATIN SMALL LETTER U WITH DIAERESIS}rich"  # a letter that each encoding writes differently
        for encoding in ("utf-8", "utf-8-sig", "cp1252", "utf-16"):
            with self.subTest(encoding):
                text = f"name;city\r\nEast;{zurich}\r\n"
                sheet = import_reading.read_files([_upload("any name.csv", text.encode(encoding))])[0]
                self.assertEqual(sheet.grid, [["name", "city"], ["East", zurich]])

    def test_long_values_and_hidden_line_breaks_are_not_accepted_as_values(self):
        import_reading.clean_text("x" * import_reading.MAX_TEXT_LENGTH)
        for bad in ("x" * 300, "East\nDC", "tab\x00"):
            with self.subTest(bad), self.assertRaises(ValueError):
                import_reading.clean_text(bad)

    def test_spreadsheets_are_read_with_the_hardened_xml_parser(self):
        import openpyxl.xml

        self.assertTrue(openpyxl.xml.DEFUSEDXML)


if __name__ == "__main__":
    unittest.main()
