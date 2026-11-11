// The site has two parts, each with its own start address:
// - the website at /      : home, pricing, sign-in, legal pages and the pages emailed links open (reset, invite ...)
// - the app at     /app/  : the dashboard and every page that needs sign-in
// Both are served by the same page. This decides which part a page belongs to and moves the browser there,
// so an old link such as /#/signals still lands on /app/#/signals.
import { NAV } from '../layout/navigation'

export type Area = 'web' | 'app'

export const APP_PATH = '/app/'
const APP_ROUTES = new Set(NAV.map(n => n.route))

export const currentArea = (): Area => (/^\/app(\/|$)/.test(window.location.pathname) ? 'app' : 'web')

/** Which part a route ("signals", "legal/terms", ...) belongs to. The empty route is each part's own start page. */
export function areaFor(route: string, here: Area = currentArea()): Area {
  const base = route.split('/')[0]
  if (base === '') return here
  return APP_ROUTES.has(base) ? 'app' : 'web'
}

/** The address of a route in a given part, for example ("signals", "app") -> "/app/#/signals". */
export const addressFor = (route: string, area: Area): string =>
  `${area === 'app' ? APP_PATH : '/'}${route ? `#/${route}` : ''}`

/** If the address shows a page of the other part, loads it there instead, keeping the ?query and #route as they are
 *  (Stripe's "?checkout=success", and tokens in emailed links, which are only read once the right part opens).
 *  Returns true when the browser is leaving, so the caller should draw nothing. */
export function moveToOwnArea(): boolean {
  const here = currentArea()
  const there = areaFor(window.location.hash.replace(/^#\/?/, ''), here)
  if (there === here) return false
  window.location.replace(`${there === 'app' ? APP_PATH : '/'}${window.location.search}${window.location.hash}`)
  return true
}
