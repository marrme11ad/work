// Market & location signals: review, apply or dismiss suggested adjustments.
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../../api/client'
import type { Signal, SignalKind, SignalsOverview, SuggestedAdjustment } from '../../api/types'
import { SeverityBadge } from '../../components/Badges'
import { KIND_LABEL } from '../../utils/labels'
import { Loading } from '../../components/Loading'
import { useApi } from '../../hooks/useApi'
import { useApp } from '../../state/appContext'
import { can } from '../../state/permissions'
import { shortDate } from '../../utils/format'
import { webLink } from '../../utils/safeLinks'
import { DASH, DOT } from '../../utils/symbols'

const STATUS_TABS = [
  { id: 'open', label: 'Open' }, { id: 'applied', label: 'Applied' }, { id: 'dismissed', label: 'Dismissed' },
  { id: 'all', label: 'All' },
] as const

const time = (iso: string) => new Date(iso).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })

function ago(iso: string): string {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000)
  if (mins < 2) return 'just now'
  if (mins < 60) return `${mins} min ago`
  if (mins < 48 * 60) return `${Math.round(mins / 60)} h ago`
  return shortDate(iso.slice(0, 10))
}

interface Edit { pct?: number; days?: number; ends_on?: string; skip?: boolean }

function AdjustmentEditor({ a, sid, i, edit, onChange }: { a: SuggestedAdjustment; sid: number; i: number; edit: Edit; onChange: (e: Edit) => void }) {
  const id = (k: string) => `adj-${sid}-${i}-${k}`
  return (
    <div className="adj">
      <input type="checkbox" id={id('use')} checked={!edit.skip} onChange={e => onChange({ ...edit, skip: !e.target.checked })} />
      <label htmlFor={id('use')} className="adj-label">{a.label}</label>
      {!edit.skip && (
        <span className="adj-fields">
          {a.kind === 'demand'
            ? <label>Change <input type="number" step={5} min={-90} max={300} value={edit.pct ?? a.pct}
                                  onChange={e => onChange({ ...edit, pct: Number(e.target.value) })} /> %</label>
            : <label>Extra <input type="number" min={1} max={90} value={edit.days ?? a.days}
                                 onChange={e => onChange({ ...edit, days: Number(e.target.value) })} /> days</label>}
          <label>until <input type="date" min={a.starts_on} value={edit.ends_on ?? a.ends_on}
                              onChange={e => onChange({ ...edit, ends_on: e.target.value })} /></label>
        </span>
      )}
    </div>
  )
}

function SignalCard({ s, onChanged }: { s: Signal; onChanged: () => void }) {
  const { user } = useApp()
  const [edits, setEdits] = useState<Record<number, Edit>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const canAct = can(user, 'applySignals') && s.status === 'new'
  const adjs = s.suggestion?.adjustments ?? []
  const articles = s.details?.articles ?? []

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true); setError(null)
    try { await fn(); onChanged() } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  const apply = () => act(() => api.post(`/signals/${s.id}/apply`, {
    adjustments: Object.entries(edits).map(([index, e]) => ({ index: Number(index), ...e })),
  }))
  const allSkipped = adjs.length > 0 && adjs.every((_, i) => edits[i]?.skip)

  return (
    <article className="signal" aria-labelledby={`sig-${s.id}`}>
      <div className="signal-head">
        <SeverityBadge severity={s.severity} />
        <span className="tag">{KIND_LABEL[s.kind]}</span>
        <h3 id={`sig-${s.id}`}>{s.title}</h3>
        <span className="meta">Updated {ago(s.updated_at)}</span>
      </div>
      <p className="why">{s.summary}</p>

      {s.ai && (
        <div className="ai-read">
          <b>AI reading{s.ai.relevant ? '' : ': probably not relevant'}.</b> {s.ai.summary} {s.ai.relevant && s.ai.supply_chain_impact}
          {s.ai.relevant && s.ai.affected_sectors.length > 0 && <div className="muted small">Most affected: {s.ai.affected_sectors.join(', ')}</div>}
        </div>
      )}

      {articles.length > 0 && (
        <details className="headlines">
          <summary>Headlines ({s.details?.article_count ?? articles.length})</summary>
          <ul>
            {articles.slice(0, 8).map(a => (
              <li key={a.url}>
                {webLink(a.url)
                  ? <a href={webLink(a.url)} target="_blank" rel="noopener noreferrer">{a.title}</a>
                  : a.title}{' '}
                <span className="muted">{a.domain}{a.seen && ` ${DOT} ${time(a.seen)}`}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
      {s.details?.events && s.details.events.length > 0 && (
        <ul className="headlines">
          {s.details.events.map((e, i) => <li key={i}>{e.headline}</li>)}
        </ul>
      )}
      {(s.details?.source || s.details?.link) && (
        <div className="muted small">
          Source: {webLink(s.details.link)
            ? <a href={webLink(s.details.link)} target="_blank" rel="noopener noreferrer">{s.details.source ?? 'details'}</a>
            : s.details.source}
        </div>
      )}

      {s.suggestion && s.status === 'new' && (
        <div className="suggest">
          {adjs.length > 0 && <div className="label">Suggested change{adjs.length > 1 ? 's' : ''}{canAct ? ' (edit before applying if you like)' : ''}</div>}
          {adjs.map((a, i) => canAct
            ? <AdjustmentEditor key={i} a={a} sid={s.id} i={i} edit={edits[i] ?? {}} onChange={e => setEdits({ ...edits, [i]: e })} />
            : <div key={i} className="adj"><span className="adj-label">{a.label}</span></div>)}
          {s.suggestion.review && <p className="review"><b>Suggested:</b> {s.suggestion.review}</p>}
          {error && <div className="notice error" role="alert">{error}</div>}
          {canAct && (
            <div className="toolbar" style={{ margin: '8px 0 0' }}>
              <button className="btn primary" disabled={busy || allSkipped} onClick={apply}>
                {adjs.length ? 'Apply to forecasts' : 'Mark as handled'}
              </button>
              <button className="btn" disabled={busy} onClick={() => act(() => api.post(`/signals/${s.id}/dismiss`))}>Dismiss</button>
            </div>
          )}
        </div>
      )}
      {!s.suggestion && canAct && (
        <div className="toolbar" style={{ margin: '8px 0 0' }}>
          <button className="btn small" disabled={busy} onClick={() => act(() => api.post(`/signals/${s.id}/dismiss`))}>Dismiss</button>
        </div>
      )}
      {s.status !== 'new' && (
        <div className="muted small">
          {s.status === 'expired' ? 'Expired' : s.status === 'applied' ? 'Applied' : 'Dismissed'}
          {s.decided_by_name && ` by ${s.decided_by_name}`}{s.decided_at && ` on ${time(s.decided_at)}`}
        </div>
      )}
    </article>
  )
}

function StatusLine({ data, onRefresh }: { data: SignalsOverview; onRefresh: () => void }) {
  const { user } = useApp()
  const [error, setError] = useState<string | null>(null)
  const locs = data.watching.filter(w => w.kind === 'location').length
  const countries = data.watching.filter(w => w.kind === 'country').length
  const refresh = async () => {
    setError(null)
    try { await api.post('/signals/refresh'); onRefresh() } catch (e) { setError((e as Error).message) }
  }
  return (
    <div className="card status-line">
      <div>
        <div role="status" aria-live="polite">
          {data.running ? <b>Checking now&hellip; news searches take a minute or two.</b>
            : data.last_run ? <>Last checked {ago(data.last_run.finished_at)}</> : 'Not checked yet'}
          {data.enabled ? ` ${DOT} checks run every ${data.interval_min} min` : ` ${DOT} scheduled checks are turned off on this server`}
        </div>
        <div className="muted small">
          {`Watching ${locs} location${locs === 1 ? '' : 's'} and ${countries} supplier countr${countries === 1 ? 'y' : 'ies'}`}
          {can(user, 'manageLocations') && <> &middot; <a href="#/settings/locations">Change locations</a></>}
          {` ${DOT} `}AI news analysis {data.ai.enabled ? `on (${data.ai.calls_today} of ${data.ai.daily_limit} reads today)` : 'off'}
        </div>
        {error && <div className="error small" role="alert">{error}</div>}
      </div>
      {can(user, 'refreshSignals') && data.enabled && (
        <button className="btn" onClick={refresh} disabled={data.running}>{data.running ? 'Checking...' : 'Check now'}</button>
      )}
      <details className="sources">
        <summary>Data sources{data.last_run?.errors.length ? ` (${data.last_run.errors.length} problem${data.last_run.errors.length === 1 ? '' : 's'} last check)` : ''}</summary>
        {data.last_run && data.last_run.errors.length > 0 && (
          <div className="notice warn">
            Some checks didn't finish last time. They retry on the next check.
            <ul>{data.last_run.errors.map((e, i) => <li key={i}>{e}</li>)}</ul>
          </div>
        )}
        <div className="table-wrap">
          <table>
            <thead><tr><th>Source</th><th>Last success</th><th>Last problem</th></tr></thead>
            <tbody>
              {data.sources.map(src => (
                <tr key={src.id}>
                  <td>{src.name}</td>
                  <td>{src.ok_at ? ago(src.ok_at) : DASH}</td>
                  <td>{src.error_at && (!src.ok_at || src.error_at > src.ok_at) ? <>{ago(src.error_at)}: <span className="muted">{src.error}</span></> : DASH}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!data.ai.enabled && <p className="hint">To turn on AI news analysis, which reads the headlines behind medium and high news signals, set ANTHROPIC_API_KEY on the server. Only public headlines and the place names they were found for are sent.</p>}
      </details>
    </div>
  )
}

export default function Signals({ onChange }: { onChange: () => void }) {
  const { user } = useApp()
  const [status, setStatus] = useState<(typeof STATUS_TABS)[number]['id']>('open')
  const [kind, setKind] = useState<'all' | SignalKind>('all')
  const [place, setPlace] = useState('all')
  const { data, error, reload } = useApi<SignalsOverview>(`/signals?status=${status}`)

  // While a check runs, poll until it finishes, then let the rest of the app refresh (counts, reorder advice)
  const running = !!data?.running
  const onChangeRef = useRef(onChange)
  onChangeRef.current = onChange
  const wasRunning = useRef(false)
  useEffect(() => {
    if (running) {
      wasRunning.current = true
      const t = setInterval(reload, 4000)
      return () => clearInterval(t)
    }
    if (wasRunning.current) { wasRunning.current = false; onChangeRef.current() }
  }, [running, reload])

  const places = useMemo(
    () => [...new Set((data?.signals ?? []).map(s => s.place))].sort((a, b) => a.localeCompare(b)), [data])
  const shown = useMemo(() => (data?.signals ?? []).filter(s =>
    (kind === 'all' || s.kind === kind) && (place === 'all' || s.place === place)), [data, kind, place])

  if (!data) return <Loading error={error} />
  const changed = () => { reload(); onChange() }
  const removeAdj = async (id: number) => {
    if (!confirm('Remove this adjustment? Forecasts and reorder points go back to normal for it.')) return
    await api.del(`/adjustments/${id}`); changed()
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Market & location signals</h1>
          <p className="sub">
            News, severe weather, holidays, exchange rates and fuel prices for your locations and supplier countries.
            Suggestions change forecasts and reorder points only after someone applies them.
          </p>
        </div>
      </div>

      <StatusLine data={data} onRefresh={reload} />

      {data.adjustments.length > 0 && (
        <div className="card table-wrap" style={{ marginBottom: 16 }}>
          <h2>Active adjustments ({data.adjustments.length})</h2>
          <table>
            <thead><tr><th>Adjustment</th><th>From signal</th><th>Applied by</th><th><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>
              {data.adjustments.map(a => (
                <tr key={a.id}>
                  <td>{a.label}</td>
                  <td className="muted">{a.signal_title ?? DASH}</td>
                  <td>{a.created_by_name ?? DASH}<div className="muted small">{time(a.created_at)}</div></td>
                  <td>{can(user, 'applySignals') && <button className="btn small" onClick={() => removeAdj(a.id)}>Remove</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="toolbar">
        <div className="chips" role="group" aria-label="Filter by status">
          {STATUS_TABS.map(t => (
            <button key={t.id} aria-pressed={status === t.id} className={`chip ${status === t.id ? 'active' : ''}`} onClick={() => setStatus(t.id)}>
              {t.label}{t.id === 'open' ? ` (${data.counts.new ?? 0})` : t.id !== 'all' ? ` (${data.counts[t.id] ?? 0})` : ''}
            </button>
          ))}
        </div>
        <select value={kind} onChange={e => setKind(e.target.value as 'all' | SignalKind)} aria-label="Type">
          <option value="all">All types</option>
          {(Object.keys(KIND_LABEL) as SignalKind[]).map(k => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
        </select>
        <select value={place} onChange={e => setPlace(e.target.value)} aria-label="Location or country">
          <option value="all">All locations & countries</option>
          {places.map(p => <option key={p}>{p}</option>)}
        </select>
        <span className="muted" role="status">{shown.length} signal{shown.length === 1 ? '' : 's'}</span>
      </div>

      {shown.map(s => <SignalCard key={s.id} s={s} onChanged={changed} />)}
      {!shown.length && (
        <div className="card empty">
          {status === 'open' ? 'Nothing needs your attention right now. New signals appear here after each check.' : 'No signals match these filters.'}
        </div>
      )}
    </>
  )
}
