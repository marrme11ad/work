// Status labels always pair an icon with text, so colour never carries meaning alone.
import type { Severity, Status } from '../api/types'
import { tone } from '../lib/utils'
import { STATUS } from '../utils/labels'
import { ICON } from '../utils/symbols'

export function StatusBadge({ status }: { status: Status }) {
  const s = STATUS[status] ?? STATUS.ok
  return (
    <span className="badge" style={tone(s.color)}>
      <span className="dot" style={{ color: s.ink }} aria-hidden="true">{s.icon}</span>
      {s.label}
    </span>
  )
}

const PO_STATUS: Record<string, { label: string; color: string; icon: string }> = {
  draft: { label: 'Draft', color: 'var(--neutral)', icon: ICON.pencil },
  ordered: { label: 'Ordered', color: 'var(--series-1)', icon: ICON.arrowRight },
  received: { label: 'Received', color: 'var(--good)', icon: ICON.check },
  cancelled: { label: 'Cancelled', color: 'var(--neutral)', icon: ICON.cross },
  overdue: { label: 'Overdue', color: 'var(--critical)', icon: '!' },
}

export function PoBadge({ status }: { status: string }) {
  const s = PO_STATUS[status]
  return (
    <span className="badge" style={tone(s.color)}>
      <span className="dot" aria-hidden="true">{s.icon}</span>
      {s.label}
    </span>
  )
}

const SEVERITY: Record<Severity, { label: string; color: string; icon: string; ink?: string }> = {
  high: { label: 'High', color: 'var(--critical)', icon: '!' },
  medium: { label: 'Medium', color: 'var(--serious)', icon: ICON.triangleUp, ink: '#0b0b0b' },
  low: { label: 'Low', color: 'var(--neutral)', icon: ICON.dot },
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  const s = SEVERITY[severity]
  return (
    <span className="badge" style={tone(s.color)}>
      <span className="dot" style={{ color: s.ink }} aria-hidden="true">{s.icon}</span>
      {s.label}<span className="sr-only"> priority</span>
    </span>
  )
}
