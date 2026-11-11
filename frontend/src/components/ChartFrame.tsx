// Wraps a chart with a text summary for screen readers and a "Show as table" toggle.
import { useState, type ReactNode } from 'react'

/** Accessible chart wrapper: a text summary for screen readers plus a "Show as table" toggle. */
export function ChartFrame({ summary, table, children }: { summary: string; table: ReactNode; children: ReactNode }) {
  const [asTable, setAsTable] = useState(false)
  return (
    <div>
      <div className="chart-tools">
        <button className="btn link" aria-pressed={asTable} onClick={() => setAsTable(t => !t)}>
          {asTable ? 'Show as chart' : 'Show as table'}
        </button>
      </div>
      {asTable
        ? <div className="table-wrap chart-table">{table}</div>
        : <div role="img" aria-label={summary}>{children}</div>}
    </div>
  )
}
