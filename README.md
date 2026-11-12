# Supply Chain AI

Supply chain planning software for retail and distribution businesses, built to be used internally and sold as a subscription (SaaS).

New to the project? Read this file for how to run it and where things are, `SECURITY.md` for how it is protected and where API keys go, and `COMPLIANCE.md` for what is left to do before launch.

## Features

| Area | How it works |
|---|---|
| **Accounts & roles** | Each organization gets its own separate database. Roles: **admin** (everything), **buyer** (purchase orders), **warehouse** (receiving). Admins invite people by email. |
| **Demand forecasting** | Holt-Winters model (level, damped trend, weekly seasonality), tuned per product on a 28-day backtest and shown alongside a naive baseline. Includes 80% ranges. |
| **Inventory & reorder alerts** | Safety stock, reorder point, days of cover, projected stockout and suggested quantity for every product and location. |
| **Daily email digest** | What's out of stock, at its reorder point or overdue, plus open market & location signals. High-priority signals are also emailed straight away to admins and buyers (at most 3 a day). One-click unsubscribe. |
| **Supplier scoring** | Built from PO history: on-time 35%, fill rate 20%, quality 20%, cost 15%, lead time 10%. Includes risk flags. |
| **Purchase orders** | Suggested POs per supplier and destination. Draft, place, receive (updates stock) or cancel, with role checks. |
| **Market & location signals** | Hourly checks of news (GDELT), severe weather (US National Weather Service, Open-Meteo), public holidays and factory closures, exchange rates (ECB) and fuel prices (FRED) for each location's city and each supplier country. Flags coverage spikes and suggests changes, such as more demand before a storm or extra lead time before Lunar New Year. Suggestions change forecasts and reorder points only once a buyer or admin applies them. An optional AI model (Anthropic API) can read the headlines behind news spikes. Locations are set in Settings > Locations. |
| **Assistant** | Rule-based plain-language questions answered from live data. |
| **Data import** | Any .csv or .xlsx, any file name, one or several. The app works out what each file and sheet holds and which column is which (title rows, `;`/tab files, Windows text, `$` and `1,240`, common date formats; an ambiguous day/month order is asked once and remembered), you fix wrong guesses with dropdowns, then a demo shows new/changed/unchanged/skipped rows, before-and-after examples and the effect on the plan. **Look around the app** opens the real pages on the new data, read-only. **Accept** applies exactly that, **Reject** discards it. Imports only add and update (never delete); purchase orders, signals and adjustments made in the app are left alone; the first real import replaces the sample company. The latest import can be undone for 14 days; uploaded files are deleted on accept/reject and after 24 hours. Optional, off-by-default AI help for unclear files (see COMPLIANCE.md). Code: `planning/data_import.py` (reading), `import_recognise.py`, `import_plan.py` + `import_apply.py` (changes), `import_session.py` (workflow). |
| **Legal & privacy** | Privacy, Terms, Refund and Cookie policies, company information, a consent banner, data export and deletion, and privacy requests. See **COMPLIANCE.md**. |

## Run it

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8000
```

Open http://localhost:8000 and create an account. New organizations start with sample data.

The website and the app have separate start addresses:

| Address | What opens |
| --- | --- |
| http://localhost:8000/ | The website: home page, pricing, sign-in, legal pages, and the pages emailed links open (password reset, invitations ...) |
| http://localhost:8000/app/ | The app: dashboard and every page that needs sign-in. Signed out, it sends you to sign-in |

Signing in takes you to the app; signed in, the website shows an **Open the app** button. Old links to app pages,
such as `/#/signals`, still work: they move to `/app/#/signals`. The same addresses work on port 5173.

Creating an account takes two steps: you enter your company, name and email address, and the app emails
a link where you choose your password. On your own computer no mail server is set, so the email is saved
to a file instead. Print its link with:

```bash
cd backend
.venv/bin/python -m app.notifications.outbox      # the newest saved email: who it is for, subject, links
```

The same command shows invitation and password-reset links. Each link works once.

For frontend work with hot reload (it proxies `/api` to port 8000):

```bash
cd frontend && npm install && npm run dev
```

Run `npm run build` in `frontend/` to refresh the version the backend serves on port 8000.

## Ask for UI changes by clicking

While the app runs on your own computer, three buttons float in the bottom-left corner of every page. That
works both in the built app at http://localhost:8000 and in the live-reload version at http://localhost:5173
(`cd frontend && npm run dev`, or the **frontend-live** preview in the Claude app), in any browser:

1. **Mark something**, then click any part of the page (Esc cancels). A small form opens: tick one or more quick
   choices ("I don't like it", "Too big", "Colour", "Remove it"...) and/or write what you'd like instead.
2. Then press one of:
   - **Send to Claude**: Claude makes the change straight away, as long as a Claude chat is open and watching
     for notes (ask it to "watch my UI notes"). The note shows a spinner in **Notes** and turns into a green tick
     with a short description of the change when it's done.
   - **Save for later**: collect notes as you go, then type `/ui-notes` in the Claude chat to have all open
     notes applied at once.
   - **Copy text instead**: copies a ready-made message to paste into the chat. Where the clipboard is blocked
     (as in the Claude app's browser pane), the text is shown so you can copy it by hand.

   You don't have to pick a quick choice or write anything: an empty note means "I don't like it, please improve it".

### Change it yourself: Edit look

**Edit look** opens a panel on the right (at the bottom on a phone). Click any part of the page to select it, then:

- **Drag it** to another place: a blue line shows where it will land. **Earlier** / **Later** swap it with its
  neighbours, **Parent** selects the box around it, **Hide** removes it.
- Change its **colours** (theme colours as swatches, or any colour), **text** size, weight and alignment,
  **space** inside, above, below and between items, and its **corners**, **width** and **shadow**.
- The **Theme colours** tab changes a colour everywhere it's used (brand colour, backgrounds, text ...), separately
  for the light and dark theme (switch with the Light / Dark buttons there).
- Hold **Alt** (Option on a Mac) to click the page normally while the panel is open. **Reset** undoes the selected
  part, the arrow button at the bottom undoes everything.

What you see is a preview: nothing changes the code until you press **Send to Claude** (or **Later**, then
`/ui-notes`). Claude then writes exactly those changes into the code. The preview stays on screen until Claude
has finished; the built app on port 8000 then reloads by itself to show the real version.

**Notes** lists everything you've marked, with a delete button and **Copy open notes**. Notes are kept in
`frontend/ui-notes.json` on your computer only (Git ignores it), through `backend/app/api/ui_notes.py`. The server
offers the tool only while the site's public address is this computer and only to requests from this computer,
so a real deployment never shows it: the tool's code is a separate file in the build that customers' browsers
never load.

## Test it

```bash
cd backend && .venv/bin/python -m unittest     # security and behaviour tests
cd frontend && npm run lint && npm run build   # code style, types and a production build
```

The backend tests use a throw-away data folder and never call an outside service. Run both commands before handing changes to someone else. `SECURITY.md` lists optional scanners (`bandit`, `pip-audit`, `ruff`, `npm audit`) that should also come back clean.

## Develop in VS Code

Open `supply-chain-ai.code-workspace` (or the folder) in VS Code and install the recommended extensions when asked.

- **Run app (live reload):** press Cmd+Shift+B (Terminal > Run Build Task). It starts the backend on port 8000, which restarts when you save a Python file, and the frontend on http://localhost:5173, which updates as soon as you save a React or CSS file. The browser opens automatically. Use port 5173 while developing. Port 8000 serves the last `npm run build`.
- **Debug:** in Run and Debug (Cmd+Shift+D), choose *Full app: debug* to stop at breakpoints in both the Python and the React code.
- **Run the tests:** Terminal > Run Task > *Run backend tests*.
- **First time on a new computer:** Terminal > Run Task > *Install dependencies (first time)*.
- If a task says port 8000 or 5173 is in use, the app is already running somewhere else, for example in another terminal or preview window. Stop that copy first.

## Demo without signing up

*Try the demo* on the home page, pricing header and sign-in page gives each visitor a private sample company. Visitors can use everything except email, billing, team invites, data import and export, and organization deletion. The company is deleted when they click *End demo* or after 24 hours. Set `SCM_DISABLE_DEMO=1` to turn it off. `DEMO_MAX_ACTIVE` caps how many demos can exist at once (default 300, about 4 MB each).

## Configuration

Settings come from three places. Keep them apart: only the third may hold anything secret.

**1. `backend/site_config.json`:** business details, prices, policy dates, analytics and the product name. Fill in every `[FILL IN]`. Most of this file is shown on public pages, so never put a key or password in it.

**2. Environment variables** for settings that are not secret:

| What | Variable |
|---|---|
| Public address (an `https://` address turns on secure cookies and HSTS) | `PUBLIC_URL` |
| Email server | `SMTP_HOST`, `SMTP_PORT` (587, or 465 for implicit TLS), `SMTP_USER`, `MAIL_FROM`. **Required on a real site:** sign-up, invitations and password resets all depend on email, and answer "503" until it is set. Only while `PUBLIC_URL` is a `localhost` address are emails saved to `backend/data/outbox/*.eml` instead (they contain sign-in links, so a real site never writes them to disk). |
| Daily digest time | `DIGEST_HOUR` (default 7, server local time). Set `SCM_DISABLE_SCHEDULER=1` to turn background jobs off. |
| Analytics | `PLAUSIBLE_DOMAIN`. Page visits are counted only after a visitor opts in. No outside script is loaded: our own code sends the page's name to `analytics.events_url` from `site_config.json`. |
| Stripe prices | `STRIPE_PRICE_<PLAN>_<INTERVAL>` (for example `STRIPE_PRICE_GROWTH_YEARLY`), or `stripe_price_monthly` / `stripe_price_yearly` in `site_config.json`. |
| Market & location signals | Checks every `SIGNALS_INTERVAL_MIN` minutes (default 60). Set `SCM_DISABLE_SIGNALS=1` to turn them off. |
| AI news analysis | `SIGNALS_AI_DAILY_LIMIT` caps calls a day (default 40). `SIGNALS_AI_MODEL` sets the model (default `claude-opus-5-5`). Only public headlines and place names are sent. |
| Largest data import | `MAX_IMPORT_MB` (default 100) |
| Data folder | `SCM_DATA_DIR` (default `backend/data/`, which holds customer data, so back it up and never share it) |

**3. Secrets** (API keys and passwords) are kept outside the project folder and set with a command that hides what you type:

```bash
cd backend
.venv/bin/python -m app.security.credentials set STRIPE_SECRET_KEY
.venv/bin/python -m app.security.credentials list
```

| Secret | Turns on |
|---|---|
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | Payments. Until both are set, with a price for every plan, Billing runs in "not connected" mode. Webhook address: `/api/billing/webhook`. |
| `ANTHROPIC_API_KEY` | AI news analysis (optional) |
| `OPEN_METEO_API_KEY` | Commercial weather use outside the US |
| `SMTP_PASSWORD` | Signing in to the email server |

On a hosting provider, set the same names in its secret manager instead. `SECURITY.md` explains the details.

## Testing payments locally

1. In the Stripe dashboard (test mode), create the products and prices, and copy the secret key.
2. Install the Stripe CLI and run `stripe listen --forward-to localhost:8000/api/billing/webhook`. It prints the webhook secret.
3. Store both with `python -m app.security.credentials set STRIPE_SECRET_KEY` and `... set STRIPE_WEBHOOK_SECRET`, and set the six `STRIPE_PRICE_...` variables.
4. In the app, go to Settings > Billing > Choose, and pay with Stripe's test card `4242 4242 4242 4242`.

## Handling privacy requests

```bash
cd backend
.venv/bin/python -m app.accounts.privacy_cli privacy-requests        # verified requests waiting for you
.venv/bin/python -m app.accounts.privacy_cli export-user EMAIL       # what we hold about someone
.venv/bin/python -m app.accounts.privacy_cli delete-user EMAIL       # erase them (shows what will go, then asks you to type the address again)
.venv/bin/python -m app.accounts.privacy_cli complete REQUEST_ID
```

The tool works directly on the data folder and only runs as the operating-system account that owns it.

## Layout

```
backend/
  site_config.json         business details, prices, policy versions (no secrets)
  requirements.txt         Python dependencies, pinned
  pyproject.toml           settings for the optional formatter, linter and security scanner
  app/
    main.py                entry point: switches on the protections, the API routers and the frontend files
    config.py              settings that are not secret (site_config.json and environment variables)
    database.py            per-organization databases (data/orgs/org_<id>.db)
    background.py          background jobs: hourly upkeep, daily digest, signal checks
    deferred.py            bounded background workers for work finished after a request is answered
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
      ui_notes.py          development only: storage for the click-to-change UI notes tool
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
      data_import.py       CSV/XLSX import with validation and upload limits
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
  tests/                   security and behaviour tests (python -m unittest)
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
  dev/                     development-only "UI notes" tool (click a part of the page to ask for a change)
frontend/dev/watch_ui_notes.py  lets a Claude chat pick up notes sent with "Send to Claude"
.claude/skills/ui-notes/   the /ui-notes command: Claude applies the saved notes
.github/workflows/checks.yml   the checks GitHub runs after every push (tests, linters, security scans)
.editorconfig              text encoding, line endings and indentation for every editor
.gitattributes, .gitignore line endings under Git, and what must never be committed
.vscode/                   VS Code tasks (run, test), debugging and recommended extensions
supply-chain-ai.code-workspace   open this in VS Code
README.md                  this file
SECURITY.md                how the app is protected and where API keys are kept
COMPLIANCE.md              the 20-item launch checklist and what's left to do
THIRD_PARTY_NOTICES.md     dependency licences and external services
```

## Conventions for anyone changing the code

- **Names.** Files and folders use lower-case words with underscores in Python (`data_import.py`) and the usual React style in the frontend (`BillingTab.tsx` for components, `safeLinks.ts` for helpers). No spaces or special characters in any file or folder name.
- **Plain text source.** Source files contain only ASCII characters, so they copy safely between editors and operating systems. Symbols shown in the interface have names in `frontend/src/utils/symbols.ts`, are written as HTML entities in markup (`&middot;`), and as named escapes in Python (`"\N{EN DASH}"`). `.editorconfig` sets UTF-8 and Unix line endings.
- **Styling.** Use Tailwind utilities (`flex gap-2 text-muted-foreground`) or the component classes in `frontend/src/styles.css` (`btn primary`, `card`, `badge`). Colours always come from the tokens at the top of `styles.css` (`--accent`, `--surface`...; in Tailwind `bg-primary`, `bg-card`, `text-muted-foreground`), never a fixed colour, so light and dark both work. To add a ready-made component, run `npx shadcn@latest add <name>` in `frontend/` (free; `components.json` is set up). Tables with a header row turn into cards on phones automatically.
- **Database queries.** Write every statement as fixed text with `?` or `:name` placeholders. Never build SQL with f-strings, `+` or `.format()`; a test fails if you do.
- **Calling other services.** Go through `security/outbound_http.py` and add the host to its allow-list. Do not use `urllib` or `requests` directly.
- **Secrets.** Add the name to `KNOWN_SECRETS` in `security/credentials.py` and read it with `credentials.get(...)`. Never read keys with `os.environ` and never write them to a file in the project.
- **Made-up values in tests.** Take the passwords, keys and tokens a test needs from `backend/tests/support.py`. Never type a value shaped like a real key or token into a file, even an invented one: the tools that scan repositories for leaked secrets cannot tell the difference, and a committed value stays in the history. `tests/test_no_secrets_in_source.py` checks every file for this.
- **Text from people or other services** is validated on the way in (`security/validation.py`) and escaped with `html.escape` wherever it is put into an HTML email. React escapes it in the browser.

## Before launch

See the **Before you launch** list in `COMPLIANCE.md`. The main items are your business details, real prices, completing the Data Processing Addendum draft, a lawyer's review of the policies, and a payment provider.
