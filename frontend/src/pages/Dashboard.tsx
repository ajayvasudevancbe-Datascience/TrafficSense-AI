import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, errorText, fmt, pct } from '../lib/api'
import { axisProps, bandColor, gridStroke, tooltipStyle } from '../lib/chart'
import { useDataset } from '../lib/dataset'
import { Badge, Card, EmptyState, ErrorBox, KpiCard, Loading, PageHeader, Table } from '../components/ui'

export default function Dashboard() {
  const { currentId, loading: datasetsLoading } = useDataset()
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const load = useCallback(() => {
    if (!currentId) {
      setLoading(false)
      return
    }
    setLoading(true)
    setError('')
    api
      .get(`/api/dashboard/${currentId}`)
      .then(setData)
      .catch((e) => setError(errorText(e)))
      .finally(() => setLoading(false))
  }, [currentId])

  useEffect(() => {
    load()
  }, [load])

  if (datasetsLoading) return <Loading />
  if (!currentId)
    return (
      <EmptyState title="No dataset loaded yet">
        Go to <Link className="text-sky-300 underline" to="/data">Traffic Data Analysis</Link> to upload a CSV, Excel or JSON file, or load the bundled sample dataset.
      </EmptyState>
    )
  if (loading && !data) return <Loading text="Loading dashboard…" />
  if (error) return <ErrorBox message={error} onRetry={load} />
  if (!data) return null

  const s = data.summary
  const cong = s.congestion
  const models = data.models || []

  return (
    <div>
      <PageHeader
        title="Smart city dashboard"
        subtitle={`Every value below is computed from the loaded dataset: ${data.dataset.name}.${data.dataset.is_sample ? ' This is the bundled synthetic sample data, not live traffic.' : ''}`}
        right={data.dataset.is_sample ? <Badge tone="sample">Sample data</Badge> : <Badge tone="upload">Uploaded dataset</Badge>}
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Total traffic records" value={fmt(s.total_records, 0)} hint={`${fmt(s.records_with_volume, 0)} with a numeric volume`} />
        <KpiCard label="Average traffic volume" value={fmt(s.avg_volume)} hint={`min ${fmt(s.min_volume, 0)} · max ${fmt(s.max_volume, 0)}`} />
        <KpiCard
          label="Highest-traffic location"
          value={s.top_location ? s.top_location.location : '—'}
          hint={s.top_location ? `mean volume ${fmt(s.top_location.mean_volume)}` : 'no location column in this dataset'}
        />
        <KpiCard
          label="Congestion status"
          value={<span className={cong ? '' : 'text-slate-500'}>{cong ? cong.status : '—'}</span>}
          hint={cong ? `${pct(cong.high_share_pct)} of records in the High band` : 'not enough volume data'}
        />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-200">Average traffic volume over time</h2>
            <span className="text-xs text-slate-400">daily mean{data.time_range ? ` · ${data.time_range.start?.slice(0, 10)} → ${data.time_range.end?.slice(0, 10)}` : ''}</span>
          </div>
          {data.trend?.length ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data.trend} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} />
                  <XAxis dataKey="date" {...axisProps} minTickGap={30} />
                  <YAxis {...axisProps} width={56} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Area isAnimationActive={false} type="monotone" dataKey="mean_volume" name="Mean volume" stroke="#4e8fe0" fill="#4e8fe0" fillOpacity={0.18} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="py-8 text-sm text-slate-400">No timestamp column in this dataset, so there is no time trend to plot.</p>
          )}
        </Card>

        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Congestion distribution</h2>
          {cong ? (
            <>
              <div className="h-40">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={cong.distribution} margin={{ top: 5, right: 5, left: -20, bottom: 0 }}>
                    <CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} />
                    <XAxis dataKey="band" {...axisProps} />
                    <YAxis {...axisProps} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar isAnimationActive={false} dataKey="pct" name="Share %" radius={[4, 4, 0, 0]}>
                      {cong.distribution.map((d: any) => (
                        <Cell key={d.band} fill={bandColor[d.band]} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-2 space-y-1 text-xs text-slate-400">
                <div>Low ≤ {fmt(cong.thresholds.low)} · Medium ≤ {fmt(cong.thresholds.high)} · High above</div>
                <div>Thresholds from this dataset's own volume percentiles — adjust them in Settings.</div>
              </div>
            </>
          ) : (
            <p className="py-6 text-sm text-slate-400">No traffic volume column to classify.</p>
          )}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-200">Latest model performance</h2>
            <Link to="/prediction" className="text-xs text-sky-300 underline">
              Train a model
            </Link>
          </div>
          {models.length ? (
            <Table head={['Horizon', 'Best model', 'MAE', 'RMSE', 'R²']}>
              {models.map((m: any) => (
                <tr key={m.model_run_id}>
                  <td className="td capitalize">{m.horizon}</td>
                  <td className="td">{m.model_name}</td>
                  <td className="td">{fmt(m.metrics.mae)}</td>
                  <td className="td">{fmt(m.metrics.rmse)}</td>
                  <td className="td">{fmt(m.metrics.r2, 3)}</td>
                </tr>
              ))}
            </Table>
          ) : (
            <p className="py-4 text-sm text-slate-400">
              No model trained on this dataset yet — open <Link to="/prediction" className="text-sky-300 underline">Traffic Prediction</Link> to train and compare four models against a naive baseline.
            </p>
          )}
        </Card>

        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Prediction summary</h2>
          {data.prediction ? (
            <div className="space-y-2 text-sm">
              <div className="text-slate-300">
                Latest forecast · {data.prediction.horizon} · {data.prediction.periods} points
              </div>
              <table className="w-full text-xs">
                <tbody>
                  {(data.prediction.first || []).slice(0, 5).map((p: any, i: number) => (
                    <tr key={i} className="border-b border-navy-700 last:border-0">
                      <td className="py-1 pr-2 font-mono text-slate-400">{String(p.timestamp).slice(0, 16)}</td>
                      <td className="py-1 text-right text-slate-200">{fmt(p.predicted_volume)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Link to="/prediction" className="text-xs text-sky-300 underline">
                See the full forecast
              </Link>
            </div>
          ) : (
            <p className="py-4 text-sm text-slate-400">No forecast saved yet. Train a model, then forecast on the Traffic Prediction page.</p>
          )}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Traffic map</h2>
          {data.map_available ? (
            <p className="text-sm text-slate-300">
              Location coordinates are available in this dataset.{' '}
              <Link to="/map" className="text-sky-300 underline">
                Open the map
              </Link>
            </p>
          ) : (
            <p className="text-sm text-slate-400">
              This dataset has no latitude/longitude columns, so no map is drawn — the Traffic Map page explains this instead of inventing locations.
            </p>
          )}
        </Card>
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Accident risk</h2>
          <p className="text-sm text-slate-400">
            {data.accident_label_available
              ? 'An accident label column is mapped in this dataset.'
              : 'No accident label column in this dataset — the Accident Risk page shows an unavailable status rather than fake predictions.'}{' '}
            <Link to="/accident-risk" className="text-sky-300 underline">
              Details
            </Link>
          </p>
        </Card>
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Recent history</h2>
          {data.recent_history?.length ? (
            <ul className="space-y-1 text-sm">
              {data.recent_history.map((r: any, i: number) => (
                <li key={i} className="flex justify-between gap-2">
                  <span className="text-slate-300">{r.label}{r.detail ? ` — ${r.detail}` : ''}</span>
                  <span className="text-xs text-slate-500">{String(r.created_at || '').slice(0, 10)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-slate-400">No reports, chats or agent runs for this dataset yet.</p>
          )}
        </Card>
      </div>
    </div>
  )
}
