// Shown while looking around the app on the demo of an import (lib/importPreview.ts). The data on every page is a
// read-only copy with the import applied; other people keep seeing the live data. Accept or reject from here.
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { useApp } from '../state/appContext'
import { isPreviewing, PREVIEW_CHANGED, setPreviewing } from '../lib/importPreview'

export default function ImportPreviewBanner() {
  const { refreshUser, go } = useApp()
  const [on, setOn] = useState(isPreviewing)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const sync = () => setOn(isPreviewing())
    window.addEventListener(PREVIEW_CHANGED, sync)
    return () => window.removeEventListener(PREVIEW_CHANGED, sync)
  }, [])
  // The demo may be gone (accepted or rejected elsewhere, or expired): then go back to the real data.
  useEffect(() => {
    if (!on) return
    api.get<{ state: { status: string } | null }>('/import/current')
      .then(r => { if (r.state?.status !== 'report') { setPreviewing(false); void refreshUser() } })
      .catch(() => undefined)
  }, [on, refreshUser])
  if (!on) return null
  const finish = async (path: string) => {
    setBusy(true)
    try { await api.post(path); setPreviewing(false); await refreshUser(); go('settings/import') } finally { setBusy(false) }
  }
  const back = () => { setPreviewing(false); void refreshUser(); go('settings/import') }
  return (
    <div className="demo-banner" role="region" aria-label="Import preview">
      <span><b>Preview of your import:</b> every page shows a read-only copy of your data with the import applied. Nothing has changed yet, and other people still see the current data.</span>
      <span className="demo-actions">
        <button className="btn primary small" disabled={busy} onClick={() => finish('/import/current/accept')}>Accept</button>
        <button className="btn small" disabled={busy} onClick={() => finish('/import/current/reject')}>Reject</button>
        <button className="btn small" disabled={busy} onClick={back}>Back to the report</button>
      </span>
    </div>
  )
}
