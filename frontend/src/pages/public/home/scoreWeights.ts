// The supplier score's parts and weights (backend/app/planning/suppliers.py), with the colour each is drawn in:
// the heaviest part in the accent, the rest in steps of the neutral ramp.
export const SCORE_WEIGHTS = [
  { label: 'On time', weight: 35, color: 'var(--accent)' },
  { label: 'Fill rate', weight: 20, color: '#a9a7a0' },
  { label: 'Quality', weight: 20, color: '#7d7b75' },
  { label: 'Cost', weight: 15, color: '#55544f' },
  { label: 'Lead time', weight: 10, color: '#3b3b37' },
]
