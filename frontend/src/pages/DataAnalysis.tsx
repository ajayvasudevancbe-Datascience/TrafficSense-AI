import { useCallback, useEffect, useRef, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, errorText, fmt, pct } from '../lib/api'
import { axisProps, gridStroke, palette, tooltipStyle } from '../lib/chart'
import { useDataset } from '../lib/dataset'
import { Badge, Card, EmptyState, ErrorBox, KpiCard, Loading, PageHeader, Stat, Table } from '../components/ui'

const MAP_FIELDS: { key: string; label: string; hint: string }[] = [
  { key: 'timestamp', label: 'Timestamp column', hint: 'drives time trends and forecasting' },
  { key: 'target', label: 'Traffic volume column (target)', hint: 'the numeric measure that is analysed and predicted' },
  { key: 'location', label: 'Location column', hint: 'used for location analysis and the map table' },
  { key: 'latitude', label: 'Latitude column', hint: 'needed to draw map points' },
  { key: 'longitude', label: 'Longitude column', hint: 'needed to draw map points' },
  { key: 'vehicle_type', label: 'Vehicle type column', hint: 'describes the vehicle category when available' },
  { key: 'speed', label: 'Speed column', hint: 'numeric vehicle speed when available' },
  { key: 'congestion_level', label: 'Congestion level column', hint: 'an existing category from the source data' },
  { key: 'accident_label', label: 'Accident label column', hint: 'only if the dataset has real crash labels' },
]

export default function DataAnalysis() {
  const { currentId, current, refresh } = useDataset()
  const [dataset, setDataset] = useState<any>(null)
  const [eda, setEda] = useState<any>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [uploadMsg, setUploadMsg] = useState('')
  const [uploadError, setUploadError] = useState('')
  const [mappingDraft, setMappingDraft] = useState<Record<string, string | null>>({})
  const [saving, setSaving] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  const load = useCallback(() => {
    if (!currentId) {
      setDataset(null)
      setEda(null)
      return
    }
    setLoading(true)
    setError('')
    Promise.all([api.get(`/api/datasets/${currentId}`), api.get(`/api/eda/${currentId}`)])
      .then(([d, e]) => {
        setDataset({ ...d.dataset, preview: d.preview, validation: d.validation })
        setEda(e)
        setMappingDraft({
          timestamp: d.dataset.mapping.timestamp ?? null,
          target: d.dataset.mapping.target ?? null,
          location: d.dataset.mapping.location ?? null,
          latitude: d.dataset.mapping.latitude ?? null,
          longitude: d.dataset.mapping.longitude ?? null,
          vehicle_type: d.dataset.mapping.vehicle_type ?? null,
          speed: d.dataset.mapping.speed ?? null,
          congestion_level: d.dataset.mapping.congestion_level ?? null,
          accident_label: d.dataset.mapping.accident_label ?? null,
        })
      })
      .catch((e) => setError(errorText(e)))
      .finally(() => setLoading(false))
  }, [currentId])

  useEffect(() => {
    load()
    setUploadMsg('')
    setUploadError('')
  }, [load])

  const onUpload = async (file: File | undefined) => {
    if (!file) return
    setUploadError('')
    setUploadMsg('')
    try {
      const res = await api.upload('/api/datasets/upload', file)
      setUploadMsg(`Uploaded ${res.dataset.name} — ${res.dataset.rows.toLocaleString()} rows detected.`)
      await refresh()
    } catch (e) {
      setUploadError(errorText(e))
    } finally {
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  const loadSample = async () => {
    try {
      await api.post('/api/datasets/sample')
      setUploadMsg('Sample dataset loaded (synthetic sample data, not live traffic).')
      await refresh()
    } catch (e) {
      setUploadError(errorText(e))
    }
  }

  const saveMapping = async () => {
    if (!currentId) return
    setSaving(true)
    setError('')
    try {
      await api.patch(`/api/datasets/${currentId}/mapping`, mappingDraft)
      await refresh()
      load()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setSaving(false)
    }
  }

  const columns: string[] = dataset?.columns || []

  return (
    <div>
      <PageHeader
        title="Traffic data analysis"
        subtitle="Upload a CSV, Excel or JSON dataset, check how columns map, preview the rows and read the automated EDA report. Everything below is computed on the dataset you choose."
      />

      <Card className="mb-4">
        <div className="flex flex-wrap items-center gap-3">
          <input ref={fileRef} type="file" accept=".csv,.xlsx,.xls,.json" className="hidden" onChange={(e) => onUpload(e.target.files?.[0])} />
          <button className="btn-primary" onClick={() => fileRef.current?.click()}>
            Upload dataset (CSV / Excel / JSON)
          </button>
          <button className="btn-ghost" onClick={loadSample}>
            Load bundled sample dataset
          </button>
          <span className="text-xs text-slate-400">Columns are detected automatically and you can correct the mapping below.</span>
        </div>
        {uploadMsg && <div className="mt-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-200">{uploadMsg}</div>}
        {uploadError && <div className="mt-3 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">{uploadError}</div>}
      </Card>

      {!currentId && (
        <EmptyState title="No dataset loaded yet">
          Upload a CSV, Excel or JSON traffic dataset above, or load the bundled sample dataset to try the app.
        </EmptyState>
      )}
      {loading && <Loading text="Loading dataset…" />}
      {error && <ErrorBox message={error} onRetry={load} />}

      {dataset && !loading && (
        <>
          <div className="mb-4 grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <div className="mb-3 flex flex-wrap items-center gap-2">
                <h2 className="text-sm font-semibold text-slate-200">{dataset.name}</h2>
                {dataset.source === 'sample' ? <Badge tone="sample">Sample data — synthetic</Badge> : <Badge tone="upload">Uploaded</Badge>}
              </div>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <Stat label="Rows" value={fmt(dataset.rows, 0)} />
                <Stat label="Columns" value={fmt(columns.length, 0)} />
                <Stat label="Duplicate rows" value={fmt(dataset.profile?.duplicates, 0)} />
                <Stat label="Missing cells" value={fmt(Object.values(dataset.profile?.missing || {}).reduce((a: number, m: any) => a + (m.count || 0), 0), 0)} />
              </div>
              <div className="mt-3 text-xs text-slate-400">
                Uploaded: {String(dataset.uploaded_at || '').slice(0, 19).replace('T', ' ')} UTC · columns: {columns.join(', ')}
              </div>
            </Card>

            <Card>
              <h2 className="mb-2 text-sm font-semibold text-slate-200">Column mapping</h2>
              <p className="mb-3 text-xs text-slate-400">Detected automatically — change a select and save if a column was misread.</p>
              <div className="space-y-2">
                {MAP_FIELDS.map((f) => (
                  <div key={f.key}>
                    <label className="label" htmlFor={`map-${f.key}`}>
                      {f.label}
                    </label>
                    <select
                      id={`map-${f.key}`}
                      className="input mt-0.5"
                      value={mappingDraft[f.key] ?? ''}
                      onChange={(e) => setMappingDraft((m) => ({ ...m, [f.key]: e.target.value || null }))}
                    >
                      <option value="">(none)</option>
                      {columns.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                    <div className="mt-0.5 text-[11px] text-slate-500">{f.hint}</div>
                  </div>
                ))}
              </div>
              <button className="btn-primary mt-3 w-full" onClick={saveMapping} disabled={saving}>
                {saving ? 'Saving…' : 'Save mapping'}
              </button>
            </Card>
          </div>

          <Card className="mb-4">
            <h2 className="mb-2 text-sm font-semibold text-slate-200">Dataset preview (first rows)</h2>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] border-collapse text-xs">
                <thead>
                  <tr className="border-b border-navy-600">
                    {(dataset.preview?.columns || []).map((c: string) => (
                      <th key={c} className="th py-1.5">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-700">
                  <PreviewRows rows={dataset.preview?.rows || []} columns={dataset.preview?.columns || []} />
                </tbody>
              </table>
            </div>
          </Card>

          {eda && <EdaReport eda={eda} />}
        </>
      )}
    </div>
  )
}

function PreviewRows({ rows, columns }: { rows: any[]; columns: string[] }) {
  return (
    <>
      {rows.map((r, i) => (
        <tr key={i}>
          {columns.map((c) => (
            <td key={c} className="td whitespace-nowrap py-1.5 text-xs">
              {r[c] === null || r[c] === undefined ? <span className="text-slate-600">—</span> : String(r[c]).slice(0, 40)}
            </td>
          ))}
        </tr>
      ))}
    </>
  )
}

function EdaReport({ eda }: { eda: any }) {
  const t = eda.target || {}
  const missingRows = Object.entries(eda.missing || {}).filter(([, m]: any) => m.count > 0) as [string, any][]
  const outliers = Object.entries(eda.outliers || {}) as [string, any][]
  const pairs = eda.correlations?.top_pairs || []
  const hourly = eda.time?.hourly_profile || []
  const weekday = eda.time?.weekday_profile || []

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Mean traffic volume" value={fmt(t.mean)} hint={t.column ? `column: ${t.column}` : undefined} />
        <KpiCard label="Median" value={fmt(t.median)} hint={`std ${fmt(t.std)}`} />
        <KpiCard label="Minimum" value={fmt(t.min)} hint={`max ${fmt(t.max)}`} />
        <KpiCard label="Records with a volume value" value={fmt(t.count, 0)} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Missing values, duplicates and outliers</h2>
          <div className="mb-3 text-sm text-slate-300">
            Duplicate rows: <span className="font-medium">{eda.duplicates}</span>. Columns with missing values:{' '}
            <span className="font-medium">{missingRows.length}</span>.
          </div>
          {missingRows.length > 0 ? (
            <Table head={['Column', 'Missing', 'Missing %']}>
              {missingRows.map(([c, m]) => (
                <tr key={c}>
                  <td className="td font-mono text-xs">{c}</td>
                  <td className="td">{m.count}</td>
                  <td className="td">{pct(m.pct)}</td>
                </tr>
              ))}
            </Table>
          ) : (
            <p className="text-sm text-slate-400">No missing values in any column.</p>
          )}
          {outliers.length > 0 && (
            <div className="mt-3">
              <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-400">Outliers (IQR rule)</h3>
              <Table head={['Numeric column', 'Outliers', 'Share', 'Lower bound', 'Upper bound']}>
                {outliers.map(([c, o]) => (
                  <tr key={c}>
                    <td className="td font-mono text-xs">{c}</td>
                    <td className="td">{o.count}</td>
                    <td className="td">{pct(o.pct)}</td>
                    <td className="td">{fmt(o.lower)}</td>
                    <td className="td">{fmt(o.upper)}</td>
                  </tr>
                ))}
              </Table>
            </div>
          )}
        </Card>

        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Correlation analysis (numeric columns)</h2>
          {pairs.length ? (
            <Table head={['Column A', 'Column B', 'Correlation']}>
              {pairs.map((p: any, i: number) => (
                <tr key={i}>
                  <td className="td font-mono text-xs">{p.a}</td>
                  <td className="td font-mono text-xs">{p.b}</td>
                  <td className="td" style={{ color: p.correlation >= 0 ? '#7fb0ec' : '#f3b33d' }}>
                    {fmt(p.correlation, 3)}
                  </td>
                </tr>
              ))}
            </Table>
          ) : (
            <p className="text-sm text-slate-400">Fewer than two numeric columns — no correlation to compute.</p>
          )}
          <div className="mt-3">
            <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-400">Descriptive statistics</h3>
            <Table head={['Column', 'Mean', 'Std', 'Min', '50%', 'Max']}>
              {Object.entries(eda.describe || {}).map(([c, s]: [string, any]) => (
                <tr key={c}>
                  <td className="td font-mono text-xs">{c}</td>
                  <td className="td">{fmt(s.mean)}</td>
                  <td className="td">{fmt(s.std)}</td>
                  <td className="td">{fmt(s.min)}</td>
                  <td className="td">{fmt(s['50%'])}</td>
                  <td className="td">{fmt(s.max)}</td>
                </tr>
              ))}
            </Table>
          </div>
        </Card>
      </div>

      {eda.time?.has_time && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <h2 className="mb-2 text-sm font-semibold text-slate-200">Average traffic volume by hour of day</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={hourly} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} />
                  <XAxis dataKey="hour" {...axisProps} />
                  <YAxis {...axisProps} width={56} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Line isAnimationActive={false} type="monotone" dataKey="mean_volume" name="Mean volume" stroke={palette[0]} strokeWidth={2} dot={{ r: 2 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card>
            <h2 className="mb-2 text-sm font-semibold text-slate-200">Average traffic volume by weekday</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={weekday} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} />
                  <XAxis dataKey="day" {...axisProps} />
                  <YAxis {...axisProps} width={56} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Bar isAnimationActive={false} dataKey="mean_volume" name="Mean volume" fill={palette[0]} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </div>
      )}

      {eda.time?.has_time && (eda.time?.daily_series?.length || 0) > 1 && (
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Daily average traffic volume</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={eda.time.daily_series} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
                <CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} />
                <XAxis dataKey="date" {...axisProps} minTickGap={30} />
                <YAxis {...axisProps} width={56} />
                <Tooltip contentStyle={tooltipStyle} />
                <Line isAnimationActive={false} type="monotone" dataKey="mean_volume" name="Mean volume" stroke={palette[1]} strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      {Object.keys(eda.categorical_summary || {}).length > 0 && (
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Categorical columns (top values)</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            {Object.entries(eda.categorical_summary || {}).map(([col, vals]: [string, any]) => (
              <div key={col}>
                <div className="label mb-1 font-mono">{col}</div>
                <ul className="space-y-0.5 text-sm text-slate-300">
                  {vals.map((v: any) => (
                    <li key={v.value} className="flex justify-between gap-2">
                      <span className="truncate">{v.value}</span>
                      <span className="text-slate-500">{v.count}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  )
}
