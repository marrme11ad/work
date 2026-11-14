// A small form in a dialog for changing a record by hand (a product, a supplier). Saves with one request, shows
// the server's message if it refuses, and closes on success. Esc or Cancel closes without saving.
import { Pencil, X } from 'lucide-react'
import { useId, useRef, useState, type FormEvent } from 'react'

export interface EditField {
  key: string; label: string; type?: 'text' | 'number' | 'email' | 'select'
  options?: { value: string; label: string }[]; min?: number; step?: string; hint?: string
}
type Values = Record<string, string>

export default function EditDialog({ title, fields, initial, onSave, buttonLabel = 'Edit', note }: {
  title: string; fields: EditField[]; initial: Values; buttonLabel?: string; note?: string
  /** Sends the changed values; throw to show an error. */
  onSave: (changed: Values) => Promise<void>
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const id = useId()
  const [values, setValues] = useState<Values>(initial)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const open = () => { setValues(initial); setErr(null); dialog.current?.showModal() }
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const changed = Object.fromEntries(Object.entries(values).filter(([k, v]) => v !== initial[k]))
    if (!Object.keys(changed).length) { dialog.current?.close(); return }
    setBusy(true); setErr(null)
    try { await onSave(changed); dialog.current?.close() }
    catch (e2) { setErr((e2 as Error).message) }
    finally { setBusy(false) }
  }

  return (
    <>
      <button type="button" className="btn small" onClick={open}><Pencil aria-hidden="true" />{buttonLabel}</button>
      <dialog ref={dialog} className="edit-dialog" aria-labelledby={`${id}-title`}
              onClick={e => { if (e.target === e.currentTarget) dialog.current?.close() }}>
        <form onSubmit={submit} noValidate>
          <div className="edit-dialog-head">
            <h2 id={`${id}-title`}>{title}</h2>
            <button type="button" className="btn ghost small" aria-label="Close" onClick={() => dialog.current?.close()}><X aria-hidden="true" /></button>
          </div>
          {note && <p className="hint !mt-0">{note}</p>}
          {err && <div className="notice error" role="alert">{err}</div>}
          {fields.map(f => (
            <div className="field" key={f.key}>
              <label htmlFor={`${id}-${f.key}`}>{f.label}</label>
              {f.type === 'select'
                ? <select id={`${id}-${f.key}`} value={values[f.key] ?? ''} onChange={e => setValues(v => ({ ...v, [f.key]: e.target.value }))}>
                    {f.options?.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                  </select>
                : <input id={`${id}-${f.key}`} type={f.type ?? 'text'} min={f.min} step={f.step} value={values[f.key] ?? ''}
                         onChange={e => setValues(v => ({ ...v, [f.key]: e.target.value }))} />}
              {f.hint && <span className="hint">{f.hint}</span>}
            </div>
          ))}
          <div className="toolbar !mb-0">
            <button type="submit" className="btn primary" disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button>
            <button type="button" className="btn" onClick={() => dialog.current?.close()}>Cancel</button>
          </div>
        </form>
      </dialog>
    </>
  )
}
