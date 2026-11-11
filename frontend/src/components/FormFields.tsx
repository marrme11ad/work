// Labelled form input and form error message.
import type { InputHTMLAttributes } from 'react'

export function Field({ label, id, hint, ...props }: { label: string; id: string; hint?: string } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} aria-describedby={hint ? `${id}-hint` : undefined} {...props} />
      {hint && <div id={`${id}-hint`} className="hint">{hint}</div>}
    </div>
  )
}

export function FormError({ error }: { error: string | null }) {
  return error ? <div className="notice error" role="alert">{error}</div> : null
}
