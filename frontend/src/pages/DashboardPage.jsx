import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Wallet, PiggyBank, Receipt, Scale, Clock, CalendarDays, Users, ArrowRightLeft, Plus } from 'lucide-react'
import api from '../api/client'
import { Avatar, EmptyState, ErrorState, MonthSelector, PageHeader, Spinner, StatCard, StatusBadge } from '../components/ui'
import { currentMonth, errMsg, inr, monthLabel } from '../utils/format'
import { useAuth } from '../context/AuthContext'

export default function DashboardPage() {
  const { user } = useAuth()
  const [month, setMonth] = useState(currentMonth())
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true); setError('')
    try { setData((await api.get('/dashboard', { params: { month } })).data) }
    catch (e) { setError(errMsg(e, 'Could not load dashboard.')) }
    finally { setLoading(false) }
  }, [month])
  useEffect(() => { load() }, [load])

  const balance = Number(data?.remaining_balance) || 0
  const pending = Number(data?.pending_contributions) || 0
  const carry = Number(data?.carry_forward_balance) || 0
  const prev = data?.previous_month

  return (
    <div>
      <PageHeader title={`Vanakkam, ${user?.name?.split(' ')[0] || 'there'} 👋`}
        subtitle={`${user?.room?.name || 'Your room'} · ${monthLabel(month)} overview`}>
        <MonthSelector month={month} onChange={setMonth} />
        <Link to="/expenses" className="btn-green"><Plus size={17} /> Add expense</Link>
      </PageHeader>

      {loading ? <Spinner label="Loading dashboard…" />
        : error ? <ErrorState message={error} onRetry={load} />
        : !data ? <EmptyState title="No data for this month" message="Add contributions and expenses to see your dashboard." />
        : (
        <>
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <StatCard icon={PiggyBank} label="Monthly budget" value={inr(data.monthly_budget)} tone="navy"
              sub={`${data.members_count ?? 0} member${data.members_count === 1 ? '' : 's'} contributing`} />
            <StatCard icon={Wallet} label="Collected" value={inr(data.total_collected)} tone="green"
              sub={Number(data.monthly_budget) > 0 ? `${Math.min(100, Math.round((Number(data.total_collected) / Number(data.monthly_budget)) * 100))}% of budget collected` : 'Contributions received'} />
            <StatCard icon={Receipt} label="Room fund spent" value={inr(data.room_fund_expenses ?? data.month_expenses)} tone="red"
              sub={`Today: ${inr(data.today_room_fund_expenses ?? data.today_expenses)} · Personal (not from fund): ${inr(data.personal_expenses)}`} />
            <StatCard icon={Scale} label="Remaining balance" value={inr(balance)} tone={balance < 0 ? 'red' : 'green'}
              valueClass={balance < 0 ? '!text-red-600' : '!text-brand-700'}
              sub={balance < 0 ? 'Over budget — collect pending contributions' : 'Collected − room fund spent'} />
            <StatCard icon={Clock} label="Pending contributions" value={inr(pending)} tone={pending > 0 ? 'orange' : 'green'}
              valueClass={pending > 0 ? '!text-orange-600' : ''} sub={pending > 0 ? 'Yet to be collected this month' : 'Everyone has paid 🎉'} />
            <StatCard icon={CalendarDays} label="Today's expenses" value={inr(data.today_room_fund_expenses ?? data.today_expenses)} tone="orange" sub={`Room fund · Personal today: ${inr(data.today_personal_expenses)}`} />
            <StatCard icon={Users} label="Members" value={data.members_count ?? 0} tone="navy" sub="Active in this room" />
            <StatCard icon={ArrowRightLeft} label="Carry-forward" value={inr(carry)} tone={carry < 0 ? 'red' : 'slate'}
              sub={prev ? `From ${monthLabel(prev.month)}` : 'From previous month'} />
          </div>

          {(carry !== 0 || prev) && (
            <div className="card mt-4 flex flex-wrap items-center gap-x-6 gap-y-2 border-l-4 !border-l-orange-400 px-5 py-4 text-sm">
              <span className="font-semibold text-navy-900">Carry-forward note</span>
              <span className="text-slate-600">
                {inr(carry)} carried into {monthLabel(month)}
                {prev && <> · Previous month ({monthLabel(prev.month)}): collected {inr(prev.collected)}, spent {inr(prev.expenses)}, balance {inr(prev.balance)}</>}
              </span>
            </div>
          )}

          <div className="card mt-6">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <h2 className="font-bold text-navy-900">Member payment status</h2>
              <Link to="/contributions" className="text-sm font-semibold text-brand-700 hover:underline">View contributions</Link>
            </div>
            {!data.member_status?.length
              ? <EmptyState title="No members yet" message="Invite your roommates from the Members page to start tracking contributions." />
              : (
                <ul className="divide-y divide-slate-50">
                  {data.member_status.map((m) => {
                    const pct = Number(m.expected) > 0 ? Math.min(100, (Number(m.paid) / Number(m.expected)) * 100) : 100
                    return (
                      <li key={m.user_id} className="flex flex-wrap items-center gap-3 px-5 py-3.5 transition hover:bg-slate-50/70">
                        <Avatar name={m.name} />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-semibold text-navy-900">{m.name}</p>
                          <div className="mt-1.5 h-1.5 w-full max-w-xs overflow-hidden rounded-full bg-slate-100">
                            <div className={`h-full rounded-full transition-all ${pct >= 100 ? 'bg-brand-500' : pct > 0 ? 'bg-orange-400' : 'bg-red-400'}`} style={{ width: `${pct}%` }} />
                          </div>
                        </div>
                        <p className="text-sm text-slate-600"><span className="font-bold text-navy-900">{inr(m.paid)}</span> / {inr(m.expected)}</p>
                        <StatusBadge status={m.status} />
                      </li>
                    )
                  })}
                </ul>
              )}
          </div>
        </>
      )}
    </div>
  )
}
