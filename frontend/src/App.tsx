// Hash-based routing (#/inventory, #/legal/privacy ...), sign-in gating and page titles.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from './api/client'
import type { Site, User } from './api/types'
import CookieBanner from './components/CookieBanner'
import AppShell from './layout/AppShell'
import { NAV } from './layout/navigation'
import PublicShell from './layout/PublicShell'
import Assistant from './pages/app/Assistant'
import Dashboard from './pages/app/Dashboard'
import Forecast from './pages/app/Forecast'
import Inventory from './pages/app/Inventory'
import PurchaseOrders from './pages/app/PurchaseOrders'
import Signals from './pages/app/Signals'
import Suppliers from './pages/app/Suppliers'
import { LegalPage } from './pages/legal'
import { legalTitle } from './pages/legal/titles'
import { AcceptInvite, Forgot, Login, Reset, Signup } from './pages/public/Auth'
import Home from './pages/public/Home'
import Pricing from './pages/public/Pricing'
import { PrivacyRequest, VerifyPrivacyRequest } from './pages/public/PrivacyRequest'
import Unsubscribe from './pages/public/Unsubscribe'
import SettingsPage from './pages/settings/SettingsPage'
import { AppContext, type Go } from './state/appContext'
import { DOT } from './utils/symbols'

const APP_ROUTES = new Set(NAV.map(n => n.route))

const SIGNED_OUT_ONLY = new Set(['', 'login', 'signup', 'forgot'])

function useHashRoute(): [string, Go] {
  const read = () => window.location.hash.replace(/^#\/?/, '')
  const [route, setRoute] = useState(read)
  useEffect(() => {
    const onHash = () => setRoute(read())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  const go = useCallback<Go>(r => { window.location.hash = `/${r}` }, [])
  return [route, go]
}

function titleFor(base: string, param: string | undefined, product: string): string {
  const nav = NAV.find(n => n.route === base)?.label
  const pub: Record<string, string> = {
    '': product, login: 'Sign in', signup: 'Create account', forgot: 'Reset password', reset: 'New password',
    invite: 'Join your team', pricing: 'Pricing', 'privacy-request': 'Privacy request', unsubscribe: 'Email preferences',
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
  const [site, setSite] = useState<Site | null>(null)
  const [user, setUser] = useState<User | null | undefined>(undefined)
  const [dataVersion, setDataVersion] = useState(0)
  const [base, ...rest] = route.split('/')
  const param = rest.join('/') || undefined

  const refreshUser = useCallback(async () => {
    try { setUser(await api.get<User>('/auth/me')) } catch { setUser(null) }
    setDataVersion(v => v + 1)
  }, [])

  useEffect(() => { api.get<Site>('/site').then(setSite) }, [])
  useEffect(() => { refreshUser() }, [refreshUser])
  useEffect(() => {
    const onSignedOut = () => setUser(null)
    window.addEventListener('scm:signed-out', onSignedOut)
    return () => window.removeEventListener('scm:signed-out', onSignedOut)
  }, [])
  useFocusOnRouteChange(route)

  // Redirects: signed-in users skip the landing/sign-in pages; signed-out users can't open app pages.
  useEffect(() => {
    if (user === undefined) return
    if (user && SIGNED_OUT_ONLY.has(base)) go('dashboard')
    else if (!user && APP_ROUTES.has(base)) go('login')
  }, [user, base, go])

  useEffect(() => { if (site) document.title = titleFor(base, param, site.product_name) }, [base, param, site])

  const ctx = useMemo(() => site && { user: user ?? null, site, go, refreshUser }, [site, user, go, refreshUser])
  if (!ctx || user === undefined) return <div className="empty" role="status">Loading&hellip;</div>

  const publicPage = (() => {
    switch (base) {
      case 'legal': return <LegalPage page={param ?? 'terms'} />
      case 'pricing': return <Pricing />
      case 'privacy-request': return param?.startsWith('verify/') ? <VerifyPrivacyRequest token={param.slice(7)} /> : <PrivacyRequest />
      case 'unsubscribe': return <Unsubscribe token={param ?? ''} />
      case 'invite': return <AcceptInvite token={param ?? ''} />
      case 'reset': return <Reset token={param ?? ''} />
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
      case 'assistant': return <Assistant />
      case 'settings': return <SettingsPage tab={param ?? null} />
      default: return <Dashboard key={dataVersion} />
    }
  })()

  return (
    <AppContext.Provider value={ctx}>
      <a className="skip-link" href="#main" onClick={e => { e.preventDefault(); document.getElementById('main')?.focus() }}>Skip to main content</a>
      {user
        ? <AppShell base={base} user={user} dataVersion={dataVersion} page={publicPage ?? appPage} />
        : <PublicShell page={publicPage ?? <Home />} />}
      <CookieBanner />
    </AppContext.Provider>
  )
}
