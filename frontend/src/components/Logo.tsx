// The product mark: two forward chevrons (goods moving on), the lead one in the burgundy accent, the other in the
// text colour, so it reads on both themes. Drawn here, so there's no file to license.

export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="logo-mark flex-none">
      <rect width="32" height="32" rx="9" style={{ fill: 'var(--text)' }} />
      <path d="M8.5 10 14.5 16 8.5 22" fill="none" style={{ stroke: 'var(--page)' }} strokeOpacity="0.5" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M16 10 22 16 16 22" fill="none" style={{ stroke: 'var(--accent-2)' }} strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
