import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import GeocodedTrafficMap from '../components/GeocodedTrafficMap'
import { CircleMarker, MapContainer, Popup, TileLayer, Tooltip as LTooltip } from 'react-leaflet'
import { api, errorText, fmt } from '../lib/api'
import { useDataset } from '../lib/dataset'
import { Badge, Card, EmptyState, ErrorBox, Loading, PageHeader, Table } from '../components/ui'

const COLORS: Record<string, string> = { Low: '#34d399', Medium: '#f3b33d', High: '#f87171' }

export default function TrafficMap() {
  const { currentId, current, datasets, setCurrentId, refresh } = useDataset()
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [locationFilter, setLocationFilter] = useState('')
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const [lastUpload, setLastUpload] = useState<{ id: number; name: string } | null>(null)
  const uploadRef = useRef<HTMLInputElement | null>(null)
  const resultsRef = useRef<HTMLDivElement | null>(null)

  const uploadDataset = async (file?: File) => {
    if (!file || uploading) return
    setUploading(true)
    setUploadError('')
    try {
      const result = await api.upload('/api/datasets/upload', file)
      await refresh()
      setLastUpload({ id: result.dataset.id, name: result.dataset.name })
      setCurrentId(result.dataset.id)
    } catch (e) {
      setUploadError(errorText(e))
    } finally {
      setUploading(false)
      if (uploadRef.current) uploadRef.current.value = ''
    }
  }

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
  const uploadPanel = <Card className="mb-4 border-sky-400/20">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><h2 className="text-sm font-semibold text-slate-100">Upload traffic dataset</h2><p className="mt-1 text-xs text-slate-400">CSV, Excel, or JSON · include latitude and longitude for a measured map.</p></div>
      <input ref={uploadRef} type="file" accept=".csv,.xlsx,.xls,.json" className="hidden" onChange={(event) => void uploadDataset(event.target.files?.[0])} />
      <button className="btn-primary" onClick={() => uploadRef.current?.click()} disabled={uploading}>{uploading ? 'Uploading dataset…' : 'Upload dataset'}</button>
    </div>
    {uploadError && <p className="mt-2 text-sm text-red-300">Upload failed: {uploadError}</p>}
    {lastUpload?.id === currentId && <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-500/25 bg-emerald-500/5 px-3 py-2">
      <p className="text-xs text-emerald-200">{lastUpload.name} uploaded. The map has refreshed for this dataset.</p>
      <button className="btn-ghost" onClick={() => resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })}>Show changes</button>
    </div>}
  </Card>

  if (!currentId) return <EmptyState title="No dataset loaded yet">Upload a dataset on the Traffic Data Analysis page first.</EmptyState>
  if (loading && !data) return <Loading text="Building the map…" />
  if (error) return <ErrorBox message={error} onRetry={load} />
  if (!data) return null

  if (data.status !== 'ok') {
    return (
      <div>
        <PageHeader title="Traffic map" subtitle="Location-wise traffic on OpenStreetMap. Points come only from coordinates that exist in the dataset — no geographical observation is invented." />
        {uploadPanel}
        <div ref={resultsRef}>
        <Card className="border-signal-400/40">
          <Badge tone="Medium">{data.status === 'no_coordinates' ? 'No coordinates' : 'Nothing to map'}</Badge>
          <p className="mt-2 text-sm text-slate-200">{data.reason}</p>
          <p className="mt-2 text-sm text-slate-400">This page maps measured points in the selected dataset. For named-place route planning, use the traffic chatbot; provider-backed distance and ETA appear when Google Routes is configured.</p>
          <Link to="/chatbot" className="btn-ghost mt-3 inline-flex">Plan a route in AI chatbot</Link>
          {data.status === 'no_coordinates' && data.locations?.length > 0 && <GeocodedTrafficMap locations={data.locations} />}
          {current?.source !== 'sample' && datasets.some((dataset) => dataset.source === 'sample') && <div className="mt-3 rounded-lg border border-navy-600 bg-navy-900/60 p-3">
            <p className="text-xs text-slate-400">Want to see the map working? The bundled sample includes coordinate-backed points and is synthetic, not live traffic.</p>
            <button className="btn-ghost mt-2" onClick={() => setCurrentId(datasets.find((dataset) => dataset.source === 'sample')!.id)}>View sample traffic map</button>
          </div>}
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

      {uploadPanel}
      <div ref={resultsRef}>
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
    </div>
  )
}
