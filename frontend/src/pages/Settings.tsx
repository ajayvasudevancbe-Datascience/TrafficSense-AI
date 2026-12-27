import { useEffect, useState } from 'react'
import { api, errorText } from '../lib/api'
import { Card, PageHeader } from '../components/ui'

export default function Settings() {
  const [settings, setSettings] = useState<any>(null)
  const [low, setLow] = useState<number>(50)
  const [high, setHigh] = useState<number>(85)
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const load = () => {
    api
      .get('/api/settings')
      .then((s) => {
        setSettings(s)
        setLow(s.congestion_low_pct)
        setHigh(s.congestion_high_pct)
      })
      .catch((e) => setError(errorText(e)))
  }

  useEffect(() => {
    load()
  }, [])

  const save = async () => {
    setSaving(true)
    setMsg('')
    setError('')
    try {
      const s = await api.put('/api/settings', { congestion_low_pct: low, congestion_high_pct: high })
      setSettings(s)
      setMsg('Saved. Congestion pages and the dashboard use the new thresholds.')
    } catch (e) {
      setError(errorText(e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <PageHeader title="Settings" subtitle="Congestion thresholds and the Gemini connection state. The API key itself is never shown — it lives only in backend/.env." />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Congestion thresholds (percentiles)</h2>
          <p className="mb-3 text-sm text-slate-400">
            Traffic is banded Low / Medium / High against the dataset's own volume distribution: a record at or below the low percentile is Low, above the high percentile is High, in between is Medium.
          </p>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label" htmlFor="low-pct">
                Low cut-off (percentile)
              </label>
              <input id="low-pct" type="number" min={1} max={90} className="input mt-1" value={low} onChange={(e) => setLow(Number(e.target.value))} />
            </div>
            <div>
              <label className="label" htmlFor="high-pct">
                High cut-off (percentile)
              </label>
              <input id="high-pct" type="number" min={10} max={99} className="input mt-1" value={high} onChange={(e) => setHigh(Number(e.target.value))} />
            </div>
          </div>
          <button className="btn-primary mt-3" onClick={save} disabled={saving}>
            {saving ? 'Saving…' : 'Save thresholds'}
          </button>
          {msg && <div className="mt-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-200">{msg}</div>}
          {error && <div className="mt-3 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">{error}</div>}
        </Card>

        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Gemini / AI configuration</h2>
          {settings ? (
            <div className="space-y-2 text-sm text-slate-300">
              <div>
                Status:{' '}
                {settings.gemini?.configured ? (
                  <span className="text-emerald-300">configured</span>
                ) : (
                  <span className="text-signal-300">not configured</span>
                )}
              </div>
              <div>Model: {settings.gemini?.model || '—'}</div>
              <div className="rounded-lg border border-navy-600 bg-navy-900/60 p-3 text-xs text-slate-400">
                Set credentials in <span className="font-mono">backend/.env</span> (never in the frontend):<br />
                <span className="font-mono">GEMINI_API_KEY=your_api_key</span><br />
                <span className="font-mono">GEMINI_MODEL=your_supported_model_name</span>
                <br />
                Changing the model name needs no code change — restart the backend and the chatbot and agent use the new model. The app runs without a key; the AI pages simply say they are not configured.
              </div>
            </div>
          ) : (
            <p className="text-sm text-slate-400">Loading…</p>
          )}
          <h2 className="mb-1 mt-4 text-sm font-semibold text-slate-200">API</h2>
          <p className="text-sm text-slate-400">
            Interactive API docs: <a className="text-sky-300 underline" href="/docs" target="_blank" rel="noreferrer">/docs</a> · health check: <a className="text-sky-300 underline" href="/api/health" target="_blank" rel="noreferrer">/api/health</a>
          </p>
        </Card>
      </div>
    </div>
  )
}
