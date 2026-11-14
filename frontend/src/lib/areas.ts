// The website build has two parts, each with its own start address:
// - the website at /      : home, pricing, sign-in, legal pages and the pages emailed links open (reset, invite ...)
// - the app at     /app/  : the dashboard and every page that needs sign-in
// Both are served by the same page. This decides which part a page belongs to and moves the browser there,
// so an old link such as /#/signals still lands on /app/#/signals.
//
// The phone app (IS_MOBILE_APP) is a single part at /: every page, signed in or not, opens at /#/route.
import { NAV } from '../layout/navigation'
import { IS_MOBILE_APP } from './target'

export type Area = 'web' | 'app'

export const APP_PATH = IS_MOBILE_APP ? '/' : '/app/'
const APP_ROUTES = new Set(NAV.map(n => n.route))

export const currentArea = (): Area =>
  IS_MOBILE_APP ? 'app' : (/^\/app(\/|$)/.test(window.location.pathname) ? 'app' : 'web')

/** Which part a route ("signals", "legal/terms", ...) belongs to. The empty route is each part's own start page. */
export function areaFor(route: string, here: Area = currentArea()): Area {
  if (IS_MOBILE_APP) return 'app'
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
  if (IS_MOBILE_APP) return false
  const here = currentArea()
  const there = areaFor(window.location.hash.replace(/^#\/?/, ''), here)
  if (there === here) return false
  window.location.replace(`${there === 'app' ? APP_PATH : '/'}${window.location.search}${window.location.hash}`)
  return true
}

/** Whether a route needs sign-in (it is one of the app's pages). */
export const isAppRoute = (route: string) => APP_ROUTES.has(route.split('/')[0])
