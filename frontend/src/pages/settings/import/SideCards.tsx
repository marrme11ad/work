// Undo, import history and the switch for AI help.
import { shortDate } from '../../../utils/format'
import type { HistoryItem, ImportResponse } from './types'

const when = (iso: string) => shortDate(iso.slice(0, 10))

export function UndoCard({ undo, busy, onUndo }: { undo: NonNullable<ImportResponse['undo']>; busy: boolean; onUndo: () => void }) {
  return (
    <div className="card">
      <h2>Undo the last import</h2>
      <p>Your latest import, from {when(undo.created_at)}, can be undone until {when(undo.until)}. Your data goes back to exactly how it was just before it, which also <b>discards any work done in the app since</b> (purchase orders, signals, adjustments).</p>
      <button className="btn" disabled={busy} onClick={onUndo}>Undo the last import</button>
    </div>
  )
}

export function HistoryCard({ history }: { history: HistoryItem[] }) {
  if (!history.length) return null
  return (
    <div className="card table-wrap">
      <h2>Import history</h2>
      <table>
        <thead><tr><th>When</th><th>Files</th><th>New</th><th>Changed</th><th>Skipped</th><th></th></tr></thead>
        <tbody>
          {history.map(h => (
            <tr key={h.id}>
              <td>{when(h.created_at)}</td><td>{h.files.join(', ')}</td>
              <td>{h.totals.new.toLocaleString()}</td><td>{h.totals.changed.toLocaleString()}</td><td>{h.totals.skipped.toLocaleString()}</td>
              <td>{h.undone_at ? 'Undone' : h.replaced_sample ? 'Replaced the sample company' : ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function AiCard({ ai, busy, onChange }: { ai: ImportResponse['ai']; busy: boolean; onChange: (on: boolean) => void }) {
  return (
    <div className="card">
      <h2>AI help with unclear files</h2>
      <p>
        Off by default. When on, and only if our built-in rules are unsure what a file holds, the column titles and up to 5 sample rows
        of that file are sent to Anthropic, an AI company, to suggest what each column is. Email addresses and phone numbers in those rows
        are blanked first. The suggestion is shown to you like any other guess and nothing is imported until you accept.
      </p>
      <label className="check">
        <input type="checkbox" checked={ai.enabled} disabled={busy || !ai.available} onChange={e => onChange(e.target.checked)} />
        Let AI help with unclear files
      </label>
      {!ai.available && <p className="hint">This isn&rsquo;t available because no Anthropic API key is set on the server.</p>}
    </div>
  )
}
