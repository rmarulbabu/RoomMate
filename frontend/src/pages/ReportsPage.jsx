import { useCallback, useEffect, useState } from 'react'
import {
  ResponsiveContainer, BarChart, Bar, LineChart, Line, PieChart, Pie, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend,
} from 'recharts'
import { Download, Printer } from 'lucide-react'
import api from '../api/client'
import { EmptyState, ErrorState, MonthSelector, PageHeader, Spinner, StatusBadge } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { currentMonth, downloadCSV, errMsg, fmtDate, inr, monthLabel } from '../utils/format'

const COLORS = ['#059669', '#102344', '#f97316', '#ef4444', '#0ea5e9', '#8b5cf6', '#eab308', '#ec4899', '#14b8a6', '#64748b']
const axisTick = { fontSize: 12, fill: '#64748b' }
const tooltipFmt = (v) => inr(v)

const ChartCard = ({ title, subtitle, children, empty }) => (
  <section className="card p-5">
    <h2 className="font-bold text-navy-900">{title}</h2>
    {subtitle && <p className="mb-3 text-xs text-slate-500">{subtitle}</p>}
    {empty
      ? <p className="py-14 text-center text-sm text-slate-400">No data for this month yet.</p>
      : <div className="h-72 w-full">{children}</div>}
  </section>
)

export default function ReportsPage() {
  const toast = useToast()
  const [month, setMonth] = useState(currentMonth())
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true); const [error, setError] = useState('')
  const [exporting, setExporting] = useState(false)

  const load = useCallback(async () => {
    setLoading(true); setError('')
    try { setData((await api.get('/reports', { params: { month } })).data) }
    catch (e) { setError(errMsg(e, 'Could not load reports.')) }
    finally { setLoading(false) }
  }, [month])
  useEffect(() => { load() }, [load])

  const exportCSV = async () => {
    setExporting(true)
    try {
      const [exp, con] = await Promise.all([
        api.get('/expenses', { params: { month } }),
        api.get('/contributions', { params: { month } }),
      ])
      const expenses = exp.data.items || []
      const contributions = Array.isArray(con.data) ? con.data : con.data?.items || []
      if (!expenses.length && !contributions.length) { toast.error('Nothing to export for this month.'); return }
      downloadCSV(`roommate-expenses-${month}.csv`, [
        ['Date', 'Title', 'Category', 'Amount (INR)', 'Purchased By', 'Payment Source', 'Description'],
        ...expenses.map((x) => [String(x.date).slice(0, 10), x.title, x.category, x.amount, x.purchased_by_name || '', x.payment_source || '', x.description || '']),
      ])
      downloadCSV(`roommate-contributions-${month}.csv`, [
        ['Date', 'Member', 'Amount (INR)', 'Method', 'Reference', 'Notes'],
        ...contributions.map((c) => [String(c.date).slice(0, 10), c.member_name || '', c.amount, c.method || '', c.reference || '', c.notes || '']),
      ])
      toast.success('CSV files downloaded!')
    } catch (e) { toast.error(errMsg(e, 'Export failed.')) }
    finally { setExporting(false) }
  }

  const daily = (data?.daily || []).map((d) => ({ ...d, label: fmtDate(d.date).replace(/ \d{4}$/, ''), total: Number(d.total) || 0 }))
  const byCategory = (data?.by_category || []).map((c) => ({ name: c.category, total: Number(c.total) || 0 })).filter((c) => c.total > 0)
  const byMember = (data?.by_member_contributions || []).map((m) => ({ name: m.name, total: Number(m.total) || 0 }))
  const bvs = data?.budget_vs_spending || {}
  const budgetData = [
    { name: 'Budget', amount: Number(bvs.budget) || 0 },
    { name: 'Collected', amount: Number(bvs.collected) || 0 },
    { name: 'Room fund spent', amount: Number(bvs.spent) || 0 },
    { name: 'Personal', amount: Number(bvs.personal_expenses) || 0 },
  ]
  const cmp = data?.previous_month_comparison || {}
  const cmpData = [
    { name: 'Collected', Current: Number(cmp.current?.collected) || 0, Previous: Number(cmp.previous?.collected) || 0 },
    { name: 'Expenses', Current: Number(cmp.current?.expenses) || 0, Previous: Number(cmp.previous?.expenses) || 0 },
  ]
  const hasAny = daily.length || byCategory.length || byMember.length || budgetData.some((b) => b.amount > 0)

  return (
    <div>
      <PageHeader title="Reports" subtitle={`Insights for ${monthLabel(month)}`}>
        <MonthSelector month={month} onChange={setMonth} />
        <button onClick={exportCSV} disabled={exporting} className="btn-ghost no-print"><Download size={16} /> {exporting ? 'Exporting…' : 'Export CSV'}</button>
        <button onClick={() => window.print()} className="btn-primary no-print"><Printer size={16} /> Print / PDF</button>
      </PageHeader>

      <div className="print-only mb-6">
        <h1 style={{ fontSize: 22, fontWeight: 800 }}>RoomMate — Monthly Report</h1>
        <p>{monthLabel(month)} · Budget {inr(bvs.budget)} · Collected {inr(bvs.collected)} · Room fund spent {inr(bvs.spent)} · Personal {inr(bvs.personal_expenses)} · Balance {inr(bvs.balance ?? (Number(bvs.collected) || 0) - (Number(bvs.spent) || 0))}</p>
      </div>

      {loading ? <Spinner label="Loading reports…" />
        : error ? <ErrorState message={error} onRetry={load} />
        : !hasAny ? <div className="card"><EmptyState title="No report data this month" message="Add contributions and expenses, then come back for charts and comparisons." /></div>
        : (
          <div className="grid gap-5 xl:grid-cols-2">
            <div className="xl:col-span-2">
              <ChartCard title="Daily spending" subtitle={`Expenses per day in ${monthLabel(month)}`} empty={!daily.length}>
                <ResponsiveContainer>
                  <BarChart data={daily} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis dataKey="label" tick={axisTick} interval="preserveStartEnd" />
                    <YAxis tick={axisTick} tickFormatter={(v) => `₹${v}`} width={64} />
                    <Tooltip formatter={tooltipFmt} />
                    <Bar dataKey="total" name="Spent" fill="#ef4444" radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </ChartCard>
            </div>

            <ChartCard title="Spending by category" empty={!byCategory.length}>
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={byCategory} dataKey="total" nameKey="name" innerRadius={55} outerRadius={95} paddingAngle={2}>
                    {byCategory.map((c, i) => <Cell key={c.name} fill={COLORS[i % COLORS.length]} />)}
                  </Pie>
                  <Tooltip formatter={tooltipFmt} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                </PieChart>
              </ResponsiveContainer>
            </ChartCard>

            <ChartCard title="Member contributions" subtitle="Who paid how much this month" empty={!byMember.length}>
              <ResponsiveContainer>
                <BarChart data={byMember} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="name" tick={axisTick} interval={0} angle={-18} textAnchor="end" height={48} />
                  <YAxis tick={axisTick} tickFormatter={(v) => `₹${v}`} width={64} />
                  <Tooltip formatter={tooltipFmt} />
                  <Bar dataKey="total" name="Contributed" fill="#059669" radius={[5, 5, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>

            <ChartCard title="Budget vs spending" empty={!budgetData.some((b) => b.amount > 0)}>
              <ResponsiveContainer>
                <BarChart data={budgetData} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="name" tick={axisTick} />
                  <YAxis tick={axisTick} tickFormatter={(v) => `₹${v}`} width={64} />
                  <Tooltip formatter={tooltipFmt} />
                  <Bar dataKey="amount" name="Amount" radius={[5, 5, 0, 0]}>
                    {budgetData.map((b, i) => <Cell key={b.name} fill={['#102344', '#059669', '#ef4444', '#f97316'][i]} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>

            <ChartCard title="Previous month comparison" subtitle="Current vs previous month" empty={!cmpData.some((c) => c.Current || c.Previous)}>
              <ResponsiveContainer>
                <LineChart data={cmpData} margin={{ top: 8, right: 16, left: 4, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="name" tick={axisTick} />
                  <YAxis tick={axisTick} tickFormatter={(v) => `₹${v}`} width={64} />
                  <Tooltip formatter={tooltipFmt} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line type="monotone" dataKey="Current" stroke="#059669" strokeWidth={2.5} dot={{ r: 4 }} />
                  <Line type="monotone" dataKey="Previous" stroke="#94a3b8" strokeWidth={2.5} dot={{ r: 4 }} />
                </LineChart>
              </ResponsiveContainer>
            </ChartCard>

            {!!data?.member_summary?.length && (
              <section className="card overflow-x-auto p-5 xl:col-span-2">
                <h2 className="font-bold text-navy-900">Member-wise summary</h2>
                <p className="mb-3 text-xs text-slate-500">Expected is the frozen monthly snapshot. Personal expenses do not reduce the room balance.</p>
                <table className="w-full min-w-[640px] text-left text-sm">
                  <thead><tr className="border-b border-slate-100 text-xs uppercase tracking-wide text-slate-400">
                    <th className="py-2 pr-3">Member</th><th className="py-2 pr-3">Expected</th><th className="py-2 pr-3">Contributed</th>
                    <th className="py-2 pr-3">Pending</th><th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Room purchases</th><th className="py-2">Personal</th>
                  </tr></thead>
                  <tbody>
                    {data.member_summary.map((m) => (
                      <tr key={m.user_id} className="border-b border-slate-50">
                        <td className="py-2.5 pr-3 font-semibold text-navy-900">{m.name}</td>
                        <td className="py-2.5 pr-3">{inr(m.expected)}</td>
                        <td className="py-2.5 pr-3">{inr(m.contributed)}</td>
                        <td className="py-2.5 pr-3">{inr(m.pending)}</td>
                        <td className="py-2.5 pr-3"><StatusBadge status={m.status} /></td>
                        <td className="py-2.5 pr-3">{inr(m.room_fund_purchases)}</td>
                        <td className="py-2.5">{inr(m.personal_expenses)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}

            {!!data?.fund_history?.length && (
              <section className="card p-5 xl:col-span-2">
                <h2 className="font-bold text-navy-900">Shared fund history</h2>
                <p className="mb-3 text-xs text-slate-500">Contributions in, room-fund expenses out, running balance.</p>
                <ul className="divide-y divide-slate-50">
                  {data.fund_history.map((t, i) => (
                    <li key={i} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
                      <span className="w-24 shrink-0 text-slate-400">{fmtDate(t.date)}</span>
                      <span className="min-w-0 flex-1 truncate font-medium text-navy-900">{t.label}</span>
                      <span className={`font-bold ${Number(t.amount) >= 0 ? 'text-brand-700' : 'text-red-600'}`}>
                        {Number(t.amount) >= 0 ? '+' : '−'}{inr(Math.abs(Number(t.amount)))}
                      </span>
                      <span className="w-28 text-right text-slate-500">Bal {inr(t.balance_after)}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        )}
    </div>
  )
}
