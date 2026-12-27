import { useCallback, useEffect, useState } from 'react'
import { api, ApiError, errorText } from '../lib/api'
import { useDataset } from '../lib/dataset'
import { Badge, Card, EmptyState, PageHeader } from '../components/ui'

const EXAMPLES = [
  'Analyse the dataset and summarise the key traffic findings.',
  'Which location has the highest traffic and when is its peak hour?',
  'Train an hourly forecast model, explain which model won and why, and give the next 12 hours.',
  'Classify congestion and tell me the high-congestion locations.',
  'Generate a PDF report for this dataset.',
]

export default function Agent() {
  const { currentId, current } = useDataset()
  const [configured, setConfigured] = useState<boolean | null>(null)
  const [model, setModel] = useState<string | null>(null)
  const [request, setRequest] = useState('')
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<any>(null)
  const [error, setError] = useState('')
  const [runs, setRuns] = useState<any[]>([])

  const loadStatus = useCallback(() => {
    api
      .get('/api/ai/status')
      .then((s) => {
        setConfigured(s.configured)
        setModel(s.model)
      })
      .catch(() => setConfigured(false))
  }, [])

  const loadRuns = useCallback(() => {
    if (!currentId) return
    api
      .get(`/api/agent/runs/${currentId}`)
      .then((r) => setRuns(r.runs))
      .catch(() => {})
  }, [currentId])

  useEffect(() => {
    loadStatus()
  }, [loadStatus])

  useEffect(() => {
    setResult(null)
    setError('')
    loadRuns()
  }, [currentId, loadRuns])

  const run = async (text?: string) => {
    const req = (text ?? request).trim()
    if (!req || !currentId || running) return
    setRunning(true)
    setError('')
    setResult(null)
    try {
      const res = await api.post('/api/agent/run', { dataset_id: currentId, request: req })
      setResult(res)
      loadRuns()
    } catch (e) {
      const code = e instanceof ApiError ? e.code : 'error'
      setError(code === 'not_configured' ? errorText(e) : `Agent error: ${errorText(e)}`)
    } finally {
      setRunning(false)
    }
  }

  if (!currentId) return <EmptyState title="No dataset loaded yet">Upload a dataset on the Traffic Data Analysis page first.</EmptyState>

  return (
    <div>
      <PageHeader
        title="TrafficSense AI agent"
        subtitle="A LangGraph tool-calling agent on Gemini. The model plans and explains; Python tools compute every number (dataset analysis, prediction, congestion, model evaluation, location analysis, report generation). A numeric guard rejects answers citing numbers that no tool produced."
        right={configured === false ? <Badge tone="Medium">Gemini not configured</Badge> : configured ? <Badge tone="Low">Gemini ready · {model}</Badge> : undefined}
      />

      {configured === false && (
        <Card className="mb-4 border-signal-400/40">
          <p className="text-sm text-slate-200">Gemini is not configured, so the agent cannot run right now.</p>
          <p className="mt-1 text-sm text-slate-400">
            Add <span className="font-mono text-xs">GEMINI_API_KEY</span> (and optionally <span className="font-mono text-xs">GEMINI_MODEL</span>) to{' '}
            <span className="font-mono text-xs">backend/.env</span> and restart the backend.
          </p>
        </Card>
      )}

      <Card className="mb-4">
        <label className="label" htmlFor="agent-request">
          What should the agent do? (dataset: {current?.name})
        </label>
        <textarea id="agent-request" className="input mt-1 min-h-[84px]" placeholder="e.g. Analyse the dataset and generate a PDF report" value={request} onChange={(e) => setRequest(e.target.value)} />
        <div className="mt-2 flex flex-wrap gap-2">
          {EXAMPLES.map((ex) => (
            <button key={ex} className="rounded-lg border border-navy-600 bg-navy-900 px-2.5 py-1.5 text-left text-xs text-slate-300 hover:border-sky-400" onClick={() => setRequest(ex)}>
              {ex}
            </button>
          ))}
        </div>
        <button className="btn-primary mt-3" onClick={() => run()} disabled={running || !request.trim() || configured === false}>
          {running ? 'Agent is working…' : 'Run agent'}
        </button>
        {error && <div className="mt-3 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">{error}</div>}
      </Card>

      {result && (
        <div className="mb-4 grid gap-4 lg:grid-cols-5">
          <Card className="lg:col-span-3">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <h2 className="text-sm font-semibold text-slate-200">Agent answer</h2>
              {result.verified ? <Badge tone="Low">numbers verified against tool output</Badge> : <Badge tone="High">unverified numbers flagged</Badge>}
            </div>
            <div className="whitespace-pre-wrap text-sm text-slate-100">{result.answer}</div>
            {!result.verified && result.unverified_numbers?.length > 0 && (
              <p className="mt-2 text-xs text-signal-300">Numbers not found in any tool output: {result.unverified_numbers.join(', ')}</p>
            )}
          </Card>
          <Card className="lg:col-span-2">
            <h2 className="mb-2 text-sm font-semibold text-slate-200">Tool steps</h2>
            <div className="max-h-[420px] space-y-2 overflow-y-auto text-xs">
              {(result.steps || []).map((s: any, i: number) => (
                <div key={i} className="rounded-lg border border-navy-600 bg-navy-900/60 p-2">
                  <div className="text-[10px] uppercase tracking-wide text-slate-500">{s.type}</div>
                  {s.type === 'tool_call' && (
                    <div className="text-slate-200">
                      <span className="font-mono">{s.tool}</span> {JSON.stringify(s.args)}
                    </div>
                  )}
                  {s.type === 'tool_result' && (
                    <details>
                      <summary className="cursor-pointer text-slate-300">{s.tool}</summary>
                      <pre className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap text-[10px] text-slate-400">{s.content}</pre>
                    </details>
                  )}
                  {(s.type === 'answer' || s.type === 'request') && <div className="whitespace-pre-wrap text-slate-300">{s.content}</div>}
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}

      <Card>
        <h2 className="mb-2 text-sm font-semibold text-slate-200">Past agent runs for this dataset</h2>
        {runs.length === 0 ? (
          <p className="text-sm text-slate-400">No agent runs yet.</p>
        ) : (
          <ul className="space-y-2">
            {runs.map((r) => (
              <li key={r.id} className="rounded-lg border border-navy-600 bg-navy-900/50 p-3">
                <button className="w-full text-left" onClick={() => setResult({ answer: r.answer, steps: r.steps, verified: true, unverified_numbers: [] })}>
                  <div className="text-sm text-slate-200">{r.request}</div>
                  <div className="text-xs text-slate-500">
                    run #{r.id} · {String(r.created_at || '').slice(0, 16).replace('T', ' ')} UTC
                  </div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
