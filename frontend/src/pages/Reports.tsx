import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, errorText } from '../lib/api'
import { useDataset } from '../lib/dataset'
import { Badge, Card, EmptyState, ErrorBox, PageHeader } from '../components/ui'

const KINDS: { kind: 'pdf' | 'xlsx' | 'csv'; label: string; blurb: string }[] = [
  { kind: 'pdf', label: 'PDF report', blurb: 'Formatted summary with charts, data findings, model results and congestion analysis' },
  { kind: 'xlsx', label: 'Excel report', blurb: 'Download summary, data quality, correlations, congestion and prediction sheets' },
  { kind: 'csv', label: 'CSV export', blurb: 'Dataset rows with a computed congestion band column' },
]

export default function Reports() {
  const { currentId, current } = useDataset()
  const [reports, setReports] = useState<any[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<string>('')
  const [msg, setMsg] = useState('')

  const load = useCallback(() => {
    if (!currentId) return
    api
      .get(`/api/reports/list/${currentId}`)
      .then((r) => {
        setReports(r.reports)
        setError('')
      })
      .catch((e) => setError(errorText(e)))
  }, [currentId])

  useEffect(() => {
    load()
    setMsg('')
  }, [load])

  const generate = async (kind: string) => {
    if (!currentId) return
    setBusy(kind)
    setError('')
    setMsg('')
    try {
      const res = await api.post('/api/reports', { dataset_id: currentId, kind })
      setMsg(`Report generated: ${res.report.filename}`)
      load()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy('')
    }
  }

  if (!currentId) return <EmptyState title="No dataset loaded yet">Load a dataset from the selector above, or open the <Link className="text-sky-300 underline" to="/data">dataset upload page</Link>.</EmptyState>

  return (
    <div>
      <PageHeader
        title="Reports"
        subtitle={`Generate downloadable reports for ${current?.name || 'the loaded dataset'}: dataset summary, EDA findings, ML model comparison, prediction results, congestion analysis, charts and — when an agent run exists — its AI explanation.`}
      />

      {error && (
        <div className="mb-3">
          <ErrorBox message={error} onRetry={load} />
        </div>
      )}
      {msg && <div className="mb-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-200">{msg}</div>}

      <div className="mb-4 grid gap-3 md:grid-cols-3">
        {KINDS.map((k) => (
          <Card key={k.kind}>
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-slate-100">{k.label}</h2>
                <p className="mt-1 text-xs text-slate-400">{k.blurb}</p>
              </div>
              <Badge tone="info">{k.kind.toUpperCase()}</Badge>
            </div>
            <button className="btn-primary mt-3 w-full" onClick={() => generate(k.kind)} disabled={busy === k.kind}>
              {busy === k.kind ? 'Generating…' : `Generate ${k.label}`}
            </button>
          </Card>
        ))}
      </div>

      <Card>
        <h2 className="mb-2 text-sm font-semibold text-slate-200">Generated reports for this dataset</h2>
        {reports.length === 0 ? (
          <p className="text-sm text-slate-400">No reports generated yet — use the buttons above.</p>
        ) : (
          <ul className="divide-y divide-navy-700">
            {reports.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <div>
                  <span className="font-mono text-xs text-slate-200">{r.filename}</span>
                  <span className="ml-2 text-xs text-slate-500">{String(r.created_at || '').slice(0, 16).replace('T', ' ')} UTC</span>
                </div>
                <a className="btn-ghost" href={`/api/reports/download/${r.id}`}>
                  Download
                </a>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
