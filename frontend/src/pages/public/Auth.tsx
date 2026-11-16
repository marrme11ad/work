// Sign in, create an account (two steps: ask for a link, then finish from the email), reset a password
// and accept an invitation.
//
// Pages opened from an emailed link receive its token as a prop. The token never stays in the address
// bar (see utils/linkToken.ts) and is sent to the server in the request body.
import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, api } from '../../api/client'
import DemoButton from '../../components/DemoButton'
import { Field, FormError } from '../../components/FormFields'
import { LogoMark } from '../../components/Logo'
import OpenLinkAgain from '../../components/OpenLinkAgain'
import { useApp } from '../../state/appContext'

function AuthCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="relative">
      <div className="auth-card card">
        <div className="mb-5"><LogoMark size={36} /></div>
        <h1>{title}</h1>{children}
      </div>
    </div>
  )
}

/** Required agreement + age confirmation. Neither box is pre-ticked; the account can't be created without both. */
function Agreements({ terms, setTerms, age, setAge }: { terms: boolean; setTerms: (v: boolean) => void; age: boolean; setAge: (v: boolean) => void }) {
  const { site } = useApp()
  return (
    <fieldset className="consents">
      <legend className="sr-only">Agreements</legend>
      <label className="check">
        <input type="checkbox" checked={terms} onChange={e => setTerms(e.target.checked)} required />
        <span>I agree to the <a href="#/legal/terms" target="_blank" rel="noopener noreferrer">Terms of Service</a> on behalf of my organization and have read
          the <a href="#/legal/privacy" target="_blank" rel="noopener noreferrer">Privacy Policy</a>.</span>
      </label>
      <label className="check">
        <input type="checkbox" checked={age} onChange={e => setAge(e.target.checked)} required />
        <span>I'm at least {site.min_age} years old.</span>
      </label>
      <p className="hint">
        We'll email you a daily stock-alert digest when something needs action. You can turn it off in Settings, or with the link in any of those emails.
        We don't send marketing emails.
      </p>
    </fieldset>
  )
}

const PASSWORD_HINT = 'At least 10 characters, with upper- and lower-case letters and a number.'

export function Login() {
  const { go, refreshUser, site } = useApp()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const signIn = async (request: () => Promise<unknown>) => {
    setBusy(true); setError(null)
    try { await request(); await refreshUser(); go('dashboard') }
    catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  const submit = (e: FormEvent) => { e.preventDefault(); signIn(() => api.post('/auth/login', { email, password })) }
  return (
    <AuthCard title="Sign in">
      <form onSubmit={submit} noValidate>
        <FormError error={error} />
        <Field id="email" label="Work email" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} required />
        <Field id="password" label="Password" type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required />
        <button type="submit" className="btn primary full" disabled={busy}>{busy ? 'Signing in...' : 'Sign in'}</button>
      </form>
      {site.test_account_enabled && (
        <>
          <button type="button" className="btn full mt-3" disabled={busy} onClick={() => signIn(() => api.post('/auth/test-account'))}>
            Skip sign-in
          </button>
          <p className="hint">Opens a shared test account (login <code>test</code>, password <code>this</code>) without signing up. Anyone can see what you change there.</p>
        </>
      )}
      <p><a href="#/forgot">Forgot your password?</a></p>
      <p>New here? <a href="#/signup">Create an account</a></p>
      {site.demo_enabled && <p>Just looking? <DemoButton className="btn link inline" label="Try the demo without signing up" /></p>}
    </AuthCard>
  )
}

/** Step 1: ask for a link. The answer is the same for every address, so it can't show who has an account. */
export function Signup() {
  const [f, setF] = useState({ company: '', name: '', email: '' })
  const [sentTo, setSentTo] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value })
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError(null)
    try { await api.post('/auth/signup', f); setSentTo(f.email) }
    catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  if (sentTo) {
    return (
      <AuthCard title="Check your inbox">
        <p role="status">We've emailed <b>{sentTo}</b> a link for the next step. It works for 24 hours.</p>
        <p className="muted">
          Nothing after a few minutes? Look in your spam folder,
          or <button className="btn link inline" onClick={() => setSentTo(null)}>try again</button>.
        </p>
      </AuthCard>
    )
  }
  return (
    <AuthCard title="Create your account">
      <p className="muted">We'll email you a link to choose your password. Your account starts with sample data.</p>
      <form onSubmit={submit} noValidate>
        <FormError error={error} />
        <Field id="company" label="Company name" autoComplete="organization" value={f.company} onChange={set('company')} required />
        <Field id="name" label="Your name" autoComplete="name" value={f.name} onChange={set('name')} required />
        <Field id="email" label="Work email" type="email" autoComplete="email" value={f.email} onChange={set('email')} required />
        <button type="submit" className="btn primary full" disabled={busy}>{busy ? 'Sending...' : 'Email me a link'}</button>
      </form>
      <p>Already have an account? <a href="#/login">Sign in</a></p>
    </AuthCard>
  )
}

/** Step 2: opened from the emailed link. Choosing a password here proves the address belongs to this person. */
export function FinishSignup({ token }: { token: string }) {
  const { go, refreshUser } = useApp()
  const [info, setInfo] = useState<{ email: string; name: string; company: string } | null>(null)
  const [password, setPassword] = useState('')
  const [terms, setTerms] = useState(false)
  const [age, setAge] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (token) api.post<typeof info>('/auth/signup-info', { token }).then(setInfo).catch(e => setError(e.message))
  }, [token])
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!terms || !age) { setError('Please tick both boxes to continue.'); return }
    setBusy(true); setError(null)
    try {
      await api.post('/auth/finish-signup', { token, password, accept_terms: terms, confirm_age: age })
      await refreshUser(); go('dashboard')
    } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  return (
    <AuthCard title="Finish creating your account">
      {!token && <OpenLinkAgain />}
      {info && <p>You're creating <b>{info.company}</b> as <b>{info.name}</b>. Import your own data any time from Settings.</p>}
      <FormError error={error} />
      {info && (
        <form onSubmit={submit} noValidate>
          <Field id="email" label="Work email" type="email" autoComplete="username" value={info.email} readOnly />
          <Field id="password" label="Password" type="password" autoComplete="new-password" hint={PASSWORD_HINT} value={password} onChange={e => setPassword(e.target.value)} required />
          <Agreements terms={terms} setTerms={setTerms} age={age} setAge={setAge} />
          <button type="submit" className="btn primary full" disabled={busy}>{busy ? 'Creating account...' : 'Create account'}</button>
        </form>
      )}
      {!info && (!token || error) && <p><a href="#/signup">Sign up again</a> to get a new link.</p>}
    </AuthCard>
  )
}

export function Forgot() {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setError(null)
    try { await api.post('/auth/forgot', { email }); setSent(true) } catch (err) { setError((err as Error).message) }
  }
  return (
    <AuthCard title="Reset your password">
      {sent ? <p role="status">If an account exists for <b>{email}</b>, we've emailed it a reset link. The link works for 1 hour.</p> : (
        <form onSubmit={submit} noValidate>
          <FormError error={error} />
          <Field id="email" label="Work email" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} required />
          <button type="submit" className="btn primary full">Email me a reset link</button>
        </form>
      )}
      <p><a href="#/login">Back to sign in</a></p>
    </AuthCard>
  )
}

export function Reset({ token }: { token: string }) {
  const { go } = useApp()
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setError(null)
    try { await api.post('/auth/reset', { token, password }); setDone(true) } catch (err) { setError((err as Error).message) }
  }
  return (
    <AuthCard title="Choose a new password">
      {!token && !done && <><OpenLinkAgain /><p><a href="#/forgot">Ask for a new link</a></p></>}
      {done && <><p role="status">Password changed. You've been signed out everywhere else.</p>
        <button className="btn primary" onClick={() => go('login')}>Sign in</button></>}
      {token && !done && (
        <form onSubmit={submit} noValidate>
          <FormError error={error} />
          <Field id="password" label="New password" type="password" autoComplete="new-password" hint={PASSWORD_HINT} value={password} onChange={e => setPassword(e.target.value)} required />
          <button type="submit" className="btn primary full">Save password</button>
        </form>
      )}
    </AuthCard>
  )
}

export function AcceptInvite({ token }: { token: string }) {
  const { go, refreshUser } = useApp()
  const [info, setInfo] = useState<{ email: string; role: string; org_name: string; already_has_account: boolean } | null>(null)
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [terms, setTerms] = useState(false)
  const [age, setAge] = useState(false)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    if (token) api.post<typeof info>('/auth/invitation', { token }).then(setInfo).catch(e => setError(e.message))
  }, [token])
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!terms || !age) { setError('Please tick both boxes to continue.'); return }
    setError(null)
    try {
      await api.post('/auth/accept-invite', { token, name, password, accept_terms: terms, confirm_age: age })
      await refreshUser(); go('dashboard')
    } catch (err) { setError((err as ApiError).message) }
  }
  return (
    <AuthCard title="Join your team">
      {!token && <OpenLinkAgain />}
      {info && <p>You've been invited to <b>{info.org_name}</b> as <b>{info.role}</b> ({info.email}).</p>}
      <FormError error={error} />
      {info?.already_has_account && (
        <div className="notice" role="note">
          This email address already has an account, and an address can belong to one organization only.
          To join <b>{info.org_name}</b>, either ask for an invitation to a different address, or <a href="#/login">sign in</a> and
          delete your current account (Settings &rarr; Privacy & data), then open this link again.
        </div>
      )}
      {info && !info.already_has_account && (
        <form onSubmit={submit} noValidate>
          <Field id="email" label="Work email" type="email" autoComplete="username" value={info.email} readOnly />
          <Field id="name" label="Your name" autoComplete="name" value={name} onChange={e => setName(e.target.value)} required />
          <Field id="password" label="Password" type="password" autoComplete="new-password" hint={PASSWORD_HINT} value={password} onChange={e => setPassword(e.target.value)} required />
          <Agreements terms={terms} setTerms={setTerms} age={age} setAge={setAge} />
          <button type="submit" className="btn primary full">Join</button>
        </form>
      )}
    </AuthCard>
  )
}
