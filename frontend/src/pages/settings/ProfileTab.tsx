// Settings > Profile & email.
import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import { Field, FormError } from '../../components/FormFields'
import StatusMessage from '../../components/StatusMessage'
import { useApp } from '../../state/appContext'
import { ROLE_HELP, ROLE_LABEL } from '../../state/permissions'

export default function ProfileTab() {
  const { user, refreshUser } = useApp()
  const [name, setName] = useState(user!.name)
  const [alerts, setAlerts] = useState(!!user!.email_alerts)
  const [msg, setMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const save = async (e: FormEvent) => {
    e.preventDefault(); setError(null)
    try { await api.patch('/account', { name, email_alerts: alerts }); await refreshUser(); setMsg('Saved.') }
    catch (err) { setError((err as Error).message) }
  }
  const test = async () => {
    try { const r = await api.post<{ to: string }>('/alerts/test'); setMsg(`Test digest sent to ${r.to}.`) }
    catch (err) { setError((err as Error).message) }
  }
  return (
    <form onSubmit={save} className="card narrow" noValidate>
      <h2>Profile</h2>
      <FormError error={error} />
      <Field id="name" label="Name" value={name} onChange={e => setName(e.target.value)} autoComplete="name" />
      <div className="field"><span className="label">Email</span><div>{user!.email}</div></div>
      <div className="field"><span className="label">Role</span><div>{ROLE_LABEL[user!.role]}: {ROLE_HELP[user!.role]}</div></div>
      <h2>Email</h2>
      <label className="check">
        <input type="checkbox" checked={alerts} onChange={e => setAlerts(e.target.checked)} />
        <span><b>Daily stock alert digest</b>: one email a day when items are out of stock, at their reorder point, or POs are overdue.</span>
      </label>
      <p className="hint">Account emails, such as invitations and password resets, are only sent when you or an admin ask for them. We don't send marketing emails.</p>
      <div className="toolbar">
        <button type="submit" className="btn primary">Save</button>
        <button type="button" className="btn" onClick={test}>Send me a test digest</button>
      </div>
      <StatusMessage msg={msg} />
    </form>
  )
}
