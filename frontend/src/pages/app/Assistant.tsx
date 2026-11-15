// Assistant page: ask anything about your own stock, sales, forecasts, suppliers and orders.
// With AI answers turned on (Settings > Organization), the AI model answers from a summary of the live data;
// otherwise, or if the AI can't be reached, the built-in rules answer the common questions.
import { Bot, Send, Sparkles } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import { LANG } from '../../i18n'
import type { ChatReply } from '../../api/types'
import { useApi } from '../../hooks/useApi'
import { useApp } from '../../state/appContext'
import { DASH } from '../../utils/symbols'

type Msg = { role: 'user'; text: string } | { role: 'bot'; reply: ChatReply }
type Status = { ai: boolean; available: boolean; can_enable: boolean }

const STARTERS = [
  'What will run out in the next 7 days?',
  'Which supplier should I worry about most?',
  'How much stock do I hold in each category?',
  'Which products are selling faster than last month?',
]

/** Renders **bold** segments and line breaks; everything else is plain text. */
function Rich({ text }: { text: string }) {
  return <>{text.split('\n').map((line, n) => (
    <span key={n} className="block">{line.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
      part.startsWith('**') ? <b key={i}>{part.slice(2, -2)}</b> : <span key={i}>{part}</span>)}</span>
  ))}</>
}

export default function Assistant() {
  const { go } = useApp()
  const { data: status } = useApi<Status>('/assistant/status')
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const end = useRef<HTMLDivElement>(null)
  const greeted = useRef(false)

  const send = async (text: string, silent = false) => {
    if (!text.trim() || busy) return
    // The last few turns go along, so follow-up questions ("and the week after?") make sense
    const history = msgs.slice(-6).map(m => m.role === 'user' ? { role: 'user', text: m.text } : { role: 'bot', text: m.reply.answer })
    if (!silent) setMsgs(m => [...m, { role: 'user', text }])
    setInput('')
    setBusy(true)
    try {
      const reply = await api.post<ChatReply>('/assistant', { message: text, history, lang: LANG })
      setMsgs(m => [...m, { role: 'bot', reply }])
    } catch (e) {
      setMsgs(m => [...m, { role: 'bot', reply: { answer: `Sorry, something went wrong: ${(e as Error).message}`, table: null, suggestions: [] } }])
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => { if (!greeted.current) { greeted.current = true; void send('hi', true) } }, []) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }) }, [msgs])

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Assistant</h1>
          <p className="sub">Ask anything about your stock, sales, forecasts, suppliers and purchase orders, in your own words.
            Answers come from your live data.</p>
        </div>
      </div>

      {status && (
        status.ai
          ? <div className="ai-status on"><Sparkles aria-hidden="true" /><span><b>AI answers are on.</b> Each question sends a summary of this company&rsquo;s
              planning data (not people&rsquo;s names or emails) to Anthropic to write the answer.</span></div>
          : <div className="ai-status"><Bot aria-hidden="true" />
              <span><b>Built-in answers.</b> {status.available
                ? <>Common questions are answered by built-in rules. {status.can_enable
                    ? <>To ask anything at all, <button className="btn link inline" onClick={() => go('settings/organization')}>turn on AI answers</button> in Settings.</>
                    : 'An administrator can turn on AI answers in Settings to ask anything at all.'}</>
                : 'Common questions are answered by built-in rules. AI answers need the server’s ANTHROPIC_API_KEY to be set.'}</span></div>
      )}

      <div className="card chat">
        <div className="messages" role="log" aria-live="polite" aria-label="Conversation">
          {msgs.map((m, i) => m.role === 'user'
            ? <div key={i} className="msg user">{m.text}</div>
            : (
              <div key={i} className="msg bot">
                <div className="bubble">
                  {m.reply.source === 'ai' && <span className="ai-tag"><Sparkles aria-hidden="true" />AI answer</span>}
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
                {(i === 0 && status?.ai ? STARTERS : m.reply.suggestions).length > 0 && (
                  <div className="chips" style={{ marginTop: 8 }}>
                    {(i === 0 && status?.ai ? STARTERS : m.reply.suggestions).map(s => <button key={s} className="chip" onClick={() => send(s)}>{s}</button>)}
                  </div>
                )}
              </div>
            ))}
          {busy && <div className="msg bot"><div className="bubble typing" aria-label="Thinking"><i /><i /><i /></div></div>}
          <div ref={end} />
        </div>
        <form className="chat-input" onSubmit={e => { e.preventDefault(); void send(input) }}>
          <label htmlFor="chat-input" className="sr-only">Your question</label>
          <input id="chat-input" type="text" maxLength={500} value={input} onChange={e => setInput(e.target.value)}
                 placeholder={status?.ai ? 'Ask anything, e.g. Which warehouse is in the worst shape and why?' : 'e.g. What will run out in the next 10 days?'} />
          <button type="submit" className="btn primary" disabled={busy || !input.trim()}><Send aria-hidden="true" />Send</button>
        </form>
      </div>
    </>
  )
}
