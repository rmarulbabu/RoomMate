import { useEffect } from 'react'
import { ChevronLeft, ChevronRight, Inbox, AlertTriangle, Loader2, X } from 'lucide-react'
import { monthLabel, shiftMonth, initials } from '../utils/format'

export const Spinner = ({ label = 'Loading…' }) => (
  <div className="flex flex-col items-center justify-center gap-3 py-16 text-slate-500">
    <Loader2 className="animate-spin text-brand-600" size={32} />
    <p className="text-sm font-medium">{label}</p>
  </div>
)

export const EmptyState = ({ title, message, action }) => (
  <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
    <div className="mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400"><Inbox size={26} /></div>
    <h3 className="font-semibold text-navy-900">{title}</h3>
    {message && <p className="mt-1 max-w-sm text-sm text-slate-500">{message}</p>}
    {action && <div className="mt-4">{action}</div>}
  </div>
)

export const ErrorState = ({ message, onRetry }) => (
  <div className="card flex flex-col items-center justify-center px-6 py-14 text-center">
    <div className="mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-red-50 text-red-500"><AlertTriangle size={26} /></div>
    <h3 className="font-semibold text-navy-900">Couldn’t load this</h3>
    <p className="mt-1 max-w-sm text-sm text-slate-500">{message}</p>
    {onRetry && <button onClick={onRetry} className="btn-ghost mt-4">Try again</button>}
  </div>
)

export function Modal({ open, onClose, title, children, wide }) {
  useEffect(() => {
    const fn = (e) => e.key === 'Escape' && onClose()
    if (open) document.addEventListener('keydown', fn)
    return () => document.removeEventListener('keydown', fn)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fade-in fixed inset-0 z-[90] flex items-end justify-center bg-navy-900/50 p-0 backdrop-blur-[2px] sm:items-center sm:p-4" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()} className={`max-h-[92vh] w-full overflow-y-auto rounded-t-3xl bg-white shadow-2xl sm:rounded-3xl ${wide ? 'max-w-2xl' : 'max-w-lg'}`}>
        <div className="sticky top-0 flex items-center justify-between border-b border-slate-100 bg-white px-6 py-4">
          <h2 className="text-base font-bold text-navy-900">{title}</h2>
          <button onClick={onClose} className="icon-btn"><X size={19} /></button>
        </div>
        <div className="px-6 py-5">{children}</div>
      </div>
    </div>
  )
}

export const ConfirmDialog = ({ open, onClose, onConfirm, title, message, busy }) => (
  <Modal open={open} onClose={onClose} title={title}>
    <p className="text-sm text-slate-600">{message}</p>
    <div className="mt-6 flex justify-end gap-2">
      <button onClick={onClose} className="btn-ghost">Cancel</button>
      <button onClick={onConfirm} disabled={busy} className="btn-danger">{busy ? 'Deleting…' : 'Delete'}</button>
    </div>
  </Modal>
)

export const MonthSelector = ({ month, onChange }) => (
  <div className="no-print flex items-center gap-1 rounded-xl border border-slate-200 bg-white p-1 shadow-sm">
    <button aria-label="Previous month" onClick={() => onChange(shiftMonth(month, -1))} className="icon-btn"><ChevronLeft size={18} /></button>
    <div className="relative">
      <span className="pointer-events-none block min-w-[8.5rem] text-center text-sm font-semibold text-navy-900">{monthLabel(month)}</span>
      <input type="month" value={month} onChange={(e) => e.target.value && onChange(e.target.value)}
        className="absolute inset-0 cursor-pointer opacity-0" aria-label="Select month" />
    </div>
    <button aria-label="Next month" onClick={() => onChange(shiftMonth(month, 1))} className="icon-btn"><ChevronRight size={18} /></button>
  </div>
)

const tones = {
  navy: 'bg-navy-50 text-navy-700', green: 'bg-brand-50 text-brand-700',
  red: 'bg-red-50 text-red-600', orange: 'bg-orange-50 text-orange-600', slate: 'bg-slate-100 text-slate-600',
}
export const StatCard = ({ icon: Icon, label, value, sub, tone = 'navy', valueClass = '' }) => (
  <div className="card p-5 transition duration-200 hover:-translate-y-0.5 hover:shadow-lg">
    <div className="flex items-start justify-between">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      <span className={`flex h-9 w-9 items-center justify-center rounded-xl ${tones[tone]}`}><Icon size={18} /></span>
    </div>
    <p className={`mt-2 truncate text-2xl font-extrabold tracking-tight text-navy-900 ${valueClass}`}>{value}</p>
    {sub && <p className="mt-1 text-xs text-slate-500">{sub}</p>}
  </div>
)

export const Avatar = ({ name, size = 'h-10 w-10 text-sm' }) => (
  <span className={`flex ${size} shrink-0 items-center justify-center rounded-full bg-navy-800 font-bold text-white`}>{initials(name)}</span>
)

export function StatusBadge({ status }) {
  const s = String(status || '').toLowerCase()
  const map = {
    paid: 'bg-brand-50 text-brand-700 ring-brand-600/20',
    partial: 'bg-orange-50 text-orange-700 ring-orange-600/20',
    pending: 'bg-orange-50 text-orange-700 ring-orange-600/20',
    overdue: 'bg-red-50 text-red-700 ring-red-600/20',
    unpaid: 'bg-red-50 text-red-700 ring-red-600/20',
    exempt: 'bg-slate-100 text-slate-600 ring-slate-500/20',
    'partially paid': 'bg-orange-50 text-orange-700 ring-orange-600/20',
  }
  return <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-semibold capitalize ring-1 ring-inset ${map[s] || 'bg-slate-100 text-slate-600 ring-slate-500/20'}`}>{status || '—'}</span>
}

export const PageHeader = ({ title, subtitle, children }) => (
  <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
    <div>
      <h1 className="text-2xl font-extrabold tracking-tight text-navy-900">{title}</h1>
      {subtitle && <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>}
    </div>
    <div className="flex flex-wrap items-center gap-2">{children}</div>
  </div>
)
