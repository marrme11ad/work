"""The server may only call its allow-listed services (protection against SSRF)."""

import socket
import unittest
from unittest import mock

from app.security import outbound_http
from app.security.outbound_http import OutboundRequestBlocked


def _resolves_to(*addresses):
    """Stand-in for the DNS lookup: the host name resolves to these addresses."""
    family = lambda a: socket.AF_INET6 if ":" in a else socket.AF_INET  # noqa: E731
    return mock.patch(
        "socket.getaddrinfo", return_value=[(family(a), socket.SOCK_STREAM, 6, "", (a, 443)) for a in addresses]
    )


class AllowListTest(unittest.TestCase):
    def test_unknown_hosts_are_refused(self):
        for host in (
            "evil.example",
            "localhost",
            "127.0.0.1",
            "169.254.169.254",
            "[::1]",
            "api.stripe.com.evil.example",
            "api.stripe.com@evil.example",
            "api.stripe.com:8443",
            "evil.example/api.stripe.com",
            "API.STRIPE.COM",
            "",
            "api.stripe.com ",
        ):
            with self.subTest(host=host), self.assertRaises(OutboundRequestBlocked):
                outbound_http.request("GET", host, ["v1", "charges"])

    def test_only_listed_methods_are_sent(self):
        for method in ("PUT", "PATCH", "CONNECT", "TRACE", "get", "GET /admin HTTP/1.1\r\nX: y"):
            with self.subTest(method=method), self.assertRaises(OutboundRequestBlocked):
                outbound_http.request(method, "api.stripe.com", ["v1", "charges"])

    def test_every_allowed_host_is_a_plain_host_name(self):
        for host in outbound_http.ALLOWED_HOSTS:
            self.assertRegex(host, r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")


class AddressBuildingTest(unittest.TestCase):
    def test_values_cannot_change_the_path_query_or_host(self):
        url = outbound_http.build_url("date.nager.at", ["api", "v3", "PublicHolidays", 2026, "US/../../admin?x=1#y"])
        self.assertEqual(url, "https://date.nager.at/api/v3/PublicHolidays/2026/US%2F..%2F..%2Fadmin%3Fx%3D1%23y")
        url = outbound_http.build_url("api.frankfurter.dev", ["v1", "latest"], {"base": "USD&symbols=@evil.example/"})
        self.assertEqual(url, "https://api.frankfurter.dev/v1/latest?base=USD%26symbols%3D%40evil.example%2F")

    def test_relative_and_empty_path_segments_are_refused(self):
        for segment in ("..", ".", ""):
            with self.subTest(segment=segment), self.assertRaises(OutboundRequestBlocked):
                outbound_http.build_url("api.stripe.com", ["v1", segment, "refunds"])

    def test_headers_cannot_carry_line_breaks(self):
        with (
            _resolves_to("93.184.216.34"),
            mock.patch("socket.create_connection") as connect,
            self.assertRaises(OutboundRequestBlocked),
        ):
            outbound_http.request("GET", "api.stripe.com", ["v1"], headers={"Authorization": "x\r\nHost: evil.example"})
        connect.assert_not_called()


class PublicAddressTest(unittest.TestCase):
    def test_internal_addresses_are_recognised(self):
        internal = (
            "127.0.0.1",
            "10.0.0.5",
            "172.16.3.4",
            "192.168.1.1",
            "169.254.169.254",
            "100.64.0.1",
            "0.0.0.0",
            "224.0.0.1",
            "255.255.255.255",
            "::1",
            "fe80::1",
            "fc00::1",
            "::ffff:127.0.0.1",
            "::ffff:10.0.0.1",
            "64:ff9b::7f00:1",
        )
        for address in internal:
            with self.subTest(address=address):
                self.assertFalse(outbound_http._is_public(address))
        for address in ("8.8.8.8", "93.184.216.34", "2606:4700::1111"):
            with self.subTest(address=address):
                self.assertTrue(outbound_http._is_public(address))

    def test_an_allowed_host_that_resolves_to_an_internal_address_is_never_contacted(self):
        for addresses in (["127.0.0.1"], ["169.254.169.254"], ["10.1.2.3"], ["::1"], ["93.184.216.34", "192.168.0.10"]):
            with (
                self.subTest(addresses=addresses),
                _resolves_to(*addresses),
                mock.patch("socket.create_connection") as connect,
            ):
                with self.assertRaises(OutboundRequestBlocked):
                    outbound_http.request("GET", "api.weather.gov", ["alerts", "active"])
                connect.assert_not_called()

    def test_the_connection_goes_to_the_address_that_was_checked(self):
        with (
            _resolves_to("93.184.216.34"),
            mock.patch("socket.create_connection", side_effect=ConnectionRefusedError) as connect,
        ):
            with self.assertRaises(outbound_http.OutboundRequestFailed):
                outbound_http.request("GET", "api.weather.gov", ["alerts", "active"])
        self.assertEqual(connect.call_args.args[0], ("93.184.216.34", 443))


if __name__ == "__main__":
    unittest.main()
