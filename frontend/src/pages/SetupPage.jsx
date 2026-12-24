import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Home, KeyRound, Loader2, LogOut, PlusCircle } from 'lucide-react'
import api from '../api/client'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { errMsg } from '../utils/format'

export default function SetupPage() {
  const { user, refreshUser, logout } = useAuth()
  const toast = useToast(); const navigate = useNavigate()
  const [tab, setTab] = useState('create')
  const [create, setCreate] = useState({ name: '', default_contribution: '' })
  const [invite, setInvite] = useState('')
  const [busy, setBusy] = useState(false)

  const done = async (msg) => { await refreshUser(); toast.success(msg); navigate('/', { replace: true }) }
  const submitCreate = async (e) => {
    e.preventDefault(); setBusy(true)
    try {
      await api.post('/rooms', { name: create.name.trim(), default_contribution: Number(create.default_contribution) || 0 })
      await done('Room created! Share the invite code with your roommates.')
    } catch (err) { toast.error(errMsg(err, 'Could not create room.')) } finally { setBusy(false) }
  }
  const submitJoin = async (e) => {
    e.preventDefault(); setBusy(true)
    try {
      await api.post('/rooms/join', { invite_code: invite.trim() })
      await done('You joined the room!')
    } catch (err) { toast.error(errMsg(err, 'Could not join. Check the invite code.')) } finally { setBusy(false) }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-navy-50 via-white to-brand-50 px-4 py-10">
      <div className="w-full max-w-lg">
        <div className="mb-6 text-center">
          <span className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-navy-800 text-white"><Home size={24} /></span>
          <h1 className="text-2xl font-extrabold tracking-tight text-navy-900">Set up your room{user?.name ? `, ${user.name.split(' ')[0]}` : ''}</h1>
          <p className="mt-1 text-sm text-slate-500">Create a new room for your group, or join one with an invite code.</p>
        </div>
        <div className="card p-6 sm:p-7">
          <div className="mb-6 grid grid-cols-2 gap-1 rounded-xl bg-slate-100 p-1">
            {[['create', 'Create room', PlusCircle], ['join', 'Join room', KeyRound]].map(([key, label, Icon]) => (
              <button key={key} onClick={() => setTab(key)}
                className={`flex items-center justify-center gap-2 rounded-lg py-2.5 text-sm font-semibold transition ${tab === key ? 'bg-white text-navy-900 shadow-sm' : 'text-slate-500 hover:text-navy-800'}`}>
                <Icon size={16} /> {label}
              </button>
            ))}
          </div>
          {tab === 'create' ? (
            <form onSubmit={submitCreate} className="space-y-4">
              <div><label className="label">Room name</label>
                <input required className="input" placeholder="e.g. Sunrise PG – Room 4" value={create.name} onChange={(e) => setCreate({ ...create, name: e.target.value })} /></div>
              <div><label className="label">Default monthly contribution (₹ per member)</label>
                <input required type="number" min="0" step="any" className="input" placeholder="e.g. 3000" value={create.default_contribution} onChange={(e) => setCreate({ ...create, default_contribution: e.target.value })} /></div>
              <button disabled={busy} className="btn-green w-full !py-3">{busy && <Loader2 size={17} className="animate-spin" />} Create room</button>
            </form>
          ) : (
            <form onSubmit={submitJoin} className="space-y-4">
              <div><label className="label">Invite code</label>
                <input required className="input text-center font-mono text-lg tracking-widest" placeholder="ABC123" value={invite} onChange={(e) => setInvite(e.target.value)} /></div>
              <p className="text-xs text-slate-500">Ask your room admin for the invite code shown in their Settings page.</p>
              <button disabled={busy} className="btn-primary w-full !py-3">{busy && <Loader2 size={17} className="animate-spin" />} Join room</button>
            </form>
          )}
        </div>
        <button onClick={() => { logout(); navigate('/login') }} className="mx-auto mt-5 flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-red-600">
          <LogOut size={15} /> Logout
        </button>
      </div>
    </div>
  )
}
