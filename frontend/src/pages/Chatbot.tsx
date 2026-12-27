import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer, useMap } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { api, ApiError, errorText } from '../lib/api'
import { useDataset } from '../lib/dataset'
import { Badge, Card, PageHeader } from '../components/ui'

const SUGGESTIONS = [
  'How does traffic congestion form, and how can cities reduce it?',
  'Explain common traffic signs and road markings.',
  'What are practical road safety steps near a school zone?',
  'How do traffic signals coordinate at a busy junction?',
  'How can AI forecast traffic, and what data does it need?',
  'How do I check road distance between two places?',
]

type RouteInfo = { status: string; provider?: string | null; origin?: string; destination?: string; resolved_origin?: string; resolved_destination?: string; travel_mode?: string; traffic_aware?: boolean; retrieved_at?: string; reason?: string; notice?: string; routes?: Array<{ index: number; description: string; distance_meters?: number; distance_km?: number; duration?: string; static_duration?: string; encoded_polyline?: string; directions?: Array<{ instruction: string; distance_km: number; duration_minutes: number }> }> }
type MapInfo = { available: boolean; reason?: string; coordinate_records?: number; center?: { latitude: number; longitude: number }; points?: Array<{ latitude: number; longitude: number; location: string; records: number; mean_volume?: number | null }> }
type Msg = { role: 'user' | 'assistant'; content: string; route?: RouteInfo; map?: MapInfo }

function durationMinutes(value?: string) {
  const seconds = Number.parseInt(value || '', 10)
  return Number.isFinite(seconds) ? `${Math.round(seconds / 60)} min` : 'Unavailable'
}

function routeMapSummary(route: RouteInfo) {
  const recommended = route.routes?.[0]
  if (!recommended) return 'The route provider did not return a route distance or travel time.'
  const start = route.resolved_origin || route.origin || 'Start'
  const end = route.resolved_destination || route.destination || 'Destination'
  const distance = typeof recommended.distance_km === 'number'
    ? `${recommended.distance_km.toFixed(2)} km`
    : typeof recommended.distance_meters === 'number'
      ? `${(recommended.distance_meters / 1000).toFixed(2)} km`
      : 'unavailable'
  return `OSRM driving route from ${start} to ${end}: ${distance}, estimated ${durationMinutes(recommended.duration)}. This is the road route shown in red on the map; it is not a live traffic estimate.`
}

function decodePolyline(encoded = ''): [number, number][] {
  const points: [number, number][] = []
  let index = 0
  let latitude = 0
  let longitude = 0
  while (index < encoded.length) {
    const values: number[] = []
    for (let coordinate = 0; coordinate < 2; coordinate++) {
      let result = 0
      let shift = 0
      let byte: number
      do {
        if (index >= encoded.length) return points
        byte = encoded.charCodeAt(index++) - 63
        result |= (byte & 0x1f) << shift
        shift += 5
      } while (byte >= 0x20)
      values.push((result & 1) ? ~(result >> 1) : result >> 1)
    }
    latitude += values[0]
    longitude += values[1]
    points.push([latitude / 1e5, longitude / 1e5])
  }
  return points
}

function FitRouteBounds({ positions }: { positions: [number, number][] }) {
  const map = useMap()
  const signature = positions.map(([lat, lon]) => `${lat},${lon}`).join('|')
  useEffect(() => {
    if (positions.length > 1) map.fitBounds(positions, { padding: [20, 20] })
  }, [map, signature])
  return null
}

function RouteMap({ routes }: { routes: NonNullable<RouteInfo['routes']> }) {
  const shapes = routes.map((route) => ({ route, positions: decodePolyline(route.encoded_polyline) })).filter((shape) => shape.positions.length > 0)
  const allPositions = shapes.flatMap((shape) => shape.positions)
  if (!allPositions.length) return <p className="mt-2 text-xs text-slate-400">Route shape is unavailable from the routing provider.</p>
  // Use the recommended route for endpoint markers and the external link.
  // Concatenating alternatives here can otherwise place the destination on a
  // different route's endpoint and produce a misleading map.
  const recommended = shapes[0]
  const start = recommended.positions[0]
  const end = recommended.positions[recommended.positions.length - 1]
  const route = recommended.route
  const distance = typeof route.distance_km === 'number'
    ? `${route.distance_km.toFixed(2)} km`
    : typeof route.distance_meters === 'number'
      ? `${(route.distance_meters / 1000).toFixed(2)} km`
      : 'Distance unavailable'
  const osmDirections = `https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=${start[0]},${start[1]}%3B${end[0]},${end[1]}`
  return <>
    <div className="relative mt-3 h-80 overflow-hidden rounded-lg border border-navy-600">
      <MapContainer key={`${start.join(',')}:${end.join(',')}`} center={start} zoom={12} scrollWheelZoom className="h-full w-full">
        <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        {shapes.map(({ route: shapeRoute, positions }, index) => <Polyline key={shapeRoute.index} positions={positions} pathOptions={{ color: index === 0 ? '#ef4444' : '#94a3b8', weight: index === 0 ? 6 : 3, opacity: index === 0 ? 0.95 : 0.55 }}>
          <Popup><strong>{shapeRoute.description}</strong><br />Road distance: {typeof shapeRoute.distance_km === 'number' ? `${shapeRoute.distance_km.toFixed(2)} km` : typeof shapeRoute.distance_meters === 'number' ? `${(shapeRoute.distance_meters / 1000).toFixed(2)} km` : 'Unavailable'}<br />Estimated travel time: {durationMinutes(shapeRoute.duration)}</Popup>
        </Polyline>)}
        <CircleMarker center={start} radius={7} pathOptions={{ color: '#064e3b', fillColor: '#34d399', fillOpacity: 1 }}><Popup><strong>Start</strong><br />{start.join(', ')}</Popup></CircleMarker>
        <CircleMarker center={end} radius={7} pathOptions={{ color: '#881337', fillColor: '#fb7185', fillOpacity: 1 }}><Popup><strong>Destination</strong><br />{end.join(', ')}</Popup></CircleMarker>
        <FitRouteBounds positions={allPositions} />
      </MapContainer>
      <div className="pointer-events-none absolute left-3 top-3 z-[1000] rounded-lg border border-navy-500 bg-navy-950/95 px-3 py-2 text-xs shadow-lg">
        <div className="font-semibold text-red-300">Recommended driving route</div>
        <div className="mt-1 text-slate-100">{distance} <span className="text-slate-500">·</span> {durationMinutes(route.duration)}</div>
        <div className="mt-1 text-[10px] text-slate-400">Green: start <span className="px-1">·</span> Pink: destination</div>
      </div>
    </div>
    <a className="mt-1 inline-block text-xs text-sky-300 underline" target="_blank" rel="noreferrer" href={osmDirections}>Open route in OpenStreetMap</a>
  </>
}

function DatasetMap({ info }: { info: MapInfo }) {
  if (!info.available || !info.center || !info.points?.length) {
    return <div className="mt-2 rounded-lg border border-navy-600 bg-navy-900/70 p-3 text-xs text-slate-300">Dataset map: {info.reason || 'No mapped coordinates are available.'}</div>
  }
  return <div className="mt-2 rounded-lg border border-navy-600 bg-navy-900/70 p-3">
    <div className="mb-2 text-xs font-medium text-sky-200">Dataset location map Ã‚Â· {info.coordinate_records?.toLocaleString()} coordinate records</div>
    <div className="h-64 overflow-hidden rounded-lg">
      <MapContainer center={[info.center.latitude, info.center.longitude]} zoom={10} scrollWheelZoom={false} className="h-full w-full">
        <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        {info.points.map((point, index) => <CircleMarker key={`${point.latitude}-${point.longitude}-${index}`} center={[point.latitude, point.longitude]} radius={7} pathOptions={{ color: '#7dd3fc', fillColor: '#38bdf8', fillOpacity: 0.8 }}><Popup><strong>{point.location}</strong><br />Records: {point.records}<br />Mean traffic volume: {point.mean_volume ?? 'Unavailable'}</Popup></CircleMarker>)}
      </MapContainer>
    </div>
  </div>
}

function formatAnswer(text: string) {
  const inline = (value: string) => value.split(/(\*\*.*?\*\*)/g).map((part, index) =>
    part.startsWith('**') && part.endsWith('**')
      ? <strong className="font-semibold text-slate-100" key={index}>{part.slice(2, -2)}</strong>
      : part,
  )

  return <div className="space-y-1.5">{text.split('\n').map((line, index) => {
    const heading = line.match(/^#{1,3}\s+(.+)$/)
    const bullet = line.match(/^\s*[-*]\s+(.+)$/)
    const numbered = line.match(/^\s*(\d+[.)])\s+(.+)$/)
    if (heading) return <h3 className="pt-1 font-semibold text-sky-200" key={index}>{inline(heading[1])}</h3>
    if (bullet) return <p className="pl-3 text-slate-200 before:mr-2 before:text-sky-300 before:content-['Ã¢â‚¬Â¢']" key={index}>{inline(bullet[1])}</p>
    if (numbered) return <p className="pl-3 text-slate-200" key={index}><span className="mr-2 text-sky-300">{numbered[1]}</span>{inline(numbered[2])}</p>
    return line.trim() ? <p key={index}>{inline(line)}</p> : <div className="h-1" key={index} />
  })}</div>
}

function shortMapAnswer(text: string) {
  const protectedDecimals = text.replace(/(\d)\.(\d)/g, '$1<decimal>$2')
  return protectedDecimals.split(/(?<=[.!?])\s+/).slice(0, 3).join(' ').replace(/<decimal>/g, '.')
}

function fileAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1] || '')
    reader.onerror = () => reject(new Error('Could not read this image. Please choose it again.'))
    reader.readAsDataURL(file)
  })
}

function imageMimeType(file: File): string | null {
  const allowed = new Set(['image/jpeg', 'image/png', 'image/webp', 'image/gif'])
  if (allowed.has(file.type)) return file.type
  const extension = file.name.split('.').pop()?.toLowerCase()
  const byExtension: Record<string, string> = { jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp', gif: 'image/gif' }
  return byExtension[extension || ''] || null
}

export default function Chatbot() {
  const { currentId, current, refresh } = useDataset()
  const [configured, setConfigured] = useState<boolean | null>(null)
  const [provider, setProvider] = useState<string | null>(null)
  const [model, setModel] = useState<string | null>(null)
  const [routeProvider, setRouteProvider] = useState<string | null>(null)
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
    api.get('/api/ai/status').then((s) => { setConfigured(s.configured); setProvider(s.provider); setModel(s.model); setRouteProvider(s.route_provider || null) }).catch(() => setConfigured(false))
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
    const imageType = image ? imageMimeType(image) : undefined
    if (image && !imageType) {
      setError('Choose a JPEG, PNG, WebP, or GIF image.')
      setErrorCode('image_type_required')
      return
    }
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
        image_mime_type: imageType || undefined,
        document_base64: encodedDocument,
        document_filename: document?.name,
        history: messages.slice(-8).map(({ role, content }) => ({ role, content })),
      })
      setSessionId(result.session_id)
      setMessages((items) => [...items, { role: 'assistant', content: result.answer, route: result.route_info, map: result.map_info }])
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
      setUploadMessage(`Loaded ${result.dataset.name} Ã‚Â· ${result.dataset.rows.toLocaleString()} rows`)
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
        subtitle={current ? `Ask traffic and road questions with or without ${current.name}. Route lookups ${routeProvider ? 'use free OpenStreetMap and OSRM' : 'are unavailable right now'}.` : `Ask traffic and road questions without uploading data. Route lookups ${routeProvider ? 'use free OpenStreetMap and OSRM' : 'are unavailable right now'}.`}
        right={configured === false ? <Badge tone="Medium">AI provider not configured</Badge> : configured ? <Badge tone="Low">{provider || 'AI'} ready Ã‚Â· {model}</Badge> : undefined}
      />

      {configured === false && <Card className="mb-4 border-signal-400/40"><p className="text-sm text-slate-200">AI replies need Gemini configured on the backend.</p><p className="mt-1 text-sm text-slate-400">Set <code className="text-sky-200">GEMINI_API_KEY</code> in <code className="text-sky-200">backend/.env</code>, then restart the backend. Dataset upload and browsing remain available.</p></Card>}

      <Card className="mb-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0"><div className="text-sm font-medium text-slate-100">Chat context</div><div className="mt-1 truncate text-xs text-slate-400">{current ? `${current.name} Ã‚Â· ${current.rows.toLocaleString()} rows` : 'No dataset loaded Ã‚Â· general chat is ready'}</div></div>
          <div className="flex flex-wrap gap-2">
            <input ref={datasetFileRef} type="file" accept=".csv,.xlsx,.xls,.json" className="hidden" onChange={(e) => uploadDataset(e.target.files?.[0])} />
            <button className="btn-ghost" onClick={() => datasetFileRef.current?.click()} disabled={uploading}>{uploading ? 'LoadingÃ¢â‚¬Â¦' : 'Load dataset'}</button>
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
            {messages.length === 0 && <div className="text-sm text-slate-400">Ask about traffic, road safety, signs, vehicles, public transport, road infrastructure, traffic AI, or your TrafficSense data. For local rules or live conditions, include the location so the assistant can tell you what it can verify. Start with a suggestion or write your own.
              <div className="mt-3 flex flex-wrap gap-2">{SUGGESTIONS.map((suggestion) => <button key={suggestion} className="rounded-lg border border-navy-600 bg-navy-900 px-2.5 py-1.5 text-left text-xs text-slate-300 hover:border-sky-400" onClick={() => setInput(suggestion)}>{suggestion}</button>)}</div>
            </div>}
            {messages.map((message, i) => <div key={i} className={`max-w-[85%] rounded-xl px-3 py-2 text-sm ${message.role === 'user' ? 'ml-auto whitespace-pre-wrap bg-sky-400/20 text-sky-100' : 'bg-navy-700/60 text-slate-100'}`}><div className="mb-0.5 text-[10px] uppercase tracking-wide text-slate-400">{message.role === 'user' ? 'You' : 'TrafficSense assistant'}</div>{message.role === 'assistant' && !message.map && message.route?.status !== 'ok' ? formatAnswer(message.content) : message.role === 'user' ? message.content : null}
              {message.route?.status === 'ok' && <div className="mt-3 rounded-lg border border-navy-500 bg-navy-900/80 p-3 text-xs text-slate-200">
                <div className="font-medium text-sky-200">Driving route: {message.route.origin} → {message.route.destination}</div>
                {(message.route.resolved_origin || message.route.resolved_destination) && <div className="mt-1 text-[10px] text-slate-400">Matched locations: {message.route.resolved_origin || message.route.origin} → {message.route.resolved_destination || message.route.destination}</div>}
                <div className="mt-2 space-y-1">{message.route.routes?.map((route) => <div key={route.index} className="flex flex-wrap gap-x-3"><span>{route.description}</span><span>Road distance: {typeof route.distance_km === 'number' ? `${route.distance_km.toFixed(2)} km` : typeof route.distance_meters === 'number' ? `${(route.distance_meters / 1000).toFixed(2)} km` : 'unavailable'}</span><span>{durationMinutes(route.duration)}</span>{message.route?.traffic_aware && <span className="text-amber-300">traffic-aware estimate</span>}</div>)}</div>
                {message.route.routes && <RouteMap routes={message.route.routes} />}
                {message.route.routes?.[0]?.directions?.length ? <details className="mt-2 text-xs text-slate-300"><summary className="cursor-pointer text-sky-200">Driving directions</summary><ol className="mt-2 max-h-40 list-inside list-decimal space-y-1 overflow-y-auto">{message.route.routes[0].directions.map((step, index) => <li key={index}>{step.instruction} Â· {step.distance_km.toFixed(2)} km Â· {step.duration_minutes.toFixed(1)} min</li>)}</ol></details> : null}
                <div className="mt-1 text-[10px] text-slate-500">Source: {message.route.provider} Â· {message.route.retrieved_at ? new Date(message.route.retrieved_at).toLocaleString() : ''}. {message.route.notice || 'Route estimates do not include live traffic, incidents, or closures.'}</div>
              </div>}
              {message.route && message.route.status !== 'ok' && <div className="mt-2 rounded-lg border border-signal-400/30 bg-navy-900/70 p-2 text-xs text-slate-300">Route lookup: {message.route.reason || 'Unavailable'}</div>}
              {message.map && <DatasetMap info={message.map} />}
              {message.role === 'assistant' && (message.map || message.route?.status === 'ok') && <div className="mt-2 rounded-lg border border-navy-600 bg-navy-900/70 p-3 text-xs text-slate-300"><div className="mb-1 font-medium text-sky-200">Map summary</div>{message.route?.status === 'ok' ? routeMapSummary(message.route) : formatAnswer(shortMapAnswer(message.content))}</div>}
            </div>)}
            {sending && <div className="text-xs text-slate-400">ThinkingÃ¢â‚¬Â¦</div>}
            <div ref={endRef} />
          </div>

          {error && <div className="mb-2 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">{errorCode === 'not_configured' ? error : `Error: ${error}`}</div>}
          <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); void send() }}>
            <label htmlFor="chat-input" className="sr-only">Ask any question related to TrafficSense</label>
            <div className="flex min-w-0 flex-1 flex-col gap-2">
              {image && <div className="flex items-center justify-between rounded-lg border border-navy-600 bg-navy-900 px-3 py-2 text-xs text-slate-300"><span className="truncate">Image attached: {image.name}</span><button type="button" className="ml-3 text-slate-400 hover:text-white" onClick={() => setImage(null)}>Remove</button></div>}
              {document && <div className="flex items-center justify-between rounded-lg border border-navy-600 bg-navy-900 px-3 py-2 text-xs text-slate-300"><span className="truncate">Document attached: {document.name} Ã‚Â· included in follow-ups</span><button type="button" className="ml-3 text-slate-400 hover:text-white" onClick={() => setDocument(null)}>Remove</button></div>}
              <input id="chat-input" className="input" maxLength={4000} placeholder="Ask anything about TrafficSense or trafficÃ¢â‚¬Â¦" value={input} onChange={(e) => setInput(e.target.value)} disabled={sending} />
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
          {!currentId || sessions.length === 0 ? <p className="text-sm text-slate-400">Chats are saved here after you load a dataset.</p> : <ul className="space-y-1">{sessions.map((s) => <li key={s.id}><button className={`w-full rounded-lg px-2 py-1.5 text-left text-xs ${sessionId === s.id ? 'bg-sky-400/15 text-sky-200' : 'text-slate-300 hover:bg-navy-700'}`} onClick={() => openSession(s.id)}><span className="block truncate">{s.title}</span><span className="text-[10px] text-slate-500">{s.messages} messages Ã‚Â· {String(s.created_at || '').slice(0, 10)}</span></button></li>)}</ul>}
          <p className="mt-3 text-[11px] text-slate-500">Images are analyzed for this reply and arenÃ¢â‚¬â„¢t saved in chat history.</p>
        </Card>
      </div>
    </div>
  )
}
