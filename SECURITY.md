# Security

How the application is protected, where secrets are kept, how to check the protections, and what the
person running the server is still responsible for.

No software can be guaranteed impossible to break into. What this project does is close the known
classes of attack, keep each protection in one clearly named place, and test them automatically so they
cannot be removed by accident.

## Where API keys and passwords are kept

Secrets are **never** stored in the project folder, so copying, zipping or committing the project cannot
leak them. The code that handles them is `backend/app/security/credentials.py`.

| Secret | Used for |
|---|---|
| `STRIPE_SECRET_KEY` | Taking payments |
| `STRIPE_WEBHOOK_SECRET` | Checking that payment notifications really come from Stripe |
| `ANTHROPIC_API_KEY` | Optional AI news analysis |
| `OPEN_METEO_API_KEY` | Weather outside the US on Open-Meteo's commercial plan |
| `SMTP_PASSWORD` | The outgoing email server |

**On your own computer** store them with the built-in command. You are asked for the value and the typing
is hidden, so it does not end up in your terminal history:

```bash
cd backend
.venv/bin/python -m app.security.credentials set STRIPE_SECRET_KEY
.venv/bin/python -m app.security.credentials list      # what is set and where it comes from (never the value)
.venv/bin/python -m app.security.credentials remove STRIPE_SECRET_KEY
.venv/bin/python -m app.security.credentials path      # where the file is
```

They are saved in `~/.config/supply-chain-ai/secrets.env`, outside the project, readable by your user
only. The server refuses to start if any other user of the computer could read that file.

**On a server** use the hosting provider's secret manager. The app reads each secret from, in order:

1. a file named by `<NAME>_FILE` (how Docker and Kubernetes mount secrets),
2. the environment variable `<NAME>`,
3. the local secrets file above.

Once loaded, a secret is wrapped in an object that prints as `***`, so it cannot appear in logs or error
messages by accident. Its real value is read in exactly one place: where the request to that service is
built. Secrets are never sent to the browser, never returned by any API endpoint, and never written to a
database or cache.

Do not put keys in `site_config.json` (most of it is shown on public pages), in `.vscode/` files, or in
shell scripts inside the project.

## What protects against what

Every cross-cutting protection lives in `backend/app/security/`.

| Attack | Protection | Where |
|---|---|---|
| **SQL injection** | Every statement is fixed text; values only travel as `?` or `:name` parameters. A test reads the whole code base and fails if any SQL is assembled at run time. | all modules; `tests/test_sql_is_fixed_text.py` |
| **Server-side request forgery (SSRF)** | The server can only call an allow-list of hosts, over HTTPS on port 443, without following redirects. A host that resolves to an internal address is refused, and the connection goes to the exact address that was checked. Callers pass a host, path segments and parameters, never a URL. | `security/outbound_http.py` |
| **Stolen or leaked keys** | See the section above. | `security/credentials.py` |
| **Cross-site request forgery (CSRF)** | State-changing requests need a header only our own pages can add, and the browser's `Origin` header must name this site (other ports on the same computer are accepted only while the site is configured for local development). The session cookie is `HttpOnly` and `SameSite=Lax` (and `Secure` on HTTPS). | `security/request_guards.py` |
| **Cross-site scripting (XSS)** | React escapes everything it renders and the code never inserts raw HTML. A Content-Security-Policy header allows scripts only from this site. Links built from outside data are only shown if they are ordinary web links. | `frontend/src`, `security/request_guards.py`, `frontend/src/utils/safeLinks.ts` |
| **Password guessing** | 10 attempts per account and 30 per network address every 15 minutes. Passwords are stored only as salted scrypt hashes (OWASP-recommended work factor), and older hashes are upgraded at the next sign-in. Sign-in takes the same time whether or not the account exists. | `security/rate_limiting.py`, `accounts/passwords.py` |
| **Flooding** (sign-ups, demos, emails, forms) | Limits per network address and per recipient. | `security/rate_limiting.py` |
| **Oversized or malicious uploads** | Requests over 1 MB are refused before they are read; only a signed-in admin may upload a data file (up to `MAX_IMPORT_MB`). Spreadsheets are checked for "zip bombs" and parsed with a hardened XML reader; rows and text lengths are limited. | `security/request_guards.py`, `planning/data_import.py` |
| **Email header or content injection** | Email addresses and names are validated on the way in; everything placed in an HTML email is escaped. The mail server's certificate is verified. | `security/validation.py`, `notifications/` |
| **One customer reading another's data** | Each organization has its own database file, chosen from the signed-in session, never from the request. | `database.py`, `api/dependencies.py` |
| **Other users of the server reading data** | The data folder and everything in it is readable by the server's own user only. | `security/storage.py` |
| **Clickjacking, content sniffing** | `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, and HSTS on HTTPS. | `security/request_guards.py` |
| **Forged payment notifications** | Stripe webhooks are accepted only with a valid, recent signature. Stripe IDs that become part of a request path must have Stripe's ID shape, and the browser is only ever redirected to `stripe.com`. | `accounts/billing.py` |

## How to check

```bash
cd backend
.venv/bin/python -m unittest            # they never touch real data or call outside services
```

Optional scanners (install them in a separate environment, not in the project):

```bash
pip install bandit pip-audit ruff
bandit -r backend/app -c backend/pyproject.toml   # security scan of the Python code: expect "No issues identified"
ruff check backend/app backend/tests    # likely mistakes and style
pip-audit -r backend/requirements.txt   # known vulnerabilities in Python dependencies
cd frontend && npm audit                # known vulnerabilities in JavaScript dependencies
```

Run all of these before every release and whenever dependencies change.

## Your part when running it in production

- Serve the site over **HTTPS only** and set `PUBLIC_URL` to the `https://` address. That switches on
  secure cookies and HSTS.
- Put it behind a reverse proxy or load balancer, and start uvicorn with `--proxy-headers` and
  `--forwarded-allow-ips` set to the proxy's address. Without that, every visitor appears to come from the
  proxy and they all share one rate limit.
- Run the server as its own unprivileged operating-system user. Never as root.
- Use an encrypted disk, and back up `backend/data/` to a place with the same access rules.
- Keep uvicorn's access log no longer than the Privacy Policy says (it contains visitor addresses), or
  start with `--no-access-log`.
- Keep Python, Node and the dependencies up to date, and re-run the checks above after each update.
- Rotate a key straight away if it may have been exposed: create a new one at the provider, store it with
  the `credentials set` command, and revoke the old one.

## Known limits

- Rate limits are kept in the memory of one server process. With several processes or servers, move
  them to a shared store such as Redis.
- Sign-up says when an email address already has an account. That is friendlier but lets someone test
  whether an address is registered (slowed down by the sign-up limit).
- Unsubscribe links do not expire, because old emails must keep working. They can only switch alert
  emails on or off.
- There is no two-factor sign-in yet.
- The application does not encrypt its database files itself. Use disk encryption on the server.

## Reporting a problem

If you find a security problem, please email the support address shown at the bottom of every page (it is
set in `backend/site_config.json`). Do not open a public issue for it.
