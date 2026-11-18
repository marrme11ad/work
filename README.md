# Supply Chain AI

Supply chain planning software for retail and distribution businesses, built to be used internally and sold as a subscription (SaaS).

New to the project? Read this file for how to run it and where things are, `SECURITY.md` for how it is protected and where API keys go, and `COMPLIANCE.md` for what is left to do before launch.

## Features

| Area | How it works |
|---|---|
| **Accounts & roles** | Each organization gets its own separate database. Roles: **admin** (everything), **manager** (orders, products, prices, suppliers and stock; invites and removes employees), **employee** (view only). Admins and managers invite people by email. |
| **Demand forecasting** | Holt-Winters model (level, damped trend, weekly seasonality), tuned per product on a 28-day backtest and shown alongside a naive baseline. Includes 80% ranges. |
| **Inventory & reorder alerts** | Safety stock, reorder point, days of cover, projected stockout and suggested quantity for every product and location. |
| **Daily email digest** | What's out of stock, at its reorder point or overdue, plus open market & location signals. High-priority signals are also emailed straight away to admins and managers (at most 3 a day). One-click unsubscribe. |
| **Messages from the team** | Any member can report a shortage, damage, a delay or a wrong price, optionally with the quantity actually counted. Admins and managers get a counter and an email, apply the count with one click, or close the message with a reply. Existing buyers become managers and warehouse staff become employees. |
| **Supplier scoring** | Built from PO history: on-time 35%, fill rate 20%, quality 20%, cost 15%, lead time 10%. Includes risk flags. |
| **Purchase orders** | Suggested POs per supplier and destination. Draft, place, receive (updates stock) or cancel, with role checks. |
| **Market & location signals** | Hourly checks of news (GDELT), severe weather (US National Weather Service, Open-Meteo), public holidays and factory closures, exchange rates (ECB) and fuel prices (FRED) for each location's city and each supplier country. Flags coverage spikes and suggests changes, such as more demand before a storm or extra lead time before Lunar New Year. Suggestions change forecasts and reorder points only once a buyer or admin applies them. An optional AI model (Anthropic API) can read the headlines behind news spikes. Locations are set in Settings > Locations. |
| **Assistant** | Rule-based plain-language questions answered from live data. |
| **Data import** | Any .csv or .xlsx, any file name, one or several. The app works out what each file and sheet holds and which column is which (title rows, `;`/tab files, Windows text, `$` and `1,240`, common date formats; an ambiguous day/month order is asked once and remembered), you fix wrong guesses with dropdowns, then a demo shows new/changed/unchanged/skipped rows, before-and-after examples and the effect on the plan. **Look around the app** opens the real pages on the new data, read-only. **Accept** applies exactly that, **Reject** discards it. Imports only add and update (never delete); purchase orders, signals and adjustments made in the app are left alone; the first real import replaces the sample company. The latest import can be undone for 14 days; uploaded files are deleted on accept/reject and after 24 hours. Optional, off-by-default AI help for unclear files (see COMPLIANCE.md). Code: `planning/import_*.py`, one file per step (see Layout). |
| **Legal & privacy** | Privacy, Terms, Refund and Cookie policies, company information, a consent banner, data export and deletion, and privacy requests. See **COMPLIANCE.md**. |

## Run it

You need **Python 3.11 or newer** (https://www.python.org/downloads/; on Windows, tick *Add python.exe to PATH*)
and **Node.js 20 or newer** (https://nodejs.org/). Run every command in this file from the project folder. They are
the same on Windows (PowerShell or Command Prompt), macOS and Linux:

```bash
npm run setup     # the first time, and after pulling changes
npm start         # the web version on http://localhost:8000 and the phone app on http://localhost:8001 (Ctrl+C stops both)
```

`npm run setup` creates the backend's Python environment (`backend/.venv`) with the packages in
`backend/requirements.txt`, installs the frontend's packages, and builds the frontend twice: the web version into
`frontend/dist` and the phone app into `frontend/dist-mobile`, which is what the backend serves. If `backend/.venv` was made on another computer, or by a Python that has since been removed,
setup replaces it. If the server ever says the pages have not been built yet, run `npm run setup` again.

Open http://localhost:8000 and create an account. New organizations start with sample data.

The website and the app have separate start addresses:

| Address | What opens |
| --- | --- |
| http://localhost:8000/ | The website: home page, pricing, sign-in, legal pages, and the pages emailed links open (password reset, invitations ...) |
| http://localhost:8000/app/ | The app: dashboard and every page that needs sign-in. Signed out, it sends you to sign-in |

Signing in takes you to the app; signed in, the website shows an **Open the app** button. Old links to app pages,
such as `/#/signals`, still work: they move to `/app/#/signals`. The same addresses work on port 5173.

### Web version and phone app

The web version (for computers: laptops, desktops) and the phone app are two separate builds of the same code,
each on its own address. They share the backend, the data and the accounts.

| Address | What opens |
| --- | --- |
| http://localhost:8000 | **Web version**: the website and the desktop app (sidebar, wide tables). `npm run start:web` alone |
| http://localhost:8001 | **Phone app**: a welcome screen with sign-in and the demo, then the app with a bottom tab bar. No marketing pages. Installable: open it on a phone and use *Add to Home Screen*. `npm run start:mobile` alone |

On a computer, the phone app shows itself inside a phone-sized frame. To open it on a real phone, the phone must reach
this computer: start it with `--host 0.0.0.0` (for example `npm run start:mobile -- --host 0.0.0.0`) and open
`http://<this computer's address>:8001` on a phone on the same Wi-Fi. The code for the phone app is in
`frontend/src/mobile/`, its install files in `frontend/public-mobile/`, and `IS_MOBILE_APP` (`src/lib/target.ts`) marks
the few places where the two builds differ. Background jobs run only in the web version's server.

Creating an account takes two steps: you enter your company, name and email address, and the app emails
a link where you choose your password. On your own computer no mail server is set, so the email is saved
to a file instead. Print its link with:

```bash
npm run outbox           # the newest saved email: who it is for, subject, links
npm run outbox -- 5      # the newest five
```

The same command shows invitation and password-reset links. Each link works once.

For frontend work with hot reload, run these two in separate terminals (the frontend passes `/api` on to port 8000):

```bash
npm run dev:backend      # the backend on port 8000; it restarts when you save a Python file
npm run dev:frontend     # the web version on http://localhost:5173; it updates as soon as you save a React or CSS file
npm run dev:mobile       # the phone app on http://localhost:5174 (a third terminal, if you work on it)
```

Run `npm run build` to refresh both builds the backend serves on ports 8000 and 8001.

## Test it

```bash
npm test          # backend: security and behaviour tests
npm run lint      # frontend: code style and likely mistakes
npm run build     # frontend: types and a production build
npm run check     # all three, one after another
```

The backend tests use a throw-away data folder and never call an outside service. Run `npm run check` before handing changes to someone else. `SECURITY.md` lists optional scanners (`bandit`, `pip-audit`, `ruff`, `npm audit`) that should also come back clean.

## Develop in VS Code

Open `supply-chain-ai.code-workspace` (or the folder) in VS Code and install the recommended extensions when asked.

- **First time on a new computer:** Terminal > Run Task > *Set up (first time, and after pulling changes)*. Then pick the backend's Python for code completion: Ctrl+Shift+P (Cmd+Shift+P on a Mac) > *Python: Select Interpreter* > the one in `backend/.venv` (`backend\.venv\Scripts\python.exe` on Windows).
- **Run app (live reload):** press Ctrl+Shift+B (Cmd+Shift+B on a Mac; or Terminal > Run Build Task). It starts the backend on port 8000, which restarts when you save a Python file, and the frontend on http://localhost:5173, which updates as soon as you save a React or CSS file. The browser opens automatically. Use port 5173 while developing. Port 8000 serves the last `npm run build`.
- **Debug:** in Run and Debug (Ctrl+Shift+D, or Cmd+Shift+D on a Mac), choose *Full app: debug* to stop at breakpoints in both the Python and the React code.
- **Run the tests:** Terminal > Run Task > *Run backend tests*.
- If a task says port 8000 or 5173 is in use, the app is already running somewhere else, for example in another terminal or preview window. Stop that copy first.

## Demo without signing up

*Try the demo* on the home page, pricing header and sign-in page gives each visitor a private sample company. Visitors can use everything except email, billing, team invites, data import and export, and organization deletion. The company is deleted when they click *End demo* or after 24 hours. Set `SCM_DISABLE_DEMO=1` to turn it off. `DEMO_MAX_ACTIVE` caps how many demos can exist at once (default 300, about 4 MB each).

*Skip sign-in* on the sign-in page opens one shared test account, a full account with sample data and no demo limits, without signing up or confirming an email address. You can also sign in to it by typing the login `test` and the password `this`. It is off unless `SCM_TEST_ACCOUNT=1`. Everyone who uses it shares the same account, so switch it on only for a site with no real customers.

## Configuration

Settings come from three places. Keep them apart: only the third may hold anything secret.

**1. `backend/site_config.json`:** business details, prices, policy dates, analytics and the product name. Fill in every `[FILL IN]`. Most of this file is shown on public pages, so never put a key or password in it.

**2. Environment variables** for settings that are not secret:

| What | Variable |
|---|---|
| Public address (an `https://` address turns on secure cookies and HSTS) | `PUBLIC_URL` |
| Email server | `SMTP_HOST`, `SMTP_PORT` (587, or 465 for implicit TLS), `SMTP_USER`, `MAIL_FROM`. **Required on a real site:** sign-up, invitations and password resets all depend on email, and answer "503" until it is set. Only while `PUBLIC_URL` is a `localhost` address are emails saved to `backend/data/outbox/*.eml` instead (they contain sign-in links, so a real site never writes them to disk). |
| Daily digest time | `DIGEST_HOUR` (default 7, server local time). Set `SCM_DISABLE_SCHEDULER=1` to turn background jobs off. |
| Analytics | `PLAUSIBLE_DOMAIN`. Page visits are counted only after a visitor opts in. No outside script is loaded: our own code sends the page's name to `analytics.events_url` from `site_config.json`. The browser only sends it to an `https://` address on Plausible's host (`plausible.io`); for a self-hosted Plausible, also add its host to `PROVIDER_HOSTS` in `frontend/src/utils/analytics.ts`. |
| Stripe prices | `STRIPE_PRICE_<PLAN>_<INTERVAL>` (for example `STRIPE_PRICE_GROWTH_YEARLY`), or `stripe_price_monthly` / `stripe_price_yearly` in `site_config.json`. |
| Market & location signals | Checks every `SIGNALS_INTERVAL_MIN` minutes (default 60). Set `SCM_DISABLE_SIGNALS=1` to turn them off. |
| AI news analysis | `SIGNALS_AI_DAILY_LIMIT` caps calls a day (default 40). `SIGNALS_AI_MODEL` sets the model (default `claude-opus-5-5`). Only public headlines and place names are sent. |
| Largest data import | `MAX_IMPORT_MB` (default 100) |
| Data folder | `SCM_DATA_DIR` (default `backend/data/`, which holds customer data, so back it up and never share it) |

**3. Secrets** (API keys and passwords) are kept outside the project folder and set with a command that hides what you type:

```bash
npm run secrets -- set STRIPE_SECRET_KEY
npm run secrets -- list
```

| Secret | Turns on |
|---|---|
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | Payments. Until both are set, with a price for every plan, Billing runs in "not connected" mode. Webhook address: `/api/billing/webhook`. |
| `ANTHROPIC_API_KEY` | AI news analysis (optional) |
| `OPEN_METEO_API_KEY` | Commercial weather use outside the US |
| `SMTP_PASSWORD` | Signing in to the email server |

On a hosting provider, set the same names in its secret manager instead. `SECURITY.md` explains the details.

## Running in Docker

The `Dockerfile` builds the website's pages and packs them with the server into one image. The server answers `/api` and sends the pages for every other address, so the whole site runs from one container on one address.

```bash
docker build -t supply-chain-ai .
docker run -p 8000:8000 -v scm-data:/data -e PUBLIC_URL=http://localhost:8000 supply-chain-ai
```

To run it on a hosting provider (Render, Railway, Fly.io or a server of your own):

- **Give it a persistent disk mounted at `/data`.** Every account and all customer data are SQLite files in that folder. Without a disk they are lost on every restart or redeploy. Back the disk up.
- **Run exactly one container.** The background jobs (digests, signals) run inside the server, and SQLite expects only one server writing to it. Don't scale it out or turn on more workers.
- **Set the settings and secrets above** in the provider's dashboard: at least `PUBLIC_URL` (the site's `https://` address) and the email server. The container listens on `$PORT` (default 8000), which most providers set themselves.
- **Set `FORWARDED_ALLOW_IPS`** to the provider's proxy addresses, so rate limits see each visitor's own address rather than the proxy's.
- **Don't use a serverless host** such as Vercel or Netlify Functions. Their disks are temporary and they don't keep a server running between requests, so data would vanish and background jobs would never run.

The image holds the website only. The phone app (`app.mobile`, `frontend/dist-mobile`) isn't included.

## Testing payments locally

1. In the Stripe dashboard (test mode), create the products and prices, and copy the secret key.
2. Install the Stripe CLI and run `stripe listen --forward-to localhost:8000/api/billing/webhook`. It prints the webhook secret.
3. Store both with `npm run secrets -- set STRIPE_SECRET_KEY` and `npm run secrets -- set STRIPE_WEBHOOK_SECRET`, and set the six `STRIPE_PRICE_...` variables.
4. In the app, go to Settings > Billing > Choose, and pay with Stripe's test card `4242 4242 4242 4242`.

## Handling privacy requests

```bash
npm run privacy -- privacy-requests        # verified requests waiting for you
npm run privacy -- export-user EMAIL       # what we hold about someone
npm run privacy -- delete-user EMAIL       # erase them (shows what will go, then asks you to type the address again)
npm run privacy -- complete REQUEST_ID
```

The tool works directly on the data folder. On macOS and Linux it only runs as the operating-system account that owns it.

## Layout

```
package.json               the project's commands (npm run setup, npm start, npm test ...): the same on every system
scripts/
  setup.mjs                npm run setup: Python environment and packages, frontend packages, frontend build
  run_python.mjs           runs a command with the backend's own Python (npm start, npm test, npm run secrets ...)
  find_python.mjs          finds backend/.venv's Python (bin/ or Scripts\), and a Python 3.11+ to create it with
backend/
  site_config.json         business details, prices, policy versions (no secrets)
  requirements.in          the Python packages the backend uses directly, pinned: change dependencies here
  requirements.txt         made from requirements.in: every package needed, pinned, with the hashes of its files
  pyproject.toml           settings for the optional formatter, linter and security scanner
  app/
    main.py                entry point: switches on the protections, the API routers and the frontend files
    config.py              settings that are not secret (site_config.json and environment variables)
    database.py            per-organization databases (data/orgs/org_<id>.db)
    background.py          background jobs: hourly upkeep, daily digest, signal checks
    deferred.py            bounded background workers for work finished after a request is answered
    file_replace.py        swaps a finished file in for an old one, waiting while Windows still has it open
    security/              every protection shared by the whole app (see SECURITY.md)
      credentials.py       API keys and passwords: where they are stored, how they are read, the command line
      outbound_http.py     the only place that calls other services: allow-listed hosts, HTTPS only
      request_guards.py    forged-request check, request size limit, browser security headers
      rate_limiting.py     limits on sign-in attempts, sign-ups, demos, emails, emailed links and API calls
      validation.py        checks on email addresses and names
      storage.py           keeps the data folder readable by the server's own user only
      log_safety.py        keeps tokens and forged lines out of logs and the operator's terminal
    api/                   HTTP endpoints only
      auth.py              two-step sign-up, sign-in, demo, password reset, invitations
      planning.py          dashboard, inventory, forecasts, suppliers, purchase orders, assistant
      settings.py          account, team, billing, data import, export, deletion
      public.py            site settings, privacy requests, unsubscribe, cookie consent, Stripe webhook
      signals.py           signals, adjustments, location places
      dependencies.py      signed-in user, role checks, session cookie
    accounts/
      users.py             organizations, users, sessions, one-time links, team rules, consents (central app.db)
      passwords.py         password rules and scrypt hashing
      billing.py           Stripe subscriptions, refunds, webhooks
      demo.py              try-without-signing-up demo organizations (24 h, auto-deleted)
      privacy_cli.py       operator command line for privacy requests
    planning/
      forecasting.py       Holt-Winters model and per-product forecasts
      adjustments.py       applied signal adjustments (extra demand, extra lead time)
      suppliers.py         supplier scorecards and best supplier per product
      inventory.py         reorder advice and suggested purchase orders
      cache.py             per-organization cache of planning results
      assistant.py         rule-based assistant
      sample_data.py       sample company generator
      import_reading.py    data import, step 1: reads .csv/.xlsx uploads safely (size, row and zip-bomb limits)
      import_values.py     data import: numbers and dates as people write them ("$1,240", "11/02/2026")
      import_recognise.py  data import, step 2: what each sheet holds and which column is which
      import_ai.py         data import: optional, off-by-default AI suggestions for sheets the rules can't place
      import_plan.py       data import, step 3: rows -> clean records to add or update
      import_apply.py      data import, step 4: applies those records to a database, with a report of the changes
      import_session.py    data import workflow: upload, analyse, demo, accept, reject, undo, history
    signals/
      monitor.py           runs the checks (hourly or on demand) and sends high-priority emails
      news.py, weather.py, holidays.py, markets.py   one module per kind of check
      news_ai.py           optional AI analysis of news spikes
      watch_list.py        which cities and supplier countries each organization watches
      places.py            countries, US states, currencies, factory closures
      sources.py           one function per outside data service (GDELT, NWS, Open-Meteo, Nager.Date, Frankfurter, FRED)
      source_cache.py      shared cache of their answers, source status, AI readings
      store.py             saved signals and adjustments: list, apply, dismiss
      common.py            shared date and label helpers
    notifications/
      mailer.py            SMTP (or, in local development only, saved files), unsubscribe headers
      outbox.py            development helper: print the links in saved emails
      stock_digest.py      daily stock-alert digest
  tests/                   security and behaviour tests (npm test)
frontend/src/
  App.tsx                  routing, sign-in gating, page titles, focus management, page-view counting
  api/                     HTTP client and data types
  state/                   app context and role permissions
  hooks/                   data loading, chart colours for the current theme
  lib/                     theme switching (theme.ts), the cn() class-name helper (utils.ts), and which pages
                           belong to the website (/) or the app (/app/) (areas.ts)
  utils/                   formatting, labels, named symbols (symbols.ts), link checks (safeLinks.ts), cookie consent,
                           emailed-link tokens (linkToken.ts), first-party page counts (analytics.ts)
  components/              shared building blocks (badges, chart frame, form fields, logo, theme switch, cookie banner...)
  components/ui/           shadcn/ui-style primitives (button, card)
  layout/                  signed-in and public page frames, navigation, phone tab bar, tables-to-cards on phones
  styles.css               the design system: Tailwind CSS, colour tokens for light and dark, component classes
  pages/app/               dashboard, inventory, signals, forecasts, suppliers, purchase orders, assistant
  pages/settings/          settings page and one file per tab
  pages/public/            landing, pricing, sign-in and sign-up, privacy requests, unsubscribe
  pages/legal/             one file per legal page
.github/workflows/checks.yml   the checks GitHub runs after every push (tests, linters, security scans)
.editorconfig              text encoding, line endings and indentation for every editor
.gitattributes, .gitignore line endings under Git, and what must never be committed
run-settings/launch.json   the ways to start the project locally, each one runs an npm command:
                             website-built           the finished website and API on port 8000
                             website-backend-dev     the API on port 8000, restarts when Python code changes
                             website-frontend-dev    the website on port 5173, updates as you edit (needs the backend)
                             phone-app-built         the finished phone app on port 8001
                             phone-app-frontend-dev  the phone app on port 5174, updates as you edit
.vscode/                   VS Code tasks (run, test), debugging and recommended extensions
supply-chain-ai.code-workspace   open this in VS Code
README.md                  this file
SECURITY.md                how the app is protected and where API keys are kept
COMPLIANCE.md              the 20-item launch checklist and what's left to do
THIRD_PARTY_NOTICES.md     dependency licences and external services
```

## Conventions for anyone changing the code

- **Names.** A file's name says what it does (`import_reading.py` reads uploaded files, `run_python.mjs` runs Python). Files and folders use lower-case words with underscores in Python and in `scripts/` (`stock_digest.py`, `find_python.mjs`) and the usual React style in the frontend (`BillingTab.tsx` for components, `safeLinks.ts` for helpers). No spaces or special characters in any file or folder name.
- **Windows and macOS.** Project commands go through `package.json` and `scripts/`, never through `.venv/bin` or `.venv\Scripts` directly. Open text files with `encoding="utf-8"`, and replace a file that others may be reading with `file_replace.replace`, not `os.replace` (Windows refuses to replace a file that is open).
- **Plain text source.** Source files contain only ASCII characters, so they copy safely between editors and operating systems. Symbols shown in the interface have names in `frontend/src/utils/symbols.ts`, are written as HTML entities in markup (`&middot;`), and as named escapes in Python (`"\N{EN DASH}"`). `.editorconfig` sets UTF-8 and Unix line endings.
- **Styling.** Use Tailwind utilities (`flex gap-2 text-muted-foreground`) or the component classes in `frontend/src/styles.css` (`btn primary`, `card`, `badge`). Colours always come from the tokens at the top of `styles.css` (`--accent`, `--surface`...; in Tailwind `bg-primary`, `bg-card`, `text-muted-foreground`), never a fixed colour, so light and dark both work. To add a ready-made component, run `npx shadcn@latest add <name>` in `frontend/` (free; `components.json` is set up). Tables with a header row turn into cards on phones automatically.
- **Database queries.** Write every statement as fixed text with `?` or `:name` placeholders. Never build SQL with f-strings, `+` or `.format()`; a test fails if you do.
- **Calling other services.** Go through `security/outbound_http.py` and add the host to its allow-list. Do not use `urllib` or `requests` directly.
- **Secrets.** Add the name to `KNOWN_SECRETS` in `security/credentials.py` and read it with `credentials.get(...)`. Never read keys with `os.environ` and never write them to a file in the project.
- **Made-up values in tests.** Take the passwords, keys and tokens a test needs from `backend/tests/support.py`. Never type a value shaped like a real key or token into a file, even an invented one: the tools that scan repositories for leaked secrets cannot tell the difference, and a committed value stays in the history. `tests/test_no_secrets_in_source.py` checks every file for this.
- **Text from people or other services** is validated on the way in (`security/validation.py`) and escaped with `html.escape` wherever it is put into an HTML email. React escapes it in the browser.

## Before launch

See the **Before you launch** list in `COMPLIANCE.md`. The main items are your business details, real prices, completing the Data Processing Addendum draft, a lawyer's review of the policies, and a payment provider.
