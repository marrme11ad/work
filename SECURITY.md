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
npm run secrets -- set STRIPE_SECRET_KEY
npm run secrets -- list      # what is set and where it comes from (never the value)
npm run secrets -- remove STRIPE_SECRET_KEY
npm run secrets -- path      # where the file is
```

They are saved outside the project, in `~/.config/supply-chain-ai/secrets.env` on macOS and Linux and in
`%APPDATA%\supply-chain-ai\secrets.env` on Windows. On macOS and Linux the file is readable by your user only,
and the server refuses to start if any other user of the computer could read it. On Windows the file is private
because your user profile folder is.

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
| **Stolen or leaked keys** | See the section above. A test also reads every file of the project and fails if anything shaped like a key, token or written-out password is found, made-up test values included. | `security/credentials.py`, `tests/test_no_secrets_in_source.py` |
| **Cross-site request forgery (CSRF)** | State-changing requests need a header only our own pages can add, and the browser's `Origin` header must name this site (other ports on the same computer are accepted only while the site is configured for local development). The session cookie is `HttpOnly` and `SameSite=Lax` (and `Secure` on HTTPS). | `security/request_guards.py` |
| **Cross-site scripting (XSS)** | React escapes everything it renders and the code never inserts raw HTML. A Content-Security-Policy header allows scripts only from this site. Links built from outside data are only shown if they are ordinary web links. | `frontend/src`, `security/request_guards.py`, `frontend/src/utils/safeLinks.ts` |
| **A compromised outside script** (for example an analytics provider's) | None is ever loaded, so no other company's code runs inside the application. After a visitor agrees, our own code sends the provider the *name* of the page, never its address. | `frontend/src/utils/analytics.ts`, `security/request_guards.py` |
| **Password guessing** | 10 attempts per account and 30 per network address every 15 minutes. Passwords are stored only as salted scrypt hashes (OWASP-recommended work factor), and older hashes are upgraded at the next sign-in. Sign-in takes the same time whether or not the account exists. | `security/rate_limiting.py`, `accounts/passwords.py` |
| **Accounts for addresses nobody confirmed** | Signing up only emails a link. The account exists, and gets its password, when the person who received the link uses it. Invitations work the same way. | `api/auth.py`, `accounts/users.py` |
| **Finding out who has an account** | Sign-up and "forgot my password" answer the same way, and take the same time, for every address: the request only checks its input and the real work happens afterwards in a background worker. Inviting an address never shows whether it has an account in another organization. | `api/auth.py`, `deferred.py`, `api/settings.py` |
| **Stolen or reused emailed links** | Links hold a random token stored only as a hash. A link works once, even if it is opened twice at the same moment; asking for a new one cancels the old one; a password reset signs every device out and emails the owner. Tokens travel in the request body, are removed from the browser's address bar when the page opens, and are masked in the access log. | `accounts/users.py`, `frontend/src/utils/linkToken.ts`, `security/log_safety.py` |
| **Flooding and exhausting the server** | Limits per network address and per recipient on sign-ups, demos, emails, public forms and emailed links; a ceiling on API calls per signed-in person; at most four password hashes at once; background work runs on a fixed number of threads with fixed-size waiting lists; caches and limiter tables have a maximum size. | `security/rate_limiting.py`, `deferred.py`, `accounts/passwords.py`, `planning/cache.py` |
| **Oversized or malicious uploads** | Requests over 1 MB are refused before they are read; only a signed-in admin may upload a data file (up to `MAX_IMPORT_MB`). Spreadsheets are checked for "zip bombs" and parsed with a hardened XML reader; rows and text lengths are limited. Uploaded files wait in a staging folder and are deleted on accept, reject or after 24 hours; the preview of an import is read-only (every change request is refused). | `security/request_guards.py`, `planning/import_reading.py` |
| **Email header or content injection** | Email addresses and names are validated on the way in; everything placed in an HTML email is escaped. The mail server's certificate is verified. | `security/validation.py`, `notifications/` |
| **One customer reading another's data** | Each organization has its own database file, chosen from the signed-in session, never from the request. | `database.py`, `api/dependencies.py` |
| **Other users of the server reading data** | The data folder and everything in it is readable by the server's own user only. | `security/storage.py` |
| **Clickjacking, content sniffing** | `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, and HSTS on HTTPS. | `security/request_guards.py` |
| **Forged payment notifications** | Stripe webhooks are accepted only with a valid, recent signature, and only if they are for the same mode (test or live) as the configured key. Stripe IDs that become part of a request path must have Stripe's ID shape, and the browser is only ever redirected to `stripe.com`. | `accounts/billing.py` |
| **Getting around business rules** | Team rules (an organization always keeps an admin) and the money-back refund are checked and applied in one database transaction, so simultaneous requests cannot both pass; the refund also carries a fixed idempotency key, so Stripe pays it once. Billing pages are for admins. A plan can be started without Stripe only in local development. | `accounts/users.py`, `accounts/billing.py`, `api/settings.py` |
| **Data left behind after deletion** | Deleting an organization removes its database and every file beside it at once, and an hourly sweep removes any file that belongs to no organization. Reloading the sample data also clears signals, adjustments and watched places. Sign-ups that are never finished are deleted after 2 days. | `database.py`, `accounts/users.py`, `planning/sample_data.py` |
| **Forged log lines, secrets in logs** | Text from outside is reduced to one printable line before it is logged or shown in the operator's terminal. Email failures are logged without the recipient's address. | `security/log_safety.py`, `notifications/mailer.py` |
| **Sign-in links stored on disk** | Emails are saved to files only in local development. A real site sends them or fails; it never writes them to disk. | `notifications/mailer.py` |
| **Development tools on a live site** | The "UI notes" tool (click a part of a page to ask for a change) and its `/api/dev/ui-notes` endpoint answer only while the public address is this computer *and* the request comes from a loopback address; otherwise the endpoint replies 404 and the page never loads the tool's code. It reads and writes one file, `frontend/ui-notes.json`, and needs the same forged-request header as every other change. | `api/ui_notes.py`, `tests/test_ui_notes.py` |
| **Fake consent records** | A cookie-consent record is kept only if it matches the consent cookie the same browser sends and names the current policy version. | `api/public.py` |
| **Misuse of the operator tool** | It runs only as the operating-system account that owns the data folder, shows what will be erased, and asks for the address to be typed again. | `accounts/privacy_cli.py` |

## How to check

```bash
npm test            # from the project folder; they never touch real data or call outside services
```

Optional scanners (install them in a separate environment, not in the project):

```bash
pip install bandit pip-audit ruff
bandit -r backend/app -c backend/pyproject.toml   # security scan of the Python code: expect "No issues identified"
ruff check backend/app backend/tests    # likely mistakes and style
pip-audit -r backend/requirements.txt --disable-pip   # known vulnerabilities in Python dependencies
cd frontend && npm audit                # known vulnerabilities in JavaScript dependencies
```

Run all of these before every release and whenever dependencies change.

On GitHub the same checks run by themselves after every push and once a week
(`.github/workflows/checks.yml`). A green tick next to a commit means they all passed.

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
- One address carries a token: the unsubscribe button built into mail programs calls
  `/api/email/one-click/<token>` (a standard fixes that form). The application masks it in its own access
  log. Make your reverse proxy do the same, or not log that path.
- Set `SMTP_HOST` and the `SMTP_PASSWORD` secret. Without a mail server a real site cannot create accounts,
  send invitations or reset passwords (those requests answer "503").
- Let the reverse proxy limit connections and slow requests (for example nginx `limit_conn` and timeouts).
  The limits in the application count requests, not open connections.
- Keep Python, Node and the dependencies up to date, and re-run the checks above after each update.
- Rotate a key straight away if it may have been exposed: create a new one at the provider, store it with
  the `credentials set` command, and revoke the old one.

## Known limits

- Rate limits are kept in the memory of one server process. With several processes or servers, move
  them to a shared store such as Redis.
- Someone who knows an email address can use up its sign-in attempts and make its owner wait up to 15
  minutes. That is the price of stopping password guessing.
- A browser may keep the address of an emailed link in its own history even though the page removes the
  token from the address bar. Links are single-use and short-lived for that reason.
- **Plan limits are not enforced.** The limits printed on the pricing page (users, products, locations)
  and the need for a paid plan at all are not checked anywhere in the code: every signed-up organization
  can use everything. Decide the rules and add them before charging customers.
- Unsubscribe links do not expire, because old emails must keep working. They can only switch alert
  emails on or off.
- There is no two-factor sign-in yet.
- The application does not encrypt its database files itself. Use disk encryption on the server.

## Reporting a problem

If you find a security problem, please email the support address shown at the bottom of every page (it is
set in `backend/site_config.json`). Do not open a public issue for it.
