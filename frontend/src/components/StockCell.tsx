// "On hand" in the inventory table, editable in place after a stock count: click the number (or the pencil),
// type the counted quantity, press Enter to save or Esc to cancel.
import { Check, Pencil } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'

export default function StockCell({ productId, locationId, value, canEdit, onSaved }: {
  productId: number; locationId: number; value: number; canEdit: boolean; onSaved: () => void
}) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(String(value))
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)
  // The button that opened the box is gone, so the cursor moves into the box (only when someone opens it)
  useEffect(() => { if (editing) input.current?.focus() }, [editing])

  if (!canEdit) return <>{value.toLocaleString()}</>
  if (!editing) {
    return (
      <button type="button" className="stock-edit" title="Correct the quantity on hand"
              onClick={e => { e.stopPropagation(); setDraft(String(value)); setErr(null); setEditing(true) }}>
        {value.toLocaleString()}<Pencil aria-hidden="true" /><span className="sr-only">, change</span>
      </button>
    )
  }
  const save = async () => {
    const n = Number(draft)
    if (!Number.isInteger(n) || n < 0) { setErr('Enter a whole number, 0 or more'); return }
    if (n === value) { setEditing(false); return }
    setBusy(true)
    try { await api.put(`/inventory/${productId}/${locationId}`, { on_hand: n }); setEditing(false); onSaved() }
    catch (e) { setErr((e as Error).message) }
    finally { setBusy(false) }
  }
  // A form, so Enter saves. The table row doesn't open the product for clicks inside a form (LinkRow).
  // noValidate: the message below explains a wrong number instead of the browser's own bubble.
  return (
    <form className="stock-editing" noValidate onSubmit={e => { e.preventDefault(); void save() }}>
      <input ref={input} type="number" min={0} step={1} value={draft} aria-label="Quantity on hand" disabled={busy}
             onChange={e => setDraft(e.target.value)}
             onKeyDown={e => { if (e.key === 'Escape') setEditing(false) }} />
      <button type="submit" className="btn small primary" aria-label="Save" disabled={busy}><Check aria-hidden="true" /></button>
      {err && <span className="error small" role="alert">{err}</span>}
    </form>
  )
}
