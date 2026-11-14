// Settings > Data import. Upload any .csv or .xlsx files (any names), see what the app found in them, see a demo of
// exactly what would change, then accept or reject. Nothing changes until Accept. Re-uploading adds and updates;
// an import never deletes anything. The server does the work (backend/app/planning/import_*.py) in the background
// for big files, so this page polls while it runs.
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, api } from '../../api/client'
import FileDrop from '../../components/FileDrop'
import StatusMessage from '../../components/StatusMessage'
import { play } from '../../utils/sound'
import { LANG } from '../../i18n'
import { setPreviewing } from '../../lib/importPreview'
import { useApp } from '../../state/appContext'
import { ImportSteps, WhatToUpload } from './import/Guide'
import MatchStep from './import/MatchStep'
import ReportStep from './import/ReportStep'
import { AiCard, HistoryCard, UndoCard } from './import/SideCards'
import type { Decision, ImportResponse, Summary } from './import/types'

const TEMPLATES = ['locations', 'suppliers', 'products', 'supplier_costs', 'inventory', 'sales', 'purchase_orders']
const toBase64 = (f: File) => new Promise<string>((res, rej) => {
  const r = new FileReader()
  r.onload = () => res((r.result as string).split(',')[1])
  r.onerror = rej
  r.readAsDataURL(f)
})

function summaryText(s: Summary): string {
  const t = s.totals
  return `Import accepted: ${t.new.toLocaleString()} new, ${t.changed.toLocaleString()} changed, ${t.unchanged.toLocaleString()} unchanged, ${t.skipped.toLocaleString()} skipped.`
    + (s.as_of ? ` Data is up to ${s.as_of}.` : '') + (s.replaced_sample ? ' The sample company was replaced.' : '')
}

export default function DataImportTab() {
  const { refreshUser, go, user } = useApp()
  const [data, setData] = useState<ImportResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<ApiError | null>(null)
  const [files, setFiles] = useState<File[]>([])
  const [editing, setEditing] = useState(false)
  const [done, setDone] = useState<string | null>(null)
  const status = data?.state?.status
  // A chime when the files have been read or the import is ready to review; a low tone when it can't go ahead
  const lastStatus = useRef(status)
  useEffect(() => {
    const was = lastStatus.current
    lastStatus.current = status
    if (was === status || was === undefined) return
    if (status === 'review' || status === 'report') play('success')
    else if (status === 'error') play('error')
  }, [status])
  useEffect(() => { if (done) play('success') }, [done])

  const load = useCallback(async () => {
    try { setData(await api.get<ImportResponse>('/import/current')) } catch (e) { setErr(e as ApiError) }
  }, [])
  useEffect(() => { void load() }, [load])
  useEffect(() => {
    if (status !== 'analysing' && status !== 'building') return
    const t = setInterval(load, 800)
    return () => clearInterval(t)
  }, [status, load])

  /** Run one request; show its problems; show the new state. */
  const act = async (fn: () => Promise<ImportResponse>, after?: (r: ImportResponse) => void) => {
    setBusy(true); setErr(null); setDone(null)
    try { const r = await fn(); setData(r); after?.(r) } catch (e) { setErr(e as ApiError) } finally { setBusy(false) }
  }
  const upload = () => act(async () => {
    const payload = await Promise.all(files.map(async f => ({ name: f.name, content_base64: await toBase64(f) })))
    setEditing(false); setFiles([])
    return api.post<ImportResponse>('/import', { files: payload })
  })
  const build = (decisions: Record<string, Decision>) => act(() => api.post('/import/current/build', { decisions, lang: LANG }), () => setEditing(false))
  const cancel = () => act(() => api.post('/import/current/reject'))
  const accept = () => {
    if (data?.state?.report?.replaces_sample && !confirm('This replaces the sample company with your data. You can undo it for 14 days. Continue?')) return
    void act(() => api.post('/import/current/accept'), r => { setPreviewing(false); setDone(r.summary ? summaryText(r.summary) : 'Import accepted.'); void refreshUser() })
  }
  const preview = () => { setPreviewing(true); void refreshUser(); go('dashboard') }
  const undo = () => {
    if (!confirm('Put your data back as it was before the last import? This also discards any work done in the app since then.')) return
    void act(() => api.post('/import/undo'), () => { setDone('The last import was undone.'); void refreshUser() })
  }
  const sample = async () => {
    if (!confirm('Replace your current data with sample data?')) return
    await api.post('/import/sample'); await refreshUser(); await load(); setDone('Sample data loaded.')
  }

  const state = data?.state
  const working = status === 'analysing' || status === 'building'
  // Which of the four steps the person is on: upload, check the matching, review the changes, accept
  const step = !state ? (done ? 4 : 0) : status === 'analysing' ? 0 : status === 'report' && !editing ? 2
    : status === 'building' ? 2 : 1
  return (
    <div className="grid" style={{ maxWidth: 900 }}>
      {data && <ImportSteps current={step} working={working} />}
      <StatusMessage msg={done} />
      {err && (
        <div className="notice error" role="alert">
          <b>{err.message}</b>
          {err.errors.length > 0 && <ul>{err.errors.map(e => <li key={e}>{e}</li>)}</ul>}
        </div>
      )}
      {!state && data && (
        <div className="card">
          <h2>Step 1: upload your files</h2>
          <p>
            You&rsquo;re using <b>{data.data_source === 'sample' ? 'the sample company' : 'your own imported data'}</b>.
            Drop in your spreadsheets and we&rsquo;ll work out what&rsquo;s in them. <b>Nothing changes until you press Accept</b> at the end,
            and importing only adds and updates, it never deletes anything.
            {data.data_source === 'sample' && ' Your first real import replaces the sample company.'}
            {user?.is_demo ? ' In the demo, your files stay private and are deleted with the demo within 24 hours.' : ''}
          </p>
          <WhatToUpload />
          <div className="field">
            <FileDrop files={files} onChange={setFiles} accept=".csv,.xlsx" label="Files (.csv or .xlsx)" />
          </div>
          <div className="toolbar">
            <button className="btn primary" disabled={!files.length || busy} onClick={upload}>{busy ? <>Uploading&hellip;</> : 'Upload and check the files'}</button>
            <button className="btn" onClick={sample}>Load sample data instead</button>
          </div>
        </div>
      )}
      {working && state && (
        <div className="card" role="status" aria-live="polite">
          <h2>{status === 'analysing' ? 'Reading your files…' : 'Working out what will change…'}</h2>
          <progress max={1} value={state.progress} aria-label="Progress" style={{ width: '100%' }} />
          <p className="hint">{state.message}</p>
        </div>
      )}
      {status === 'error' && state && (
        <div className="card">
          <h2>This import can&rsquo;t go ahead</h2>
          <p>{state.error}</p>
          {state.errors.length > 0 && <ul>{state.errors.map(e => <li key={e}>{e}</li>)}</ul>}
          <div className="toolbar">
            {state.analyses.length > 0 && <button className="btn" onClick={() => setEditing(true)}>Change the matching</button>}
            <button className="btn primary" disabled={busy} onClick={cancel}>Start over</button>
          </div>
        </div>
      )}
      {data && state && (status === 'review' || (status === 'error' && editing) || (status === 'report' && editing)) && (
        <MatchStep key={state.created_at + String(editing)} analyses={state.analyses} catalog={data.catalog} locations={data.locations}
                   saved={state.decisions} busy={busy} onBuild={build} onCancel={cancel} />
      )}
      {data && state?.report && status === 'report' && !editing && (
        <ReportStep report={state.report} catalog={data.catalog} busy={busy} onPreview={preview} onAccept={accept} onReject={cancel}
                    onChangeMatching={() => setEditing(true)} />
      )}
      {data && !state && data.undo && <UndoCard undo={data.undo} busy={busy} onUndo={undo} />}
      {data && !state && <HistoryCard history={data.history} />}
      {data && !state && <AiCard ai={data.ai} busy={busy} onChange={on => act(() => api.put('/import/ai', { enabled: on }))} />}
      {!state && (
        <div className="card">
          <h2>Templates</h2>
          <p>You don&rsquo;t have to use these: any layout works. They are examples of the columns we look for. Sales ideally cover 6&ndash;12 months by day.</p>
          <ul className="inline-list">
            {TEMPLATES.map(t => <li key={t}><a href={`/api/import/templates/${t}.csv`} download>{t}.csv</a></li>)}
          </ul>
        </div>
      )}
      {working && <p className="hint">Big files are read in the background. You can leave this page open.</p>}
    </div>
  )
}
