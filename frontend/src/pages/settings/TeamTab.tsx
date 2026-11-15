// Settings > Team: invite members and change roles.
import { useState } from 'react'
import { api } from '../../api/client'
import type { Role } from '../../api/types'
import { Field, FormError } from '../../components/FormFields'
import { Loading } from '../../components/Loading'
import StatusMessage from '../../components/StatusMessage'
import { useApi } from '../../hooks/useApi'
import { useApp } from '../../state/appContext'
import { can, ROLE_HELP, ROLE_LABEL } from '../../state/permissions'
import { DASH } from '../../utils/symbols'

interface Member { id: number; email: string; name: string; role: Role; status: string; created_at: string }

export default function TeamTab() {
  const { user } = useApp()
  const { data, error, reload } = useApi<Member[]>('/users')
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<Role>('employee')
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const act = async (fn: () => Promise<unknown>, done: string) => {
    setErr(null)
    try { await fn(); setMsg(done); reload() } catch (e) { setErr((e as Error).message) }
  }
  const isAdmin = can(user, 'manageTeam')
  const inviteRoles = (Object.keys(ROLE_LABEL) as Role[]).filter(r => isAdmin || r === 'employee')
  if (!data) return <Loading error={error} />
  return (
    <div className="grid">
      <form className="card" noValidate onSubmit={e => { e.preventDefault(); void act(async () => { await api.post('/users/invite', { email, role }); setEmail('') }, `Invitation sent to ${email}.`) }}>
        <h2>Invite someone</h2>
        <FormError error={err} />
        <div className="toolbar" style={{ alignItems: 'flex-end' }}>
          <Field id="inv-email" label="Work email" type="email" value={email} onChange={e => setEmail(e.target.value)} />
          <div className="field">
            <label htmlFor="inv-role">Role</label>
            <select id="inv-role" value={role} onChange={e => setRole(e.target.value as Role)}>
              {inviteRoles.map(r => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
            </select>
          </div>
          <button type="submit" className="btn primary" disabled={!email}>Send invitation</button>
        </div>
        <p className="hint">{ROLE_LABEL[role]}: {ROLE_HELP[role]}</p>
        <StatusMessage msg={msg} />
      </form>
      <div className="card table-wrap">
        <h2>Members</h2>
        <table>
          <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
          <tbody>
            {data.map(m => (
              <tr key={m.id}>
                <td>{m.name || DASH}{m.id === user!.id && <span className="muted"> (you)</span>}</td>
                <td>{m.email}</td>
                <td>
                  {!isAdmin ? ROLE_LABEL[m.role] : <>
                  <label className="sr-only" htmlFor={`role-${m.id}`}>Role for {m.email}</label>
                  <select id={`role-${m.id}`} value={m.role} onChange={e => act(() => api.patch(`/users/${m.id}`, { role: e.target.value }), `Role updated for ${m.email}.`)}>
                    {(Object.keys(ROLE_LABEL) as Role[]).map(r => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
                  </select></>}
                </td>
                <td>{m.status === 'invited' ? 'Invited' : 'Active'}</td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  {(isAdmin || m.role === 'employee') && m.status === 'invited' && <button className="btn small" onClick={() => act(() => api.post(`/users/${m.id}/resend`), `Invitation re-sent to ${m.email}.`)}>Resend</button>}{' '}
                  {m.id !== user!.id && (isAdmin || m.role === 'employee') && <button className="btn small" onClick={() => confirm(`Remove ${m.email} from the organization?`) && act(() => api.del(`/users/${m.id}`), `${m.email} removed.`)}>Remove</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
