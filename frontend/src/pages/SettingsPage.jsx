import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Copy, Loader2, LogOut, Save } from 'lucide-react'
import api from '../api/client'
import { Avatar, ErrorState, PageHeader, Spinner } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { enablePush } from '../utils/push'
import { useToast } from '../context/ToastContext'
import { errMsg, inr } from '../utils/format'

export default function SettingsPage() {
  const { user, isAdmin, logout, refreshUser } = useAuth()
  const toast = useToast(); const navigate = useNavigate()
  const [room, setRoom] = useState(null)
  const [form, setForm] = useState({ name: '', default_contribution: '' })
  const [loading, setLoading] = useState(true); const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    setLoading(true); setError('')
    try {
      const { data } = await api.get('/rooms/me')
      setRoom(data)
      setForm({ name: data.name || '', default_contribution: data.default_contribution ?? '' })
    } catch (e) { setError(errMsg(e, 'Could not load room settings.')) }
    finally { setLoading(false) }
  }, [])
  useEffect(() => { load() }, [load])

  const save = async (e) => {
    e.preventDefault(); setSaving(true)
    try {
      await api.patch('/rooms/me', { name: form.name.trim(), default_contribution: Number(form.default_contribution) || 0 })
      toast.success('Room settings saved!')
      await Promise.all([load(), refreshUser().catch(() => {})])
    } catch (err) { toast.error(errMsg(err)) } finally { setSaving(false) }
  }
  const copyInvite = async () => {
    try { await navigator.clipboard.writeText(room.invite_code); toast.success('Invite code copied! Share it with your roommates.') }
    catch { toast.error('Could not copy. Code: ' + room.invite_code) }
  }

  if (loading) return <Spinner label="Loading settings…" />
  if (error) return <ErrorState message={error} onRetry={load} />

  return (
    <div>
      <PageHeader title="Settings" subtitle="Room settings, invite code and your profile" />
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="card p-6">
          <h2 className="mb-1 font-bold text-navy-900">Room settings</h2>
          <p className="mb-5 text-sm text-slate-500">{isAdmin ? 'Only the admin can change these.' : 'Only the room admin can change these settings.'}</p>
          <form onSubmit={save} className="space-y-4">
            <div><label className="label">Room name</label>
              <input required disabled={!isAdmin} className="input disabled:bg-slate-50 disabled:text-slate-500" value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
            <div><label className="label">Default monthly contribution (₹ per member)</label>
              <input required disabled={!isAdmin} type="number" min="0" step="any" className="input disabled:bg-slate-50 disabled:text-slate-500"
                value={form.default_contribution} onChange={(e) => setForm({ ...form, default_contribution: e.target.value })} /></div>
            {isAdmin && <button disabled={saving} className="btn-green">{saving ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />} Save settings</button>}
          </form>

          <div className="mt-7 rounded-2xl bg-slate-50 p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Invite code</p>
            <div className="mt-2 flex items-center gap-3">
              <code className="flex-1 rounded-xl border border-dashed border-slate-300 bg-white px-4 py-3 text-center font-mono text-lg font-bold tracking-[0.25em] text-navy-900">{room?.invite_code || '—'}</code>
              <button onClick={copyInvite} className="btn-primary"><Copy size={16} /> Copy</button>
            </div>
            <p className="mt-2 text-xs text-slate-500">Roommates can join with this code after creating their account. Default contribution: {inr(room?.default_contribution)}/month.</p>
          </div>
        </section>

        <section className="card h-fit p-6">
          <h2 className="mb-5 font-bold text-navy-900">Your profile</h2>
          <div className="flex items-center gap-4">
            <Avatar name={user?.name} size="h-14 w-14 text-lg" />
            <div className="min-w-0">
              <p className="truncate text-lg font-bold text-navy-900">{user?.name}</p>
              <p className="truncate text-sm text-slate-500">{user?.email}</p>
              {user?.phone && <p className="text-sm text-slate-500">{user.phone}</p>}
            </div>
          </div>
          <dl className="mt-6 space-y-3 text-sm">
            <div className="flex justify-between border-b border-slate-50 pb-3"><dt className="text-slate-500">Role</dt><dd className="font-semibold capitalize text-navy-900">{user?.role || 'member'}</dd></div>
            <div className="flex justify-between border-b border-slate-50 pb-3"><dt className="text-slate-500">Room</dt><dd className="font-semibold text-navy-900">{room?.name || user?.room?.name || '—'}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Members</dt><dd className="font-semibold text-navy-900">{room?.members?.length ?? '—'}</dd></div>
          </dl>
          <button onClick={() => { logout(); navigate('/login') }} className="btn-danger mt-7 w-full"><LogOut size={16} /> Logout</button>
        </section>

        <section className="card h-fit p-6">
          <h2 className="mb-1 font-bold text-navy-900">Notifications</h2>
          <p className="text-sm text-slate-500">Innaiku expense add pannalana, night 8 PM, 9 PM, 10 PM ku phone la automatic reminder varum.</p>
          <button onClick={async () => { try { await enablePush(); toast.success('Notifications on aayiduchu 🔔') } catch (e) { toast.error(e.message) } }} className="btn-primary mt-4 w-full">Enable Notifications</button>
        </section>

        <section className="card h-fit p-6">
          <h2 className="mb-1 font-bold text-navy-900">About RoomMate</h2>
          <p className="text-sm text-slate-500">Smart Food &amp; Expense Tracker · Version 1.0</p>
          <div className="mt-5 border-t border-slate-100 pt-5">
            <p className="text-xs uppercase tracking-wide text-slate-400">Designed &amp; Developed by</p>
            <p className="mt-1 text-lg font-bold text-navy-900">R. Arulbabu</p>
            <p className="text-sm text-slate-500">Python Full Stack Developer · Coimbatore, India</p>
            <p className="mt-3 text-sm font-semibold text-brand-700">
              <a href="https://github.com/rmarulbabu" target="_blank" rel="noreferrer" className="hover:underline">GitHub</a>
              <span className="mx-2 text-slate-300">|</span>
              <a href="https://linkedin.com/in/rmarulbabu" target="_blank" rel="noreferrer" className="hover:underline">LinkedIn</a>
              <span className="mx-2 text-slate-300">|</span>
              <a href="https://codebyarul.onrender.com" target="_blank" rel="noreferrer" className="hover:underline">Portfolio</a>
            </p>
          </div>
        </section>
      </div>
    </div>
  )
}
