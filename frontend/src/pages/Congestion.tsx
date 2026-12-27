import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, errorText, fmt, pct } from '../lib/api'
import { axisProps, bandColor, gridStroke, tooltipStyle } from '../lib/chart'
import { useDataset } from '../lib/dataset'
import { Badge, Card, EmptyState, ErrorBox, KpiCard, Loading, PageHeader, Table } from '../components/ui'

export default function Congestion() {
  const { currentId } = useDataset()
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const load = useCallback(() => {
    if (!currentId) return
    setLoading(true)
    setError('')
    api
      .get(`/api/congestion/${currentId}`)
      .then(setData)
      .catch((e) => setError(errorText(e)))
      .finally(() => setLoading(false))
  }, [currentId])

  useEffect(() => {
    load()
  }, [load])

  if (!currentId) return <EmptyState title="No dataset loaded yet">Upload a dataset on the Traffic Data Analysis page first.</EmptyState>
  if (loading && !data) return <Loading text="Classifying congestion…" />
  if (error) return <ErrorBox message={error} onRetry={load} />
  if (!data) return null

  const dist = data.distribution || []
  const locs = data.by_location || []

  return (
    <div>
      <PageHeader
        title="Congestion detection"
        subtitle="Traffic is classified Low / Medium / High against thresholds taken from this dataset's own volume distribution — not a universal standard. Change the percentile cut-offs in Settings."
        right={
          data.latest ? (
            <Badge tone={data.latest.band}>
              Latest record: {data.latest.band} ({fmt(data.latest.volume)})
            </Badge>
          ) : undefined
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Low threshold (P" value={`${fmt(data.thresholds.low)}`} hint={`≤ ${data.thresholds.low_pct}th percentile`} />
        <KpiCard label="High threshold (P" value={`${fmt(data.thresholds.high)}`} hint={`≤ ${data.thresholds.high_pct}th percentile above → High`} />
        <KpiCard label="Records classified" value={fmt(data.records, 0)} />
        <KpiCard label="High-band share" value={pct(dist.find((d: any) => d.band === 'High')?.pct)} hint="share of records above the High threshold" />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Congestion levels — record counts and share</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={dist} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
                <CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} />
                <XAxis dataKey="band" {...axisProps} />
                <YAxis {...axisProps} width={56} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar isAnimationActive={false} dataKey="count" name="Records" radius={[4, 4, 0, 0]}>
                  {dist.map((d: any) => (
                    <Cell key={d.band} fill={bandColor[d.band]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <Table head={['Band', 'Records', 'Share']}>
            {dist.map((d: any) => (
              <tr key={d.band}>
                <td className="td">
                  <Badge tone={d.band}>{d.band}</Badge>
                </td>
                <td className="td">{fmt(d.count, 0)}</td>
                <td className="td">{pct(d.pct)}</td>
              </tr>
            ))}
          </Table>
        </Card>

        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">High-congestion locations</h2>
          {locs.length ? (
            <Table head={['Location', 'Records', 'Mean volume', 'High share', 'Level']}>
              {locs.map((l: any) => (
                <tr key={l.location}>
                  <td className="td">{l.location}</td>
                  <td className="td">{fmt(l.records, 0)}</td>
                  <td className="td">{fmt(l.mean_volume)}</td>
                  <td className="td">{pct(l.high_share_pct)}</td>
                  <td className="td">
                    <Badge tone={l.congestion}>{l.congestion}</Badge>
                  </td>
                </tr>
              ))}
            </Table>
          ) : (
            <p className="text-sm text-slate-400">This dataset has no location column.</p>
          )}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Historical pattern by hour of day</h2>
          {data.by_hour?.length ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.by_hour} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} />
                  <XAxis dataKey="hour" {...axisProps} />
                  <YAxis {...axisProps} width={56} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Line isAnimationActive={false} type="monotone" dataKey="mean_volume" name="Mean volume" stroke="#4e8fe0" strokeWidth={2} dot={{ r: 2 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="text-sm text-slate-400">No timestamp column — hourly patterns are not available.</p>
          )}
        </Card>
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-200">Historical pattern by weekday</h2>
          {data.by_day?.length ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.by_day} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={gridStroke} strokeDasharray="4 4" vertical={false} />
                  <XAxis dataKey="day" {...axisProps} />
                  <YAxis {...axisProps} width={56} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Bar isAnimationActive={false} dataKey="mean_volume" name="Mean volume" fill="#4e8fe0" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="text-sm text-slate-400">No timestamp column — weekday patterns are not available.</p>
          )}
        </Card>
      </div>

      <p className="mt-3 text-xs text-slate-500">
        {data.note} Adjust the thresholds in <Link className="text-sky-300 underline" to="/settings">Settings</Link>.
      </p>
    </div>
  )
}
