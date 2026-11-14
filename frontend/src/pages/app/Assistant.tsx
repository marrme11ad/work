// Assistant page: plain-language questions answered from live planning data.
import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import type { ChatReply } from '../../api/types'
import { DASH } from '../../utils/symbols'

type Msg = { role: 'user'; text: string } | { role: 'bot'; reply: ChatReply }

/** Renders **bold** segments; everything else is plain text. */
function Rich({ text }: { text: string }) {
  return <>{text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith('**') ? <b key={i}>{part.slice(2, -2)}</b> : <span key={i}>{part}</span>)}</>
}

export default function Assistant() {
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const end = useRef<HTMLDivElement>(null)
  const greeted = useRef(false)

  const send = async (text: string, silent = false) => {
    if (!text.trim() || busy) return
    if (!silent) setMsgs(m => [...m, { role: 'user', text }])
    setInput('')
    setBusy(true)
    try {
      const reply = await api.post<ChatReply>('/assistant', { message: text })
      setMsgs(m => [...m, { role: 'bot', reply }])
    } catch (e) {
      setMsgs(m => [...m, { role: 'bot', reply: { answer: `Sorry, something went wrong: ${(e as Error).message}`, table: null, suggestions: [] } }])
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => { if (!greeted.current) { greeted.current = true; void send('hi', true) } }, []) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs])

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Assistant</h1>
          <p className="sub">Ask in plain language. This assistant is rule-based: it recognises common questions and answers from your live inventory,
            forecast and supplier data. If it doesn't understand, it suggests questions it can answer.</p>
        </div>
      </div>
      <div className="card chat">
        <div className="messages" role="log" aria-live="polite" aria-label="Conversation">
          {msgs.map((m, i) => m.role === 'user'
            ? <div key={i} className="msg user">{m.text}</div>
            : (
              <div key={i} className="msg bot">
                <div className="bubble">
                  <Rich text={m.reply.answer} />
                  {m.reply.table && (
                    <div className="table-wrap">
                      <table>
                        <thead><tr>{m.reply.table.columns.map(c => <th key={c}>{c}</th>)}</tr></thead>
                        <tbody>{m.reply.table.rows.map((r, j) => (
                          <tr key={j}>{r.map((cell, k) => <td key={k} className={typeof cell === 'number' ? 'num' : ''}>{cell ?? DASH}</td>)}</tr>
                        ))}</tbody>
                      </table>
                    </div>
                  )}
                </div>
                {m.reply.suggestions.length > 0 && (
                  <div className="chips" style={{ marginTop: 8 }}>
                    {m.reply.suggestions.map(s => <button key={s} className="chip" onClick={() => send(s)}>{s}</button>)}
                  </div>
                )}
              </div>
            ))}
          {busy && <div className="msg bot muted">Looking that up&hellip;</div>}
          <div ref={end} />
        </div>
        <form className="chat-input" onSubmit={e => { e.preventDefault(); void send(input) }}>
          <label htmlFor="chat-input" className="sr-only">Your question</label>
          <input id="chat-input" type="text" value={input} onChange={e => setInput(e.target.value)} placeholder="e.g. What will run out in the next 10 days?" />
          <button type="submit" className="btn primary" disabled={busy || !input.trim()}>Send</button>
        </form>
      </div>
    </>
  )
}
