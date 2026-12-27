import { NavLink, Outlet } from 'react-router-dom'
import { useDataset } from '../lib/dataset'

const nav = [
  { to: '/', label: 'Dashboard', end: true, icon: 'M3 13h8V3H3v10zm0 8h8v-6H3v6zm10 0h8V11h-8v10zm0-18v6h8V3h-8z' },
  { to: '/data', label: 'Traffic Data Analysis', icon: 'M12 3v12m0 0-4-4m4 4 4-4M4 17v4h16v-4' },
  { to: '/risk-intelligence', label: 'Traffic Risk Intelligence', icon: 'M12 3 3 20h18L12 3zm0 6v5m0 3h.01' },
  { to: '/chatbot', label: 'AI Chatbot', icon: 'M4 5h16v10H8l-4 4V5zm4 4h8m-8 3h5' },
  { to: '/reports', label: 'Reports', icon: 'M7 3h7l5 5v13H7V3zm7 0v5h5M10 13h6m-6 4h6' },
]

function Icon({ d }: { d: string }) {
  return <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
}

export default function Layout() {
  const { datasets, currentId, setCurrentId, current } = useDataset()

  return (
    <div className="flex min-h-screen bg-navy-900">
      <aside className="sticky top-0 hidden h-screen w-72 shrink-0 flex-col border-r border-navy-600/80 bg-[#08111f] md:flex">
        <div className="flex items-center gap-3 px-6 py-6">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-sky-400/15 text-sky-300 ring-1 ring-sky-400/30">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 19V9m7 10V5m7 14v-7M3 19h18" /></svg>
          </span>
          <div>
            <div className="text-sm font-semibold leading-tight text-slate-50">TrafficSense</div>
            <div className="mt-1 text-[10px] font-medium uppercase tracking-[0.16em] text-slate-500">Traffic intelligence</div>
          </div>
        </div>
        <div className="px-5 pb-3 text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-500">Workspace</div>
        <nav className="px-3">
          <ul className="space-y-1.5">
            {nav.map((item) => (
              <li key={item.to}>
                <NavLink to={item.to} end={item.end} className={({ isActive }) => `group flex items-center gap-3 rounded-xl px-3 py-3 text-sm transition-all ${isActive ? 'bg-sky-400/10 text-sky-200 ring-1 ring-inset ring-sky-400/30' : 'text-slate-400 hover:bg-white/[0.04] hover:text-slate-100'}`}>
                  {({ isActive }) => <>
                    <span className={`grid h-8 w-8 place-items-center rounded-lg ${isActive ? 'bg-sky-400/15 text-sky-300' : 'bg-white/[0.035] text-slate-500 group-hover:text-slate-300'}`}><Icon d={item.icon} /></span>
                    {item.label}
                    {isActive && <span className="ml-auto h-1.5 w-1.5 rounded-full bg-sky-300" />}
                  </>}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="mt-auto p-4">
          <div className="rounded-xl border border-navy-600/80 bg-navy-800/70 p-3">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-200"><span className={`h-2 w-2 rounded-full ${current ? 'bg-emerald-400' : 'bg-slate-500'}`} />Dataset status</div>
            <div className="mt-2 truncate text-xs text-slate-400">{current ? current.name : 'No dataset loaded'}</div>
            {current && <div className="mt-1 text-[10px] text-slate-500">{current.rows.toLocaleString()} rows{current.source === 'sample' ? ' · sample data' : ''}</div>}
          </div>
          <div className="px-1 pt-3 text-[10px] text-slate-600">Smart city analytics workspace</div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-navy-600/70 bg-navy-900/90 backdrop-blur-xl">
          <div className="flex flex-wrap items-center gap-3 px-4 py-3 md:px-8">
            <span className="text-sm font-semibold text-slate-100 md:hidden">TrafficSense AI</span>
            <div className="flex flex-1 items-center gap-2">
              <label htmlFor="dataset-select" className="text-xs text-slate-400">Dataset</label>
              <select id="dataset-select" className="max-w-[320px] rounded-lg border border-navy-600 bg-navy-800 px-2.5 py-1.5 text-sm text-slate-100 outline-none focus:border-sky-400" value={currentId ?? ''} onChange={(e) => setCurrentId(Number(e.target.value))} disabled={datasets.length === 0}>
                {datasets.length === 0 && <option value="">No dataset yet</option>}
                {datasets.map((d) => <option key={d.id} value={d.id}>{d.name} ({d.rows.toLocaleString()} rows{d.source === 'sample' ? ' · sample' : ''})</option>)}
              </select>
              {current?.source === 'sample' && <span className="hidden rounded-md border border-signal-400/40 bg-signal-400/10 px-2 py-0.5 text-[11px] text-signal-300 sm:inline">Sample data · synthetic, not live traffic</span>}
            </div>
          </div>
          <nav className="flex gap-1 overflow-x-auto px-3 pb-2 md:hidden">
            {nav.map((item) => <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => `whitespace-nowrap rounded-lg px-2.5 py-1.5 text-xs ${isActive ? 'bg-sky-400/15 text-sky-200 ring-1 ring-sky-400/40' : 'text-slate-300'}`}>{item.label}</NavLink>)}
          </nav>
        </header>
        <main className="w-full flex-1 px-4 py-5 md:px-8 md:py-8 xl:px-10">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
