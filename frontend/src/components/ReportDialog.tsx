// A dialog for telling the managers about something unexpected: a shortage, damaged goods, a delay, a wrong price.
// Opened from the Messages page, from an inventory row (product and location filled in, with the quantity actually
// counted) and from a purchase order row. Built like EditDialog.
import { Flag, X } from 'lucide-react'
import { useId, useRef, useState, type FormEvent } from 'react'
import { api } from '../api/client'
import type { ReportCategory } from '../api/types'
import { CATEGORY_LABEL } from '../utils/labels'

export default function ReportDialog({ productId, locationId, poId, subject, onHand, onSent, buttonLabel = 'Report a problem', small = false }: {
  productId?: number; locationId?: number; poId?: number
  /** What the message is about, shown above the form, e.g. "Blue mug · East DC". */
  subject?: string
  /** The quantity the system shows now. When given, the form asks for the quantity actually counted. */
  onHand?: number
  onSent?: () => void; buttonLabel?: string; small?: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const id = useId()
  const [category, setCategory] = useState<ReportCategory>(onHand !== undefined ? 'shortage' : 'other')
  const [message, setMessage] = useState('')
  const [counted, setCounted] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const open = () => { setMessage(''); setCounted(''); setErr(null); dialog.current?.showModal() }
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true); setErr(null)
    try {
      await api.post('/reports', {
        category, message, product_id: productId, location_id: locationId, po_id: poId,
        proposed_on_hand: onHand !== undefined && counted !== '' ? Number(counted) : undefined,
      })
      dialog.current?.close()
      onSent?.()
    } catch (e2) { setErr((e2 as Error).message) } finally { setBusy(false) }
  }

  return (
    <>
      <button type="button" className={small ? 'btn small' : 'btn primary'} onClick={open}><Flag aria-hidden="true" />{buttonLabel}</button>
      <dialog ref={dialog} className="edit-dialog" aria-labelledby={`${id}-title`}
              onClick={e => { if (e.target === e.currentTarget) dialog.current?.close() }}>
        <form onSubmit={submit} noValidate>
          <div className="edit-dialog-head">
            <h2 id={`${id}-title`}>Report a problem</h2>
            <button type="button" className="btn ghost small" aria-label="Close" onClick={() => dialog.current?.close()}><X aria-hidden="true" /></button>
          </div>
          <p className="hint !mt-0">{subject && <><b>{subject}</b>. </>}Your message goes to the admins and managers. Nothing changes until one of them acts on it.</p>
          {err && <div className="notice error" role="alert">{err}</div>}
          <div className="field">
            <label htmlFor={`${id}-category`}>What happened</label>
            <select id={`${id}-category`} value={category} onChange={e => setCategory(e.target.value as ReportCategory)}>
              {(Object.keys(CATEGORY_LABEL) as ReportCategory[]).map(c => <option key={c} value={c}>{CATEGORY_LABEL[c]}</option>)}
            </select>
          </div>
          {onHand !== undefined && (
            <div className="field">
              <label htmlFor={`${id}-counted`}>Actual quantity on hand</label>
              <input id={`${id}-counted`} type="number" min={0} step="1" value={counted} onChange={e => setCounted(e.target.value)} />
              <span className="hint">{`The system shows ${onHand}. Leave empty if you only want to describe the problem.`}</span>
            </div>
          )}
          <div className="field">
            <label htmlFor={`${id}-message`}>Details</label>
            <textarea id={`${id}-message`} rows={4} maxLength={2000} value={message} onChange={e => setMessage(e.target.value)} />
          </div>
          <div className="toolbar !mb-0">
            <button type="submit" className="btn primary" disabled={busy || !message.trim()}>{busy ? 'Sending…' : 'Send message'}</button>
            <button type="button" className="btn" onClick={() => dialog.current?.close()}>Cancel</button>
          </div>
        </form>
      </dialog>
    </>
  )
}
