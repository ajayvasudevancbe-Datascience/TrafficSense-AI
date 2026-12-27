import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, errorText, fmt } from '../lib/api'
import { axisProps, bandColor, gridStroke, tooltipStyle } from '../lib/chart'
import { useDataset } from '../lib/dataset'
import { Badge, Card, EmptyState, ErrorBox, KpiCard, Loading, PageHeader, Table } from '../components/ui'

export default function AccidentRisk() {
  const { currentId } = useDataset()
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const load = useCallback(() => {
    if (!currentId) return
    setLoading(true)
    setError('')
    api
      .get(`/api/accident-risk/${currentId}`)
      .then(setData)
      .catch((e) => setError(errorText(e)))
      .finally(() => setLoading(false))
  }, [currentId])

  useEffect(() => {
    load()
  }, [load])

  if (!currentId) return <EmptyState title="No dataset loaded yet">Upload a dataset on the Traffic Data Analysis page first.</EmptyState>
  if (loading && !data) return <Loading text="Checking accident labels…" />
  if (error) return <ErrorBox message={error} onRetry={load} />
  if (!data) return null

  if (data.status === 'unavailable') {
    return (
      <div>
        <PageHeader title="Accident risk analysis" subtitle="An accident-risk classifier is trained only when the dataset carries real accident/crash labels." />
        <Card className="border-signal-400/40">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <Badge tone="Medium">Unavailable</Badge>
            <span className="text-sm text-slate-300">No accident-risk model for this dataset</span>
          </div>
          <p className="text-sm text-slate-200">{data.reason}</p>
          <p className="mt-2 text-sm text-slate-400">{data.detail}</p>
          {data.label_column && <p className="mt-2 text-sm text-slate-300">Mapped label: <span className="font-mono">{data.label_column}</span></p>}
          {data.class_distribution?.length > 0 && <div className="mt-2 text-xs text-slate-400">Actual label classes: {data.class_distribution.map((item: any) => `${item.class}: ${item.records}`).join(' · ')}</div>}
          <p className="mt-3 text-sm text-slate-300">{data.statement}</p>
          <p className="mt-3 text-sm text-slate-400">This only limits accident-risk predictions from this dataset. You can still ask TrafficSense AI general road-safety questions; it will identify when current incident information cannot be verified.</p>
          <Link to="/chatbot" className="btn-ghost mt-3 inline-flex">Ask a road-safety question</Link>
          <div className="mt-4 rounded-lg border border-navy-600 bg-navy-900/60 p-3 text-sm text-slate-400">
            To enable this page, upload a dataset with an accident label column (for example <span className="font-mono text-xs">accident</span>, <span className="font-mono text-xs">crash</span> or{' '}
            <span className="font-mono text-xs">incident</span> with at least two classes and enough examples), then map it as the accident label in Traffic Data Analysis.
          </div>
        </Card>
      </div>
    )
  }

  const m = data.metrics || {}
  const cm = data.confusion_matrix || []
  const cats = data.risk_categories || []

  return (
    <div>
      <PageHeader
        title="Accident risk analysis"
        subtitle={`Classifier trained on the label column "${data.label_column}" (${data.rows} labelled rows, chronological-style 75/25 split). These are estimated risk scores — not calibrated accident probabilities.`}
        right={<Badge tone="Low">Model available</Badge>}
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <KpiCard label="Accuracy" value={fmt(m.accuracy, 3)} />
        <KpiCard label="Precision" value={fmt(m.precision, 3)} />
        <KpiCard label="Recall" value={fmt(m.recall, 3)} />
        <KpiCard label="F1" value={fmt(m.f1, 3)} />
        <KpiCard label="ROC AUC" value={m.roc_auc === null ? '—' : fmt(m.roc_auc, 3)} hint={`Brier ${fmt(m.brier_score, 3)}`} />
      </div>

      <Card className="mt-4">
        <h2 className="mb-1 text-sm font-semibold text-slate-200">Label column and class distribution</h2>
        <p className="mb-2 text-xs text-slate-400">Mapped target: <span className="font-mono text-slate-200">{data.label_column}</span> · {data.rows} labelled records.</p>
        <div className="flex flex-wrap gap-2">{(data.class_distribution || []).map((item: any) => <Badge key={item.class} tone="muted">{item.class}: {fmt(item.records, 0)}</Badge>)}</div>
      </Card>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Confusion matrix (holdout)</h2>
          {cm.length ? (
            <Table head={['Actual \\ Predicted', 'Predicted 0', 'Predicted 1']}>
              {cm.map((row: number[], i: number) => (
                <tr key={i}>
                  <td className="td font-mono text-xs">Actual {i}</td>
                  {row.map((v, j) => (
                    <td key={j} className="td">
                      {v}
                    </td>
                  ))}
                </tr>
              ))}
            </Table>
          ) : (
            <p className="text-sm text-slate-400">No confusion matrix available.</p>
          )}
          <p className="mt-2 text-xs text-slate-400">
            Train {data.train_rows} rows · test {data.test_rows} rows · features: {(data.features || []).join(', ')}
          </p>
        </Card>

        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Risk categories on the holdout (estimated)</h2>
          {cats.length ? (
            <>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={cats} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} />
                    <XAxis dataKey="risk" {...axisProps} />
                    <YAxis {...axisProps} width={40} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar isAnimationActive={false} dataKey="records" name="Records" radius={[4, 4, 0, 0]}>
                      {cats.map((c: any) => (
                        <Cell key={c.risk} fill={bandColor[c.risk] || '#4e8fe0'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <p className="mt-1 text-xs text-slate-400">Risk bands from the predicted score: &lt;0.33 Low, &lt;0.66 Medium, above High — estimates, not calibrated probabilities.</p>
            </>
          ) : (
            <p className="text-sm text-slate-400">No risk categories available.</p>
          )}
        </Card>
      </div>

      <Card className="mt-4 border-signal-400/40">
        <p className="text-sm text-slate-300">{data.statement}</p>
      </Card>
    </div>
  )
}
