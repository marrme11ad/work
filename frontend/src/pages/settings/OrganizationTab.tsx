// Settings > Organization: export all data or delete the organization.
import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import { Field, FormError } from '../../components/FormFields'
import { useApp } from '../../state/appContext'
import { download } from '../../utils/download'

export default function OrganizationTab() {
  const { user } = useApp()
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [confirming, setConfirming] = useState(false)
  const exportOrg = async () => download('organization-data.json', await api.get('/org/export'))
  const remove = async (e: FormEvent) => {
    e.preventDefault(); setErr(null)
    try { await api.post('/org/delete', { password, confirm_name: name }); window.location.assign('/') /* signed out now: back to the website's home page */ }
    catch (e2) { setErr((e2 as Error).message) }
  }
  return (
    <div className="grid" style={{ maxWidth: 720 }}>
      <div className="card">
        <h2>Export organization data</h2>
        <p>Download all of {user!.org_name}'s planning data (products, sales, inventory, suppliers, purchase orders) and the member list as JSON.</p>
        <button className="btn" onClick={exportOrg}>Export all data</button>
      </div>
      <div className="card">
        <h2>Delete organization</h2>
        <p>Permanently deletes <b>{user!.org_name}</b>, all its data and every member's account, straight away. This can't be undone. Export first if you need a copy.</p>
        {!confirming ? <button className="btn danger" onClick={() => setConfirming(true)}>Delete organization&hellip;</button> : (
          <form onSubmit={remove} noValidate>
            <FormError error={err} />
            <Field id="org-name" label={`Type "${user!.org_name}" to confirm`} value={name} onChange={e => setName(e.target.value)} autoComplete="off" />
            <Field id="org-pw" label="Your password" type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} />
            <div className="toolbar">
              <button type="submit" className="btn danger" disabled={!password || name !== user!.org_name}>Permanently delete organization</button>
              <button type="button" className="btn" onClick={() => setConfirming(false)}>Cancel</button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
