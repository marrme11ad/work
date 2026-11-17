// Signed-in layout. Wide screens: sidebar navigation with alert counts. Phones: a top bar, a bottom tab bar
// with the four main pages, and a "More" sheet with the rest. Then the page and the footer.
import { Ellipsis, LogOut } from 'lucide-react'
import { useRef, type ReactNode } from 'react'
import { api } from '../api/client'
import type { User } from '../api/types'
import Footer from '../components/Footer'
import { LogoMark } from '../components/Logo'
import LanguageSwitch from '../components/LanguageSwitch'
import SoundToggle from '../components/SoundToggle'
import ThemeSwitch from '../components/ThemeSwitch'
import { useApi } from '../hooks/useApi'
import { useApp } from '../state/appContext'
import { ROLE_LABEL } from '../state/permissions'
import { shortDate } from '../utils/format'
import DemoBanner from './DemoBanner'
import ImportPreviewBanner from './ImportPreviewBanner'
import { NAV } from './navigation'
import { useCardTables } from './useCardTables'

function initials(user: User) {
  const name = (user.name || user.email).trim()
  const parts = name.split(/[\s@._-]+/).filter(Boolean)
  return ((parts[0]?.[0] ?? '') + (parts.length > 1 ? parts[1][0] : '')).toUpperCase() || '?'
}

export default function AppShell({ base, page, user, dataVersion }: { base: string; page: ReactNode; user: User; dataVersion: number }) {
  const { site } = useApp()
  const { data: meta } = useApi<{ as_of: string }>(`/meta?v=${dataVersion}`)
  const { data: dash } = useApi<{ kpis: { stockouts: number; at_risk: number } }>(`/dashboard?v=${dataVersion}`)
  const alerts = dash ? dash.kpis.stockouts + dash.kpis.at_risk : 0
  const { data: sig } = useApi<{ high: number; medium: number }>(`/signals/count?v=${dataVersion}`)
  const { data: rep } = useApi<{ open: number }>(`/reports/count?v=${dataVersion}`)
  const important = sig ? sig.high + sig.medium : 0
  const signOut = async () => { await api.post('/auth/logout'); window.location.assign('/') } // back to the website
  const mainRef = useRef<HTMLElement>(null)
  const sheet = useRef<HTMLDialogElement>(null)
  useCardTables(mainRef)

  const count = (route: string) => {
    if (route === 'inventory' && alerts > 0) return <span className="count" aria-label={`${alerts} items need action`}>{alerts}</span>
    if (route === 'signals' && important > 0) return <span className="count" aria-label={`${important} medium or high priority signals`}>{important}</span>
    if (route === 'reports' && rep && rep.open > 0) return <span className="count" aria-label={`${rep.open} open messages`}>{rep.open}</span>
    return null
  }
  const link = (n: (typeof NAV)[number], onClick?: () => void) => {
    const Icon = n.icon
    const active = base === n.route || (base === '' && n.route === 'dashboard')
    return (
      <a key={n.route} href={`#/${n.route}`} className={active ? 'active' : ''} aria-current={active ? 'page' : undefined} onClick={onClick}>
        <Icon aria-hidden="true" />{n.label}{count(n.route)}
      </a>
    )
  }
  const userChip = (
    <div className="user-chip">
      <span className="avatar" aria-hidden="true">{initials(user)}</span>
      <span className="who"><b>{user.name || user.email}</b><span>{ROLE_LABEL[user.role]}</span></span>
    </div>
  )
  const asOf = meta && <div className="data-asof">{user.data_source === 'sample' ? 'Sample data' : 'Your data'} as of {shortDate(meta.as_of)}</div>
  const signOutLabel = user.is_demo ? 'End demo' : 'Sign out'
  const more = NAV.filter(n => !n.tab)
  const moreActive = more.some(n => n.route === base)

  return (
    <div className="layout">
      <aside className="sidebar">
        <a href="#/dashboard" className="brand-row">
          <LogoMark size={32} />
          <span className="min-w-0"><span className="brand block">{site.product_name}</span><span className="brand-sub block truncate">{user.org_name}</span></span>
        </a>
        <nav className="nav" aria-label="Main">
          {[...new Set(NAV.map(n => n.group))].map(g => (
            <div key={g} className="nav-group">
              <div className="nav-label">{g}</div>
              {NAV.filter(n => n.group === g).map(n => link(n))}
            </div>
          ))}
        </nav>
        <div className="sidebar-foot">
          {asOf}
          {userChip}
          <div className="prefs"><LanguageSwitch /><ThemeSwitch /><SoundToggle /></div>
          <button type="button" className="nav-action" onClick={signOut}><LogOut aria-hidden="true" />{signOutLabel}</button>
        </div>
      </aside>

      <div className="main-col">
        <header className="mobile-top">
          <a href="#/dashboard" className="brand-row !p-0 min-w-0">
            <LogoMark size={28} /><span className="brand truncate">{site.product_name}</span>
          </a>
          <span className="flex flex-none items-center gap-2"><LanguageSwitch /><SoundToggle /></span>
        </header>
        {!!user.is_demo && <DemoBanner />}
        <ImportPreviewBanner />
        <main id="main" tabIndex={-1} ref={mainRef}>
          <div className="page-enter" key={base}>{page}</div>
        </main>
        <Footer />
      </div>

      <nav className="tabbar" aria-label="Main">
        {NAV.filter(n => n.tab).map(n => {
          const Icon = n.icon
          const active = base === n.route || (base === '' && n.route === 'dashboard')
          return (
            <a key={n.route} href={`#/${n.route}`} className={active ? 'active' : ''} aria-current={active ? 'page' : undefined}>
              <Icon aria-hidden="true" />{n.short ?? n.label}{count(n.route)}
            </a>
          )
        })}
        <button type="button" className={moreActive ? 'active' : ''} aria-haspopup="dialog" onClick={() => sheet.current?.showModal()}>
          <Ellipsis aria-hidden="true" />More
        </button>
      </nav>

      <dialog ref={sheet} className="sheet" aria-label="More pages and account"
              onClick={e => { if (e.target === e.currentTarget) sheet.current?.close() }}>
        <div className="sheet-inner">
          <div className="sheet-grip" aria-hidden="true" />
          <nav className="nav" aria-label="More pages">{more.map(n => link(n, () => sheet.current?.close()))}</nav>
          <div className="sidebar-foot">
            {asOf}
            <div className="flex items-center justify-between gap-2">
              {userChip}
              <SoundToggle />
            </div>
            <div className="flex items-center justify-between gap-2">
              <LanguageSwitch />
              <ThemeSwitch />
            </div>
            <div className="flex gap-2">
              <button className="btn flex-1" onClick={() => { sheet.current?.close(); void signOut() }}><LogOut aria-hidden="true" />{signOutLabel}</button>
              <button className="btn flex-1" onClick={() => sheet.current?.close()}>Close</button>
            </div>
          </div>
        </div>
      </dialog>
    </div>
  )
}
