/** A polite live region for success messages. */
export default function StatusMessage({ msg }: { msg: string | null }) {
  return <div role="status" aria-live="polite">{msg && <div className="notice">{msg}</div>}</div>
}
