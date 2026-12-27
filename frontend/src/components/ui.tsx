import type { ReactNode } from 'react'

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`card ${className}`}>{children}</div>
}

export function PageHeader({ title, subtitle, right }: { title: string; subtitle?: string; right?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-50">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-sm text-slate-400">{subtitle}</p>}
      </div>
      {right}
    </div>
  )
}

export function KpiCard({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="card">
      <div className="label">{label}</div>
      <div className="mt-1 text-2xl font-semibold text-slate-50">{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-400">{hint}</div>}
    </div>
  )
}

const badgeTones: Record<string, string> = {
  Low: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  Medium: 'bg-signal-400/15 text-signal-300 border-signal-400/40',
  High: 'bg-red-500/15 text-red-300 border-red-500/40',
  sample: 'bg-signal-400/15 text-signal-300 border-signal-400/40',
  upload: 'bg-sky-400/15 text-sky-200 border-sky-400/40',
  info: 'bg-sky-400/15 text-sky-200 border-sky-400/40',
  muted: 'bg-navy-700 text-slate-300 border-navy-600',
}

export function Badge({ tone = 'muted', children }: { tone?: string; children: ReactNode }) {
  return <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${badgeTones[tone] || badgeTones.muted}`}>{children}</span>
}

export function Loading({ text = 'Loading…' }: { text?: string }) {
  return (
    <div className="flex items-center gap-3 py-10 text-sm text-slate-400">
      <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-sky-400 border-t-transparent" />
      {text}
    </div>
  )
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="card border-red-500/40 bg-red-500/5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-sm font-medium text-red-300">Something went wrong</div>
          <div className="mt-1 text-sm text-slate-300">{message}</div>
        </div>
        {onRetry && (
          <button className="btn-ghost" onClick={onRetry}>
            Try again
          </button>
        )}
      </div>
    </div>
  )
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="card border-dashed py-10 text-center">
      <div className="text-base font-medium text-slate-200">{title}</div>
      {children && <div className="mx-auto mt-2 max-w-xl text-sm text-slate-400">{children}</div>}
    </div>
  )
}

export function Stat({ label, value, mono = false }: { label: string; value: ReactNode; mono?: boolean }) {
  return (
    <div>
      <div className="label">{label}</div>
      <div className={`mt-0.5 text-slate-100 ${mono ? 'font-mono text-sm' : 'text-base font-medium'}`}>{value}</div>
    </div>
  )
}

export function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[520px] border-collapse">
        <thead>
          <tr className="border-b border-navy-600">
            {head.map((h) => (
              <th key={h} className="th">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-navy-700">{children}</tbody>
      </table>
    </div>
  )
}
