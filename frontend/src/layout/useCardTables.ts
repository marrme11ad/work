// On phones, data tables are shown as stacked cards (styles.css, "table[data-cards]"). Each card row needs
// its column name next to each value, so this copies every column heading into its cells' data-label.
// It watches the page for tables that appear or change, so no page has to do anything itself.
import { useEffect, type RefObject } from 'react'

function label(table: HTMLTableElement) {
  const head = table.tHead?.rows[0]
  if (!head) return
  const names: string[] = []
  for (const th of Array.from(head.cells)) {
    for (let i = 0; i < (th.colSpan || 1); i++) names.push(th.textContent?.trim() ?? '')
  }
  for (const body of Array.from(table.tBodies)) {
    for (const row of Array.from(body.rows)) {
      let col = 0
      for (const cell of Array.from(row.cells)) {
        const name = cell.colSpan > 1 ? '' : names[col] ?? ''
        if (cell.getAttribute('data-label') !== name) cell.setAttribute('data-label', name)
        col += cell.colSpan || 1
      }
    }
  }
  if (!table.hasAttribute('data-cards')) table.setAttribute('data-cards', '')
}

export function useCardTables(root: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const el = root.current
    if (!el) return
    let frame = 0
    const run = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        el.querySelectorAll<HTMLTableElement>('table').forEach(t => {
          if (!t.closest('.chart-table, [data-no-cards]')) label(t)
        })
      })
    }
    run()
    // Only element additions and removals are watched, so setting the labels doesn't wake this up again.
    const observer = new MutationObserver(run)
    observer.observe(el, { childList: true, subtree: true })
    return () => { observer.disconnect(); cancelAnimationFrame(frame) }
  }, [root])
}
