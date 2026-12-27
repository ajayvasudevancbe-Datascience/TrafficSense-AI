import { useCallback, useEffect, useMemo, useState } from 'react'
import { CircleMarker, MapContainer, Popup, TileLayer, Tooltip as LTooltip } from 'react-leaflet'
import { api, errorText, fmt } from '../lib/api'
import { useDataset } from '../lib/dataset'
import { Badge, Card, EmptyState, ErrorBox, Loading, PageHeader, Table } from '../components/ui'

const COLORS: Record<string, string> = { Low: '#34d399', Medium: '#f3b33d', High: '#f87171' }

export default function TrafficMap() {
  const { currentId } = useDataset()
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [locationFilter, setLocationFilter] = useState('')

  const load = useCallback(() => {
    if (!currentId) return
    setLoading(true)
    setError('')
    api
      .get(`/api/map/${currentId}`)
      .then(setData)
      .catch((e) => setError(errorText(e)))
      .finally(() => setLoading(false))
  }, [currentId])

  useEffect(() => {
    setLocationFilter('')
    load()
  }, [load])

  const points = useMemo(() => (data?.points || []).filter((p: any) => !locationFilter || p.location === locationFilter), [data, locationFilter])

  if (!currentId) return <EmptyState title="No dataset loaded yet">Upload a dataset on the Traffic Data Analysis page first.</EmptyState>
  if (loading && !data) return <Loading text="Building the map…" />
  if (error) return <ErrorBox message={error} onRetry={load} />
  if (!data) return null

  if (data.status !== 'ok') {
    return (
      <div>
        <PageHeader title="Traffic map" subtitle="Location-wise traffic on OpenStreetMap. Points come only from coordinates that exist in the dataset — no geographical observation is invented." />
        <Card className="border-signal-400/40">
          <Badge tone="Medium">{data.status === 'no_coordinates' ? 'No coordinates' : 'Nothing to map'}</Badge>
          <p className="mt-2 text-sm text-slate-200">{data.reason}</p>
          {data.locations?.length > 0 && (
            <div className="mt-4">
              <h2 className="mb-1 text-sm font-semibold text-slate-200">Location table (no map — no coordinates)</h2>
              <Table head={['Location', 'Records', 'Mean volume', 'Max volume', 'Congestion']}>
                {data.locations.map((l: any) => (
                  <tr key={l.location}>
                    <td className="td">{l.location}</td>
                    <td className="td">{fmt(l.records, 0)}</td>
                    <td className="td">{fmt(l.mean_volume)}</td>
                    <td className="td">{fmt(l.max_volume)}</td>
                    <td className="td">
                      <Badge tone={l.congestion}>{l.congestion}</Badge>
                    </td>
                  </tr>
                ))}
              </Table>
            </div>
          )}
        </Card>
      </div>
    )
  }

  const all = data.points || []
  const center: [number, number] = all.length ? [all.reduce((a: number, p: any) => a + p.lat, 0) / all.length, all.reduce((a: number, p: any) => a + p.lon, 0) / all.length] : [20, 0]
  const names = Array.from(new Set(all.map((p: any) => p.location)))

  return (
    <div>
      <PageHeader
        title="Traffic map"
        subtitle="Measured traffic per location on OpenStreetMap. Circle size follows mean volume and colour follows the dataset's own congestion bands."
        right={
          <div>
            <label htmlFor="loc-filter" className="label mr-2">
              Location filter
            </label>
            <select id="loc-filter" className="rounded-lg border border-navy-600 bg-navy-800 px-2 py-1.5 text-sm text-slate-100" value={locationFilter} onChange={(e) => setLocationFilter(e.target.value)}>
              <option value="">All locations</option>
              {names.map((n) => (
                <option key={n as string} value={n as string}>
                  {n as string}
                </option>
              ))}
            </select>
          </div>
        }
      />

      <Card className="mb-4">
        <div className="h-[420px] overflow-hidden rounded-lg">
          <MapContainer center={center} zoom={12} scrollWheelZoom style={{ height: '100%', width: '100%' }}>
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            {points.map((p: any) => (
              <CircleMarker key={p.location} center={[p.lat, p.lon]} radius={Math.max(8, Math.min(26, Math.sqrt(p.mean_volume) / 4))} pathOptions={{ color: COLORS[p.congestion] || '#4e8fe0', fillColor: COLORS[p.congestion] || '#4e8fe0', fillOpacity: 0.45 }}>
                <Popup>
                  <div className="text-sm">
                    <div className="font-semibold">{p.location}</div>
                    <div>Mean volume: {fmt(p.mean_volume)}</div>
                    <div>Max volume: {fmt(p.max_volume)}</div>
                    <div>Records: {fmt(p.records, 0)}</div>
                    <div>Congestion: {p.congestion}</div>
                    {Object.entries(p.details || {}).map(([key, value]) => <div key={key}>{key.replace(/_/g, ' ')}: {String(value)}</div>)}
                  </div>
                </Popup>
                <LTooltip>{p.location}</LTooltip>
              </CircleMarker>
            ))}
          </MapContainer>
        </div>
      </Card>

      <Card>
        <h2 className="mb-2 text-sm font-semibold text-slate-200">Location-wise traffic</h2>
        <Table head={['Location', 'Latitude', 'Longitude', 'Records', 'Mean volume', 'Max volume', 'Congestion']}>
          {points.map((p: any) => (
            <tr key={p.location}>
              <td className="td">{p.location}</td>
              <td className="td font-mono text-xs">{p.lat}</td>
              <td className="td font-mono text-xs">{p.lon}</td>
              <td className="td">{fmt(p.records, 0)}</td>
              <td className="td">{fmt(p.mean_volume)}</td>
              <td className="td">{fmt(p.max_volume)}</td>
              <td className="td">
                <Badge tone={p.congestion}>{p.congestion}</Badge>
              </td>
            </tr>
          ))}
        </Table>
        <p className="mt-2 text-xs text-slate-500">Tile attribution: © OpenStreetMap contributors. Thresholds: Low ≤ {fmt(data.thresholds?.low)}, High above {fmt(data.thresholds?.high)}.</p>
      </Card>
    </div>
  )
}
