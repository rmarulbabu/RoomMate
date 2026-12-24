import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Home, Loader2 } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { errMsg } from '../utils/format'

function Shell({ title, subtitle, children, footer }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-navy-50 via-white to-brand-50 px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-center justify-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-navy-800 text-white"><Home size={22} /></span>
          <div>
            <p className="text-xl font-extrabold tracking-tight text-navy-900">RoomMate</p>
            <p className="text-xs text-slate-500">Smart Food &amp; Expense Tracker</p>
          </div>
        </div>
        <div className="card p-7">
          <h1 className="text-xl font-extrabold text-navy-900">{title}</h1>
          <p className="mb-6 mt-1 text-sm text-slate-500">{subtitle}</p>
          {children}
        </div>
        <p className="mt-5 text-center text-sm text-slate-500">{footer}</p>
        <div className="mt-6 rounded-2xl border border-slate-200 bg-white/70 px-5 py-4 text-center">
          <p className="text-xs uppercase tracking-wide text-slate-400">Developed by</p>
          <p className="mt-1 font-bold text-navy-900">R. Arulbabu</p>
          <p className="text-xs text-slate-500">Python Full Stack Developer</p>
          <p className="mt-2 text-xs font-semibold text-brand-700">
            <a href="https://github.com/rmarulbabu" target="_blank" rel="noreferrer" className="hover:underline">GitHub</a>
            <span className="mx-2 text-slate-300">|</span>
            <a href="https://linkedin.com/in/rmarulbabu" target="_blank" rel="noreferrer" className="hover:underline">LinkedIn</a>
            <span className="mx-2 text-slate-300">|</span>
            <a href="https://codebyarul.onrender.com" target="_blank" rel="noreferrer" className="hover:underline">Portfolio</a>
          </p>
        </div>
      </div>
    </div>
  )
}

const goNext = (user, navigate) =>
  navigate(user?.room_id || user?.room?.id ? '/' : '/setup', { replace: true })

export function LoginPage() {
  const { login } = useAuth(); const toast = useToast(); const navigate = useNavigate()
  const [form, setForm] = useState({ email: '', password: '' }); const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault(); setBusy(true)
    try { const u = await login(form); toast.success(`Welcome back, ${u.name}!`); goNext(u, navigate) }
    catch (err) { toast.error(errMsg(err, 'Login failed. Check your email and password.')) }
    finally { setBusy(false) }
  }
  return (
    <Shell title="Welcome back" subtitle="Login to your room dashboard."
      footer={<>New to RoomMate? <Link to="/register" className="font-semibold text-brand-700 hover:underline">Create an account</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        <div><label className="label">Email</label>
          <input type="email" required className="input" placeholder="you@example.com" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
        <div><label className="label">Password</label>
          <input type="password" required className="input" placeholder="••••••••" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></div>
        <button disabled={busy} className="btn-primary w-full !py-3">{busy && <Loader2 size={17} className="animate-spin" />} Login</button>
      </form>
    </Shell>
  )
}

export function RegisterPage() {
  const { register } = useAuth(); const toast = useToast(); const navigate = useNavigate()
  const [form, setForm] = useState({ name: '', email: '', phone: '', password: '' }); const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault(); setBusy(true)
    try {
      const payload = { name: form.name.trim(), email: form.email.trim(), password: form.password }
      if (form.phone.trim()) payload.phone = form.phone.trim()
      const u = await register(payload); toast.success('Account created! Now set up your room.'); goNext(u, navigate)
    } catch (err) { toast.error(errMsg(err, 'Registration failed.')) }
    finally { setBusy(false) }
  }
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  return (
    <Shell title="Create your account" subtitle="Start tracking your room’s food and expenses together."
      footer={<>Already have an account? <Link to="/login" className="font-semibold text-brand-700 hover:underline">Login</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        <div><label className="label">Full name</label><input required className="input" placeholder="Your name" value={form.name} onChange={set('name')} /></div>
        <div><label className="label">Email</label><input type="email" required className="input" placeholder="you@example.com" value={form.email} onChange={set('email')} /></div>
        <div><label className="label">Phone <span className="normal-case text-slate-400">(optional)</span></label><input className="input" placeholder="+91 …" value={form.phone} onChange={set('phone')} /></div>
        <div><label className="label">Password</label><input type="password" required minLength={6} className="input" placeholder="At least 6 characters" value={form.password} onChange={set('password')} /></div>
        <button disabled={busy} className="btn-green w-full !py-3">{busy && <Loader2 size={17} className="animate-spin" />} Create account</button>
      </form>
    </Shell>
  )
}
