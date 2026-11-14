/**
 * Page-visit counts, sent by our own code.
 *
 * No script from the analytics provider is ever loaded. Code from another company therefore never runs
 * inside the application and can never read what is on a page, whatever happens to that company.
 *
 * After the visitor has agreed (see cookieConsent.ts), this file tells the provider one thing per page
 * view: the name of the page, such as "pricing" or "inventory". The real address is never sent, because
 * an address can contain private things (the token of an emailed link, a product number). No cookie is
 * set and no referring site is passed on. As with any request, the provider's server sees the visitor's
 * network address and browser type; it uses them to count visits and does not store them (see its data
 * policy, linked from our Privacy Policy).
 *
 * The count goes only to the provider's own address, over https (PROVIDER_HOSTS below). That rule is written
 * here in the code, so no setting can make the browser send it anywhere else.
 */
import type { Site } from '../api/types'

/** Pages that are counted by name. Anything else, including pages opened from emailed links, is "other". */
const COUNTED_PAGES = new Set([
  '', 'login', 'signup', 'forgot', 'pricing', 'privacy-request', 'legal',
  'dashboard', 'inventory', 'forecast', 'suppliers', 'signals', 'orders', 'assistant', 'settings',
])
const SECTION_NAME = /^[a-z-]{1,30}$/
/** Where page counts may be sent. A self-hosted Plausible needs its host here as well as in analytics.events_url. */
const PROVIDER_HOSTS = ['plausible.io']
const SECURE_PROTOCOLS = ['https:']

/** The page's name with everything private removed: no tokens and no record numbers. */
export function pageName(route: string): string {
  const [base, section] = route.split('/')
  if (!COUNTED_PAGES.has(base)) return 'other'
  if ((base === 'legal' || base === 'settings') && SECTION_NAME.test(section ?? '')) return `${base}/${section}`
  return base || 'home'
}

/** `text` as an address, or null if it isn't a complete one. */
function absoluteUrl(text: string): URL | null {
  try {
    return new URL(text)
  } catch {
    return null
  }
}

/** Tell the analytics provider that `page` (a name from pageName) was viewed. Does nothing unless `allowed`. */
export function countPageView(site: Site, page: string, allowed: boolean): void {
  const a = site.analytics
  if (!allowed || !a.enabled || !a.domain) return
  const url = absoluteUrl(a.events_url)
  if (!url || !SECURE_PROTOCOLS.includes(url.protocol) || !PROVIDER_HOSTS.includes(url.hostname)) return
  fetch(url, {
    method: 'POST',
    // "text/plain" keeps this a simple request; the body is the provider's documented JSON event
    headers: { 'Content-Type': 'text/plain' },
    body: JSON.stringify({ name: 'pageview', domain: a.domain, url: `${site.public_url}/${page}` }),
    credentials: 'omit',
    referrerPolicy: 'no-referrer',
    keepalive: true,
  }).catch(() => {}) // counting visits must never get in the way of using the application
}
