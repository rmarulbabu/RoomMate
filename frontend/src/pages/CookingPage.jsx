import { useCallback, useEffect, useState } from 'react'
import { ChefHat, Coffee, Moon, Sun, X } from 'lucide-react'
import api from '../api/client'
import { Avatar, EmptyState, ErrorState, PageHeader, Spinner } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { errMsg } from '../utils/format'

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const MEALS = [
  { key: 'breakfast', label: 'Breakfast', icon: Coffee },
  { key: 'lunch', label: 'Lunch', icon: Sun },
  { key: 'dinner', label: 'Dinner', icon: Moon },
]
// JS getDay(): 0=Sun..6=Sat -> index into DAYS (Mon first)
const todayIdx = (new Date().getDay() + 6) % 7
const norm = (v) => String(v ?? '').trim().toLowerCase()
const dayMatches = (v, day) => Number(v) === DAYS.indexOf(day) // backend: 0=Monday..6=Sunday

export default function CookingPage() {
  const toast = useToast()
  const [slots, setSlots] = useState([]); const [members, setMembers] = useState([])
  const [loading, setLoading] = useState(true); const [error, setError] = useState('')
  const [savingKey, setSavingKey] = useState('')

  const load = useCallback(async () => {
    setLoading(true); setError('')
    try {
      const [c, r] = await Promise.all([api.get('/cooking'), api.get('/rooms/me').catch(() => ({ data: { members: [] } }))])
      setSlots(Array.isArray(c.data) ? c.data : c.data?.items || [])
      setMembers(r.data?.members || [])
    } catch (e) { setError(errMsg(e, 'Could not load the cooking schedule.')) }
    finally { setLoading(false) }
  }, [])
  useEffect(() => { load() }, [load])

  const slotFor = (day, meal) => slots.find((s) => dayMatches(s.day_of_week, day) && norm(s.meal) === meal)

  const assign = async (day, meal, memberUserId) => {
    const key = `${day}-${meal}`; setSavingKey(key)
    const existing = slotFor(day, meal)
    try {
      if (!memberUserId) {
        if (existing) { await api.delete(`/cooking/${existing.id}`); toast.success(`${day} ${meal} cleared.`) }
      } else {
        await api.put('/cooking', {
          day_of_week: DAYS.indexOf(day), meal,
          member_user_id: isNaN(Number(memberUserId)) ? memberUserId : Number(memberUserId),
        })
        toast.success(`${day} ${meal} assigned!`)
      }
      const { data } = await api.get('/cooking')
      setSlots(Array.isArray(data) ? data : data?.items || [])
    } catch (e) { toast.error(errMsg(e)) }
    finally { setSavingKey('') }
  }

  if (loading) return <Spinner label="Loading cooking schedule…" />
  if (error) return <ErrorState message={error} onRetry={load} />

  return (
    <div>
      <PageHeader title="Cooking schedule" subtitle="Who cooks what, every day of the week. Pick a member for each meal." />
      {members.length === 0
        ? <div className="card"><EmptyState title="No members yet" message="Add roommates first, then assign cooking duties here." /></div>
        : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
            {DAYS.map((day, i) => {
              const isToday = i === todayIdx
              return (
                <section key={day} className={`card p-5 transition hover:shadow-lg ${isToday ? 'ring-2 ring-brand-500' : ''}`}>
                  <div className="mb-4 flex items-center justify-between">
                    <h2 className="flex items-center gap-2 font-bold text-navy-900"><ChefHat size={17} className={isToday ? 'text-brand-600' : 'text-slate-400'} /> {day}</h2>
                    {isToday && <span className="rounded-full bg-brand-50 px-2.5 py-1 text-[11px] font-bold uppercase tracking-wide text-brand-700">Today</span>}
                  </div>
                  <div className="space-y-3">
                    {MEALS.map(({ key, label, icon: Icon }) => {
                      const slot = slotFor(day, key)
                      const saving = savingKey === `${day}-${key}`
                      return (
                        <div key={key} className="rounded-xl bg-slate-50 p-3">
                          <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                            <Icon size={13} /> {label}
                            {slot?.member_name && <span className="ml-auto flex items-center gap-1.5 normal-case tracking-normal text-navy-800"><Avatar name={slot.member_name} size="h-5 w-5 text-[9px]" /> {slot.member_name}</span>}
                          </p>
                          <div className="flex items-center gap-1.5">
                            <select aria-label={`${day} ${label} cook`} disabled={saving}
                              className="input !py-2 text-sm" value={slot?.member_user_id ?? ''}
                              onChange={(e) => assign(day, key, e.target.value)}>
                              <option value="">— Not assigned —</option>
                              {members.map((m) => <option key={m.user_id} value={m.user_id}>{m.name}</option>)}
                            </select>
                            {slot && (
                              <button aria-label={`Clear ${day} ${label}`} disabled={saving} onClick={() => assign(day, key, '')}
                                className="icon-btn shrink-0 hover:!bg-red-50 hover:!text-red-600"><X size={15} /></button>
                            )}
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </section>
              )
            })}
          </div>
        )}
    </div>
  )
}
