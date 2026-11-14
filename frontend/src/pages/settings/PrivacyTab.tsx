// Settings > Privacy & data: download your data or delete your account.
import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import { Field, FormError } from '../../components/FormFields'
import { useApp } from '../../state/appContext'
import { can } from '../../state/permissions'
import { download } from '../../utils/download'

export default function PrivacyTab() {
  const { user } = useApp()
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [confirming, setConfirming] = useState(false)
  const exportMine = async () => download('my-personal-data.json', await api.get('/account/export'))
  const remove = async (e: FormEvent) => {
    e.preventDefault(); setError(null)
    try { await api.post('/account/delete', { password }); window.location.assign('/') /* signed out now: back to the website's home page */ }
    catch (err) { setError((err as Error).message) }
  }
  return (
    <div className="grid" style={{ maxWidth: 720 }}>
      <div className="card">
        <h2>Download your data</h2>
        <p>Get a copy of the personal data we hold about you (profile, consent records and email preferences) as a JSON file.</p>
        <button className="btn" onClick={exportMine}>Download my data</button>
        {can(user, 'manageOrg') && <p className="hint">To export your organization's business data, go to <a href="#/settings/organization">Organization</a>.</p>}
      </div>
      <div className="card">
        <h2>Delete your account</h2>
        <p>
          This removes your profile, sign-in and email preferences straight away and signs you out. Your organization's business data stays,
          because it belongs to the organization. If you're the only member, delete the organization instead.
        </p>
        {!confirming ? <button className="btn danger" onClick={() => setConfirming(true)}>Delete my account&hellip;</button> : (
          <form onSubmit={remove} noValidate>
            <FormError error={error} />
            <Field id="del-pw" label="Enter your password to confirm" type="password" autoComplete="current-password"
                   value={password} onChange={e => setPassword(e.target.value)} />
            <div className="toolbar">
              <button type="submit" className="btn danger" disabled={!password}>Permanently delete my account</button>
              <button type="button" className="btn" onClick={() => setConfirming(false)}>Cancel</button>
            </div>
          </form>
        )}
      </div>
      <div className="card">
        <h2>Your rights</h2>
        <p>See the <a href="#/legal/privacy">Privacy Policy</a>, or make any other request with the <a href="#/privacy-request">privacy request form</a>.</p>
      </div>
    </div>
  )
}
