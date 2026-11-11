"""Protections shared by the whole application. Each module guards against one kind of attack.

| Module             | Protects against                                                                  |
|--------------------|-----------------------------------------------------------------------------------|
| credentials.py     | API keys and passwords leaking: where they are stored and how they are read       |
| outbound_http.py   | The server being tricked into calling internal or unexpected addresses (SSRF)     |
| request_guards.py  | Forged cross-site requests, oversized requests, missing browser security headers  |
| rate_limiting.py   | Password guessing and floods of sign-ups, demos or emails                         |
| validation.py      | Malformed or malicious text in email addresses and names                          |
| storage.py         | Other users of the server reading the data folder                                 |

SECURITY.md in the project root explains how these fit together.
"""
