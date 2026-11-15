// Hash-based routing (#/inventory, #/legal/privacy ...), sign-in gating and page titles.
// The website (/) and the app (/app/) have separate start addresses; lib/areas.ts says which page goes where.
// Tokens from emailed links are taken out of the address as soon as a page opens (utils/linkToken.ts).
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from './api/client'
import type { Site, User } from './api/types'
import CookieBanner from './components/CookieBanner'
import AppShell from './layout/AppShell'
import { addressFor, areaFor, currentArea, isAppRoute, moveToOwnArea } from './lib/areas'
import { IS_MOBILE_APP } from './lib/target'
import MobilePublicShell from './mobile/MobilePublicShell'
import MobileWelcome from './mobile/MobileWelcome'
import { NAV } from './layout/navigation'
import PublicShell from './layout/PublicShell'
import Assistant from './pages/app/Assistant'
import Dashboard from './pages/app/Dashboard'
import Forecast from './pages/app/Forecast'
import Inventory from './pages/app/Inventory'
import PurchaseOrders from './pages/app/PurchaseOrders'
import Reports from './pages/app/Reports'
import Signals from './pages/app/Signals'
import Suppliers from './pages/app/Suppliers'
import { LegalPage } from './pages/legal'
import { legalTitle } from './pages/legal/titles'
import { AcceptInvite, FinishSignup, Forgot, Login, Reset, Signup } from './pages/public/Auth'
import Home from './pages/public/Home'
import Pricing from './pages/public/Pricing'
import { PrivacyRequest, VerifyPrivacyRequest } from './pages/public/PrivacyRequest'
import Unsubscribe from './pages/public/Unsubscribe'
import SettingsPage from './pages/settings/SettingsPage'
import { AppContext, type Go } from './state/appContext'
import { countPageView, pageName } from './utils/analytics'
import { analyticsAllowed, CONSENT_CHANGED } from './utils/cookieConsent'
import { linkToken, takeLinkToken } from './utils/linkToken'
import { DOT } from './utils/symbols'

// Signed-in people who open these go to the app instead. The website's home page stays open to them.
const SIGNED_OUT_ONLY = new Set(['login', 'signup', 'forgot'])

function useHashRoute(): [string, Go] {
  const read = () => takeLinkToken(window.location.hash.replace(/^#\/?/, ''))
  const [route, setRoute] = useState(read)
  const [, setAddressChanges] = useState(0)
  useEffect(() => {
    // Counting every address change makes the page draw again even when the route stays the same. That
    // happens when an emailed link is opened on the page it leads to: its token is not part of the route.
    const onHash = () => {
      if (moveToOwnArea()) return // a link to the other part, for example the Terms from the app's footer
      setRoute(read()); setAddressChanges(n => n + 1)
    }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  const go = useCallback<Go>(r => {
    const there = areaFor(r)
    if (there === currentArea()) window.location.hash = `/${r}`
    else window.location.assign(addressFor(r, there))
  }, [])
  return [route, go]
}

function titleFor(base: string, param: string | undefined, product: string): string {
  const nav = NAV.find(n => n.route === base)?.label
  const pub: Record<string, string> = {
    '': product, login: 'Sign in', signup: 'Create account', forgot: 'Reset password', reset: 'New password',
    invite: 'Join your team', pricing: 'Pricing', 'privacy-request': 'Privacy request', unsubscribe: 'Email preferences',
    'finish-signup': 'Finish creating your account',
  }
  const t = nav ?? (base === 'legal' ? legalTitle(param ?? '') : pub[base]) ?? product
  return t === product ? product : `${t} ${DOT} ${product}`
}

/** Moves focus to the main heading after navigation so screen-reader and keyboard users land on the new page. */
function useFocusOnRouteChange(route: string) {
  const [first, setFirst] = useState(true)
  useEffect(() => {
    if (first) { setFirst(false); return }
    const t = setTimeout(() => {
      const h = document.querySelector<HTMLElement>('main h1')
      if (h) { h.tabIndex = -1; h.focus({ preventScroll: false }) }
    }, 50)
    return () => clearTimeout(t)
  }, [route]) // eslint-disable-line react-hooks/exhaustive-deps
}

export default function App() {
  const [route, go] = useHashRoute()
  const [area] = useState(currentArea)
  const [site, setSite] = useState<Site | null>(null)
  const [siteFailed, setSiteFailed] = useState(false)
  const [user, setUser] = useState<User | null | undefined>(undefined)
  const [dataVersion, setDataVersion] = useState(0)
  const [base, ...rest] = route.split('/')
  const param = rest.join('/') || undefined

  const refreshUser = useCallback(async () => {
    try { setUser(await api.get<User>('/auth/me')) } catch { setUser(null) }
    setDataVersion(v => v + 1)
  }, [])

  useEffect(() => { api.get<Site>('/site').then(setSite, () => setSiteFailed(true)) }, [])
  useEffect(() => { void refreshUser() }, [refreshUser]) // refreshUser handles its own errors
  useEffect(() => {
    const onSignedOut = () => setUser(null)
    window.addEventListener('scm:signed-out', onSignedOut)
    return () => window.removeEventListener('scm:signed-out', onSignedOut)
  }, [])
  useFocusOnRouteChange(route)

  // Redirects: signed-in users skip the sign-in pages; signed-out users can't open the app.
  useEffect(() => {
    if (user === undefined) return
    if (IS_MOBILE_APP) {  // the phone app: one part; signed out, app pages lead back to the welcome screen
      if (user && SIGNED_OUT_ONLY.has(base)) go('dashboard')
      else if (!user && isAppRoute(base)) go('')
      return
    }
    if (user && area === 'web' && SIGNED_OUT_ONLY.has(base)) go('dashboard')
    else if (!user && area === 'app') go('login')
  }, [user, area, base, go])

  useEffect(() => { if (site) document.title = titleFor(base, param, site.product_name) }, [base, param, site])

  // Count the page view, by name only and only for visitors who agreed (utils/analytics.ts)
  const page = pageName(route)
  useEffect(() => {
    if (!site) return
    const count = () => countPageView(site, page, analyticsAllowed(site))
    count()
    window.addEventListener(CONSENT_CHANGED, count) // someone who has just agreed is counted on this page too
    return () => window.removeEventListener(CONSENT_CHANGED, count)
  }, [page, site])

  const ctx = useMemo(() => site && { user: user ?? null, site, go, refreshUser }, [site, user, go, refreshUser])
  if (siteFailed) return <div className="empty error" role="alert">Couldn&rsquo;t reach the server. Check your connection, then reload the page.</div>
  if (!ctx || user === undefined) return <div className="empty" role="status">Loading&hellip;</div>

  const publicPage = (() => {
    switch (base) {
      case 'legal': return <LegalPage page={param ?? 'terms'} />
      case 'pricing': return <Pricing />
      case 'privacy-request':
        return param === 'verify' ? <VerifyPrivacyRequest token={linkToken('privacy-request/verify')} /> : <PrivacyRequest />
      case 'unsubscribe': return <Unsubscribe token={linkToken('unsubscribe')} />
      case 'invite': return <AcceptInvite token={linkToken('invite')} />
      case 'reset': return <Reset token={linkToken('reset')} />
      case 'finish-signup': return <FinishSignup token={linkToken('finish-signup')} />
      case 'login': return <Login />
      case 'signup': return <Signup />
      case 'forgot': return <Forgot />
      default: return null
    }
  })()

  const appPage = user && (() => {
    switch (base) {
      case 'inventory': return <Inventory key={dataVersion} />
      case 'forecast': return <Forecast productId={param ? Number(param) : null} key={dataVersion} />
      case 'suppliers': return <Suppliers supplierId={param ? Number(param) : null} key={dataVersion} />
      case 'signals': return <Signals onChange={() => setDataVersion(v => v + 1)} />
      case 'orders': return <PurchaseOrders key={dataVersion} onChange={() => setDataVersion(v => v + 1)} />
      case 'reports': return <Reports onChange={() => setDataVersion(v => v + 1)} />
      case 'assistant': return <Assistant />
      case 'settings': return <SettingsPage tab={param ?? null} />
      default: return <Dashboard key={dataVersion} />
    }
  })()

  return (
    <AppContext.Provider value={ctx}>
      <a className="skip-link" href="#main" onClick={e => { e.preventDefault(); document.getElementById('main')?.focus() }}>Skip to main content</a>
      {IS_MOBILE_APP
        ? (publicPage
            ? <MobilePublicShell page={publicPage} />
            : user ? <AppShell base={base} user={user} dataVersion={dataVersion} page={appPage} />
                   : <MobilePublicShell bare page={<MobileWelcome />} />)
        : area === 'app'
          ? (user ? <AppShell base={base} user={user} dataVersion={dataVersion} page={appPage} />
                  : <div className="empty" role="status">Opening sign-in&hellip;</div>)
          : <PublicShell page={publicPage ?? <Home />} fullBleed={!publicPage} />}
      <CookieBanner />
    </AppContext.Provider>
  )
}
