import { useCallback, useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, errorText, fmt } from '../lib/api'
import { notifyDashboardRefresh } from '../lib/dashboardRefresh'
import { axisProps, bandColor, gridStroke, tooltipStyle } from '../lib/chart'
import { useDataset } from '../lib/dataset'
import { Badge, Card, EmptyState, ErrorBox, KpiCard, Loading, PageHeader, Table } from '../components/ui'

export default function RiskIntelligence() {
  const { currentId, loading: datasetsLoading } = useDataset()
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const load = useCallback(() => {
    if (!currentId) { setData(null); setLoading(false); return }
    setLoading(true); setError('')
    api.get(`/api/risk/${currentId}`).then(setData).catch((e) => setError(errorText(e))).finally(() => setLoading(false))
  }, [currentId])
  useEffect(load, [load])
  const run = async (action: 'train' | 'predict') => {
    setBusy(true); setError('')
    try {
      if (action === 'train') await api.post('/api/risk/train', {})
      else await api.post(`/api/risk/${currentId}/predict`, {})
      load()
      notifyDashboardRefresh()
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  if (datasetsLoading || loading) return <Loading text="Loading traffic risk intelligenceâ€¦" />
  if (!currentId) return <EmptyState title="Load a dataset to begin">Use Traffic Data Analysis to upload traffic records or load the bundled sample.</EmptyState>
  if (error && !data) return <ErrorBox message={error} onRetry={load} />
  const pred = data?.prediction
  const models = (data?.models || []).filter(Boolean)
  const trainingDatasets = data?.training_datasets || []
  const sourceTotals = trainingDatasets.reduce((totals: Record<string, number>, dataset: any) => {
    for (const [source, count] of Object.entries(dataset.record_sources || {})) {
      totals[source] = (totals[source] || 0) + Number(count)
    }
    return totals
  }, {})
  const totalTrainingRows = trainingDatasets.reduce((total: number, dataset: any) => total + Number(dataset.rows || 0), 0)
  const observedRows = Object.entries(sourceTotals).filter(([source]) => source.startsWith('observed')).reduce((total, [, count]) => total + Number(count), 0)
  const syntheticRows = sourceTotals.synthetic || 0
  const curatedRows = sourceTotals.curated || 0
  return <div>
    <PageHeader title="Traffic Risk Intelligence" subtitle="Predicted road risk and congestion are shown separately from observed traffic and accident labels." right={<div className="flex gap-2"><button className="btn-ghost" disabled={busy} onClick={() => void run('train')}>{busy ? 'Workingâ€¦' : 'Train both models'}</button><button className="btn-primary" disabled={busy || models.length < 2} onClick={() => void run('predict')}>Generate predictions</button></div>} />
    {error && <div className="mb-4"><ErrorBox message={error} onRetry={() => setError('')} /></div>}
    <Card className="mb-4">
      <h2 className="mb-2 text-sm font-semibold text-slate-200">Training Data Report</h2>
      <div className="space-y-2 text-sm text-slate-400">
        <p>The risk models use {fmt(trainingDatasets.length, 0)} reference datasets with {fmt(totalTrainingRows, 0)} source rows across traffic, roads, vehicles, incidents, weather, signals, and curated road knowledge.</p>
        <p>This catalog contains {fmt(observedRows, 0)} observed source rows, {fmt(syntheticRows, 0)} synthetic supporting rows, and {fmt(curatedRows, 0)} curated knowledge entries. Synthetic records support model development and are not observed local conditions.</p>
        <ul className="grid gap-1 border-t border-navy-700 pt-2 text-xs sm:grid-cols-2 lg:grid-cols-3">
          {trainingDatasets.map((dataset: any) => <li key={dataset.name}><span className="text-slate-200">{dataset.name}</span>: {fmt(dataset.rows, 0)} rows</li>)}
        </ul>
      </div>
    </Card>
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <KpiCard label="Total predictions" value={fmt(pred?.total_predictions ?? 0, 0)} hint="Latest saved prediction batch" />
      <KpiCard label="High-risk roads" value={fmt(pred?.high_risk_roads ?? 0, 0)} hint="Predicted road-level category" />
      <KpiCard label="Traffic volume alerts" value={fmt(pred?.volume_alerts ?? 0, 0)} hint="Observed volume above training-data threshold" />
      <KpiCard label="Abnormal records" value={fmt(pred?.abnormal_traffic_records ?? 0, 0)} hint="Robust median absolute deviation flag" />
    </div>
    <div className="mt-4 grid gap-4 xl:grid-cols-2">
      <Card><h2 className="mb-3 text-sm font-semibold text-slate-200">Latest Model Performance</h2>{models.length ? models.map((m: any) => <div key={m.model_type} className="mb-4 last:mb-0"><div className="mb-2 flex flex-wrap items-center gap-2"><span className="font-medium text-slate-100">{m.model_name}</span><Badge tone="upload">{m.algorithm}</Badge><span className="text-xs text-slate-500">{m.train_samples} train / {m.test_samples} test Â· {String(m.created_at || '').slice(0, 16).replace('T', ' ')} UTC</span></div><div className="grid grid-cols-4 gap-2 text-center text-xs">{['accuracy', 'precision', 'recall', 'f1'].map((key) => <div key={key} className="rounded-lg bg-navy-900 p-2"><div className="text-slate-500">{key.toUpperCase()}</div><div className="mt-1 text-slate-100">{fmt(m.metrics?.[key], 3)}</div></div>)}</div><div className="mt-2 text-xs text-slate-500">Training source: {m.training_source} Â· features: {(m.features || []).join(', ')}</div><div className="mt-2 overflow-x-auto"><table className="text-xs"><thead><tr><th className="px-2 py-1 text-left text-slate-500">Actual \ Predicted</th>{m.class_labels.map((l: string) => <th className="px-2 py-1 text-slate-400" key={l}>{l}</th>)}</tr></thead><tbody>{m.confusion_matrix.map((row: number[], i: number) => <tr key={i}><th className="px-2 py-1 text-left text-slate-400">{m.class_labels[i]}</th>{row.map((v, j) => <td className="px-2 py-1 text-center text-slate-200" key={j}>{v}</td>)}</tr>)}</tbody></table></div></div>) : <p className="text-sm text-slate-400">No trained risk models yet. Train both models to calculate and save evaluation metrics from the prepared datasets.</p>}</Card>
      <Card><h2 className="mb-3 text-sm font-semibold text-slate-200">Prediction Summary</h2>{pred ? <><p className="mb-2 text-xs text-slate-500">Batch {pred.batch_id} Â· generated {String(pred.created_at || '').slice(0, 16).replace('T', ' ')} UTC Â· stored rows {fmt(pred.historical_prediction_records, 0)}</p><div className="grid gap-4 sm:grid-cols-2">{[['Congestion', pred.congestion_distribution], ['Predicted risk', pred.risk_distribution]].map(([title, rows]: any) => <div key={title}><h3 className="mb-2 text-xs text-slate-400">{title}</h3><div className="h-44"><ResponsiveContainer width="100%" height="100%"><BarChart data={rows} margin={{ top: 4, right: 4, left: -18, bottom: 0 }}><CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} /><XAxis dataKey="band" {...axisProps} /><YAxis {...axisProps} /><Tooltip contentStyle={tooltipStyle} /><Bar dataKey="count" name="Predictions" radius={[4, 4, 0, 0]}>{rows.map((r: any) => <Cell key={r.band} fill={bandColor[r.band]} />)}</Bar></BarChart></ResponsiveContainer></div></div>)}</div></> : <p className="text-sm text-slate-400">No prediction records exist for this dataset. Train models, then generate predictions.</p>}</Card>
    </div>
    <Card className="mt-4"><h2 className="mb-3 text-sm font-semibold text-slate-200">Road-wise Risk Comparison</h2>{pred?.road_comparison?.length ? <Table head={['Road', 'Rows', 'Mean risk score', 'Predicted risk', 'Congestion', 'High risk rows', 'Mean observed volume']}>
      {pred.road_comparison.map((r: any) => <tr key={r.road_name}><td className="td">{r.road_name}</td><td className="td">{r.records}</td><td className="td">{fmt(r.mean_risk_score)}</td><td className="td"><Badge tone={r.predicted_risk}>{r.predicted_risk}</Badge></td><td className="td"><Badge tone={r.predicted_congestion}>{r.predicted_congestion}</Badge></td><td className="td">{r.high_risk_records}</td><td className="td">{fmt(r.mean_observed_volume)}</td></tr>)}
    </Table> : <p className="text-sm text-slate-400">Generate a prediction batch to compare roads.</p>}</Card>
    <div className="mt-4 grid gap-4 lg:grid-cols-2"><Card><h2 className="mb-2 text-sm font-semibold text-slate-200">Observed Accident Analysis</h2>{data?.actual_accidents?.status === 'observed' ? <><p className="mb-2 text-xs text-slate-400">Observed label: {data.actual_accidents.label_column} Â· {data.actual_accidents.records} labeled rows</p>{data.actual_accidents.distribution.map((x: any) => <div className="text-sm text-slate-300" key={x.class}>{x.class}: {x.records}</div>)}</> : <p className="text-sm text-slate-400">{data?.actual_accidents?.note}</p>}</Card><Card><h2 className="mb-2 text-sm font-semibold text-slate-200">Interpretation</h2><p className="text-sm text-slate-400">The 0â€“100 score is an expected class-weight score from the road risk classifier. It is a model estimate, not an observed accident count or calibrated probability. Congestion is model-predicted; the observed volume remains a separate field in each record.</p></Card></div>
    {pred?.records?.length > 0 && <Card className="mt-4"><h2 className="mb-3 text-sm font-semibold text-slate-200">Prediction Records (first 100)</h2><Table head={['Road', 'Timestamp', 'Observed volume', 'Observed band', 'Predicted congestion', 'Predicted risk', 'Score', 'Alert', 'Abnormal']}>
      {pred.records.map((r: any, i: number) => <tr key={`${r.road_name}-${r.timestamp}-${i}`}><td className="td">{r.road_name}</td><td className="td">{String(r.timestamp || '').slice(0, 16)}</td><td className="td">{fmt(r.actual_volume)}</td><td className="td">{r.actual_congestion || 'â€”'}</td><td className="td">{r.predicted_congestion}</td><td className="td">{r.predicted_risk}</td><td className="td">{r.road_risk_score}</td><td className="td">{r.volume_alert ? 'Yes' : 'No'}</td><td className="td">{r.abnormal_traffic ? 'Yes' : 'No'}</td></tr>)}
    </Table></Card>}
  </div>
}
