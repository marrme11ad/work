// "Try the demo" button.
import { useState } from 'react'
import { api } from '../api/client'
import { useApp } from '../state/appContext'

/** Starts a private demo (fresh sample company, no sign-up) and opens the dashboard. */
export default function DemoButton({ className = 'btn large', label = 'Try the demo' }: { className?: string; label?: string }) {
  const { site, refreshUser, go } = useApp()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  if (!site.demo_enabled) return null
  const start = async () => {
    setBusy(true); setError(null)
    try { await api.post('/auth/demo'); await refreshUser(); go('dashboard') }
    catch (e) { setError((e as Error).message); setBusy(false) }
  }
  return (
    <>
      <button type="button" className={className} onClick={start} disabled={busy}>{busy ? 'Opening the demo...' : label}</button>
      {error && <span className="error small" role="alert">{error}</span>}
    </>
  )
}
