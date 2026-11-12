// Step 2: "what can I import?" What the app found in each file and sheet, in plain words, with a dropdown for
// every guess. Choices are remembered by the server for the next file with the same columns.
import { useMemo, useState } from 'react'
import { DOT, ELLIPSIS } from '../../../utils/symbols'
import type { Analysis, Catalog, DateOrder, Decision, Use } from './types'

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

/** "11/02/2026" read day first or month first, in words. */
function readAs(example: string, order: DateOrder): string {
  const m = /^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})/.exec(example)
  if (!m) return example
  const [a, b] = [Number(m[1]), Number(m[2])]
  const [day, month] = order === 'dmy' ? [a, b] : [b, a]
  return `${day} ${MONTHS[month - 1] ?? '?'} ${m[3]}`
}

function initialDecision(a: Analysis, saved?: Partial<Decision>): Decision {
  return {
    skip: saved?.skip ?? a.skip,
    date_order: saved?.date_order ?? a.date_order,
    default_location: saved?.default_location ?? null,
    uses: saved?.uses ?? a.uses,
  }
}

function missingRequired(catalog: Catalog, uses: Use[]): string[] {
  return uses.filter(u => u.enabled).flatMap(u =>
    catalog[u.kind].fields.filter(f => f.required && u.mapping[f.field] == null).map(f => `${catalog[u.kind].label}: ${f.label}`))
}

interface SheetProps {
  analysis: Analysis; catalog: Catalog; locations: string[]
  decision: Decision; onChange: (d: Decision) => void
}

function SheetCard({ analysis: a, catalog, locations, decision, onChange }: SheetProps) {
  const name = a.file + (a.sheet ? ` (${a.sheet})` : '')
  const setUse = (i: number, use: Use) => onChange({ ...decision, uses: decision.uses.map((u, j) => (j === i ? use : u)) })
  const addKind = (kind: string) => onChange({ ...decision, skip: false, uses: [...decision.uses, { kind, mapping: {}, enabled: true }] })
  const used = decision.skip ? [] : decision.uses.filter(u => u.enabled)
  const dateColumns = new Set(used.flatMap(u => catalog[u.kind].fields.filter(f => f.type === 'date').map(f => u.mapping[f.field]).filter((i): i is number => i != null)))
  const ambiguous = [...dateColumns].map(i => a.date_info[String(i)]).filter(info => info?.order === 'ambiguous')
  const example = ambiguous[0]?.examples[0] ?? '11/02/2026'
  const needsLocation = locations.length > 1 && used.some(u => ['sales', 'inventory', 'purchase_orders'].includes(u.kind) && u.mapping.location == null)
  const usedIndexes = new Set(used.flatMap(u => Object.values(u.mapping)).filter((i): i is number => i != null))
  const ignored = a.headers.filter((_, i) => !usedIndexes.has(i))
  const sentence = decision.skip || !used.length
    ? `${name} will be left out.`
    : `${name} is ${used.map(u => catalog[u.kind].label.toLowerCase()).join(' and ')}, ${a.rows.toLocaleString()} rows. ${ignored.length} column${ignored.length === 1 ? '' : 's'} ignored.`
  const missing = missingRequired(catalog, used)

  return (
    <div className="card" data-testid="sheet">
      <h2>{name}</h2>
      <p><b>{sentence}</b></p>
      {a.remembered && <p className="hint">Matched the way you matched this layout last time.</p>}
      {a.notes.map(n => <p key={n} className="hint">{n}</p>)}
      <label className="check">
        <input type="checkbox" checked={decision.skip} onChange={e => onChange({ ...decision, skip: e.target.checked })} /> Leave this {a.sheet ? 'sheet' : 'file'} out
      </label>
      {!decision.skip && decision.uses.map((use, i) => (
        <fieldset key={i} className="field" style={{ marginTop: 12 }}>
          <legend>
            <select aria-label={`What ${name} holds`} value={use.kind}
                    onChange={e => setUse(i, { kind: e.target.value, mapping: {}, enabled: use.enabled })}>
              {Object.entries(catalog).map(([k, c]) => <option key={k} value={k}>{c.label}</option>)}
            </select>
            {' '}
            <label className="inline-check"><input type="checkbox" checked={use.enabled} onChange={e => setUse(i, { ...use, enabled: e.target.checked })} /> use it</label>
          </legend>
          {use.enabled && (
            <div className="table-wrap">
              <table>
                <thead><tr><th>Field</th><th>Comes from column</th><th>Example</th></tr></thead>
                <tbody>
                  {catalog[use.kind].fields.map(f => {
                    const value = use.mapping[f.field]
                    return (
                      <tr key={f.field}>
                        <td>{f.label}{f.required && <span aria-label="required"> *</span>}</td>
                        <td>
                          <select aria-label={`${catalog[use.kind].label}: ${f.label}`} value={value ?? ''}
                                  onChange={e => setUse(i, { ...use, mapping: { ...use.mapping, [f.field]: e.target.value === '' ? null : Number(e.target.value) } })}>
                            <option value="">{f.required ? 'Choose a column' : 'None'}</option>
                            {a.headers.map((h, j) => <option key={j} value={j}>{h}</option>)}
                          </select>
                        </td>
                        <td className="hint">{value != null ? a.samples[value]?.join(` ${DOT} `) : ''}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </fieldset>
      ))}
      {!decision.skip && (
        <div className="toolbar">
          <select aria-label="Also use this file for" value="" onChange={e => e.target.value && addKind(e.target.value)}>
            <option value="">{`${decision.uses.length ? 'Also use this file for' : 'Choose what this file holds'}${ELLIPSIS}`}</option>
            {Object.entries(catalog).map(([k, c]) => <option key={k} value={k}>{c.label}</option>)}
          </select>
        </div>
      )}
      {ambiguous.length > 0 && (
        <fieldset className="field" role="radiogroup" aria-label="Date order">
          <legend>Dates like {example}: which comes first?</legend>
          {(['mdy', 'dmy'] as const).map(order => (
            <label key={order} className="check">
              <input type="radio" name={`order-${a.key}`} checked={decision.date_order === order} onChange={() => onChange({ ...decision, date_order: order })} />
              {order === 'dmy' ? 'Day first' : 'Month first'}: {example} is {readAs(example, order)}
            </label>
          ))}
          <div className="hint">We ask once and remember the answer for files with these columns.</div>
        </fieldset>
      )}
      {needsLocation && (
        <div className="field">
          <label htmlFor={`loc-${a.key}`}>This file has no location column. Which location do its rows belong to?</label>
          <select id={`loc-${a.key}`} value={decision.default_location ?? ''} onChange={e => onChange({ ...decision, default_location: e.target.value || null })}>
            <option value="">Choose a location</option>
            {locations.map(l => <option key={l} value={l}>{l}</option>)}
          </select>
        </div>
      )}
      {missing.length > 0 && <div className="notice error" role="alert">Still to choose: {missing.join(', ')}</div>}
      {ignored.length > 0 && !decision.skip && used.length > 0 && <p className="hint">Ignored columns: {ignored.join(', ')}</p>}
    </div>
  )
}

export default function MatchStep({ analyses, catalog, locations, saved, busy, onBuild, onCancel }: {
  analyses: Analysis[]; catalog: Catalog; locations: string[]; saved: Record<string, Partial<Decision>>
  busy: boolean; onBuild: (d: Record<string, Decision>) => void; onCancel: () => void
}) {
  const [decisions, setDecisions] = useState<Record<string, Decision>>(() =>
    Object.fromEntries(analyses.map(a => [a.key, initialDecision(a, saved[a.key])])))
  const problems = useMemo(() => analyses.flatMap(a => {
    const d = decisions[a.key]
    if (d.skip) return []
    const used = d.uses.filter(u => u.enabled)
    const name = a.file + (a.sheet ? ` (${a.sheet})` : '')
    const issues = missingRequired(catalog, used).map(m => `${name}: ${m}`)
    const dateCols = used.flatMap(u => catalog[u.kind].fields.filter(f => f.type === 'date').map(f => u.mapping[f.field]).filter((i): i is number => i != null))
    if (dateCols.some(i => a.date_info[String(i)]?.order === 'ambiguous') && !d.date_order) issues.push(`${name}: choose day first or month first`)
    if (locations.length > 1 && !d.default_location && used.some(u => ['sales', 'inventory', 'purchase_orders'].includes(u.kind) && u.mapping.location == null)) issues.push(`${name}: choose a location`)
    return issues
  }), [analyses, decisions, catalog, locations])
  const anything = analyses.some(a => !decisions[a.key].skip && decisions[a.key].uses.some(u => u.enabled))

  return (
    <>
      <div className="card">
        <h2>What we found</h2>
        <p>Here is what each file holds and which column is which. Nothing is imported yet. Fix any wrong guess with the dropdowns; we remember it for the next file with the same columns.</p>
        <ul>{analyses.map(a => <li key={a.key}>{a.summary}</li>)}</ul>
      </div>
      {analyses.map(a => (
        <SheetCard key={a.key} analysis={a} catalog={catalog} locations={locations} decision={decisions[a.key]}
                   onChange={d => setDecisions(prev => ({ ...prev, [a.key]: d }))} />
      ))}
      <div className="toolbar">
        <button className="btn primary" disabled={busy || !anything || problems.length > 0} onClick={() => onBuild(decisions)}>Show me what will change</button>
        <button className="btn" disabled={busy} onClick={onCancel}>Cancel</button>
        {problems.length > 0 && <span className="hint">{problems[0]}{problems.length > 1 ? ` (and ${problems.length - 1} more)` : ''}</span>}
      </div>
    </>
  )
}
