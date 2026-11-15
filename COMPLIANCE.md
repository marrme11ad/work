# Compliance checklist

Status of the 20 launch items, as of 2026-11-03. "Done" means it's built and was tested in the running app.
**This isn't legal advice.** The policies are drafts, and a lawyer should review them before launch (see *Before you launch* at the end).

| # | Item | Status | Where |
|---|---|---|---|
| 1 | Privacy policy | Done, draft | `#/legal/privacy` |
| 2 | Terms of service | Done, draft | `#/legal/terms` |
| 3 | Refund policy | Done, draft (14-day money-back) | `#/legal/refunds` |
| 4 | Cookie policy | Done | `#/legal/cookies` |
| 5 | Cookie consent banner | Done | `components/CookieBanner.tsx`, `utils/cookieConsent.ts` |
| 6 | Form consents | Done | Signup, invitation and privacy-request forms |
| 7 | No unnecessary data | Done | `accounts/users.py` schema, retention clean-up |
| 8 | Third-party SDK audit | Done | `THIRD_PARTY_NOTICES.md` |
| 9 | Dark patterns removed | Done | See below |
| 10 | Hidden fees removed | Done (prices are still examples) | `#/pricing`, Settings > Billing |
| 11 | Fake reviews removed | Checked: none exist | - |
| 12 | Unsupported claims removed | Done, one decision left for you | See below |
| 13 | Alt text | Done | Charts, icons |
| 14 | Colour contrast | Done (measured) | `styles.css` |
| 15 | Keyboard navigation | Done | Whole app |
| 16 | Business details | Done, needs your details | `backend/site_config.json` |
| 17 | Age consent / children's data | Done (18+) | Signup and invitation |
| 18 | Unsubscribe link in emails | Done | `notifications/mailer.py`, `#/unsubscribe/...` |
| 19 | Font and image licences | Done: none used | `THIRD_PARTY_NOTICES.md` |
| 20 | Data deletion requests | Done | Settings > Privacy & data, `#/privacy-request`, `python -m app.accounts.privacy_cli` |

## Details

**1-4. Policies.** All four policies, the Data Processing Addendum (`#/legal/dpa`) and a *Company information* page are generated from `backend/site_config.json`, so business details, prices and dates live in one place. They cover GDPR/UK GDPR (legal bases, rights, transfers, retention, complaints), CCPA/CPRA (categories, no sale or sharing, GPC, sensitive data, authorized agents) and COPPA (children). The Terms disclose auto-renewal, in-app cancellation, the 30-day notice before price increases, and that forecasts are statistical estimates, not guarantees. Every page shows a **Draft** banner and highlights unfilled `[FILL IN]` values until you set `legal_reviewed: true`.

**5. Cookie banner.**
- Only strictly necessary cookies are set without consent: `scm_session` (httpOnly) and `scm_consent`.
- Analytics (Plausible, which is cookieless) is **off until the visitor clicks Accept**. *Accept* and *Reject* are the same size and style, and nothing is pre-selected.
- The banner can be reopened from "Cookie settings" in every footer, and withdrawing consent stops the counting at once (there is no script to unload: see the next section).
- A browser Global Privacy Control signal counts as a refusal.
- Consent expires after 6 months, or when the cookie policy version changes.
- Each choice is logged anonymously (random ID, choice, policy version, time) as proof of consent.

**6. Form consents.**
- Signup and invitation acceptance need two separate, **unticked**, required boxes: agree to the Terms, and confirm age 18+. The Privacy Policy is acknowledged, not "consented to", which is the correct framing under GDPR.
- Each acceptance is stored with the document version and date.
- There's no bundled marketing consent, because the app sends no marketing.
- Stock-alert emails are disclosed at signup and can be switched off at any time.

**7. Data minimisation.**
- Signup asks only for company, name, email and password. Supplier contact email is optional in imports.
- The database stores no IP addresses, user agents, phone numbers or postal addresses.
- Passwords are stored as scrypt hashes, and sessions and one-time links only as SHA-256 hashes.
- API keys and passwords for other services are kept outside the project folder, readable by the server's user only. `SECURITY.md` lists every protection and how to check it.
- An hourly job deletes expired sessions and links, unverified privacy requests after 30 days, completed ones after 24 months, and development email copies after 30 days.
- **Attention:** uvicorn's access log prints visitor IP addresses. Either keep those logs no more than 30 days (as the Privacy Policy says) or run with `--no-access-log`.

**8. SDK audit.**
- All frontend and backend packages are permissively licensed, with 0 known vulnerabilities from `npm audit` and `pip-audit` (checked 2026-11-11).
- No tracking SDKs. FastAPI brings in `opentelemetry-api`, but only the no-op API is installed, with no exporter.
- The frontend bundle loads nothing from third parties. After a visitor accepts analytics, our own code sends the name of each
  page they open (never its address) to the analytics provider. No analytics script is loaded at any point.
- The Content-Security-Policy header blocks scripts from any other domain.

**9. Dark patterns: what was checked and fixed.**
- Equal-weight cookie choices.
- No pre-ticked boxes.
- Cancelling takes the same number of steps as subscribing, and there's no guilt-trip wording.
- Unsubscribing takes one click, with no sign-in.
- Account and organization deletion are self-service.
- Privacy requests work without an account.
- No countdown timers, fake scarcity or nagging.
- Auto-renewal is stated before subscribing and in the confirmation dialog.

**Billing (Stripe).**
- Card details never reach this app. Payment happens on Stripe's own checkout page, and no Stripe script is loaded on our pages.
- The checkout page shows the full total including tax, plus a line saying the plan renews automatically every month or year at that price until cancelled.
- Cancel and resume are one click in Settings > Billing, and cancellation takes effect at the end of the paid period.
- Plan switches go through Stripe's portal, which shows the prorated amount before you confirm. Upgrades are charged straight away; downgrades and switches to monthly wait until renewal.
- The money-back guarantee is a self-service button that refunds the first payment in full and ends the subscription. It works once per organization.
- Deleting an organization cancels its subscription first. If Stripe can't be reached, the deletion is refused, so nobody keeps getting charged for a deleted account.
- Webhooks are signature-checked, and each event is processed only once.
- Tested against a local fake Stripe server (36 checks), **not against real Stripe**. Run the full flow in Stripe test mode before going live.

**10. Hidden fees.**
- The pricing page and billing settings show the **amount actually billed**. Yearly plans show the full yearly charge, not just a monthly equivalent.
- They state that there are no setup fees, explain how tax is handled, and give 30 days' notice of price changes.
- **Attention:** The prices are examples (`prices_are_examples: true` shows a notice on the pricing page).

**11. Reviews.**
- There are no testimonials, star ratings, customer logos or user counts anywhere.
- If you add them later, they must be real and verifiable. The FTC's 2024 rule bans fake or AI-generated reviews.

**12. Claims.**
- "AI assistant" is now "Assistant", and it's described as **rule-based** in the app and in its replies.
- "The AI groups..." was removed.
- "95% service level" now reads as a target.
- The landing page makes no numeric promises.
- Forecasts show their measured error next to a baseline.
- **Attention:** **Your decision:** the product name "Supply Chain AI" suggests AI. The app actually uses a statistical forecasting model and rule-based logic, not machine learning or a language model. US and UK regulators are acting against overstated "AI" claims. Either rename it (`product_name` in `site_config.json`) or add a genuine AI feature, such as an AI-powered assistant, before marketing it as AI.
- Market & location signals can use an AI model (Anthropic API) to read the news behind spikes, but only when `ANTHROPIC_API_KEY` is set. Without it, signals come from keyword rules and statistics. Describe it that way in marketing: "AI reading of news" only if you turn it on.

**13-15. Accessibility (targeting WCAG 2.2 AA).**
- No content images. Decorative icons are hidden from screen readers.
- Each chart has a text summary and a **Show as table** toggle.
- Every form field has a visible label, and errors are announced.
- Colour contrast was measured:

| Element | Before | After |
|---|---|---|
| Grey hint text, light mode | 3.5:1 | 5.3:1 |
| Grey hint text, dark mode | 4.4:1 | 6.1:1 |
| White text on buttons | 3.6:1 | 5.4:1 |
| Form field borders | 1.75:1 | 3.4:1 |
| Yellow and orange status icons | white glyph, 1.8-2.6:1 | dark glyph, 7.5:1 or more |

- Keyboard support:
  - a skip link and a visible focus outline everywhere;
  - table rows and dashboard cards are real links;
  - focus moves to the page heading after navigation;
  - toggles use `aria-pressed` and `aria-expanded`;
  - chat replies and status messages are announced.
- Reduced-motion preferences are respected.
- **Attention:** Still worth doing: a manual pass with VoiceOver or NVDA, plus 200% zoom.

**16. Business details.** These appear in the footer of every page, on the Company information page, in every email footer and in the policies. **Attention:** They're placeholders until you fill in `backend/site_config.json`.

**17. Children.**
- The Service is for businesses and people aged 18 or over, and isn't directed at children.
- 18+ confirmation is required (and recorded) at signup and when accepting an invitation.
- The policy explains that any children's data found is deleted.
- Because it isn't aimed at under-13s, COPPA's verifiable parental consent process doesn't apply.

**18. Email unsubscribe.**
- Every alert email has a visible unsubscribe link, plus RFC 8058 `List-Unsubscribe` and `List-Unsubscribe-Post` one-click headers (required by Gmail and Yahoo for bulk senders).
- Each email also has a link to manage preferences, the sender's business name and postal address (CAN-SPAM and PECR), and a line saying why the person is receiving it.
- Unsubscribing needs no sign-in and takes effect immediately.

**19. Fonts and images.** None are bundled: the app uses the system font, Unicode icons and generated SVG charts. `THIRD_PARTY_NOTICES.md` has a table for recording any you add.

**20. Deletion and other data requests.**
- **Users:** Settings > Privacy & data lets you download your data (JSON) and delete your account with immediate effect.
- **Admins:** Settings > Organization lets you export all data, or delete the organization, its database file and every member.
- **Anyone:** `#/privacy-request` handles deletion, access, correction, opt-out or other requests. An email link confirms identity, then you're notified at `privacy_email`.
- **Operator tools:** `python -m app.accounts.privacy_cli privacy-requests | export-user EMAIL | delete-user EMAIL | complete ID`

## Before you launch

1. Fill in every `[FILL IN]` value in `backend/site_config.json`: legal name, address, company number, emails, governing law, hosting and email providers, and EU/UK representatives if you need them. Set `public_url` to your HTTPS address.
2. Put in your real prices, then set `prices_are_examples` to `false`.
3. **Complete the Data Processing Addendum (DPA)** at `#/legal/dpa`. Business customers in the EU and UK need it (GDPR Art. 28). It's a draft generated from `site_config.json` and linked from the Terms, Privacy Policy and footer. It covers the Art. 28(3) terms, sub-processors with 30 days' notice of changes, the security measures the app actually has, breach notice, help with data requests, deletion, audits, EU SCCs (Modules 2 and 3) with the UK Addendum, and CCPA service-provider terms.
   - Fill in its own `[FILL IN]` items: sub-processor locations, encryption at rest, backups, staff access, the breach-notice deadline, the SCC governing law and courts, and UK Addendum Table 4. Your lawyer should check the SCC options.
   - The sub-processor table (section 6) names Stripe for payments. If you add or change a provider, update it there and give customers 30 days' notice.
   - **Attention:** It promises to delete Customer Data 30 days after a subscription ends, but nothing does this automatically yet. Until it does, delete lapsed organizations by hand. `python -m app.accounts.privacy_cli delete-user EMAIL` deletes the organization along with its last member.
   - Change `legal_versions.dpa` whenever you edit it.
4. Have a lawyer review all the policies, then set `legal_reviewed` to `true`.
5. **Connect Stripe** (the integration is built; it's off until configured). In your Stripe account:
   1. Create one product per plan, with a monthly and a yearly recurring price.
   2. Activate Stripe Tax, or set `billing.stripe.automatic_tax` to `false` and reword `tax_note`.
   3. Add a webhook endpoint at `https://<your-domain>/api/billing/webhook` for these events: `checkout.session.completed`, `customer.subscription.created`, `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.paid` and `invoice.payment_failed`.
   4. Store the two secrets with `python -m app.security.credentials set STRIPE_SECRET_KEY` and `... set STRIPE_WEBHOOK_SECRET` (or in your host's secret manager), and set the six price IDs (see README).
   5. Test the whole flow with test keys and Stripe's test cards before switching to live keys.

   Stripe is already listed as a processor in the Privacy Policy.
6. Set the email settings (`SMTP_HOST`, `SMTP_USER`, `MAIL_FROM`, and the `SMTP_PASSWORD` secret) and set up SPF, DKIM and DMARC for your sending domain.
7. Set `PLAUSIBLE_DOMAIN` to turn on analytics. Until then, the banner works but nothing is sent.
8. Hosting: use HTTPS only, set backup retention and fill in that number in the Privacy Policy, and keep access logs no more than 30 days. Follow the production list in `SECURITY.md` (reverse-proxy settings, an unprivileged user, disk encryption).
9. Decide on the "AI" product name (item 12).
10. Keep an internal record of processing activities (GDPR Art. 30) and a data-breach response plan.
11a. **Member messages.** Members can send free-text messages to their organization's admins and managers (a shortage, damage, a delay, a price problem). They are stored in the central database with the author's account ID but not a copy of the name, so the name disappears when the account is deleted. They are included in the member's own data export (`GET /account/export`) and in the organization export, are deleted with the organization, and are listed as a data category in the Data Processing Addendum. Admins and managers receive an email about a new message only if their stock-alert emails are on (one-click unsubscribe), capped per organization per hour.
11. **Demo** (*Try the demo*): each visitor gets a private sample company for 24 hours. It uses the strictly necessary session cookie, so no consent is needed. It collects no name or email: the demo user has a random placeholder address and email alerts off. It's deleted on *End demo* or expiry. Email, billing, invites, import/export and deletion are blocked. Demo starts are rate-limited by network address, and that address is held in memory only, never stored. The Privacy and Cookie policies mention the 24-hour demo session.
12. **Market & location signals** (`#/signals`, see README):
   - Open-Meteo's free API is for non-commercial use only. Before charging customers, buy their commercial plan and store its key as the `OPEN_METEO_API_KEY` secret, or limit locations to the US (the National Weather Service is free for any use).
   - GDELT is free but asks for attribution (each news signal names it as the source) and at most one request every 5 seconds. With many customers watching many places, ask GDELT about higher volumes.
   - These services and, if you turn it on, Anthropic receive only city names, coordinates, supplier countries and currencies, or public headlines. They get no personal data. **Exception: AI import help** (below).
   - **AI import help (needs a lawyer's check before launch).** Settings > Data import has a per-organization switch, off by default. When on, and only for a file the built-in rules are unsure about, the column titles and at most 5 sample rows (email addresses and phone numbers blanked, values cut to 40 characters, at most 3 files per import) are sent to Anthropic. That can include Customer Data such as product and supplier names, so Anthropic is a sub-processor of Customer Data for this feature. The Privacy Policy (section 5) and DPA (section 6) were updated to say so; they previously said only public headlines are sent. Have your lawyer check that wording, the DPA sub-processor list and whether customers must be notified before the feature is enabled. Until then, leave `ANTHROPIC_API_KEY` unset: the switch is then unavailable. They're listed in DPA section 6 for transparency. Ask your lawyer whether they count as sub-processors of Customer Data.
   - Signal suggestions are estimates from public data. Nothing changes forecasts or reorder points until a manager or admin applies it, and every change is logged with who applied it.
