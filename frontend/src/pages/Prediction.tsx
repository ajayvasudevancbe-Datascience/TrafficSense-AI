import { useCallback, useEffect, useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, errorText, fmt } from '../lib/api'
import { axisProps, gridStroke, palette, tooltipStyle } from '../lib/chart'
import { useDataset } from '../lib/dataset'
import { Badge, Card, EmptyState, ErrorBox, KpiCard, Loading, PageHeader, Table } from '../components/ui'

const HORIZONS = ['hourly', 'daily', 'weekly'] as const
type Horizon = (typeof HORIZONS)[number]

export default function Prediction() {
  const { currentId } = useDataset()
  const [horizons, setHorizons] = useState<any>(null)
  const [horizon, setHorizon] = useState<Horizon>('hourly')
  const [models, setModels] = useState<any[]>([])
  const [forecasts, setForecasts] = useState<any[]>([])
  const [trainResult, setTrainResult] = useState<any>(null)
  const [forecast, setForecast] = useState<any>(null)
  const [periods, setPeriods] = useState(24)
  const [loading, setLoading] = useState(false)
  const [training, setTraining] = useState(false)
  const [forecasting, setForecasting] = useState(false)
  const [error, setError] = useState('')

  const loadMeta = useCallback(() => {
    if (!currentId) return
    setLoading(true)
    setError('')
    Promise.all([api.get(`/api/predict/horizons/${currentId}`), api.get(`/api/predict/models/${currentId}`), api.get(`/api/predict/forecasts/${currentId}`)])
      .then(([h, m, f]) => {
        setHorizons(h)
        setModels(m.models)
        setForecasts(f.forecasts)
        const supported: string[] = h.supported || []
        if (!supported.includes(horizon) && supported.length) setHorizon(supported[0] as Horizon)
      })
      .catch((e) => setError(errorText(e)))
      .finally(() => setLoading(false))
  }, [currentId, horizon])

  useEffect(() => {
    setTrainResult(null)
    setForecast(null)
  }, [currentId])

  useEffect(() => {
    loadMeta()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentId])

  const horizonModels = useMemo(() => models.filter((m) => m.horizon === horizon), [models, horizon])
  const latestBest = useMemo(() => horizonModels.find((m) => m.is_best && m.has_artifact), [horizonModels])

  const train = async () => {
    if (!currentId) return
    setTraining(true)
    setError('')
    try {
      const res = await api.post('/api/predict/train', { dataset_id: currentId, horizon })
      setTrainResult(res)
      setForecast(null)
      loadMeta()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setTraining(false)
    }
  }

  const runForecast = async () => {
    if (!latestBest) {
      setError('Train a model for this horizon first — the best model is saved and used for forecasting.')
      return
    }
    setForecasting(true)
    setError('')
    try {
      const res = await api.post('/api/predict/forecast', { model_run_id: latestBest.id, periods })
      setForecast(res)
      loadMeta()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setForecasting(false)
    }
  }

  if (!currentId)
    return (
      <EmptyState title="No dataset loaded yet">
        Upload a dataset on the Traffic Data Analysis page first.
      </EmptyState>
    )
  if (loading && !horizons) return <Loading text="Checking dataset…" />

  const supported: string[] = horizons?.supported || []
  const detail = horizons?.detail || {}
  const activeDetail = detail[horizon]

  const comparison = trainResult
    ? [
        ...trainResult.results.map((r: any) => ({ ...r, label: r.model })),
        { ...trainResult.baseline, model: 'Naive baseline', label: 'Naive baseline', is_best: false },
      ]
    : []

  const actualPredicted = trainResult
    ? trainResult.actual.map((a: number, i: number) => ({ i, actual: a, predicted: trainResult.predicted[i] }))
    : []

  const forecastChart = (forecast?.points || forecasts[0]?.points || []).map((p: any) => ({
    timestamp: String(p.timestamp).slice(5, 16),
    predicted_volume: p.predicted_volume,
  }))

  return (
    <div>
      <PageHeader
        title="Traffic volume prediction"
        subtitle="Models are trained on a chronological split (the most recent 20% is held out), compared with a naive lag baseline, and scored with MAE, MSE, RMSE and R². Forecasts are point estimates — no confidence figure is shown unless a method justifies one."
      />

      {error && (
        <div className="mb-3">
          <ErrorBox message={error} onRetry={loadMeta} />
        </div>
      )}

      <Card className="mb-4">
        <div className="flex flex-wrap items-center gap-3">
          <span className="label">Forecast horizon</span>
          <div className="flex flex-wrap gap-1">
            {HORIZONS.map((h) => {
              const ok = supported.includes(h)
              return (
                <button
                  key={h}
                  onClick={() => ok && setHorizon(h)}
                  disabled={!ok}
                  title={ok ? undefined : detail[h]?.reason}
                  className={`btn ${horizon === h ? 'bg-sky-400 text-navy-950' : 'border border-navy-600 bg-navy-800 text-slate-200'} capitalize disabled:opacity-40`}
                >
                  {h}
                </button>
              )
            })}
          </div>
          <button className="btn-primary" onClick={train} disabled={training || !supported.includes(horizon)}>
            {training ? 'Training models…' : `Train & compare models (${horizon})`}
          </button>
        </div>
        {activeDetail && (
          <p className="mt-2 text-xs text-slate-400">
            {activeDetail.supported
              ? `${fmt(activeDetail.points, 0)} ${horizon} points in the series (minimum ${activeDetail.min_required}).`
              : `Not supported: ${activeDetail.reason}`}
          </p>
        )}
        {supported.length < 3 && (
          <p className="mt-1 text-xs text-slate-500">
            Horizons switch on only when the timestamps and length of the series support them.
          </p>
        )}
      </Card>

      {trainResult && (
        <div className="mb-4 space-y-4">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <KpiCard label="Best model" value={trainResult.best_model} hint={`horizon: ${trainResult.horizon}`} />
            <KpiCard label="RMSE (holdout)" value={fmt(trainResult.best_metrics.rmse)} hint={`baseline ${fmt(trainResult.baseline.rmse)}`} />
            <KpiCard label="MAE (holdout)" value={fmt(trainResult.best_metrics.mae)} />
            <KpiCard label="R² (holdout)" value={fmt(trainResult.best_metrics.r2, 3)} hint={`n train ${trainResult.train_rows} · n test ${trainResult.test_rows}`} />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <div className="mb-2 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-200">Model comparison</h2>
                <Badge tone={trainResult.beats_baseline ? 'Low' : 'Medium'}>{trainResult.beats_baseline ? 'Beats the baseline' : 'Does not beat the baseline'}</Badge>
              </div>
              <Table head={['Model', 'MAE', 'MSE', 'RMSE', 'R²']}>
                {comparison.map((r: any) => (
                  <tr key={r.label} className={r.is_best ? 'bg-sky-400/10' : ''}>
                    <td className="td">
                      {r.label} {r.is_best && <Badge tone="info">best</Badge>} {r.model === 'Naive baseline' && <Badge>baseline</Badge>}
                    </td>
                    <td className="td">{fmt(r.mae)}</td>
                    <td className="td">{fmt(r.mse, 1)}</td>
                    <td className="td">{fmt(r.rmse)}</td>
                    <td className="td">{fmt(r.r2, 3)}</td>
                  </tr>
                ))}
              </Table>
              <p className="mt-2 text-xs text-slate-400">Features: {trainResult.features.join(', ')}. All lag features come only from past values.</p>
            </Card>

            <Card>
              <h2 className="mb-2 text-sm font-semibold text-slate-200">RMSE by model</h2>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={comparison} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} />
                    <XAxis dataKey="label" {...axisProps} tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis {...axisProps} width={56} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar isAnimationActive={false} dataKey="rmse" name="RMSE" radius={[4, 4, 0, 0]}>
                      {comparison.map((r: any, i: number) => (
                        <Cell key={i} fill={r.is_best ? palette[1] : r.model === 'Naive baseline' ? '#64748b' : palette[0]} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          <Card>
            <h2 className="mb-2 text-sm font-semibold text-slate-200">Actual vs predicted (holdout, best model: {trainResult.best_model})</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={actualPredicted} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} />
                  <XAxis dataKey="i" {...axisProps} minTickGap={40} tickFormatter={(v) => String(trainResult.test_index[v] || '').slice(5, 16)} />
                  <YAxis {...axisProps} width={56} />
                  <Tooltip contentStyle={tooltipStyle} labelFormatter={(v) => String(trainResult.test_index[Number(v)] || '')} />
                  <Legend />
                  <Line isAnimationActive={false} type="monotone" dataKey="actual" name="Actual" stroke={palette[0]} dot={false} strokeWidth={2} />
                  <Line isAnimationActive={false} type="monotone" dataKey="predicted" name="Predicted" stroke={palette[1]} dot={false} strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </div>
      )}

      <Card className="mb-4">
        <h2 className="mb-2 text-sm font-semibold text-slate-200">Forecast the future ({horizon})</h2>
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label className="label" htmlFor="periods">
              Points to forecast
            </label>
            <input id="periods" type="number" min={1} max={720} className="input mt-1 w-28" value={periods} onChange={(e) => setPeriods(Math.max(1, Math.min(720, Number(e.target.value) || 1)))} />
          </div>
          <button className="btn-primary" onClick={runForecast} disabled={forecasting || !latestBest}>
            {forecasting ? 'Forecasting…' : 'Forecast'}
          </button>
          <div className="text-xs text-slate-400">
            {latestBest ? (
              <>
                Uses the saved best model for {horizon}: <span className="text-slate-200">{latestBest.model_name}</span> (run #{latestBest.id})
              </>
            ) : (
              <>No saved model for {horizon} yet — train one above.</>
            )}
          </div>
        </div>
        {forecastChart.length > 0 && (
          <div className="mt-4">
            <div className="mb-1 text-xs text-slate-400">
              {forecast ? `Forecast #${forecast.prediction_id} · ${forecast.periods} points · saved to history` : `Latest saved forecast (${forecasts[0]?.horizon} · ${forecasts[0]?.periods} points)`}
            </div>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={forecastChart} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} />
                  <XAxis dataKey="timestamp" {...axisProps} minTickGap={30} />
                  <YAxis {...axisProps} width={56} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Line isAnimationActive={false} type="monotone" dataKey="predicted_volume" name="Predicted volume" stroke={palette[2]} strokeWidth={2} dot={{ r: 2 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
        <p className="mt-2 text-xs text-slate-500">Forecast values are model estimates for the next {horizon} steps, produced recursively from the saved model's own lag history.</p>
      </Card>

      <Card>
        <h2 className="mb-2 text-sm font-semibold text-slate-200">Saved models for this dataset</h2>
        {models.length === 0 ? (
          <p className="text-sm text-slate-400">No models saved yet. Training saves the best model's file and its metadata row in SQLite.</p>
        ) : (
          <Table head={['Run', 'Horizon', 'Model', 'RMSE', 'R²', 'Saved file', 'Trained (UTC)']}>
            {models.slice(0, 30).map((m) => (
              <tr key={m.id} className={m.is_best ? 'bg-sky-400/10' : ''}>
                <td className="td">#{m.id}</td>
                <td className="td capitalize">{m.horizon}</td>
                <td className="td">
                  {m.model_name} {m.is_best && <Badge tone="info">best</Badge>} {m.is_baseline && <Badge>baseline</Badge>}
                </td>
                <td className="td">{fmt(m.metrics?.rmse)}</td>
                <td className="td">{fmt(m.metrics?.r2, 3)}</td>
                <td className="td">{m.has_artifact ? 'yes' : '—'}</td>
                <td className="td text-xs text-slate-400">{String(m.created_at || '').slice(0, 16).replace('T', ' ')}</td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </div>
  )
}
