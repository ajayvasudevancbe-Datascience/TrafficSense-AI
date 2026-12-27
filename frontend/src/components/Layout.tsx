import { NavLink, Outlet } from 'react-router-dom'
import { useDataset } from '../lib/dataset'

const nav = [
  { to: '/', label: 'Dashboard', end: true, icon: 'M3 13h8V3H3v10zm0 8h8v-6H3v6zm10 0h8V11h-8v10zm0-18v6h8V3h-8z' },
  { to: '/data', label: 'Traffic Data Analysis', icon: 'M4 6h16M4 12h16M4 18h16' },
  { to: '/prediction', label: 'Traffic Prediction', icon: 'M3 17l6-6 4 4 8-8' },
  { to: '/congestion', label: 'Congestion Detection', icon: 'M12 2v4m0 12v4M2 12h4m12 0h4M5 5l3 3m8 8l3 3M19 5l-3 3M8 16l-3 3' },
  { to: '/accident-risk', label: 'Accident Risk Analysis', icon: 'M12 3l9 16H3L12 3zm0 6v5m0 2.5v.5' },
  { to: '/map', label: 'Traffic Map', icon: 'M9 3l6 2 6-2v16l-6 2-6-2-6 2V5l6-2zm0 2v14m6-12v14' },
  { to: '/chatbot', label: 'AI Chatbot', icon: 'M4 5h16v10H8l-4 4V5zm4 4h8m-8 3h5' },
  { to: '/agent', label: 'AI Agent', icon: 'M9 3v3m6-3v3M6 6h12v9H6V6zm3 14v-3m6 3v-3M9 10h.01M15 10h.01' },
  { to: '/reports', label: 'Reports', icon: 'M7 3h7l5 5v13H7V3zm7 0v5h5M10 13h6m-6 4h6' },
  { to: '/history', label: 'History', icon: 'M4 12a8 8 0 1 0 2.3-5.7M4 4v4h4M12 8v4l3 2' },
  { to: '/settings', label: 'Settings', icon: 'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zm8 3l2-1-2-4-2.2.6a7 7 0 0 0-1.6-1l-.2-2.3h-4L11.8 6a7 7 0 0 0-1.6 1L8 6.4 6 10.4l2 1v1.2l-2 1 2 4 2.2-.6a7 7 0 0 0 1.6 1l.2 2.3h4l.2-2.3a7 7 0 0 0 1.6-1l2.2.6 2-4-2-1v-1.2z' },
]

function Icon({ d }: { d: string }) {
  return (
    <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={d} />
    </svg>
  )
}

export default function Layout() {
  const { datasets, currentId, setCurrentId, current } = useDataset()

  return (
    <div className="flex min-h-screen">
      {/* desktop sidebar */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-navy-600 bg-navy-950/70 md:flex">
        <div className="flex items-center gap-2 px-5 py-5">
          <span className="inline-block h-7 w-7 rounded-lg bg-sky-400/20 ring-1 ring-sky-400/50" />
          <div>
            <div className="text-sm font-semibold leading-tight text-slate-50">TrafficSense AI</div>
            <div className="text-[11px] text-slate-400">Smart city traffic analytics</div>
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto px-3 pb-4">
          <ul className="space-y-1">
            {nav.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `flex items-center gap-2 rounded-lg px-3 py-2 text-sm ${
                      isActive ? 'bg-sky-400/15 text-sky-200 ring-1 ring-sky-400/40' : 'text-slate-300 hover:bg-navy-800'
                    }`
                  }
                >
                  <Icon d={item.icon} />
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="border-t border-navy-700 px-4 py-3 text-[11px] text-slate-500">
          FastAPI · scikit-learn · XGBoost · Gemini
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-navy-600 bg-navy-900/95 backdrop-blur">
          <div className="flex flex-wrap items-center gap-3 px-4 py-3 md:px-6">
            <span className="text-sm font-semibold text-slate-100 md:hidden">TrafficSense AI</span>
            <div className="flex flex-1 items-center gap-2">
              <label htmlFor="dataset-select" className="text-xs text-slate-400">
                Dataset
              </label>
              <select
                id="dataset-select"
                className="max-w-[260px] rounded-lg border border-navy-600 bg-navy-800 px-2 py-1.5 text-sm text-slate-100"
                value={currentId ?? ''}
                onChange={(e) => setCurrentId(Number(e.target.value))}
                disabled={datasets.length === 0}
              >
                {datasets.length === 0 && <option value="">No dataset yet</option>}
                {datasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} ({d.rows.toLocaleString()} rows{d.source === 'sample' ? ' · sample' : ''})
                  </option>
                ))}
              </select>
              {current?.source === 'sample' && (
                <span className="hidden rounded-md border border-signal-400/40 bg-signal-400/10 px-2 py-0.5 text-[11px] text-signal-300 sm:inline">
                  Sample data — synthetic, not live traffic
                </span>
              )}
            </div>
          </div>
          {/* mobile nav */}
          <nav className="flex gap-1 overflow-x-auto px-3 pb-2 md:hidden">
            {nav.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `whitespace-nowrap rounded-lg px-2.5 py-1.5 text-xs ${
                    isActive ? 'bg-sky-400/15 text-sky-200 ring-1 ring-sky-400/40' : 'text-slate-300'
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-5 md:px-6 md:py-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
