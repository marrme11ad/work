// The product mark: a flat tile in the accent colour with two forward chevrons (goods moving on). Drawn here, so there's no file to license.

export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="flex-none">
      <rect width="32" height="32" rx="8" fill="var(--accent)" />
      <path d="M9 10.5 14.5 16 9 21.5" fill="none" stroke="var(--accent-ink)" strokeOpacity="0.45" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M16 10.5 21.5 16 16 21.5" fill="none" stroke="var(--accent-ink)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
