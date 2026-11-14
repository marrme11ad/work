// Settings > Organization: AI answers in the Assistant, export all data, or delete the organization.
import { Sparkles } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import { Field, FormError } from '../../components/FormFields'
import { useApi } from '../../hooks/useApi'
import { useApp } from '../../state/appContext'
import { download } from '../../utils/download'

export default function OrganizationTab() {
  const { user, refreshUser } = useApp()
  const { data: ai } = useApi<{ ai: boolean; available: boolean }>('/assistant/status')
  const [aiOn, setAiOn] = useState<boolean | null>(null)
  const aiEnabled = aiOn ?? !!user!.ai_assistant
  const switchAi = async (on: boolean) => {
    await api.put('/org/ai-assistant', { enabled: on }); setAiOn(on); void refreshUser()
  }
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
        <h2><Sparkles aria-hidden="true" className="h-4 w-4 text-brand" />AI answers in the Assistant</h2>
        <p>With this on, people in {user!.org_name} can ask the Assistant <b>any question</b> about your stock, sales, forecasts,
          suppliers and orders, and an AI model (Anthropic&rsquo;s Claude) writes the answer.</p>
        <p className="hint">To do that, each question is sent to Anthropic together with a summary of your planning data: stock status, the most
          urgent items, the products the question names, supplier scores and open purchase orders. People&rsquo;s names, email addresses and
          supplier contact details are never included. Off until you turn it on;
          without it, the built-in rules answer common questions.</p>
        {ai && !ai.available
          ? <div className="notice">AI answers need the server&rsquo;s <code>ANTHROPIC_API_KEY</code> secret to be set (see SECURITY.md).</div>
          : <label className="check">
              <input type="checkbox" checked={aiEnabled} onChange={e => void switchAi(e.target.checked)} />
              <span><b>Use AI to answer questions in the Assistant</b></span>
            </label>}
      </div>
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
