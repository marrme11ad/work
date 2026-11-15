// Messages from the team. Everyone can send one and follow its status; admins and managers see all of them,
// apply a suggested stock correction with one click, or close a message with a reply.
import { useState } from 'react'
import { api } from '../../api/client'
import type { Report, ReportStatus } from '../../api/types'
import { Loading } from '../../components/Loading'
import ReportDialog from '../../components/ReportDialog'
import StatusMessage from '../../components/StatusMessage'
import { useApi } from '../../hooks/useApi'
import { useApp } from '../../state/appContext'
import { can } from '../../state/permissions'
import { CATEGORY_LABEL } from '../../utils/labels'
import { DASH, DOT } from '../../utils/symbols'

const TABS = [{ id: 'open', label: 'Open' }, { id: 'closed', label: 'Closed' }, { id: 'all', label: 'All' }] as const
const STATUS_LABEL: Record<ReportStatus, string> = { open: 'Open', applied: 'Correction applied', resolved: 'Resolved', rejected: 'Rejected' }
const when = (iso: string) => new Date(iso).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })

export default function Reports({ onChange }: { onChange: () => void }) {
  const { user } = useApp()
  const handles = can(user, 'handleReports')
  const [tab, setTab] = useState<(typeof TABS)[number]['id']>('open')
  const { data, error, reload } = useApi<Report[]>(`/reports?status=${tab}`)
  const [replies, setReplies] = useState<Record<number, string>>({})
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const act = async (fn: () => Promise<unknown>, done: string) => {
    setErr(null)
    try { await fn(); setMsg(done); reload(); onChange() } catch (e) { setErr((e as Error).message) }
  }
  const reply = (r: Report) => replies[r.id] ?? ''

  return (
    <>
      <div className="page-head">
        <div><h1>Messages</h1><p className="sub">{handles ? 'What your team reports: shortages, damage, delays and wrong prices.' : 'Tell the managers about anything unexpected and follow what happens to it.'}</p></div>
        <ReportDialog onSent={() => { setMsg('Message sent.'); reload(); onChange() }} />
      </div>
      <nav className="tabs" aria-label="Message status">
        {TABS.map(t => (
          <a key={t.id} href="#/reports" className={tab === t.id ? 'active' : ''} aria-current={tab === t.id ? 'page' : undefined}
             onClick={e => { e.preventDefault(); setTab(t.id) }}>{t.label}</a>
        ))}
      </nav>
      <StatusMessage msg={msg} />
      {err && <div className="notice error" role="alert">{err}</div>}
      {!data ? <Loading error={error} /> : data.length === 0 ? <div className="card"><p className="muted">No messages here.</p></div> : (
        <div className="grid">
          {data.map(r => (
            <article className="card" key={r.id}>
              <h2>{CATEGORY_LABEL[r.category]}{r.subject && <span className="muted"> {DOT} {r.subject}</span>}</h2>
              <p className="muted small">{handles && <>{r.author || 'A former member'} {DOT} </>}{when(r.created_at)} {DOT} {STATUS_LABEL[r.status]}</p>
              {r.proposed_on_hand !== null && <p><b>{`On hand: ${r.on_hand_before ?? DASH} → ${r.proposed_on_hand}`}</b></p>}
              <p style={{ whiteSpace: 'pre-wrap' }}>{r.message}</p>
              {r.status !== 'open' && (
                <>
                  <p className="hint"><b>{STATUS_LABEL[r.status]}</b> {DOT} {r.decided_by_name ?? 'A former member'}{r.decided_at && ` ${DOT} ${when(r.decided_at)}`}</p>
                  {r.reply && <p>{r.reply}</p>}
                </>
              )}
              {handles && r.status === 'open' && (
                <>
                  <div className="field">
                    <label htmlFor={`reply-${r.id}`}>Reply (optional)</label>
                    <input id={`reply-${r.id}`} value={reply(r)} maxLength={2000} onChange={e => setReplies(v => ({ ...v, [r.id]: e.target.value }))} />
                  </div>
                  <div className="toolbar !mb-0">
                    {r.proposed_on_hand !== null && <button className="btn primary small"
                      onClick={() => act(() => api.post(`/reports/${r.id}/apply`, { reply: reply(r) }), 'Stock corrected.')}>Apply correction</button>}
                    <button className="btn small" onClick={() => act(() => api.post(`/reports/${r.id}/close`, { outcome: 'resolved', reply: reply(r) }), 'Marked as resolved.')}>Resolved</button>
                    <button className="btn small" onClick={() => act(() => api.post(`/reports/${r.id}/close`, { outcome: 'rejected', reply: reply(r) }), 'Message rejected.')}>Reject</button>
                  </div>
                </>
              )}
            </article>
          ))}
        </div>
      )}
    </>
  )
}
