import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CircleMarker, MapContainer, Popup, TileLayer } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { api, errorText, fmt, pct } from '../lib/api'
import { subscribeDashboardRefresh } from '../lib/dashboardRefresh'
import { axisProps, bandColor, gridStroke, tooltipStyle } from '../lib/chart'
import { useDataset } from '../lib/dataset'
import { Badge, Card, EmptyState, ErrorBox, KpiCard, Loading, PageHeader, Table } from '../components/ui'

export default function Dashboard() {
  const { currentId, loading: datasetsLoading } = useDataset()
  const [data, setData] = useState<any>(null)
  const [period, setPeriod] = useState<'daily' | 'weekly' | 'monthly'>('daily')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [question, setQuestion] = useState('')
  const [explanation, setExplanation] = useState('')
  const [asking, setAsking] = useState(false)
  const explanationRequest = useRef(0)
  const dashboardRequest = useRef(0)
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)

  const load = useCallback((silent = false) => {
    if (!currentId) {
      setData(null)
      setLoading(false)
      return
    }
    const requestId = ++dashboardRequest.current
    if (!silent) {
      setLoading(true)
      setData(null)
      setError('')
    }
    api
      .get(`/api/dashboard/${currentId}?period=${period}`)
      .then((result) => {
        if (requestId !== dashboardRequest.current) return
        setData(result)
        setLastUpdated(new Date())
        setError('')
      })
      .catch((e) => {
        if (requestId === dashboardRequest.current && !silent) setError(errorText(e))
      })
      .finally(() => {
        if (requestId === dashboardRequest.current && !silent) setLoading(false)
      })
  }, [currentId, period])

  useEffect(() => {
    load()
    const timer = window.setInterval(() => load(true), 30_000)
    const refreshWhenVisible = () => {
      if (document.visibilityState === 'visible') load(true)
    }
    window.addEventListener('focus', refreshWhenVisible)
    document.addEventListener('visibilitychange', refreshWhenVisible)
    const unsubscribeRefresh = subscribeDashboardRefresh(() => load(true))
    return () => {
      window.clearInterval(timer)
      window.removeEventListener('focus', refreshWhenVisible)
      document.removeEventListener('visibilitychange', refreshWhenVisible)
      unsubscribeRefresh()
      dashboardRequest.current += 1
    }
  }, [load])

  useEffect(() => {
    explanationRequest.current += 1
    setQuestion('')
    setExplanation('')
    setAsking(false)
  }, [currentId])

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
  const askDashboard = async (text = question) => {
    if (!currentId || !text.trim() || asking) return
    const requestId = ++explanationRequest.current
    const datasetId = currentId
    setQuestion(text)
    setAsking(true)
    setExplanation('')
    try {
      const response = await api.post('/api/chat', { dataset_id: datasetId, message: text.trim() })
      if (requestId === explanationRequest.current) setExplanation(response.answer)
    } catch (e) {
      if (requestId === explanationRequest.current) setExplanation(errorText(e))
    } finally {
      if (requestId === explanationRequest.current) setAsking(false)
    }
  }

  return (
    <div>
      <PageHeader
        title="Smart city dashboard"
        subtitle={`Every value below is computed from the loaded dataset: ${data.dataset.name}.${data.dataset.is_sample ? ' This is the bundled synthetic sample data, not live traffic.' : ''}`}
        right={<div className="flex flex-wrap items-center justify-end gap-2"><span className="text-[11px] text-slate-500">Updated {lastUpdated?.toLocaleTimeString() || 'just now'} · auto refresh 30s</span><button className="btn-ghost py-1 text-xs" onClick={() => load()} disabled={loading}>Refresh</button>{data.dataset.is_sample ? <Badge tone="sample">Sample data</Badge> : <Badge tone="upload">Uploaded dataset</Badge>}</div>}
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

      <Card className="mt-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-200">Dataset map view</h2>
            <p className="mt-1 text-xs text-slate-400">Mapped locations from {data.dataset.name}; this view does not show live traffic.</p>
          </div>
          {data.map_view?.available && <Badge tone="upload">{fmt(data.map_view.coordinate_records, 0)} coordinate records</Badge>}
        </div>
        {data.map_view?.available && data.map_view.points?.length ? (
          <div className="h-80 overflow-hidden rounded-lg border border-navy-600">
            <MapContainer center={[data.map_view.center.latitude, data.map_view.center.longitude]} zoom={10} scrollWheelZoom={false} className="h-full w-full">
              <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
              {data.map_view.points.map((point: any, index: number) => (
                <CircleMarker key={`${point.latitude}-${point.longitude}-${index}`} center={[point.latitude, point.longitude]} radius={7} pathOptions={{ color: '#7dd3fc', fillColor: '#38bdf8', fillOpacity: 0.78, weight: 1 }}>
                  <Popup>
                    <strong>{point.location}</strong><br />
                    Records at point: {fmt(point.records, 0)}<br />
                    {point.mean_volume !== null && point.mean_volume !== undefined ? `Mean traffic volume: ${fmt(point.mean_volume)}` : 'Traffic volume unavailable'}
                  </Popup>
                </CircleMarker>
              ))}
            </MapContainer>
          </div>
        ) : <p className="py-6 text-sm text-slate-400">{data.map_view?.reason || 'Map points are unavailable for this dataset.'} Use Traffic Data Analysis to map latitude and longitude columns.</p>}
      </Card>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-200">Average traffic volume over time</h2>
            <div className="flex items-center gap-2">
              <select aria-label="Trend aggregation" className="input w-auto py-1 text-xs" value={period} onChange={(event) => setPeriod(event.target.value as typeof period)}>
                <option value="daily">Daily mean</option>
                <option value="weekly">Weekly mean</option>
                <option value="monthly">Monthly mean</option>
              </select>
              <span className="hidden text-xs text-slate-400 sm:inline">{data.time_range ? `${data.time_range.start?.slice(0, 10)} → ${data.time_range.end?.slice(0, 10)}` : ''}</span>
            </div>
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
            <p className="py-8 text-sm text-slate-400">{data.trend_message || 'No valid timestamp and traffic volume rows are available for this trend.'}</p>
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
                {cong.distribution.map((row: any) => <div key={row.band}>{row.band}: {fmt(row.count, 0)} records ({pct(row.pct)})</div>)}
                <div>Thresholds use this dataset's traffic-volume percentiles ({fmt(cong.thresholds.low_pct, 0)}th and {fmt(cong.thresholds.high_pct, 0)}th). Change them in <Link className="text-sky-300 underline" to="/settings">Settings</Link>.</div>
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
          {data.latest_model ? (
            <>
              <div className="mb-2 text-xs text-slate-400">{data.latest_model.dataset_name} · {data.latest_model.horizon} · trained {String(data.latest_model.created_at || '').slice(0, 16).replace('T', ' ')} UTC</div>
              <Table head={['Model', 'MAE', 'RMSE', 'R²', 'Result']}>
                {(data.latest_model.comparison || []).map((m: any) => (
                  <tr key={`${m.model_name}-${m.is_baseline}`} className={m.is_best ? 'bg-sky-400/10' : ''}>
                    <td className="td">{m.model_name}</td>
                    <td className="td">{fmt(m.metrics.mae)}</td>
                    <td className="td">{fmt(m.metrics.rmse)}</td>
                    <td className="td">{fmt(m.metrics.r2, 3)}</td>
                    <td className="td">{m.is_baseline ? 'Naive baseline' : m.is_best ? 'Best model' : m.metrics.beats_baseline ? 'Beats baseline' : 'Below baseline'}</td>
                  </tr>
                ))}
              </Table>
            </>
          ) : (
            <p className="py-4 text-sm text-slate-400">
              No model has been trained on this dataset yet. Open <Link to="/prediction" className="text-sky-300 underline">Traffic Prediction</Link> to train and compare models.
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
              <div className="text-xs text-slate-400">Model: {data.prediction.model_name || 'Unavailable'} · generated {String(data.prediction.created_at || '').slice(0, 16).replace('T', ' ')} UTC</div>
              <table className="w-full text-xs">
                <tbody>
                  {(data.prediction.first || []).slice(0, 5).map((p: any, i: number) => (
                    <tr key={i} className="border-b border-navy-700 last:border-0">
                      <td className="py-1 pr-2 font-mono text-slate-400">{String(p.timestamp).slice(0, 16)}</td>
                      <td className="py-1 text-right text-slate-200">{fmt(p.predicted_volume)} {p.congestion && <Badge tone={p.congestion}>{p.congestion}</Badge>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Link to="/prediction" className="text-xs text-sky-300 underline">
                See the full forecast
              </Link>
            </div>
          ) : (
            <p className="py-4 text-sm text-slate-400">No forecast is available yet. Train a model and generate a forecast on the <Link to="/prediction" className="text-sky-300 underline">Traffic Prediction</Link> page.</p>
          )}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 text-sm font-semibold text-slate-200">Dashboard features report</h2>
          <ol className="list-inside list-decimal space-y-2 text-sm text-slate-400">
            <li>Summarizes the selected dataset and traffic record coverage.</li>
            <li>Shows average, minimum, and maximum traffic volume.</li>
            <li>Highlights the location with the highest average traffic.</li>
            <li>Displays traffic volume trends by day, week, or month.</li>
            <li>Reports congestion status, saved forecasts, and recent activity.</li>
          </ol>
        </Card>
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Recent history</h2>
          {data.recent_history?.length ? (
            <ul className="space-y-1 text-sm">
              {data.recent_history.map((r: any, i: number) => (
                <li key={i} className="flex justify-between gap-2">
                  <span className="text-slate-300">{r.kind === 'model_training' || r.kind === 'prediction' ? <Link to="/prediction" className="text-sky-300 underline">{r.label}</Link> : r.kind === 'accident_risk' ? <Link to="/accident-risk" className="text-sky-300 underline">{r.label}</Link> : r.kind === 'analysis' || r.kind === 'dataset_upload' ? <Link to="/data" className="text-sky-300 underline">{r.label}</Link> : r.kind === 'report' ? <Link to="/reports" className="text-sky-300 underline">{r.label}</Link> : r.kind === 'chat' ? <Link to="/chatbot" className="text-sky-300 underline">{r.label}</Link> : r.label}{r.detail ? ` — ${r.detail}` : ''}</span>
                  <span className="whitespace-nowrap text-xs text-slate-500">{String(r.created_at || '').slice(0, 16).replace('T', ' ')}</span>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-slate-400">No activity has been recorded for this dataset yet.</p>}
        </Card>
      </div>
      <Card className="mt-4">
        <h2 className="mb-2 text-sm font-semibold text-slate-200">Accident Risk Analysis</h2>
        {data.risk_intelligence?.actual_accidents?.status === 'observed' ? (
          <div className="space-y-2 text-sm text-slate-400">
            <p>Dataset evidence comes from the mapped column <span className="font-medium text-slate-200">{data.risk_intelligence.actual_accidents.label_column}</span>. It contains {fmt(data.risk_intelligence.actual_accidents.records, 0)} labeled records.</p>
            <p>{(data.risk_intelligence.actual_accidents.distribution || []).map((item: any) => `${item.class}: ${fmt(item.records, 0)}`).join(' · ')}</p>
            <p className="text-xs text-slate-500">{data.risk_intelligence.actual_accidents.note}</p>
          </div>
        ) : (
          <p className="text-sm text-slate-400">{data.risk_intelligence?.actual_accidents?.note || 'This dataset has no mapped accident label, so observed accident analysis is unavailable.'}</p>
        )}
      </Card>
      <Card className="mt-4">
        <h2 className="mb-2 text-sm font-semibold text-slate-200">Traffic Risk Intelligence Report</h2>
        {data.risk_intelligence?.prediction ? (() => {
          const risk = data.risk_intelligence.prediction
          const bands = (risk.risk_distribution || []).map((item: any) => `${item.band}: ${fmt(item.count, 0)}`).join(' · ')
          return <div className="space-y-2 text-sm text-slate-400">
            <p>The latest saved prediction for <span className="font-medium text-slate-200">{data.dataset.name}</span> covers {fmt(risk.total_predictions, 0)} dataset records. Predicted road risk levels: {bands || 'unavailable'}.</p>
            <p>It identifies {fmt(risk.high_risk_roads, 0)} high-risk roads, {fmt(risk.volume_alerts, 0)} traffic-volume alerts, and {fmt(risk.abnormal_traffic_records, 0)} abnormal records.</p>
            <p className="text-xs text-slate-500">Prediction generated {String(risk.created_at || '').slice(0, 16).replace('T', ' ')} UTC. These are model estimates, not observed accident counts.</p>
          </div>
        })() : <p className="text-sm text-slate-400">{(data.risk_intelligence?.models || []).filter(Boolean).length ? 'Risk models are available, but no prediction has been saved for this dataset yet. Generate predictions to create a dataset-based report.' : 'No risk model results are available yet. Train the models and generate a prediction to report risk for this dataset.'}</p>}
        <Link to="/risk-intelligence" className="mt-2 inline-block text-xs text-sky-300 underline">Open Traffic Risk Intelligence</Link>
      </Card>
      <Card className="mt-4">
        <h2 className="mb-1 text-sm font-semibold text-slate-200">Ask about this dashboard</h2>
        <p className="mb-3 text-xs text-slate-400">Answers use the selected dataset's calculated values, mapped columns, saved models, and forecasts.</p>
        <div className="mb-3 flex flex-wrap gap-2">
          {['What is the average daily traffic volume?', 'Which congestion category has the most records?', 'Why is the time trend unavailable?', 'Has a model been trained and what is the latest forecast?', 'Does this dataset contain accident labels?'].map((prompt) => (
            <button key={prompt} className="btn-ghost text-xs" disabled={asking} onClick={() => askDashboard(prompt)}>{prompt}</button>
          ))}
        </div>
        <form className="flex flex-wrap gap-2" onSubmit={(event) => { event.preventDefault(); void askDashboard() }}>
          <input className="input min-w-56 flex-1" value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask a question about these results" />
          <button className="btn-primary" type="submit" disabled={asking || !question.trim()}>{asking ? 'Asking…' : 'Ask TrafficSense AI'}</button>
        </form>
        {explanation && <div className="mt-3 whitespace-pre-wrap rounded-lg border border-navy-600 bg-navy-900/60 p-3 text-sm text-slate-200">{explanation}</div>}
      </Card>
    </div>
  )
}
