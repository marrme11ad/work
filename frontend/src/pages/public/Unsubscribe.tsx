// Unsubscribe page linked from alert emails. Nothing changes until the person presses a button.
import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { FormError } from '../../components/FormFields'
import OpenLinkAgain from '../../components/OpenLinkAgain'

export default function Unsubscribe({ token }: { token: string }) {
  const [info, setInfo] = useState<{ email: string; subscribed: boolean } | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    if (token) api.post<typeof info>('/email/preferences', { token }).then(setInfo).catch(e => setError(e.message))
  }, [token])
  const toggle = async (subscribe: boolean) => {
    try {
      await api.post(subscribe ? '/email/resubscribe' : '/email/unsubscribe', { token })
      setInfo(i => i && { ...i, subscribed: subscribe })
    } catch (e) { setError((e as Error).message) }
  }
  return (
    <div className="auth-card card">
      <h1>Email preferences</h1>
      {!token && <OpenLinkAgain />}
      <FormError error={error} />
      {info && (info.subscribed ? (
        <>
          <p>Stop daily stock alert emails to <b>{info.email}</b>?</p>
          <button className="btn primary" onClick={() => toggle(false)}>Unsubscribe</button>
        </>
      ) : (
        <>
          <p role="status"><b>You're unsubscribed.</b> {info.email} won't get daily stock alerts any more. Account emails, such as password
            resets, still arrive when you ask for them.</p>
          <button className="btn" onClick={() => toggle(true)}>Subscribe again</button>
        </>
      ))}
    </div>
  )
}
