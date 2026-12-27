import { useState } from 'react'

type PlaceTraffic = {
  location: string
  records: number
  mean_volume: number
  max_volume: number
  congestion: string
}

type GeocodedPlace = PlaceTraffic & { lat: number; lon: number; formatted_address: string }

const LIMIT = 50
const SCRIPT_ID = 'trafficsense-google-maps-js'
let googleMapsLoading: Promise<void> | null = null

function getBrowserKey() {
  return (import.meta as ImportMeta & { env: Record<string, string | undefined> }).env.VITE_GOOGLE_MAPS_BROWSER_KEY?.trim() || ''
}

function loadGoogleMaps(key: string): Promise<void> {
  if ((window as any).google?.maps?.Geocoder) return Promise.resolve()
  if (googleMapsLoading) return googleMapsLoading
  googleMapsLoading = new Promise<void>((resolve, reject) => {
    const existing = document.getElementById(SCRIPT_ID) as HTMLScriptElement | null
    existing?.remove()
    const script = document.createElement('script')
    script.id = SCRIPT_ID
    script.async = true
    script.defer = true
    script.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&v=weekly`
    script.onload = () => resolve()
    script.onerror = () => reject(new Error('Google Maps could not be loaded. Check the browser key and API settings.'))
    document.head.appendChild(script)
  }).catch((error) => {
    googleMapsLoading = null
    throw error
  })
  return googleMapsLoading!
}

function geocode(geocoder: any, address: string): Promise<{ result: any | null; status: string }> {
  return new Promise((resolve) => {
    geocoder.geocode({ address }, (results: any[], status: string) => {
      if (status !== 'OK' || !results?.[0] || results[0].partial_match) return resolve({ result: null, status })
      resolve({ result: results[0], status })
    })
  })
}

function pause(ms: number) {
  return new Promise((resolve) => window.setTimeout(resolve, ms))
}

export default function GeocodedTrafficMap({ locations }: { locations: PlaceTraffic[] }) {
  const [active, setActive] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [summary, setSummary] = useState('')
  const key = getBrowserKey()

  const locate = async () => {
    setActive(true)
    setLoading(true)
    setError('')
    setSummary('Resolving place names…')
    try {
      await loadGoogleMaps(key)
      await new Promise<void>((resolve) => window.requestAnimationFrame(() => resolve()))
      const googleMaps = (window as any).google.maps
      const mapNode = document.getElementById('trafficsense-geocoded-map')
      if (!mapNode) throw new Error('The map container is not ready. Please try again.')
      const map = new googleMaps.Map(mapNode, { center: { lat: 20, lng: 0 }, zoom: 2, mapTypeControl: true, streetViewControl: false, fullscreenControl: true })
      const geocoder = new googleMaps.Geocoder()
      const found: GeocodedPlace[] = []
      let providerIssue = ''
      let processed = 0
      const candidates = locations.slice(0, LIMIT)
      for (let index = 0; index < candidates.length; index += 1) {
        processed = index + 1
        const place = candidates[index]
        const lookup = await geocode(geocoder, place.location)
        if (lookup.result) {
          const position = lookup.result.geometry.location
          found.push({ ...place, lat: position.lat(), lon: position.lng(), formatted_address: lookup.result.formatted_address })
        } else if (lookup.status !== googleMaps.GeocoderStatus.ZERO_RESULTS && lookup.status !== googleMaps.GeocoderStatus.OK) {
          providerIssue = lookup.status
          break
        }
        if (index < candidates.length - 1) await pause(250)
      }

      if (found.length) {
        const bounds = new googleMaps.LatLngBounds()
        found.forEach((place) => {
          const position = { lat: place.lat, lng: place.lon }
          bounds.extend(position)
          const marker = new googleMaps.Marker({ map, position, title: `${place.location} · ${place.congestion} traffic`, label: place.congestion === 'Medium' ? 'M' : place.congestion === 'High' ? 'H' : 'L' })
          const content = document.createElement('div')
          content.className = 'text-sm'
          const title = document.createElement('strong')
          title.textContent = place.location
          content.appendChild(title)
          const details = document.createElement('div')
          details.textContent = `${place.formatted_address} · ${place.congestion} traffic · mean volume ${place.mean_volume} · ${place.records} records`
          content.appendChild(details)
          const info = new googleMaps.InfoWindow({ content })
          marker.addListener('click', () => info.open({ map, anchor: marker }))
        })
        map.fitBounds(bounds)
        if (found.length === 1) map.setZoom(13)
      }
      const skipped = processed - found.length
      const notAttempted = candidates.length - processed
      setSummary(`${found.length} of ${candidates.length} place names located${skipped ? `; ${skipped} unmatched or ambiguous locations were skipped` : ''}${notAttempted ? `; ${notAttempted} were not attempted` : ''}.${locations.length > LIMIT ? ` Showing the first ${LIMIT} of ${locations.length} locations.` : ''}${providerIssue ? ` Geocoding stopped with ${providerIssue}; check Maps API setup and quota.` : ''}`)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not geocode these places.')
      setSummary('')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="mt-4 rounded-lg border border-navy-600 bg-navy-900/60 p-3">
      <h2 className="text-sm font-semibold text-slate-200">Optional map for named locations</h2>
      {!key ? <p className="mt-1 text-xs text-slate-400">Set <code className="text-sky-200">VITE_GOOGLE_MAPS_BROWSER_KEY</code> in <code className="text-sky-200">frontend/.env</code>, enable Maps JavaScript API and Geocoding API, and restart Vite to place these names on a Google map.</p> : <>
        <p className="mt-1 text-xs text-slate-400">Click to send up to {Math.min(locations.length, LIMIT)} location names to Google for geocoding. Include city and country in location values for better matches. This may use billable API quota. Unmatched or ambiguous names are omitted.</p>
        <button className="btn-ghost mt-2" onClick={() => void locate()} disabled={loading}>{loading ? 'Locating places…' : `Locate ${Math.min(locations.length, LIMIT)} dataset places on map`}</button>
        {summary && <p className="mt-2 text-xs text-slate-400">{summary}</p>}
        {error && <p className="mt-2 text-xs text-red-300">{error}</p>}
        {active && <div id="trafficsense-geocoded-map" className="mt-3 h-[420px] overflow-hidden rounded-lg" />}
      </>}
    </div>
  )
}
