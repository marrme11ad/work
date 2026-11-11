# Third-party software, fonts and images

Audited 2026-11-11. Regenerate this list whenever dependencies change.

## Summary

| Check | Result |
|---|---|
| Licences | All permissive (MIT, ISC, BSD-3-Clause, Apache-2.0, PSF-2.0), plus the SIL Open Font Licence 1.1 for the Inter font (free for commercial use, including in a paid product; the font itself may not be sold on its own). No copyleft (GPL/AGPL) licences. Nothing to pay for. |
| Known vulnerabilities | `npm audit`: 0, including development tools. `pip-audit`: 0 (checked 2026-11-11). Run both before each release. `frontend/package.json` has one `overrides` entry that gives the linter a patched `minimatch`; remove it once `typescript-eslint` depends on minimatch 11 or later itself. |
| Tracking / telemetry SDKs | None that send data. `opentelemetry-api` is pulled in by FastAPI and the Anthropic SDK, but only the no-op API is installed (no SDK or exporter), so it collects and sends nothing. |
| Network calls from the frontend bundle | No script, font or image is loaded from a third party. The one outside call is a page-view count (the page's name only) sent by our own code to Plausible, and only after a visitor opts in and an analytics domain is configured. |
| Fonts | Inter (`@fontsource-variable/inter`, SIL Open Font Licence 1.1, by Rasmus Andersson). Bundled with the app and served from our own server, never from Google Fonts or another CDN. |
| Images and icons | Icons come from Lucide (`lucide-react`, ISC licence), bundled with the app. The logo mark is drawn in code (`frontend/src/components/Logo.tsx`) and owned by us. A few status markers are still standard Unicode characters. Charts are generated SVG. If you add photos or other artwork, record their source and licence below. |

## Frontend (shipped to browsers)

| Package | Licence |
|---|---|
| @babel/runtime@7.29.10 | MIT |
| class-variance-authority@0.7.1 | Apache-2.0 |
| clsx@2.1.1 | MIT |
| csstype@3.2.3 | MIT |
| d3-array@3.2.4 | ISC |
| d3-color@3.1.0 | ISC |
| d3-ease@3.0.1 | BSD-3-Clause |
| d3-format@3.1.2 | ISC |
| d3-interpolate@3.0.1 | ISC |
| d3-path@3.1.0 | ISC |
| d3-scale@4.0.2 | ISC |
| d3-shape@3.2.0 | ISC |
| d3-time@3.1.0 | ISC |
| d3-time-format@4.1.0 | ISC |
| d3-timer@3.0.1 | ISC |
| decimal.js-light@2.5.1 | MIT |
| dom-helpers@5.2.1 | MIT |
| eventemitter3@4.0.7 | MIT |
| fast-equals@5.4.4 | MIT |
| @fontsource-variable/inter@5.3.0 | OFL-1.1 |
| internmap@2.0.3 | ISC |
| js-tokens@4.0.0 | MIT |
| lodash@4.18.1 | MIT |
| loose-envify@1.4.0 | MIT |
| lucide-react@1.72.0 | ISC |
| object-assign@4.1.1 | MIT |
| prop-types@15.8.1 | MIT |
| react@19.3.0 | MIT |
| react-dom@19.3.0 | MIT |
| react-is@16.13.1 | MIT |
| react-is@18.3.1 | MIT |
| react-smooth@4.0.4 | MIT |
| react-transition-group@4.4.5 | BSD-3-Clause |
| recharts@2.15.4 | MIT |
| recharts-scale@0.4.5 | MIT |
| scheduler@0.28.0 | MIT |
| tailwind-merge@3.7.0 | MIT |
| tiny-invariant@1.3.3 | MIT |
| @types/d3-array@3.2.2 | MIT |
| @types/d3-color@3.1.3 | MIT |
| @types/d3-ease@3.0.2 | MIT |
| @types/d3-interpolate@3.0.4 | MIT |
| @types/d3-path@3.1.1 | MIT |
| @types/d3-scale@4.0.9 | MIT |
| @types/d3-shape@3.2.0 | MIT |
| @types/d3-time@3.0.4 | MIT |
| @types/d3-timer@3.0.2 | MIT |
| @types/react@19.3.0 | MIT |
| victory-vendor@36.9.2 | MIT AND ISC |

Build-time only, not shipped: Tailwind CSS and `@tailwindcss/vite` (MIT) turn the stylesheet into plain CSS during `npm run build`. The free, open-source edition is used; the paid "Tailwind Plus" templates are not.

## Backend (Python, runs on your server)

| Package | Version | Licence |
|---|---|---|
| annotated-doc | 0.0.5 | MIT |
| annotated-types | 0.8.0 | MIT |
| anthropic | 2.3.0 | Apache-2.0 |
| anyio | 4.15.1 | MIT |
| click | 8.5.0 | BSD-3-Clause |
| defusedxml | 0.7.1 | PSF-2.0 |
| docstring_parser | 0.18.0 | MIT |
| et_xmlfile | 2.0.0 | MIT |
| fastapi | 0.143.2 | MIT |
| h11 | 0.16.0 | MIT |
| httpcore2 | 2.16.0 | BSD-3-Clause |
| httptools | 0.9.0 | MIT |
| httpx2 | 2.16.0 | BSD-3-Clause |
| idna | 3.20 | BSD-3-Clause |
| jiter | 0.18.0 | MIT |
| openpyxl | 3.1.5 | MIT |
| opentelemetry-api | 1.45.1 | Apache-2.0 |
| pydantic | 2.14.1 | MIT |
| pydantic_core | 2.50.1 | MIT |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| PyYAML | 6.0.3 | MIT |
| sniffio | 1.3.1 | MIT OR Apache-2.0 |
| starlette | 1.8.0 | BSD-3-Clause |
| truststore | 0.10.5 | MIT |
| typing-inspection | 0.4.4 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| uvicorn | 0.54.0 | BSD-3-Clause |
| uvloop | 0.23.0 | MIT License |
| watchfiles | 1.3.0 | MIT |
| websockets | 17.2 | BSD-3-Clause |

## External services

| Service | Purpose | When it receives data |
|---|---|---|
| Plausible Analytics | Anonymous page-visit counts | Only after the visitor clicks *Accept analytics*, and only if `analytics.domain` is set |
| Your SMTP / email provider | Sending invitations, password resets and alert digests | When an email is sent (configure `SMTP_HOST`) |
| Your hosting provider | Running the app | Always |
| Stripe (payments) | Checkout, subscriptions, invoices, refunds, Customer Portal. Called server-to-server through its REST API, with no SDK or browser script. | When an admin subscribes, changes plan, cancels or asks for a refund, and through webhooks. Stripe receives the billing contact's name, email and billing address and handles card details itself. |
| Public data services: GDELT Project (news), US National Weather Service, Open-Meteo (weather and place search), Nager.Date (public holidays), Frankfurter (European Central Bank exchange rates), FRED (EIA fuel prices) | Market & location signals. Called server-to-server with the standard library, results cached and shared across organizations. | Hourly checks. They receive search terms and coordinates only: your locations' cities and coordinates, supplier country names and currency codes. No personal data. Open-Meteo is free for non-commercial use only: set `OPEN_METEO_API_KEY` (their commercial plan) before selling the service. GDELT asks for attribution and at most one request every 5 seconds. |
| Anthropic (Claude API) | Optional: reads the public headlines behind medium and high news signals and explains them | Only when `ANTHROPIC_API_KEY` is set. Receives public news headlines, outlets and dates and the city or country they were found for. No customer business data or personal data. At most `SIGNALS_AI_DAILY_LIMIT` calls a day (default 40). |

## Assets you add later

| Asset | Source | Licence / proof |
|---|---|---|
| _(none yet)_ | | |
