import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, errorText } from '../lib/api'
import { useDataset } from '../lib/dataset'
import { Badge, Card, ErrorBox, Loading, PageHeader } from '../components/ui'

export default function History() {
  const { refresh } = useDataset()
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [msg, setMsg] = useState('')

  const load = useCallback(() => {
    setLoading(true)
    api
      .get('/api/history')
      .then((d) => {
        setData(d)
        setError('')
      })
      .catch((e) => setError(errorText(e)))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const removeDataset = async (id: number, name: string) => {
    if (!window.confirm(`Delete dataset "${name}" and its models, predictions, reports, chats, agent runs, and activity history?`)) return
    try {
      await api.del(`/api/history/datasets/${id}`)
      setMsg('Dataset deleted.')
      await refresh()
      load()
    } catch (e) {
      setError(errorText(e))
    }
  }

  const removeItem = async (kind: string, id: number) => {
    try {
      await api.del(`/api/history/items/${kind}/${id}`)
      load()
    } catch (e) {
      setError(errorText(e))
    }
  }

  if (loading && !data) return <Loading text="Loading history…" />
  if (error && !data) return <ErrorBox message={error} onRetry={load} />
  if (!data) return null

  return (
    <div>
      <PageHeader title="History" subtitle="Actual dataset activity, models, forecasts, reports, chat sessions and agent runs are stored in SQLite. Delete anything you no longer need." />
      {error && (
        <div className="mb-3">
          <ErrorBox message={error} onRetry={load} />
        </div>
      )}
      {msg && <div className="mb-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-200">{msg}</div>}

      {data.datasets.length === 0 && <Card>No datasets yet.</Card>}

      <div className="space-y-4">
        {data.datasets.map((d: any) => (
          <Card key={d.id}>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-semibold text-slate-100">{d.name}</h2>
                {d.source === 'sample' ? <Badge tone="sample">sample</Badge> : <Badge tone="upload">upload</Badge>}
                <span className="text-xs text-slate-500">
                  #{d.id} · {d.rows?.toLocaleString?.() ?? d.rows} rows · {String(d.uploaded_at || '').slice(0, 16).replace('T', ' ')} UTC
                </span>
              </div>
              <button className="btn-danger" onClick={() => removeDataset(d.id, d.name)}>
                Delete dataset
              </button>
            </div>

            <div className="grid gap-4 md:grid-cols-3">
              <div>
                <h3 className="label mb-1">Models ({d.models.length})</h3>
                {d.models.length === 0 ? (
                  <p className="text-xs text-slate-500">None</p>
                ) : (
                  <ul className="space-y-1 text-xs">
                    {d.models.map((m: any) => (
                      <li key={m.id} className="flex items-center justify-between gap-2 text-slate-300">
                        <span>
                          {m.model_name} · {m.horizon} · RMSE {m.metrics?.rmse ?? '—'}
                          {m.is_best ? ' · best' : ''}
                        </span>
                        <button className="text-red-300 underline" onClick={() => removeItem('model', m.id)}>
                          delete
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                <h3 className="label mb-1 mt-3">Predictions ({d.predictions.length})</h3>
                {d.predictions.length === 0 ? (
                  <p className="text-xs text-slate-500">None</p>
                ) : (
                  <ul className="space-y-1 text-xs">
                    {d.predictions.map((p: any) => (
                      <li key={p.id} className="flex items-center justify-between gap-2 text-slate-300">
                        <span>
                          #{p.id} · {p.horizon} · {p.periods} points
                        </span>
                        <button className="text-red-300 underline" onClick={() => removeItem('prediction', p.id)}>
                          delete
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div>
                <h3 className="label mb-1">Reports ({d.reports.length})</h3>
                {d.reports.length === 0 ? (
                  <p className="text-xs text-slate-500">None</p>
                ) : (
                  <ul className="space-y-1 text-xs">
                    {d.reports.map((r: any) => (
                      <li key={r.id} className="flex items-center justify-between gap-2 text-slate-300">
                        <a className="truncate text-sky-300 underline" href={`/api/reports/download/${r.id}`}>
                          {r.filename}
                        </a>
                        <button className="text-red-300 underline" onClick={() => removeItem('report', r.id)}>
                          delete
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                <h3 className="label mb-1 mt-3">Chat sessions ({d.chats.length})</h3>
                {d.chats.length === 0 ? (
                  <p className="text-xs text-slate-500">None</p>
                ) : (
                  <ul className="space-y-1 text-xs">
                    {d.chats.map((c: any) => (
                      <li key={c.id} className="flex items-center justify-between gap-2 text-slate-300">
                        <span className="truncate">
                          {c.title} ({c.messages})
                        </span>
                        <button className="text-red-300 underline" onClick={() => removeItem('chat', c.id)}>
                          delete
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div>
                <h3 className="label mb-1">Agent runs ({d.agent_runs.length})</h3>
                {d.agent_runs.length === 0 ? (
                  <p className="text-xs text-slate-500">None</p>
                ) : (
                  <ul className="space-y-1 text-xs">
                    {d.agent_runs.map((a: any) => (
                      <li key={a.id} className="flex items-center justify-between gap-2 text-slate-300">
                        <span className="truncate">{a.request}</span>
                        <button className="text-red-300 underline" onClick={() => removeItem('agent_run', a.id)}>
                          delete
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
            <div className="mt-4 border-t border-navy-700 pt-3">
              <h3 className="label mb-2">Recent activity ({d.activities?.length || 0})</h3>
              {d.activities?.length ? (
                <ul className="space-y-1 text-xs">
                  {d.activities.map((activity: any) => (
                    <li key={activity.id} className="flex flex-wrap justify-between gap-x-4 gap-y-1 text-slate-300">
                      <span>
                        {activity.kind === 'analysis' || activity.kind === 'dataset_upload' ? <Link className="text-sky-300 underline" to="/data">{activity.label}</Link> : activity.kind === 'model_training' || activity.kind === 'prediction' ? <Link className="text-sky-300 underline" to="/prediction">{activity.label}</Link> : activity.kind === 'accident_risk' ? <Link className="text-sky-300 underline" to="/accident-risk">{activity.label}</Link> : activity.label}
                        {activity.detail ? ` · ${activity.detail}` : ''}
                      </span>
                      <span className="whitespace-nowrap text-slate-500">{String(activity.created_at || '').slice(0, 16).replace('T', ' ')} UTC</span>
                    </li>
                  ))}
                </ul>
              ) : <p className="text-xs text-slate-500">No activity recorded yet.</p>}
            </div>
          </Card>
        ))}
      </div>
    </div>
  )
}
