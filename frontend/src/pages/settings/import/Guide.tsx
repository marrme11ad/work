// The parts of the import page that keep people oriented: where they are in the four steps, what files to bring,
// and after the files are read, what the data still needs (backend/app/planning/import_advice.py).
import { AlertTriangle, Check, CircleAlert, CircleCheck, Sparkles } from 'lucide-react'
import type { Advice } from './types'

const STEPS = [
  { title: 'Upload files', hint: 'CSV or Excel, any layout' },
  { title: 'Check what we found', hint: 'Fix any wrong guess' },
  { title: 'Review the changes', hint: 'Nothing changes yet' },
  { title: 'Accept', hint: 'Undo for 14 days' },
]

/** Step 1-4 bar. `current` is 0-based; steps before it show a tick. */
export function ImportSteps({ current, working }: { current: number; working?: boolean }) {
  return (
    <ol className="import-steps" aria-label="Import steps">
      {STEPS.map((s, i) => (
        <li key={s.title} className={i < current ? 'done' : i === current ? 'current' : ''} aria-current={i === current ? 'step' : undefined}>
          <span className="num">{i < current ? <Check aria-hidden="true" /> : i + 1}</span>
          <span className="text"><b>{s.title}</b><span>{i === current && working ? 'Working on it…' : s.hint}</span></span>
        </li>
      ))}
    </ol>
  )
}

const KINDS: { title: string; need: 'needed' | 'recommended' | 'optional'; what: string; columns: string }[] = [
  { title: 'Sales history', need: 'needed', what: 'What sold, when and where. Forecasts are built from it; 6–12 months is ideal.', columns: 'date, SKU, quantity, (location)' },
  { title: 'Stock on hand', need: 'needed', what: 'How much you have of each product at each location today.', columns: 'SKU, location, quantity' },
  { title: 'Products', need: 'recommended', what: 'Names, categories and selling prices.', columns: 'SKU, name, category, price' },
  { title: 'Suppliers & costs', need: 'recommended', what: 'Who you buy from, what it costs and how long delivery takes.', columns: 'supplier, SKU, unit cost, lead time' },
  { title: 'Purchase orders', need: 'optional', what: 'Past orders, so supplier scores use real delivery dates.', columns: 'PO number, supplier, SKU, quantity, dates' },
  { title: 'Locations', need: 'optional', what: 'Warehouses and stores, with their city for weather and holiday signals.', columns: 'name, city' },
]

/** What to bring, before anything is uploaded. */
export function WhatToUpload() {
  return (
    <div className="what-to-upload">
      <p className="hint !mt-0">You don&rsquo;t need all of these, and the columns can have any names and any order. One Excel workbook with several sheets works too.</p>
      <ul>
        {KINDS.map(k => (
          <li key={k.title}>
            <span className={`need ${k.need}`}>{k.need}</span>
            <b>{k.title}</b>
            <span className="what">{k.what}</span>
            <span className="cols mono">{k.columns}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

const ICON = { ok: CircleCheck, warn: AlertTriangle, missing: CircleAlert }

/** Renders **bold** segments. */
function Rich({ text }: { text: string }) {
  return <>{text.split(/(\*\*[^*]+\*\*)/g).map((p, i) => (p.startsWith('**') ? <b key={i}>{p.slice(2, -2)}</b> : <span key={i}>{p}</span>))}</>
}

/** After the files are read: is the data ready for planning, and what to add first. */
export function DataCheck({ advice }: { advice: Advice }) {
  if (!advice.items.length) return null
  const missing = advice.items.filter(i => i.level === 'missing').length
  const warn = advice.items.filter(i => i.level === 'warn').length
  const verdict = missing ? 'missing' : warn ? 'warn' : 'ok'
  return (
    <div className={`card data-check ${verdict}`}>
      <h2>Is your data ready for planning?</h2>
      <div className="data-check-summary">
        {advice.summary_by === 'ai' && <span className="ai-tag"><Sparkles aria-hidden="true" />AI summary</span>}
        <p><Rich text={advice.summary} /></p>
      </div>
      <ul className="check-list">
        {[...advice.items].sort((a, b) => ['missing', 'warn', 'ok'].indexOf(a.level) - ['missing', 'warn', 'ok'].indexOf(b.level)).map(item => {
          const Icon = ICON[item.level]
          return (
            <li key={item.title} className={item.level}>
              <Icon aria-hidden="true" />
              <div>
                <b>{item.title}</b>
                <span className="sr-only"> ({item.level === 'ok' ? 'fine' : item.level === 'warn' ? 'could be better' : 'missing'})</span>
                <p>{item.detail}</p>
                {item.fix && <p className="fix"><b>What to do:</b> {item.fix}</p>}
              </div>
            </li>
          )
        })}
      </ul>
      <p className="hint !mb-0">You can accept now and add the rest later: every new upload only adds and updates.</p>
    </div>
  )
}
