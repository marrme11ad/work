// Development only (loaded by main.tsx under "npm run dev"; never part of the production build).
//
// "UI notes": click the floating button, then click any part of the page you want changed. Either
//  - Save note: kept in frontend/ui-notes.json (through dev/uiNotesPlugin.ts) until you type /ui-notes
//    to Claude, which applies every open note and marks it done, or
//  - Copy request: copies a ready-made message about that element to paste straight into the chat.
import { Check, ClipboardCopy, Crosshair, MessageSquarePlus, Trash2, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'

interface ElementInfo {
  tag: string; text: string; classes: string; selector: string; label: string; context: string
  rect: { x: number; y: number; width: number; height: number }
}
export interface UiNote {
  id: string; created_at: string; status: 'open' | 'done'; route: string; viewport: string; theme: 'light' | 'dark'
  element: ElementInfo; quick: string[]; comment: string; done_note?: string
}

const QUICK = ["I don't like it", 'Too big', 'Too small', 'Colour', 'Spacing', 'Alignment', 'Wording', 'Remove it', 'Make it stand out']
const ROOT_ID = 'ui-notes-root'
const HEADERS = { 'X-UI-Notes': '1', 'Content-Type': 'application/json' }

const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 3)}...` : s)
const squash = (s: string | null | undefined) => (s ?? '').replace(/\s+/g, ' ').trim()

/** A CSS path to the element: tag, id or two classes, and position among siblings, for up to 6 levels. */
function selectorFor(el: Element): string {
  const parts: string[] = []
  let node: Element | null = el
  while (node && node !== document.body && parts.length < 6) {
    let part = node.tagName.toLowerCase()
    if (node.id && node.id !== 'root') { parts.unshift(`${part}#${node.id}`); break }
    const cls = Array.from(node.classList).filter(c => !c.includes(':') && !c.includes('[')).slice(0, 2)
    if (cls.length) part += '.' + cls.join('.')
    const parent: Element | null = node.parentElement
    if (parent) {
      const same = Array.from(parent.children).filter(c => c.tagName === node!.tagName)
      if (same.length > 1) part += `:nth-of-type(${same.indexOf(node) + 1})`
    }
    parts.unshift(part)
    node = parent
  }
  return parts.join(' > ')
}

/** Where the element sits: the page heading and the nearest section or card heading above it. */
function contextFor(el: Element): string {
  const page = squash(document.querySelector('main h1')?.textContent)
  let section = ''
  for (let n: Element | null = el; n && n.tagName !== 'MAIN'; n = n.parentElement) {
    const h = n.querySelector(':scope > h2, :scope > h3, :scope > div > h2, :scope > div > div > h2')
    if (h && h !== el) { section = squash(h.textContent); break }
  }
  return [page, section].filter(Boolean).join(' > ')
}

function describe(el: Element): ElementInfo {
  const r = el.getBoundingClientRect()
  return {
    tag: el.tagName.toLowerCase(),
    text: clip(squash((el as HTMLElement).innerText ?? el.textContent), 160),
    classes: typeof el.className === 'string' ? clip(el.className, 200) : '',
    selector: selectorFor(el),
    label: squash(el.getAttribute('aria-label')),
    context: contextFor(el),
    rect: { x: Math.round(r.x), y: Math.round(r.y + window.scrollY), width: Math.round(r.width), height: Math.round(r.height) },
  }
}

function asRequest(n: Pick<UiNote, 'route' | 'viewport' | 'theme' | 'element' | 'quick' | 'comment'>): string {
  const e = n.element
  const what = [n.quick.join(', '), n.comment].filter(Boolean).join(': ') || 'Please improve this.'
  return [
    `UI change request: ${what}`,
    `Page: ${n.route || '#/'} (window ${n.viewport}, ${n.theme} theme)`,
    `Element: <${e.tag}${e.classes ? ` class="${e.classes}"` : ''}>${e.text ? ` showing "${e.text}"` : ''}${e.label ? ` (label "${e.label}")` : ''}`,
    e.context && `Inside: ${e.context}`,
    `Selector: ${e.selector}`,
  ].filter(Boolean).join('\n')
}

async function load(): Promise<UiNote[]> {
  const r = await fetch('/__ui-notes', { headers: HEADERS })
  return r.ok ? r.json() : []
}
async function save(notes: UiNote[]): Promise<UiNote[]> {
  const r = await fetch('/__ui-notes', { method: 'PUT', headers: HEADERS, body: JSON.stringify(notes) })
  if (!r.ok) throw new Error('Could not save the note (is "npm run dev" running?)')
  return r.json()
}

export default function UiNotes() {
  const [picking, setPicking] = useState(false)
  const [panel, setPanel] = useState(false)
  const [hover, setHover] = useState<{ rect: DOMRect; name: string } | null>(null)
  const [picked, setPicked] = useState<{ el: Element; info: ElementInfo } | null>(null)
  const [quick, setQuick] = useState<string[]>([])
  const [comment, setComment] = useState('')
  const [notes, setNotes] = useState<UiNote[]>([])
  const [flash, setFlash] = useState<string | null>(null)
  const textRef = useRef<HTMLTextAreaElement>(null)

  const refresh = useCallback(() => { load().then(setNotes).catch(() => {}) }, [])
  useEffect(refresh, [refresh])
  useEffect(() => { if (flash) { const t = setTimeout(() => setFlash(null), 2600); return () => clearTimeout(t) } }, [flash])

  // Picking: highlight what's under the pointer, take it on click, Esc to stop.
  useEffect(() => {
    if (!picking) return
    const ours = (t: EventTarget | null) => t instanceof Element && !!t.closest(`#${ROOT_ID}`)
    const onMove = (e: MouseEvent) => {
      if (ours(e.target)) { setHover(null); return }
      const el = e.target as Element
      const cls = typeof el.className === 'string' ? el.className.split(/\s+/).filter(Boolean).slice(0, 2) : []
      setHover({ rect: el.getBoundingClientRect(), name: el.tagName.toLowerCase() + (cls.length ? '.' + cls.join('.') : '') })
    }
    const onClick = (e: MouseEvent) => {
      if (ours(e.target)) return
      e.preventDefault(); e.stopPropagation()
      const el = e.target as Element
      setPicked({ el, info: describe(el) }); setQuick([]); setComment('')
      setPicking(false); setHover(null)
      setTimeout(() => textRef.current?.focus(), 30)
    }
    const block = (e: Event) => { if (!ours(e.target)) { e.preventDefault(); e.stopPropagation() } }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { setPicking(false); setHover(null) } }
    document.addEventListener('mousemove', onMove, true)
    document.addEventListener('click', onClick, true)
    document.addEventListener('mousedown', block, true)
    document.addEventListener('mouseup', block, true)
    document.addEventListener('keydown', onKey, true)
    document.documentElement.style.cursor = 'crosshair'
    return () => {
      document.removeEventListener('mousemove', onMove, true)
      document.removeEventListener('click', onClick, true)
      document.removeEventListener('mousedown', block, true)
      document.removeEventListener('mouseup', block, true)
      document.removeEventListener('keydown', onKey, true)
      document.documentElement.style.cursor = ''
    }
  }, [picking])

  // Keep the picked element outlined while the note is written.
  const [pickedRect, setPickedRect] = useState<DOMRect | null>(null)
  useEffect(() => {
    if (!picked) { setPickedRect(null); return }
    const update = () => setPickedRect(picked.el.getBoundingClientRect())
    update()
    window.addEventListener('scroll', update, true); window.addEventListener('resize', update)
    return () => { window.removeEventListener('scroll', update, true); window.removeEventListener('resize', update) }
  }, [picked])

  const draft = () => ({
    route: window.location.hash.replace(/^#/, '') || '/', viewport: `${window.innerWidth}x${window.innerHeight}`,
    theme: (document.documentElement.classList.contains('dark') ? 'dark' : 'light') as UiNote['theme'],
    element: picked!.info, quick, comment: comment.trim(),
  })
  const saveNote = async () => {
    const note: UiNote = { id: crypto.randomUUID().slice(0, 8), created_at: new Date().toISOString(), status: 'open', ...draft() }
    try {
      setNotes(await save([...(await load()), note]))
      setPicked(null); setFlash('Saved. Type /ui-notes to Claude when you want the open notes applied.')
    } catch (e) { setFlash((e as Error).message) }
  }
  const copyNow = async () => {
    await navigator.clipboard.writeText(asRequest(draft()))
    setPicked(null); setFlash('Copied. Paste it into the Claude chat to have it changed now.')
  }
  const remove = async (id: string) => setNotes(await save((await load()).filter(n => n.id !== id)))
  const copyAll = async () => {
    const open = notes.filter(n => n.status === 'open')
    await navigator.clipboard.writeText(open.map((n, i) => `${i + 1}. ${asRequest(n)}`).join('\n\n'))
    setFlash(`Copied ${open.length} open note${open.length === 1 ? '' : 's'}.`)
  }
  const openCount = notes.filter(n => n.status === 'open').length

  // Pop-up position: under the element if there's room, otherwise above it.
  const pop = (() => {
    if (!pickedRect) return {}
    const w = Math.min(380, window.innerWidth - 24)
    const left = Math.max(12, Math.min(pickedRect.left, window.innerWidth - w - 12))
    const below = pickedRect.bottom + 10
    return below + 330 < window.innerHeight
      ? { left, top: below, width: w }
      : { left, top: Math.max(12, pickedRect.top - 340), width: w }
  })()

  const chip = 'rounded-full border px-2.5 py-1 text-[12px] font-medium transition-colors'
  return (
    <div id={ROOT_ID} style={{ fontFamily: 'Inter Variable, system-ui, sans-serif', fontSize: 13 }}>
      {hover && (
        <div aria-hidden="true" style={{ position: 'fixed', left: hover.rect.left, top: hover.rect.top, width: hover.rect.width, height: hover.rect.height,
          outline: '2px solid #f97316', outlineOffset: 1, background: 'rgba(249,115,22,0.08)', pointerEvents: 'none', zIndex: 2147483000, borderRadius: 4 }}>
          <span style={{ position: 'absolute', left: -2, top: hover.rect.top > 24 ? -24 : '100%', background: '#f97316', color: '#fff', fontSize: 11,
            fontWeight: 600, padding: '2px 6px', borderRadius: 4, whiteSpace: 'nowrap' }}>{hover.name}</span>
        </div>
      )}
      {pickedRect && (
        <div aria-hidden="true" style={{ position: 'fixed', left: pickedRect.left, top: pickedRect.top, width: pickedRect.width, height: pickedRect.height,
          outline: '2px solid #f97316', outlineOffset: 2, pointerEvents: 'none', zIndex: 2147483000, borderRadius: 4, boxShadow: '0 0 0 9999px rgba(0,0,0,0.25)' }} />
      )}

      {picking && (
        <div role="status" className="fixed top-3 left-1/2 -translate-x-1/2 rounded-full bg-[#111] px-4 py-2 text-[13px] font-medium text-white shadow-lg" style={{ zIndex: 2147483001 }}>
          Click the part you want changed &middot; Esc to cancel
        </div>
      )}

      {picked && (
        <div role="dialog" aria-label="Note about this element" className="fixed rounded-2xl border border-black/10 bg-white p-4 text-[#111] shadow-2xl"
             style={{ ...pop, zIndex: 2147483002 }} onKeyDown={e => { if (e.key === 'Escape') setPicked(null) }}>
          <div className="mb-2 flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="font-semibold">What should change?</div>
              <div className="truncate text-[12px] text-[#666]">&lt;{picked.info.tag}&gt; {picked.info.text || picked.info.label || picked.info.classes}</div>
            </div>
            <button type="button" aria-label="Cancel" className="rounded-md p-1 text-[#666] hover:bg-black/5" onClick={() => setPicked(null)}><X className="h-4 w-4" /></button>
          </div>
          <div className="mb-2 flex flex-wrap gap-1.5" role="group" aria-label="Quick choices">
            {QUICK.map(q => {
              const on = quick.includes(q)
              return <button key={q} type="button" aria-pressed={on} onClick={() => setQuick(on ? quick.filter(x => x !== q) : [...quick, q])}
                             className={`${chip} ${on ? 'border-[#f97316] bg-[#f97316] text-white' : 'border-black/15 bg-white text-[#333] hover:bg-black/5'}`}>{q}</button>
            })}
          </div>
          <textarea ref={textRef} rows={3} value={comment} onChange={e => setComment(e.target.value)}
                    placeholder="Optional: say what you'd like instead, e.g. 'make this smaller and grey'"
                    onKeyDown={e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) saveNote() }}
                    className="mb-3 w-full rounded-lg border border-black/15 bg-white p-2 text-[13px] text-[#111] outline-none focus:border-[#f97316]" />
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={saveNote} disabled={!quick.length && !comment.trim()}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#111] px-3 py-2 font-semibold text-white disabled:opacity-40">
              <MessageSquarePlus className="h-4 w-4" />Save note
            </button>
            <button type="button" onClick={copyNow} className="inline-flex items-center gap-1.5 rounded-lg border border-black/15 px-3 py-2 font-semibold hover:bg-black/5">
              <ClipboardCopy className="h-4 w-4" />Copy request
            </button>
          </div>
          <p className="mt-2 mb-0 text-[11.5px] text-[#777]">Save note: collected for later. Copy request: paste into the Claude chat right away.</p>
        </div>
      )}

      {panel && (
        <div role="dialog" aria-label="UI notes" className="fixed bottom-[132px] left-4 flex max-h-[60vh] w-[360px] max-w-[calc(100vw-32px)] flex-col rounded-2xl border border-black/10 bg-white text-[#111] shadow-2xl max-md:bottom-[150px]"
             style={{ zIndex: 2147482999 }}>
          <div className="flex items-center justify-between border-b border-black/10 px-4 py-3">
            <b>UI notes ({openCount} open)</b>
            <button type="button" aria-label="Close" className="rounded-md p-1 text-[#666] hover:bg-black/5" onClick={() => setPanel(false)}><X className="h-4 w-4" /></button>
          </div>
          <ul className="m-0 flex-1 list-none overflow-y-auto p-2">
            {!notes.length && <li className="p-3 text-[#666]">No notes yet. Press &ldquo;Mark something&rdquo; and click a part of the page.</li>}
            {notes.map(n => (
              <li key={n.id} className="m-0 flex gap-2 rounded-lg p-2 hover:bg-black/[0.03]">
                <span className={`mt-0.5 grid h-5 w-5 flex-none place-items-center rounded-full ${n.status === 'done' ? 'bg-[#16a34a] text-white' : 'border-2 border-[#f97316]'}`}>
                  {n.status === 'done' && <Check className="h-3 w-3" />}
                </span>
                <span className="min-w-0 flex-1">
                  <span className={`block font-medium ${n.status === 'done' ? 'text-[#888] line-through' : ''}`}>{[n.quick.join(', '), n.comment].filter(Boolean).join(': ')}</span>
                  <span className="block truncate text-[11.5px] text-[#777]">#{n.route} &middot; &lt;{n.element.tag}&gt; {n.element.text || n.element.context}</span>
                  {n.done_note && <span className="block text-[11.5px] text-[#16a34a]">{n.done_note}</span>}
                </span>
                <button type="button" aria-label="Delete note" className="self-start rounded-md p-1 text-[#999] hover:bg-black/5 hover:text-[#dc2626]" onClick={() => remove(n.id)}>
                  <Trash2 className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ul>
          <div className="flex gap-2 border-t border-black/10 p-3">
            <button type="button" disabled={!openCount} onClick={copyAll} className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-black/15 px-3 py-2 font-semibold hover:bg-black/5 disabled:opacity-40">
              <ClipboardCopy className="h-4 w-4" />Copy open notes
            </button>
          </div>
          <p className="m-0 px-4 pb-3 text-[11.5px] text-[#777]">Or type <b>/ui-notes</b> in the Claude chat: Claude applies every open note and ticks it off here.</p>
        </div>
      )}

      {flash && (
        <div role="status" className="fixed bottom-[132px] left-1/2 max-w-[90vw] -translate-x-1/2 rounded-xl bg-[#111] px-4 py-2.5 text-[13px] text-white shadow-lg max-md:bottom-[150px]" style={{ zIndex: 2147483003 }}>{flash}</div>
      )}

      <div className="fixed bottom-4 left-4 flex gap-2 max-md:bottom-[84px]" style={{ zIndex: 2147482998 }}>
        <button type="button" onClick={() => { setPicked(null); setPicking(p => !p) }} aria-pressed={picking}
                className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-[13px] font-semibold shadow-lg ${picking ? 'bg-[#f97316] text-white' : 'bg-[#111] text-white hover:bg-[#333]'}`}>
          <Crosshair className="h-4 w-4" />{picking ? 'Cancel' : 'Mark something'}
        </button>
        <button type="button" onClick={() => { refresh(); setPanel(p => !p) }} aria-expanded={panel}
                className="inline-flex items-center gap-1.5 rounded-full bg-white px-3.5 py-2 text-[13px] font-semibold text-[#111] shadow-lg ring-1 ring-black/10 hover:bg-[#f5f5f5]">
          Notes{openCount > 0 && <span className="rounded-full bg-[#f97316] px-1.5 text-[11px] text-white">{openCount}</span>}
        </button>
      </div>
    </div>
  )
}
