// Click-to-sort table columns. Each sortable column gets a header button; clicking it sorts by that column
// (numbers biggest first, text A to Z), clicking again reverses the order. Empty values always go last.
import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react'
import { useMemo, useState } from 'react'

type Value = number | string | null | undefined
export type SortColumns<T> = Record<string, (row: T) => Value>

export function useSort<T>(rows: T[], columns: SortColumns<T>, initial?: { key: string; dir: 'asc' | 'desc' }) {
  const [sort, setSort] = useState(initial ?? null)

  const sorted = useMemo(() => {
    if (!sort || !columns[sort.key]) return rows
    const get = columns[sort.key]
    const sign = sort.dir === 'asc' ? 1 : -1
    return [...rows].sort((a, b) => {
      const x = get(a), y = get(b)
      if (x == null || x === '') return y == null || y === '' ? 0 : 1
      if (y == null || y === '') return -1
      if (typeof x === 'number' && typeof y === 'number') return (x - y) * sign
      return String(x).localeCompare(String(y), undefined, { numeric: true, sensitivity: 'base' }) * sign
    })
  }, [rows, columns, sort])

  /** A sortable column heading. `numeric` right-aligns it and starts with the biggest first.
   *  A plain function (not a component), so the heading keeps keyboard focus when the order changes. */
  function th(col: string, children: string, numeric = false) {
    const active = sort?.key === col
    const Icon = !active ? ArrowUpDown : sort.dir === 'asc' ? ArrowUp : ArrowDown
    const next = () => setSort(s => s?.key === col
      ? { key: col, dir: s.dir === 'asc' ? 'desc' : 'asc' }
      : { key: col, dir: numeric ? 'desc' : 'asc' })
    return (
      <th key={col} className={numeric ? 'num' : undefined} aria-sort={active ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none'}>
        <button type="button" className={`sort-btn${active ? ' active' : ''}`} onClick={next}
                title={`Sort by ${children.toLowerCase()}`}>
          {children}<Icon aria-hidden="true" />
        </button>
      </th>
    )
  }

  return { sorted, th }
}
