// Public privacy request form, and its email confirmation step.
import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import { Field, FormError } from '../../components/FormFields'
import OpenLinkAgain from '../../components/OpenLinkAgain'
import { useApp } from '../../state/appContext'

const KINDS = [
  { id: 'deletion', label: 'Delete my personal data' },
  { id: 'access', label: 'Send me a copy of my personal data' },
  { id: 'correction', label: 'Correct my personal data' },
  { id: 'opt_out', label: 'Opt out of sale/sharing or limit use of sensitive data' },
  { id: 'other', label: 'Something else' },
]

export function PrivacyRequest() {
  const { site, user } = useApp()
  const [email, setEmail] = useState(user?.email ?? '')
  const [kind, setKind] = useState('deletion')
  const [details, setDetails] = useState('')
  const [sent, setSent] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setError(null)
    try { await api.post('/privacy/requests', { email, kind, details }); setSent(true) } catch (err) { setError((err as Error).message) }
  }
  return (
    <div className="legal">
      <h1>Privacy request</h1>
      <p>
        Use this form to ask us to delete, copy or correct personal data, or to opt out. It works even if you don't have an account,
        for example if you received an email from us.
      </p>
      {user && (
        <div className="notice" role="note">
          You're signed in. You can download your data or delete your account straight away in{' '}
          <a href="#/settings/privacy">Settings &rarr; Privacy & data</a>.
        </div>
      )}
      {sent ? (
        <div className="notice" role="status">
          <b>Check your inbox.</b> We've sent a confirmation link to {email}. Your request starts once you click it, so that nobody else can make
          requests about your data. We'll reply within one month.
        </div>
      ) : (
        <form onSubmit={submit} noValidate className="card" style={{ maxWidth: 560 }}>
          <FormError error={error} />
          <Field id="pr-email" label="Your email address" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} required
                 hint="We only use this to verify and answer your request." />
          <fieldset className="field">
            <legend>What would you like us to do?</legend>
            {KINDS.map(k => (
              <label key={k.id} className="check">
                <input type="radio" name="kind" value={k.id} checked={kind === k.id} onChange={() => setKind(k.id)} />
                <span>{k.label}</span>
              </label>
            ))}
          </fieldset>
          <div className="field">
            <label htmlFor="pr-details">Details (optional)</label>
            <textarea id="pr-details" rows={4} maxLength={2000} value={details} onChange={e => setDetails(e.target.value)} />
          </div>
          <button type="submit" className="btn primary">Send request</button>
          <p className="hint">You can also email <a href={`mailto:${site.business.privacy_email}`}>{site.business.privacy_email}</a>.
            See the <a href="#/legal/privacy">Privacy Policy</a> for your rights.</p>
        </form>
      )}
    </div>
  )
}

export function VerifyPrivacyRequest({ token }: { token: string }) {
  const [state, setState] = useState<'idle' | 'done' | string>('idle')
  const confirm = async () => {
    try { await api.post('/privacy/verify', { token }); setState('done') } catch (e) { setState((e as Error).message) }
  }
  return (
    <div className="auth-card card">
      <h1>Confirm your privacy request</h1>
      {!token && <OpenLinkAgain />}
      {token && state === 'idle' && <><p>Confirm that you made this request, and we'll start working on it.</p>
        <button className="btn primary" onClick={confirm}>Confirm request</button></>}
      {state === 'done' && <p role="status">Thanks, your request is confirmed. We'll reply by email within one month.</p>}
      {state !== 'idle' && state !== 'done' && <FormError error={state} />}
    </div>
  )
}
