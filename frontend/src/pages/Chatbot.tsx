import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError, errorText } from '../lib/api'
import { Link } from 'react-router-dom'
import { useDataset } from '../lib/dataset'
import { Badge, Card, EmptyState, PageHeader } from '../components/ui'

const SUGGESTIONS = [
  'Which location has the highest traffic?',
  'What is the average traffic volume?',
  'Which day has the highest congestion?',
  'Predict traffic for the next hour.',
  'Compare traffic between North Junction and Central Avenue.',
  'Explain the ML model results.',
  'Summarise the uploaded dataset.',
  'Identify unusual traffic patterns.',
  'What traffic details should I look for in an uploaded road image?',
  'What can a traffic camera help measure, and what data is missing here?',
]

type Msg = { role: 'user' | 'assistant'; content: string }

export default function Chatbot() {
  const { currentId, current } = useDataset()
  const [configured, setConfigured] = useState<boolean | null>(null)
  const [model, setModel] = useState<string | null>(null)
  const [messages, setMessages] = useState<Msg[]>([])
  const [input, setInput] = useState('')
  const [sessionId, setSessionId] = useState<number | null>(null)
  const [sessions, setSessions] = useState<any[]>([])
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [errorCode, setErrorCode] = useState('')
  const endRef = useRef<HTMLDivElement | null>(null)

  const loadStatus = useCallback(() => {
    api
      .get('/api/ai/status')
      .then((s) => {
        setConfigured(s.configured)
        setModel(s.model)
      })
      .catch(() => setConfigured(false))
  }, [])

  const loadSessions = useCallback(() => {
    if (!currentId) return
    api
      .get(`/api/chat/sessions/${currentId}`)
      .then((r) => setSessions(r.sessions))
      .catch(() => {})
  }, [currentId])

  useEffect(() => {
    loadStatus()
  }, [loadStatus])

  useEffect(() => {
    setMessages([])
    setSessionId(null)
    setError('')
    setErrorCode('')
    loadSessions()
  }, [currentId, loadSessions])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  const send = async (text?: string) => {
    const q = (text ?? input).trim()
    if (!q || !currentId || sending) return
    setInput('')
    setError('')
    setErrorCode('')
    setMessages((m) => [...m, { role: 'user', content: q }])
    setSending(true)
    try {
      const res = await api.post('/api/chat', { dataset_id: currentId, message: q, session_id: sessionId })
      setSessionId(res.session_id)
      setMessages((m) => [...m, { role: 'assistant', content: res.answer }])
      loadSessions()
    } catch (e) {
      const code = e instanceof ApiError ? e.code : 'error'
      setErrorCode(code)
      setError(errorText(e))
      setMessages((m) => m.slice(0, -1))
    } finally {
      setSending(false)
    }
  }

  const openSession = async (id: number) => {
    try {
      const r = await api.get(`/api/chat/sessions/${id}/messages`)
      setSessionId(id)
      setMessages(r.messages.map((m: any) => ({ role: m.role, content: m.content })))
      setError('')
      setErrorCode('')
    } catch (e) {
      setError(errorText(e))
    }
  }

  if (!currentId) return <EmptyState title="No dataset loaded yet">Load a dataset from the selector above, or open the <Link className="text-sky-300 underline" to="/data">dataset upload page</Link>.</EmptyState>

  return (
    <div>
      <PageHeader
        title="AI chatbot"
        subtitle={`Ask questions about the loaded dataset (${current?.name || ''}). Answers are grounded in an evidence bundle the backend builds from real analysis results — the model is instructed to say when something is not in the data.`}
        right={configured === false ? <Badge tone="Medium">Gemini not configured</Badge> : configured ? <Badge tone="Low">Gemini ready · {model}</Badge> : undefined}
      />

      {configured === false && (
        <Card className="mb-4 border-signal-400/40">
          <p className="text-sm text-slate-200">Gemini is not configured, so the chatbot cannot answer right now.</p>
          <p className="mt-1 text-sm text-slate-400">
            Add <span className="font-mono text-xs">GEMINI_API_KEY</span> (and optionally <span className="font-mono text-xs">GEMINI_MODEL</span>) to{' '}
            <span className="font-mono text-xs">backend/.env</span> and restart the backend. Everything else in the app keeps working without a key.
          </p>
        </Card>
      )}

      <div className="grid gap-4 lg:grid-cols-4">
        <Card className="lg:col-span-3">
          <div className="mb-3 flex min-h-[320px] flex-col gap-3 overflow-y-auto">
            {messages.length === 0 && (
              <div className="text-sm text-slate-400">
                No messages yet. Ask something below, or tap a suggestion. Image and camera prompts discuss traffic analysis needs; image upload and live camera inspection are not available in this chat yet.
                <div className="mt-3 flex flex-wrap gap-2">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} className="rounded-lg border border-navy-600 bg-navy-900 px-2.5 py-1.5 text-xs text-slate-300 hover:border-sky-400" onClick={() => setInput(s)}>
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m, i) => (
              <div key={i} className={`max-w-[85%] rounded-xl px-3 py-2 text-sm ${m.role === 'user' ? 'ml-auto bg-sky-400/20 text-sky-100' : 'bg-navy-700/60 text-slate-100'}`}>
                <div className="mb-0.5 text-[10px] uppercase tracking-wide text-slate-400">{m.role === 'user' ? 'You' : 'TrafficSense assistant'}</div>
                <div className="whitespace-pre-wrap">{m.content}</div>
              </div>
            ))}
            {sending && <div className="text-xs text-slate-400">Thinking…</div>}
            <div ref={endRef} />
          </div>

          {error && (
            <div className="mb-2 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">
              {errorCode === 'not_configured' ? error : `Error: ${error}`}
            </div>
          )}

          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              send()
            }}
          >
            <label htmlFor="chat-input" className="sr-only">
              Ask a question about the dataset
            </label>
            <input id="chat-input" className="input" placeholder="Ask about the dataset…" value={input} onChange={(e) => setInput(e.target.value)} disabled={sending} />
            <button className="btn-primary" type="submit" disabled={sending || !input.trim()}>
              Send
            </button>
          </form>
        </Card>

        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Chat sessions</h2>
          {sessions.length === 0 ? (
            <p className="text-sm text-slate-400">No saved conversations yet for this dataset.</p>
          ) : (
            <ul className="space-y-1">
              {sessions.map((s) => (
                <li key={s.id}>
                  <button className={`w-full rounded-lg px-2 py-1.5 text-left text-xs ${sessionId === s.id ? 'bg-sky-400/15 text-sky-200' : 'text-slate-300 hover:bg-navy-700'}`} onClick={() => openSession(s.id)}>
                    <span className="block truncate">{s.title}</span>
                    <span className="text-[10px] text-slate-500">
                      {s.messages} messages · {String(s.created_at || '').slice(0, 10)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-3 text-[11px] text-slate-500">Chat sessions are stored in SQLite and listed under History; the API key is never sent to the browser.</p>
        </Card>
      </div>
    </div>
  )
}
