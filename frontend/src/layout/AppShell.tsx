// Signed-in layout: sidebar navigation with alert counts, the page, and the footer.
import type { ReactNode } from 'react'
import { api } from '../api/client'
import type { User } from '../api/types'
import Footer from '../components/Footer'
import { useApi } from '../hooks/useApi'
import { useApp } from '../state/appContext'
import { ROLE_LABEL } from '../state/permissions'
import { shortDate } from '../utils/format'
import DemoBanner from './DemoBanner'
import { NAV } from './navigation'

export default function AppShell({ base, page, user, dataVersion }: { base: string; page: ReactNode; user: User; dataVersion: number }) {
  const { site } = useApp()
  const { data: meta } = useApi<{ as_of: string }>(`/meta?v=${dataVersion}`)
  const { data: dash } = useApi<{ kpis: { stockouts: number; at_risk: number } }>(`/dashboard?v=${dataVersion}`)
  const alerts = dash ? dash.kpis.stockouts + dash.kpis.at_risk : 0
  const { data: sig } = useApi<{ high: number; medium: number }>(`/signals/count?v=${dataVersion}`)
  const important = sig ? sig.high + sig.medium : 0
  const signOut = async () => { await api.post('/auth/logout'); window.dispatchEvent(new Event('scm:signed-out')); window.location.hash = '/' }
  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">{site.product_name}</div>
        <div className="brand-sub">{user.org_name}</div>
        <nav className="nav" aria-label="Main">
          {NAV.map(n => (
            <a key={n.route} href={`#/${n.route}`} className={base === n.route ? 'active' : ''} aria-current={base === n.route ? 'page' : undefined}>
              <span aria-hidden="true">{n.icon}</span>{n.label}
              {n.route === 'inventory' && alerts > 0 && <span className="count" aria-label={`${alerts} items need action`}>{alerts}</span>}
              {n.route === 'signals' && important > 0 && <span className="count" aria-label={`${important} medium or high priority signals`}>{important}</span>}
            </a>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div><b>{user.name || user.email}</b></div>
          <div>{ROLE_LABEL[user.role]}</div>
          {meta && <div>{user.data_source === 'sample' ? 'Sample data' : 'Your data'} as of {shortDate(meta.as_of)}</div>}
          <button className="btn small" onClick={signOut}>{user.is_demo ? 'End demo' : 'Sign out'}</button>
        </div>
      </aside>
      <div className="main-col">
        {!!user.is_demo && <DemoBanner />}
        <main id="main" tabIndex={-1}>{page}</main>
        <Footer />
      </div>
    </div>
  )
}
