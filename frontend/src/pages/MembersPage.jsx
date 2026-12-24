import { useCallback, useEffect, useState } from 'react'
import { Copy, Crown, Loader2, Pencil, Trash2, UserPlus } from 'lucide-react'
import api from '../api/client'
import { Avatar, ConfirmDialog, EmptyState, ErrorState, Modal, PageHeader, Spinner, StatusBadge } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { currentMonth, errMsg, inr } from '../utils/format'

export default function MembersPage() {
  const { user, isAdmin } = useAuth(); const toast = useToast()
  const [room, setRoom] = useState(null)
  const [statusById, setStatusById] = useState({})
  const [loading, setLoading] = useState(true); const [error, setError] = useState('')
  const [email, setEmail] = useState(''); const [adding, setAdding] = useState(false)
  const [editMember, setEditMember] = useState(null); const [editAmount, setEditAmount] = useState(''); const [saving, setSaving] = useState(false)
  const [removeMember, setRemoveMember] = useState(null); const [removing, setRemoving] = useState(false)

  const load = useCallback(async () => {
    setLoading(true); setError('')
    try {
      const [roomRes, dashRes] = await Promise.all([
        api.get('/rooms/me'),
        api.get('/dashboard', { params: { month: currentMonth() } }).catch(() => ({ data: null })),
      ])
      setRoom(roomRes.data)
      const map = {}
      dashRes.data?.member_status?.forEach((m) => { map[m.user_id] = m })
      setStatusById(map)
    } catch (e) { setError(errMsg(e, 'Could not load members.')) }
    finally { setLoading(false) }
  }, [])
  useEffect(() => { load() }, [load])

  const copyInvite = async () => {
    try { await navigator.clipboard.writeText(room.invite_code); toast.success('Invite code copied!') }
    catch { toast.error('Could not copy. Code: ' + room.invite_code) }
  }
  const addMember = async (e) => {
    e.preventDefault(); setAdding(true)
    try { await api.post('/rooms/me/members', { email: email.trim() }); toast.success('Member added!'); setEmail(''); load() }
    catch (err) { toast.error(errMsg(err, 'Could not add member. They must have a RoomMate account.')) }
    finally { setAdding(false) }
  }
  const saveContribution = async (e) => {
    e.preventDefault(); setSaving(true)
    try {
      await api.patch(`/rooms/me/members/${editMember.user_id}`, { monthly_contribution: Number(editAmount) || 0 })
      toast.success('Contribution updated!'); setEditMember(null); load()
    } catch (err) { toast.error(errMsg(err)) } finally { setSaving(false) }
  }
  const doRemove = async () => {
    setRemoving(true)
    try { await api.delete(`/rooms/me/members/${removeMember.user_id}`); toast.success(`${removeMember.name} removed from the room.`); setRemoveMember(null); load() }
    catch (err) { toast.error(errMsg(err)) } finally { setRemoving(false) }
  }

  if (loading) return <Spinner label="Loading members…" />
  if (error) return <ErrorState message={error} onRetry={load} />
  const members = room?.members || []

  return (
    <div>
      <PageHeader title="Members" subtitle={`${room?.name || 'Your room'} · ${members.length} member${members.length === 1 ? '' : 's'}`}>
        {room?.invite_code && (
          <button onClick={copyInvite} className="btn-ghost"><Copy size={16} /> Invite code: <span className="font-mono font-bold">{room.invite_code}</span></button>
        )}
      </PageHeader>

      {isAdmin && (
        <form onSubmit={addMember} className="card mb-6 flex flex-col gap-3 p-5 sm:flex-row sm:items-end">
          <div className="flex-1">
            <label className="label">Add member by email (they need a RoomMate account)</label>
            <input type="email" required className="input" placeholder="roommate@example.com" value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <button disabled={adding} className="btn-green">{adding ? <Loader2 size={16} className="animate-spin" /> : <UserPlus size={16} />} Add member</button>
        </form>
      )}

      <div className="card">
        {members.length === 0
          ? <EmptyState title="No members yet" message="Share your invite code so roommates can join this room." />
          : (
            <ul className="divide-y divide-slate-50">
              {members.map((m) => {
                const st = statusById[m.user_id]
                return (
                  <li key={m.user_id} className="flex flex-wrap items-center gap-3 px-5 py-4 transition hover:bg-slate-50/70">
                    <Avatar name={m.name} size="h-11 w-11 text-sm" />
                    <div className="min-w-0 flex-1">
                      <p className="flex items-center gap-1.5 truncate text-sm font-semibold text-navy-900">
                        {m.name}
                        {m.role === 'admin' && <span className="inline-flex items-center gap-1 rounded-full bg-orange-50 px-2 py-0.5 text-[11px] font-bold text-orange-700"><Crown size={11} /> Admin</span>}
                        {m.user_id === user?.id && <span className="rounded-full bg-navy-50 px-2 py-0.5 text-[11px] font-bold text-navy-700">You</span>}
                        {m.is_active === false && <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-bold text-slate-500">Inactive</span>}
                      </p>
                      <p className="truncate text-xs text-slate-500">{m.email}{m.phone ? ` · ${m.phone}` : ''}</p>
                    </div>
                    <div className="text-right">
                      <p className="text-sm font-bold text-navy-900">{inr(m.monthly_contribution)}<span className="text-xs font-medium text-slate-400">/month</span></p>
                      {st && <p className="text-xs text-slate-500">Paid {inr(st.paid)} of {inr(st.expected)} this month</p>}
                    </div>
                    {st && <StatusBadge status={st.status} />}
                    {isAdmin && (
                      <div className="flex items-center gap-1">
                        <button className="icon-btn" title="Set monthly contribution" onClick={() => { setEditMember(m); setEditAmount(m.monthly_contribution ?? '') }}><Pencil size={16} /></button>
                        {m.user_id !== user?.id && (
                          <button className="icon-btn hover:!bg-red-50 hover:!text-red-600" title="Remove member" onClick={() => setRemoveMember(m)}><Trash2 size={16} /></button>
                        )}
                      </div>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
      </div>

      <Modal open={Boolean(editMember)} onClose={() => setEditMember(null)} title={`Contribution — ${editMember?.name || ''}`}>
        <form onSubmit={saveContribution} className="space-y-4">
          <div><label className="label">Monthly contribution (₹)</label>
            <input type="number" min="0" step="any" required className="input" value={editAmount} onChange={(e) => setEditAmount(e.target.value)} /></div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setEditMember(null)} className="btn-ghost">Cancel</button>
            <button disabled={saving} className="btn-green">{saving && <Loader2 size={16} className="animate-spin" />} Save</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog open={Boolean(removeMember)} onClose={() => setRemoveMember(null)} onConfirm={doRemove} busy={removing}
        title="Remove member?" message={`${removeMember?.name} will be removed from this room. Their past contributions and expenses stay in the records.`} />
    </div>
  )
}
