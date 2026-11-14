// Local development only (loaded with UiNotes.tsx, never on a real deployment).
//
// "Edit look": change the page by hand and see it straight away.
//  - Click any part of the page to select it, then use the panel: colours, text size and weight, spacing,
//    corners, width, shadow, alignment, hide it. "Parent" selects the box around it.
//  - Drag the selected part to another place on the page (a blue line shows where it will go), or use
//    Earlier / Later to swap it with its neighbours.
//  - "Theme colours" changes a colour everywhere it is used, for the light or dark theme.
//  - Hold Alt (Option on a Mac) to click the page normally while the panel is open.
// Nothing here changes the code by itself: the changes are previews on this page. "Send to Claude" (or "Save for
// later") saves exactly what was changed as an "edit" note in frontend/ui-notes.json, and Claude writes it into
// the code. When Claude marks the note done, the previews are taken away so the real version shows.
//
// Moving is previewed with a copy at the new place while the original is hidden, because the page's own
// elements belong to React and must not be moved by anyone else.
import { ArrowDown, ArrowUp, CornerLeftUp, Eye, EyeOff, Hand, MessageSquarePlus, Paintbrush, RotateCcw, Send, Undo2, X } from 'lucide-react'
import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { setThemeChoice } from '../lib/theme'
import { addNote, describe, isOurs, newId, pageFacts, shortName, type ElementEdit, type ElementInfo, type UiNote } from './shared'

type Mode = 'light' | 'dark'
type Where = 'before' | 'after'
type ThemeEdits = Record<Mode, Record<string, { from: string; to: string }>>

interface Live {
  el: HTMLElement        // the element React drew
  shown: HTMLElement     // what is on screen now: the element itself, or its copy at the place it was dragged to
  copy?: HTMLElement     // the copy made by this batch of changes
  display: string        // the element's own inline display, to show it again
  info: ElementInfo
  style: ElementEdit['style']
  inline: Record<string, string> // inline values before editing, to undo
  move?: ElementEdit['move']
}

const COPY = 'data-ui-edit-copy'
const BLUE = '#2563eb'
const EMPTY_THEME: ThemeEdits = { light: {}, dark: {} }

const TOKENS: [string, string][] = [
  ['--accent', 'Brand colour (buttons, links)'], ['--accent-2', 'Brand colour 2'], ['--accent-3', 'Brand colour 3'],
  ['--page', 'Page background'], ['--surface', 'Cards and panels'], ['--surface-2', 'Soft background'], ['--sidebar', 'Sidebar'],
  ['--text', 'Main text'], ['--text-2', 'Secondary text'], ['--muted', 'Muted text'], ['--link', 'Links'],
  ['--good', 'Good (green)'], ['--warning', 'Warning (amber)'], ['--serious', 'Serious (orange)'], ['--critical', 'Critical (red)'],
]
const TEXT_COLOURS: [string, string][] = [['Main text', '--text'], ['Secondary', '--text-2'], ['Muted', '--muted'], ['Brand', '--accent'], ['Brand 2', '--accent-2'], ['Good', '--good'], ['Warning', '--warning'], ['Critical', '--critical'], ['White', '#ffffff']]
const BACKGROUNDS: [string, string][] = [['None', 'transparent'], ['Page', '--page'], ['Card', '--surface'], ['Soft', '--surface-2'], ['Brand tint', '--accent-soft'], ['Brand', '--accent']]
const BORDERS: [string, string][] = [['None', 'transparent'], ['Line', '--border'], ['Strong line', '--field-border'], ['Brand', '--accent']]
const SHADOWS: [string, string][] = [['None', 'none'], ['Small', 'var(--shadow-sm)'], ['Medium', 'var(--shadow-md)'], ['Large', 'var(--shadow-lg)'], ['Glow', 'var(--glow)']]
const LABEL: Record<string, string> = {
  color: 'text colour', 'background-color': 'background', 'background-image': 'background image', 'border-color': 'border colour',
  'border-width': 'border width', 'border-style': 'border style', 'font-size': 'text size', 'font-weight': 'weight',
  padding: 'inside space', 'margin-top': 'space above', 'margin-bottom': 'space below', gap: 'gap between items',
  'border-radius': 'corners', width: 'width', 'text-align': 'text alignment', 'box-shadow': 'shadow',
}

const modeNow = (): Mode => (document.documentElement.classList.contains('dark') ? 'dark' : 'light')
const px = (v: string) => Math.round(Number.parseFloat(v) || 0)
const asCss = (v: string) => (v.startsWith('--') ? `var(${v})` : v)
function toHex(v: string): string {
  v = v.trim()
  if (/^#[0-9a-f]{6}$/i.test(v)) return v.toLowerCase()
  if (/^#[0-9a-f]{3}$/i.test(v)) return '#' + v.slice(1).split('').map(c => c + c).join('').toLowerCase()
  const m = v.match(/rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)(?:[\s,/]+([\d.]+))?/)
  if (m && m[4] !== undefined && Number(m[4]) === 0) return '#ffffff' // see-through
  return m ? '#' + m.slice(1, 4).map(n => Math.round(+n).toString(16).padStart(2, '0')).join('') : '#000000'
}
const htmlOf = (t: EventTarget | null): HTMLElement | null => {
  let n = t instanceof Element ? t : null
  while (n && !(n instanceof HTMLElement)) n = n.parentElement
  return n ? ((n.closest(`[${COPY}]`) as HTMLElement | null) ?? n) : null
}
const isChanged = (l: Live) => Object.keys(l.style).length > 0 || !!l.move

/** Where a dragged element would land: next to the element under the pointer, preferring its own neighbours. */
function dropPlace(x: number, y: number, dragged: HTMLElement) {
  const root = document.getElementById('root')
  let el = document.elementFromPoint(x, y) as HTMLElement | null
  if (!el || !root || isOurs(el) || !root.contains(el) || el === root) return null
  if (el === dragged || dragged.contains(el) || el.contains(dragged)) return null
  for (let n: HTMLElement | null = el; n && n !== root; n = n.parentElement) {
    if (n.parentElement === dragged.parentElement) { el = n; break }
  }
  if (['MAIN', 'BODY', 'HTML'].includes(el.tagName)) return null
  const r = el.getBoundingClientRect()
  const parent = el.parentElement
  const ps = parent ? getComputedStyle(parent) : null
  const across = !!ps && !!parent && ((ps.display.includes('flex') && ps.flexDirection.startsWith('row'))
    || (ps.display.includes('grid') && r.width < parent.getBoundingClientRect().width * 0.9))
  const where: Where = across ? (x < r.left + r.width / 2 ? 'before' : 'after') : (y < r.top + r.height / 2 ? 'before' : 'after')
  const line = across
    ? { left: (where === 'before' ? r.left : r.right) - 2, top: r.top, width: 4, height: r.height }
    : { left: r.left, top: (where === 'before' ? r.top : r.bottom) - 2, width: r.width, height: 4 }
  return { target: el, where, line }
}

function summary(l: Live): string {
  const parts = Object.entries(l.style).map(([p, v]) =>
    p === 'display' ? (v.to === 'none' ? 'hide it' : `display ${v.to}`) : `${LABEL[p] ?? p} ${v.from.length > 40 ? 'as it was' : v.from} -> ${v.to}`)
  if (l.move) parts.push(`move it ${l.move.where} ${shortName(l.move.of)}`)
  return `${shortName(l.info)}${l.info.context ? ` (in ${l.info.context})` : ''}: ${parts.join('; ')}`
}

export default function UiEditor({ open, notes, onClose, onSaved }: {
  open: boolean; notes: UiNote[]; onClose: () => void; onSaved: (notes: UiNote[], message: string) => void
}) {
  const pending = useRef(new Map<HTMLElement, Live>())
  const copies = useRef(new WeakMap<HTMLElement, HTMLElement>()) // copy -> the element it stands in for
  const sent = useRef(new Map<string, { lives: Live[]; theme: ThemeEdits }>())
  const themeShown = useRef<Record<Mode, Record<string, string>>>({ light: {}, dark: {} })
  const [themePending, setThemePending] = useState<ThemeEdits>(EMPTY_THEME)
  const [sel, setSel] = useState<HTMLElement | null>(null)
  const [tab, setTab] = useState<'element' | 'theme'>('element')
  const [hover, setHover] = useState<DOMRect | null>(null)
  const [drop, setDrop] = useState<ReturnType<typeof dropPlace>>(null)
  const [error, setError] = useState<string | null>(null)
  const [, setTick] = useState(0)
  const bump = useCallback(() => setTick(t => t + 1), [])

  // ---- theme colours: shown as inline values on <html>, for the theme that is on
  const showTheme = useCallback(() => {
    const root = document.documentElement
    for (const [name] of TOKENS) root.style.removeProperty(name)
    for (const [name, v] of Object.entries(themeShown.current[modeNow()])) root.style.setProperty(name, v)
  }, [])
  useEffect(() => {
    const watch = new MutationObserver(() => { showTheme(); bump() })
    watch.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
    return () => watch.disconnect()
  }, [showTheme, bump])
  const setToken = (name: string, value: string) => {
    const mode = modeNow()
    const from = themePending[mode][name]?.from ?? getComputedStyle(document.documentElement).getPropertyValue(name).trim()
    themeShown.current[mode][name] = value
    document.documentElement.style.setProperty(name, value)
    setThemePending(p => ({ ...p, [mode]: { ...p[mode], [name]: { from, to: value } } }))
  }

  // ---- element changes
  const liveFor = (shown: HTMLElement): Live => {
    const el = copies.current.get(shown) ?? shown
    let live = pending.current.get(el)
    if (!live) {
      live = { el, shown, display: el.style.display, info: describe(el), style: {}, inline: {} }
      pending.current.set(el, live)
    }
    return live
  }
  const setStyle = (props: Record<string, string>) => {
    if (!sel) return
    const live = liveFor(sel)
    const cs = getComputedStyle(live.shown)
    for (const [prop, to] of Object.entries(props)) {
      if (!live.style[prop]) {
        live.style[prop] = { from: cs.getPropertyValue(prop), to }
        live.inline[prop] = live.shown.style.getPropertyValue(prop)
      }
      live.style[prop].to = to
      live.shown.style.setProperty(prop, to)
    }
    bump()
  }
  const clearStyle = (prop: string) => {
    if (!sel) return
    const live = liveFor(sel)
    if (!live.style[prop]) return
    if (live.inline[prop]) live.shown.style.setProperty(prop, live.inline[prop])
    else live.shown.style.removeProperty(prop)
    delete live.style[prop]; delete live.inline[prop]
    bump()
  }
  const moveTo = (target: HTMLElement, where: Where) => {
    if (!sel) return
    const live = liveFor(sel)
    const copy = live.shown.cloneNode(true) as HTMLElement
    copy.setAttribute(COPY, '')
    copy.removeAttribute('id')
    target.parentNode?.insertBefore(copy, where === 'before' ? target : target.nextSibling)
    if (live.shown !== live.el) live.shown.remove()
    else live.el.style.display = 'none'
    copies.current.set(copy, live.el)
    live.shown = copy; live.copy = copy
    live.move = { where, of: describe(copies.current.get(target) ?? target) }
    setSel(copy)
  }
  const undo = (live: Live) => {
    if (live.copy) { live.copy.remove(); live.el.style.display = live.display; live.shown = live.el; live.copy = undefined }
    for (const prop of Object.keys(live.style)) {
      if (live.inline[prop]) live.shown.style.setProperty(prop, live.inline[prop])
      else live.shown.style.removeProperty(prop)
    }
  }
  const undoTheme = (theme: ThemeEdits) => {
    for (const mode of ['light', 'dark'] as Mode[]) {
      for (const [name, { from }] of Object.entries(theme[mode])) themeShown.current[mode][name] = from
    }
    showTheme()
  }
  const undoAll = () => {
    pending.current.forEach(undo); pending.current.clear()
    undoTheme(themePending); setThemePending(EMPTY_THEME)
    setSel(null); bump()
  }
  const resetSelected = () => {
    if (!sel) return
    const live = pending.current.get(copies.current.get(sel) ?? sel)
    if (!live) return
    undo(live); pending.current.delete(live.el)
    setSel(live.shown)
  }

  // Once Claude has written a sent change into the code (its note is done), take the preview away so the real
  // version shows. The built app on port 8000 reloads for that; the live-reload version updates by itself.
  useEffect(() => {
    let finished = false
    for (const [id, batch] of sent.current) {
      const note = notes.find(n => n.id === id)
      if (note && note.status !== 'done') continue
      batch.lives.forEach(undo)
      for (const mode of ['light', 'dark'] as Mode[]) for (const name of Object.keys(batch.theme[mode])) delete themeShown.current[mode][name]
      showTheme()
      sent.current.delete(id)
      if (note) finished = true
    }
    const unsent = [...pending.current.values()].some(isChanged) || Object.keys(themePending.light).length + Object.keys(themePending.dark).length > 0
    if (finished && !import.meta.hot && !unsent) window.location.reload()
  }, [notes]) // eslint-disable-line react-hooks/exhaustive-deps

  // ---- picking and dragging on the page (only while the panel is open)
  const latest = useRef({ sel, moveTo, select: (el: HTMLElement) => setSel(el) })
  latest.current = { sel, moveTo, select: (el: HTMLElement) => setSel(el) }
  useEffect(() => {
    if (!open) return
    let down: { x: number; y: number; onSel: boolean } | null = null
    let dragging = false
    let place: ReturnType<typeof dropPlace> = null
    let draggedAt = 0
    const stop = (e: Event) => { e.preventDefault(); e.stopPropagation() }
    const onDown = (e: MouseEvent) => {
      if (isOurs(e.target) || e.button !== 0 || e.altKey) return
      stop(e)
      const s = latest.current.sel
      down = { x: e.clientX, y: e.clientY, onSel: !!s && s.contains(e.target as Node) }
    }
    const onMove = (e: MouseEvent) => {
      if (down?.onSel && !dragging && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 5) {
        dragging = true; setHover(null); document.documentElement.style.cursor = 'grabbing'
      }
      if (dragging && latest.current.sel) { place = dropPlace(e.clientX, e.clientY, latest.current.sel); setDrop(place); return }
      setHover(isOurs(e.target) || !(e.target instanceof Element) ? null : e.target.getBoundingClientRect())
    }
    const onUp = (e: MouseEvent) => {
      if ((isOurs(e.target) || e.altKey) && !dragging) return
      stop(e)
      if (dragging) {
        if (place) latest.current.moveTo(place.target, place.where)
        draggedAt = Date.now()
      }
      dragging = false; down = null; place = null; setDrop(null); document.documentElement.style.cursor = ''
    }
    const onClick = (e: MouseEvent) => {
      if (isOurs(e.target) || e.altKey) return
      stop(e)
      if (Date.now() - draggedAt < 300) return
      const el = htmlOf(e.target)
      if (el && el !== document.body && el.id !== 'root') latest.current.select(el)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || isOurs(e.target)) return
      if (latest.current.sel) setSel(null); else onClose()
    }
    const onScroll = () => bump()
    document.addEventListener('mousedown', onDown, true)
    document.addEventListener('mousemove', onMove, true)
    document.addEventListener('mouseup', onUp, true)
    document.addEventListener('click', onClick, true)
    document.addEventListener('keydown', onKey, true)
    window.addEventListener('scroll', onScroll, true)
    window.addEventListener('resize', onScroll)
    return () => {
      document.removeEventListener('mousedown', onDown, true)
      document.removeEventListener('mousemove', onMove, true)
      document.removeEventListener('mouseup', onUp, true)
      document.removeEventListener('click', onClick, true)
      document.removeEventListener('keydown', onKey, true)
      window.removeEventListener('scroll', onScroll, true)
      window.removeEventListener('resize', onScroll)
      document.documentElement.style.cursor = ''
      setHover(null); setDrop(null)
    }
  }, [open, onClose, bump])

  // ---- saving
  const changed = [...pending.current.values()].filter(isChanged)
  const themeCount = Object.keys(themePending.light).length + Object.keys(themePending.dark).length
  const count = changed.length + themeCount
  const save = async (send: boolean) => {
    setError(null)
    const theme: ThemeEdits = themePending
    const lines = [
      ...changed.map(summary),
      ...(['light', 'dark'] as Mode[]).flatMap(m => Object.entries(theme[m]).map(([n, v]) => `Theme colour ${n} (${m} theme): ${v.from} -> ${v.to}`)),
    ]
    const themeColours = Object.fromEntries((['light', 'dark'] as Mode[])
      .filter(m => Object.keys(theme[m]).length)
      .map(m => [m, Object.fromEntries(Object.entries(theme[m]).map(([n, v]) => [n, v.to]))]))
    const note: UiNote = {
      id: newId(), created_at: new Date().toISOString(), status: 'open', ...pageFacts(), kind: 'edit',
      element: changed[0]?.info ?? { tag: 'html', text: 'Theme colours', classes: '', selector: ':root', label: '', context: '', rect: { x: 0, y: 0, width: 0, height: 0 } },
      quick: ['Edit look'], comment: lines.join('\n'), send,
      edits: changed.map(l => ({ element: l.info, style: l.style, ...(l.move && { move: l.move }) })),
      ...(themeCount && { theme_colours: themeColours }),
    }
    try {
      const all = await addNote(note)
      sent.current.set(note.id, { lives: changed, theme })
      pending.current.clear(); setThemePending(EMPTY_THEME); setSel(null)
      onSaved(all, send
        ? 'Sent to Claude. The changes stay on screen until Claude has put them in the code.'
        : 'Saved for later. Type /ui-notes to Claude to put them in the code.')
    } catch (e) { setError((e as Error).message) }
  }

  // ---- drawing
  const selRect = sel?.isConnected ? sel.getBoundingClientRect() : null
  const cs = sel?.isConnected ? getComputedStyle(sel) : null
  const live = sel ? pending.current.get(copies.current.get(sel) ?? sel) : undefined
  const hidden = live?.style.display?.to === 'none'
  const parentOk = !!sel?.parentElement && sel.parentElement.id !== 'root' && sel.parentElement !== document.body
  const neighbour = (dir: -1 | 1): HTMLElement | null => {
    let n = sel ? (dir < 0 ? sel.previousElementSibling : sel.nextElementSibling) : null
    while (n && getComputedStyle(n).display === 'none') n = dir < 0 ? n.previousElementSibling : n.nextElementSibling
    return n as HTMLElement | null
  }
  const before = neighbour(-1), after = neighbour(1)
  const name = sel ? shortName({ tag: sel.tagName.toLowerCase(), text: (sel.innerText || '').replace(/\s+/g, ' ').trim(), label: sel.getAttribute('aria-label') ?? '', classes: typeof sel.className === 'string' ? sel.className : '' } as ElementInfo) : ''
  const pickBorder = (c: string) => setStyle({ 'border-color': c, ...(cs && px(cs.borderTopWidth) === 0 && c !== 'transparent' ? { 'border-width': '1px', 'border-style': 'solid' } : {}) })
  const pickBackground = (c: string) => setStyle({ 'background-color': c, ...(cs && cs.backgroundImage !== 'none' && !cs.backgroundClip.includes('text') ? { 'background-image': 'none' } : {}) })
  const smallBtn = 'inline-flex items-center gap-1 rounded-lg border border-black/15 px-2 py-1 text-[12px] font-medium hover:bg-black/5 disabled:opacity-35'

  return (
    <>
      {open && hover && !drop && (
        <div aria-hidden="true" style={{ position: 'fixed', left: hover.left, top: hover.top, width: hover.width, height: hover.height, outline: `1px dashed ${BLUE}`,
          pointerEvents: 'none', zIndex: 2147483000 }} />
      )}
      {open && selRect && (
        <div aria-hidden="true" style={{ position: 'fixed', left: selRect.left, top: selRect.top, width: selRect.width, height: selRect.height,
          outline: `2px solid ${BLUE}`, outlineOffset: 1, background: 'rgba(37,99,235,0.06)', pointerEvents: 'none', zIndex: 2147483000 }}>
          <span style={{ position: 'absolute', left: -2, top: selRect.top > 24 ? -24 : '100%', background: BLUE, color: '#fff', fontSize: 11, fontWeight: 600,
            padding: '2px 6px', borderRadius: 4, whiteSpace: 'nowrap', display: 'inline-flex', gap: 4, alignItems: 'center' }}>
            <Hand style={{ width: 12, height: 12 }} />drag to move
          </span>
        </div>
      )}
      {open && drop && (
        <div aria-hidden="true" style={{ position: 'fixed', ...drop.line, background: BLUE, borderRadius: 2, pointerEvents: 'none', zIndex: 2147483001,
          boxShadow: '0 0 0 2px #fff' }} />
      )}

      {open && (
        <div role="dialog" aria-label="Edit look" className="fixed top-3 right-3 bottom-3 flex w-[320px] flex-col rounded-2xl border border-black/10 bg-white text-[#111] shadow-2xl max-md:top-auto max-md:right-2 max-md:bottom-2 max-md:left-2 max-md:max-h-[55vh] max-md:w-auto"
             style={{ zIndex: 2147483002 }}>
          <div className="flex items-center justify-between border-b border-black/10 px-4 py-3">
            <b className="inline-flex items-center gap-1.5"><Paintbrush className="h-4 w-4" />Edit look</b>
            <button type="button" aria-label="Close" className="rounded-md p-1 text-[#666] hover:bg-black/5" onClick={onClose}><X className="h-4 w-4" /></button>
          </div>
          <div className="flex gap-1 border-b border-black/10 px-3 py-2" role="tablist">
            {(['element', 'theme'] as const).map(t => (
              <button key={t} type="button" role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
                      className={`rounded-lg px-3 py-1.5 text-[12.5px] font-semibold ${tab === t ? 'bg-[#111] text-white' : 'text-[#555] hover:bg-black/5'}`}>
                {t === 'element' ? 'Selected part' : 'Theme colours'}
              </button>
            ))}
          </div>

          <div className="flex-1 overflow-y-auto px-4 py-3">
            {tab === 'theme' && (
              <>
                <p className="mt-0 mb-2 text-[12px] text-[#666]">Changes a colour everywhere it&rsquo;s used, in the theme shown now. Each theme keeps its own colours.</p>
                <Choice label="Theme" value={modeNow()} options={[['light', 'Light'], ['dark', 'Dark']]} onPick={v => setThemeChoice(v as Mode)} />
                {TOKENS.map(([token, label]) => (
                  <label key={token} className="flex items-center justify-between gap-3 py-1.5">
                    <span className="min-w-0 text-[13px]">{label}<span className="block font-mono text-[11px] text-[#888]">{token}</span></span>
                    <input type="color" value={toHex(getComputedStyle(document.documentElement).getPropertyValue(token))} onChange={e => setToken(token, e.target.value)}
                           className="h-8 w-12 flex-none cursor-pointer rounded-md border border-black/15 bg-white p-0.5" />
                  </label>
                ))}
              </>
            )}

            {tab === 'element' && !sel && (
              <p className="m-0 text-[13px] text-[#555]">Click any part of the page to select it. Then change it here, or <b>drag it</b> to another place on the page.
                <span className="mt-2 block text-[12px] text-[#777]">Hold Alt (Option) to click the page normally, for example to open a menu.</span></p>
            )}

            {tab === 'element' && sel && cs && (
              <>
                <div className="mb-2 truncate text-[12.5px] font-semibold" title={name}>{name}</div>
                <div className="mb-3 flex flex-wrap gap-1.5">
                  <button type="button" className={smallBtn} disabled={!parentOk} onClick={() => sel.parentElement && setSel(sel.parentElement)} title="Select the box around it"><CornerLeftUp className="h-3.5 w-3.5" />Parent</button>
                  <button type="button" className={smallBtn} disabled={!before} onClick={() => before && moveTo(before, 'before')}><ArrowUp className="h-3.5 w-3.5" />Earlier</button>
                  <button type="button" className={smallBtn} disabled={!after} onClick={() => after && moveTo(after, 'after')}><ArrowDown className="h-3.5 w-3.5" />Later</button>
                  <button type="button" className={smallBtn} onClick={() => (hidden ? clearStyle('display') : setStyle({ display: 'none' }))}>
                    {hidden ? <><Eye className="h-3.5 w-3.5" />Show</> : <><EyeOff className="h-3.5 w-3.5" />Hide</>}
                  </button>
                  <button type="button" className={smallBtn} disabled={!live || !isChanged(live)} onClick={resetSelected}><RotateCcw className="h-3.5 w-3.5" />Reset</button>
                </div>

                <Section title="Colours">
                  <Swatches label="Text" current={cs.color} options={TEXT_COLOURS} onPick={c => setStyle({ color: c })} />
                  <Swatches label="Background" current={cs.backgroundColor} options={BACKGROUNDS} onPick={pickBackground} />
                  <Swatches label="Border" current={cs.borderTopColor} options={BORDERS} onPick={pickBorder} />
                </Section>
                <Section title="Text">
                  <Slider label="Size" value={px(cs.fontSize)} min={8} max={96} onChange={v => setStyle({ 'font-size': `${v}px` })} />
                  <Choice label="Weight" value={String(cs.fontWeight)} options={[['400', 'Regular'], ['500', 'Medium'], ['600', 'Semibold'], ['700', 'Bold'], ['800', 'Heavy']]} onPick={v => setStyle({ 'font-weight': v })} />
                  <Choice label="Align" value={cs.textAlign === 'start' ? 'left' : cs.textAlign} options={[['left', 'Left'], ['center', 'Centre'], ['right', 'Right']]} onPick={v => setStyle({ 'text-align': v })} />
                </Section>
                <Section title="Space">
                  <Slider label="Inside" value={px(cs.paddingTop)} min={0} max={80} onChange={v => setStyle({ padding: `${v}px` })} />
                  <Slider label="Above" value={px(cs.marginTop)} min={0} max={120} onChange={v => setStyle({ 'margin-top': `${v}px` })} />
                  <Slider label="Below" value={px(cs.marginBottom)} min={0} max={120} onChange={v => setStyle({ 'margin-bottom': `${v}px` })} />
                  {(cs.display.includes('flex') || cs.display.includes('grid')) && (
                    <Slider label="Between items" value={px(cs.columnGap || cs.rowGap)} min={0} max={80} onChange={v => setStyle({ gap: `${v}px` })} />
                  )}
                </Section>
                <Section title="Shape">
                  <Slider label="Corners" value={px(cs.borderTopLeftRadius)} min={0} max={48} onChange={v => setStyle({ 'border-radius': `${v}px` })} />
                  <Slider label="Width" value={Math.round(selRect?.width ?? 0)} min={20} max={Math.max(400, Math.round(sel.parentElement?.getBoundingClientRect().width ?? 1200))}
                          onChange={v => setStyle({ width: `${v}px` })} extra={<button type="button" className="underline" onClick={() => clearStyle('width')}>auto</button>} />
                  <Choice label="Shadow" value={live?.style['box-shadow']?.to ?? ''} options={SHADOWS} onPick={v => setStyle({ 'box-shadow': v })} />
                </Section>
              </>
            )}
          </div>

          <div className="border-t border-black/10 p-3">
            {error && <p role="alert" className="mt-0 mb-2 text-[12px] text-[#dc2626]">{error}</p>}
            <div className="mb-2 text-[12px] text-[#666]">{count ? `${count} change${count === 1 ? '' : 's'} not sent yet` : 'No changes yet. Nothing here changes the code until you send it.'}</div>
            <div className="flex flex-wrap gap-2">
              <button type="button" disabled={!count} onClick={() => save(true)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-[#f97316] px-3 py-2 text-[13px] font-semibold text-white hover:bg-[#ea580c] disabled:opacity-40">
                <Send className="h-4 w-4" />Send to Claude
              </button>
              <button type="button" disabled={!count} onClick={() => save(false)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-black/15 px-3 py-2 text-[13px] font-semibold hover:bg-black/5 disabled:opacity-40">
                <MessageSquarePlus className="h-4 w-4" />Later
              </button>
              <button type="button" disabled={!count} onClick={undoAll} aria-label="Undo all changes" title="Undo all changes"
                      className="ml-auto inline-flex items-center rounded-lg border border-black/15 px-2.5 py-2 hover:bg-black/5 disabled:opacity-40">
                <Undo2 className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="m-0 mb-3 border-0 border-t border-black/10 p-0 pt-2">
      <legend className="pr-2 text-[11px] font-semibold tracking-wide text-[#888] uppercase">{title}</legend>
      {children}
    </fieldset>
  )
}

function Slider({ label, value, min, max, onChange, extra }: { label: string; value: number; min: number; max: number; onChange: (v: number) => void; extra?: ReactNode }) {
  // The label names only the slider: `extra` (a button) and the value stay outside it
  const id = useId()
  return (
    <div className="mb-2">
      <div className="mb-0.5 flex justify-between text-[12px] text-[#555]"><span><label htmlFor={id}>{label}</label> {extra}</span><span className="text-[#111] tabular-nums">{value}px</span></div>
      <input id={id} type="range" min={min} max={max} value={Math.min(max, Math.max(min, value))} onChange={e => onChange(Number(e.target.value))} className="w-full accent-[#2563eb]" />
    </div>
  )
}

function Choice({ label, value, options, onPick }: { label: string; value: string; options: [string, string][]; onPick: (v: string) => void }) {
  return (
    <div className="mb-2">
      <div className="mb-1 text-[12px] text-[#555]">{label}</div>
      <div className="flex flex-wrap gap-1">
        {options.map(([v, text]) => (
          <button key={v} type="button" aria-pressed={value === v} onClick={() => onPick(v)}
                  className={`rounded-md border px-2 py-1 text-[12px] ${value === v ? 'border-[#2563eb] bg-[#2563eb] text-white' : 'border-black/15 hover:bg-black/5'}`}>{text}</button>
        ))}
      </div>
    </div>
  )
}

function Swatches({ label, current, options, onPick }: { label: string; current: string; options: [string, string][]; onPick: (css: string) => void }) {
  return (
    <div className="mb-2">
      <div className="mb-1 text-[12px] text-[#555]">{label}</div>
      <div className="flex flex-wrap items-center gap-1.5">
        {options.map(([name, v]) => (
          <button key={name} type="button" title={name} aria-label={`${label}: ${name}`} onClick={() => onPick(asCss(v))}
                  className="h-6 w-6 rounded-full border border-black/20"
                  style={{ background: v === 'transparent' ? 'repeating-conic-gradient(#ddd 0 25%, #fff 0 50%) 50% / 8px 8px' : asCss(v) }} />
        ))}
        <input type="color" value={toHex(current)} onChange={e => onPick(e.target.value)} aria-label={`${label}: any colour`} title="Any colour"
               className="h-6 w-9 cursor-pointer rounded border border-black/20 bg-white p-0" />
      </div>
    </div>
  )
}
