// Step 3: the demo. What accepting would do, per file, with before-and-after examples and the effect on the
// plan. Nothing has changed yet; the real app pages can be opened on the new data, read-only.
import { Eye } from 'lucide-react'
import { ARROW, DASH, ELLIPSIS } from '../../../utils/symbols'
import { DataCheck } from './Guide'
import type { Catalog, Example, FileReport, Report, Snapshot } from './types'

const n = (x: number) => x.toLocaleString()
const money = (x: number) => `$${x.toLocaleString()}`
const show = (v: unknown) => (typeof v === 'number' ? v.toLocaleString() : String(v ?? ''))

function ExampleList({ title, examples }: { title: string; examples: Example[] }) {
  if (!examples.length) return null
  return (
    <details>
      <summary>{title}</summary>
      <ul>
        {examples.map(e => (
          <li key={e.key}>
            <b>{e.key}</b>:{' '}
            {Object.keys(e.after).map(field => (
              <span key={field}>{field.replace(/_/g, ' ')} {e.before ? <>{show(e.before[field])} &rarr; </> : null}<b>{show(e.after[field])}</b>{'; '}</span>
            ))}
          </li>
        ))}
      </ul>
    </details>
  )
}

function FileRow({ f, catalog }: { f: FileReport; catalog: Catalog }) {
  return (
    <div className="card" data-testid="file-report">
      <h2>{f.label} <span className="hint">{catalog[f.kind]?.label}</span></h2>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Rows read</th><th>New</th><th>Changed</th><th>Unchanged</th><th>Skipped</th></tr></thead>
          <tbody><tr><td>{n(f.rows)}</td><td>{n(f.new)}</td><td>{n(f.changed)}</td><td>{n(f.unchanged)}</td><td>{n(f.skipped)}</td></tr></tbody>
        </table>
      </div>
      {f.combined > 0 && <p className="hint">{n(f.combined)} rows were added up with others about the same thing (for example order lines into one day&rsquo;s sales).</p>}
      <ExampleList title={`Examples of changed rows (before ${ARROW} after)`} examples={f.examples_changed} />
      <ExampleList title="Examples of new rows" examples={f.examples_new} />
      {f.skipped > 0 && (
        <div>
          <p>Skipped rows, and why:</p>
          <ul>{f.reasons.map(r => <li key={r.reason}>{r.reason}: {n(r.count)}</li>)}</ul>
          <a className="btn small" href={`/api/import/current/skipped/${f.use + 1}.csv`} download>Download the skipped rows (CSV)</a>
        </div>
      )}
    </div>
  )
}

function Impact({ before, after, replaces }: { before: Snapshot | null; after: Snapshot | null; replaces: boolean }) {
  if (!after) return <p>We couldn&rsquo;t work out the effect on your plan for this data. Open the app on the new data to look.</p>
  const rows: [string, (s: Snapshot) => string][] = [
    ['Data is up to', s => s.as_of],
    ['Products', s => n(s.products)],
    ['Stock value', s => money(s.inventory_value)],
    ['Reorder alerts', s => n(s.reorder_alerts)],
    ['Out of stock', s => n(s.stockouts)],
    ['Suggested order value', s => money(s.suggested_order_value)],
  ]
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Your plan</th><th>{replaces ? 'Sample company' : 'Now'}</th><th>After accepting</th></tr></thead>
        <tbody>{rows.map(([label, get]) => <tr key={label}><td>{label}</td><td>{before ? get(before) : DASH}</td><td><b>{get(after)}</b></td></tr>)}</tbody>
      </table>
    </div>
  )
}

export default function ReportStep({ report, catalog, busy, onPreview, onAccept, onReject, onChangeMatching }: {
  report: Report; catalog: Catalog; busy: boolean
  onPreview: () => void; onAccept: () => void; onReject: () => void; onChangeMatching: () => void
}) {
  const t = report.totals
  const c = report.created
  return (
    <>
      {report.advice && <DataCheck advice={report.advice} />}
      <div className="card">
        <h2>What will change</h2>
        <p><b>Nothing has changed yet.</b> This is what accepting would do: {n(t.new)} new, {n(t.changed)} changed, {n(t.unchanged)} unchanged, {n(t.skipped)} skipped. Nothing is ever deleted, and purchase orders, signals and adjustments made in the app are left alone.</p>
        {report.replaces_sample && <div className="notice" role="note"><b>This replaces the sample company.</b> Your account still holds invented sample data. The first real import replaces it, so real and invented data don&rsquo;t mix. You can undo this for 14 days.</div>}
        <Impact before={report.impact.before} after={report.impact.after} replaces={report.replaces_sample} />
        <div className="toolbar">
          <button className="btn primary" disabled={busy} onClick={onAccept}>Accept: apply these changes</button>
          <button className="btn" disabled={busy} onClick={onPreview}><Eye aria-hidden="true" />Look around the app on the new data first</button>
          <button className="btn ghost" disabled={busy} onClick={onChangeMatching}>Back: change the matching</button>
          <button className="btn ghost" disabled={busy} onClick={onReject}>Cancel this import</button>
        </div>
      </div>
      {(c.products_count > 0 || c.locations_count > 0 || c.suppliers_count > 0) && (
        <div className="card" data-testid="created">
          <h2>Created because they were mentioned but didn&rsquo;t exist</h2>
          {c.locations_count > 0 && <p>{n(c.locations_count)} location{c.locations_count === 1 ? '' : 's'}: {c.locations.join(', ')}{c.locations_count > c.locations.length ? ELLIPSIS : ''}</p>}
          {c.suppliers_count > 0 && <p>{n(c.suppliers_count)} supplier{c.suppliers_count === 1 ? '' : 's'} (with a 14-day lead time to start with): {c.suppliers.join(', ')}{c.suppliers_count > c.suppliers.length ? ELLIPSIS : ''}</p>}
          {c.products_count > 0 && <p>{n(c.products_count)} product{c.products_count === 1 ? '' : 's'}: {c.products.slice(0, 20).map(p => p.sku).join(', ')}{c.products_count > 20 ? ELLIPSIS : ''}</p>}
          {report.incomplete_count > 0 && (
            <div className="notice" role="note">
              <b>{n(report.incomplete_count)} product{report.incomplete_count === 1 ? ' is' : 's are'} missing a price, a supplier or a cost.</b> Stock value and reorder advice for them are unreliable until completed.
              {' '}<a href="/api/import/current/complete-products.csv" download>Download a file to complete them</a>, fill it in and upload it like any other file.
            </div>
          )}
        </div>
      )}
      {report.files.map(f => <FileRow key={f.use} f={f} catalog={catalog} />)}
    </>
  )
}
