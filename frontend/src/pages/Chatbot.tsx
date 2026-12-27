import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError, errorText } from '../lib/api'
import { useDataset } from '../lib/dataset'
import { Badge, Card, PageHeader } from '../components/ui'

const SUGGESTIONS = [
  'What features are available in TrafficSense?',
  'How do I upload a dataset and map its columns?',
  'How does TrafficSense calculate congestion?',
  'What can I include in a traffic report?',
  'How can I use an image to review a traffic scene?',
]

type Msg = { role: 'user' | 'assistant'; content: string }

function fileAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1] || '')
    reader.onerror = () => reject(new Error('Could not read this image. Please choose it again.'))
    reader.readAsDataURL(file)
  })
}

export default function Chatbot() {
  const { currentId, current, refresh } = useDataset()
  const [configured, setConfigured] = useState<boolean | null>(null)
  const [provider, setProvider] = useState<string | null>(null)
  const [model, setModel] = useState<string | null>(null)
  const [messages, setMessages] = useState<Msg[]>([])
  const [input, setInput] = useState('')
  const [sessionId, setSessionId] = useState<number | null>(null)
  const [sessions, setSessions] = useState<any[]>([])
  const [sending, setSending] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [image, setImage] = useState<File | null>(null)
  const [document, setDocument] = useState<File | null>(null)
  const [error, setError] = useState('')
  const [errorCode, setErrorCode] = useState('')
  const [uploadMessage, setUploadMessage] = useState('')
  const endRef = useRef<HTMLDivElement | null>(null)
  const datasetFileRef = useRef<HTMLInputElement | null>(null)
  const imageFileRef = useRef<HTMLInputElement | null>(null)
  const documentFileRef = useRef<HTMLInputElement | null>(null)

  const loadStatus = useCallback(() => {
    api.get('/api/ai/status').then((s) => { setConfigured(s.configured); setProvider(s.provider); setModel(s.model) }).catch(() => setConfigured(false))
  }, [])

  const loadSessions = useCallback(() => {
    if (!currentId) { setSessions([]); return }
    api.get(`/api/chat/sessions/${currentId}`).then((r) => setSessions(r.sessions)).catch(() => {})
  }, [currentId])

  useEffect(() => { loadStatus() }, [loadStatus])
  useEffect(() => {
    setMessages([])
    setSessionId(null)
    setError('')
    setErrorCode('')
    loadSessions()
  }, [currentId, loadSessions])
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, sending])

  const send = async (text?: string) => {
    const question = (text ?? input).trim()
    if ((!question && !image && !document) || sending) return
    setInput('')
    setError('')
    setErrorCode('')
    setMessages((items) => [...items, { role: 'user', content: `${question || (image ? 'Please analyze this image.' : 'Please review this document.')}${image ? `\n[Image attached: ${image.name}]` : ''}${document ? `\n[Document attached: ${document.name}]` : ''}` }])
    setSending(true)
    try {
      const encoded = image ? await fileAsBase64(image) : undefined
      const encodedDocument = document ? await fileAsBase64(document) : undefined
      const result = await api.post('/api/chat', {
        dataset_id: currentId,
        message: question || 'Describe the traffic-relevant details visible in this image. Separate observations from uncertainty.',
        session_id: sessionId,
        image_base64: encoded,
        image_mime_type: image?.type || undefined,
        document_base64: encodedDocument,
        document_filename: document?.name,
        history: messages.slice(-8),
      })
      setSessionId(result.session_id)
      setMessages((items) => [...items, { role: 'assistant', content: result.answer }])
      setImage(null)
      setDocument(null)
      if (imageFileRef.current) imageFileRef.current.value = ''
      if (documentFileRef.current) documentFileRef.current.value = ''
      loadSessions()
    } catch (e) {
      setErrorCode(e instanceof ApiError ? e.code : 'error')
      setError(errorText(e))
      setMessages((items) => items.slice(0, -1))
    } finally {
      setSending(false)
    }
  }

  const uploadDataset = async (file?: File) => {
    if (!file) return
    setUploading(true)
    setError('')
    setUploadMessage('')
    try {
      const result = await api.upload('/api/datasets/upload', file)
      await refresh()
      setUploadMessage(`Loaded ${result.dataset.name} · ${result.dataset.rows.toLocaleString()} rows`)
    } catch (e) {
      setError(errorText(e))
    } finally {
      setUploading(false)
      if (datasetFileRef.current) datasetFileRef.current.value = ''
    }
  }

  const attachImage = (file?: File) => {
    if (!file) return
    if (file.size > 8 * 1024 * 1024) {
      setError('Choose an image smaller than 8 MB.')
      return
    }
    setError('')
    setImage(file)
  }

  const attachDocument = (file?: File) => {
    if (!file) return
    if (file.size > 8 * 1024 * 1024) {
      setError('Choose a document smaller than 8 MB.')
      return
    }
    setError('')
    setDocument(file)
  }

  const newChat = () => {
    setMessages([])
    setSessionId(null)
    setInput('')
    setImage(null)
    setDocument(null)
    setError('')
    setErrorCode('')
  }

  const clearConversation = async () => {
    if (sessionId) {
      try {
        await api.del(`/api/chat/sessions/${sessionId}`)
        loadSessions()
      } catch (e) {
        setError(errorText(e))
        return
      }
    }
    newChat()
  }

  const openSession = async (id: number) => {
    try {
      const result = await api.get(`/api/chat/sessions/${id}/messages`)
      setSessionId(id)
      setMessages(result.messages.map((m: any) => ({ role: m.role, content: m.content })))
      setError('')
      setErrorCode('')
    } catch (e) { setError(errorText(e)) }
  }

  return (
    <div>
      <PageHeader
        title="AI chatbot"
        subtitle={current ? `Ask any question about TrafficSense or traffic. Dataset-specific answers can use ${current.name}.` : 'Ask any kind of question about TrafficSense, its features, datasets, reports, or traffic analysis. You can load a dataset whenever you need data-based answers.'}
        right={configured === false ? <Badge tone="Medium">AI provider not configured</Badge> : configured ? <Badge tone="Low">{provider || 'AI'} ready · {model}</Badge> : undefined}
      />

      {configured === false && <Card className="mb-4 border-signal-400/40"><p className="text-sm text-slate-200">AI replies need Gemini configured on the backend.</p><p className="mt-1 text-sm text-slate-400">Set <code className="text-sky-200">GEMINI_API_KEY</code> in <code className="text-sky-200">backend/.env</code>, then restart the backend. Dataset upload and browsing remain available.</p></Card>}

      <Card className="mb-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0"><div className="text-sm font-medium text-slate-100">Chat context</div><div className="mt-1 truncate text-xs text-slate-400">{current ? `${current.name} · ${current.rows.toLocaleString()} rows` : 'No dataset loaded · general chat is ready'}</div></div>
          <div className="flex flex-wrap gap-2">
            <input ref={datasetFileRef} type="file" accept=".csv,.xlsx,.xls,.json" className="hidden" onChange={(e) => uploadDataset(e.target.files?.[0])} />
            <button className="btn-ghost" onClick={() => datasetFileRef.current?.click()} disabled={uploading}>{uploading ? 'Loading…' : 'Load dataset'}</button>
            <button className="btn-ghost" onClick={newChat}>New chat</button>
            {(messages.length > 0 || sessionId) && <button className="btn-ghost" onClick={clearConversation}>Clear conversation</button>}
            <Link to="/data" className="btn-ghost">Manage dataset</Link>
          </div>
        </div>
        {uploadMessage && <div className="mt-3 text-xs text-emerald-300">{uploadMessage}</div>}
      </Card>

      <div className="grid gap-4 lg:grid-cols-4">
        <Card className="lg:col-span-3">
          <div className="mb-3 flex min-h-[320px] max-h-[60vh] flex-col gap-3 overflow-y-auto">
            {messages.length === 0 && <div className="text-sm text-slate-400">Ask any question related to TrafficSense: features, setup, datasets, analysis, predictions, reports, or traffic scenes. Start with a suggestion or write your own.
              <div className="mt-3 flex flex-wrap gap-2">{SUGGESTIONS.map((suggestion) => <button key={suggestion} className="rounded-lg border border-navy-600 bg-navy-900 px-2.5 py-1.5 text-left text-xs text-slate-300 hover:border-sky-400" onClick={() => setInput(suggestion)}>{suggestion}</button>)}</div>
            </div>}
            {messages.map((message, i) => <div key={i} className={`max-w-[85%] whitespace-pre-wrap rounded-xl px-3 py-2 text-sm ${message.role === 'user' ? 'ml-auto bg-sky-400/20 text-sky-100' : 'bg-navy-700/60 text-slate-100'}`}><div className="mb-0.5 text-[10px] uppercase tracking-wide text-slate-400">{message.role === 'user' ? 'You' : 'TrafficSense assistant'}</div>{message.content}</div>)}
            {sending && <div className="text-xs text-slate-400">Thinking…</div>}
            <div ref={endRef} />
          </div>

          {error && <div className="mb-2 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">{errorCode === 'not_configured' ? error : `Error: ${error}`}</div>}
          <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); void send() }}>
            <label htmlFor="chat-input" className="sr-only">Ask any question related to TrafficSense</label>
            <div className="flex min-w-0 flex-1 flex-col gap-2">
              {image && <div className="flex items-center justify-between rounded-lg border border-navy-600 bg-navy-900 px-3 py-2 text-xs text-slate-300"><span className="truncate">Image attached: {image.name}</span><button type="button" className="ml-3 text-slate-400 hover:text-white" onClick={() => setImage(null)}>Remove</button></div>}
              {document && <div className="flex items-center justify-between rounded-lg border border-navy-600 bg-navy-900 px-3 py-2 text-xs text-slate-300"><span className="truncate">Document attached: {document.name} · included in follow-ups</span><button type="button" className="ml-3 text-slate-400 hover:text-white" onClick={() => setDocument(null)}>Remove</button></div>}
              <input id="chat-input" className="input" placeholder="Ask anything about TrafficSense or traffic…" value={input} onChange={(e) => setInput(e.target.value)} disabled={sending} />
            </div>
            <input ref={imageFileRef} type="file" accept="image/png,image/jpeg,image/webp,image/gif" className="hidden" onChange={(e) => attachImage(e.target.files?.[0])} />
            <input ref={documentFileRef} type="file" accept=".pdf,.docx,.txt" className="hidden" onChange={(e) => attachDocument(e.target.files?.[0])} />
            <button className="btn-ghost shrink-0" type="button" onClick={() => imageFileRef.current?.click()} disabled={sending}>Add image</button>
            <button className="btn-ghost shrink-0" type="button" onClick={() => documentFileRef.current?.click()} disabled={sending}>Add document</button>
            <button className="btn-primary shrink-0" type="submit" disabled={sending || (!input.trim() && !image && !document)}>Send</button>
          </form>
        </Card>

        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Saved chats</h2>
          {!currentId || sessions.length === 0 ? <p className="text-sm text-slate-400">Chats are saved here after you load a dataset.</p> : <ul className="space-y-1">{sessions.map((s) => <li key={s.id}><button className={`w-full rounded-lg px-2 py-1.5 text-left text-xs ${sessionId === s.id ? 'bg-sky-400/15 text-sky-200' : 'text-slate-300 hover:bg-navy-700'}`} onClick={() => openSession(s.id)}><span className="block truncate">{s.title}</span><span className="text-[10px] text-slate-500">{s.messages} messages · {String(s.created_at || '').slice(0, 10)}</span></button></li>)}</ul>}
          <p className="mt-3 text-[11px] text-slate-500">Images are analyzed for this reply and aren’t saved in chat history.</p>
        </Card>
      </div>
    </div>
  )
}
