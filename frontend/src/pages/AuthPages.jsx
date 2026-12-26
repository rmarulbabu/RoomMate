import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Home, Loader2 } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { errMsg } from '../utils/format'
import api from '../api/client'

function Shell({ title, subtitle, children, footer }) {
  return (
    <div className="flex min-h-screen flex-col items-center bg-gradient-to-br from-navy-50 via-white to-brand-50 px-4 pb-6 pt-10">
      <div className="flex w-full max-w-md flex-1 flex-col justify-center">
        <div className="mb-6 flex items-center justify-center gap-3">
          <img src="/logo.png" alt="RoomMate logo" className="h-14 w-14 rounded-2xl shadow-md" />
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
      </div>
      <div className="mt-8 flex items-center gap-2 rounded-full bg-black px-5 py-2.5 text-xs text-slate-300 shadow-lg shadow-black/20 ring-1 ring-amber-400/40">
        <span className="text-amber-400">✦</span>
        <span>Crafted by <span className="font-bold text-amber-400">R. Arulbabu</span></span>
        <span className="text-slate-600">|</span>
        <a href="https://github.com/rmarulbabu" target="_blank" rel="noreferrer" className="font-medium text-white hover:text-amber-300">GitHub</a>
        <span className="text-slate-600">·</span>
        <a href="https://linkedin.com/in/rmarulbabu" target="_blank" rel="noreferrer" className="font-medium text-white hover:text-amber-300">LinkedIn</a>
      </div>
    </div>
  )
}


function GoogleButton() {
  const { googleLogin } = useAuth(); const toast = useToast(); const navigate = useNavigate()
  const ref = useRef(null)
  const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID
  useEffect(() => {
    if (!clientId || !ref.current) return
    const render = () => {
      if (!window.google?.accounts?.id) return
      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: async (res) => {
          try { const u = await googleLogin(res.credential); toast.success(`Welcome, ${u.name}!`); goNext(u, navigate) }
          catch (err) { toast.error(errMsg(err, 'Google login failed. Try again.')) }
        },
      })
      window.google.accounts.id.renderButton(ref.current, { theme: 'outline', size: 'large', width: 320, text: 'continue_with', shape: 'pill' })
    }
    if (window.google?.accounts?.id) render()
    else {
      const sc = document.createElement('script')
      sc.src = 'https://accounts.google.com/gsi/client'; sc.async = true; sc.onload = render
      document.head.appendChild(sc)
    }
  }, [])
  if (!clientId) return null
  return (
    <div className="mt-5">
      <div className="flex items-center gap-3 text-xs text-slate-400"><span className="h-px flex-1 bg-slate-200" />or<span className="h-px flex-1 bg-slate-200" /></div>
      <div ref={ref} className="mt-4 flex justify-center" />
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
      <GoogleButton />
    </Shell>
  )
}

export function RegisterPage() {
  const { register } = useAuth(); const toast = useToast(); const navigate = useNavigate()
  const [form, setForm] = useState({ name: '', email: '', phone: '', password: '', otp: '' })
  const [busy, setBusy] = useState(false)
  const [sending, setSending] = useState(false)
  const [codeSentTo, setCodeSentTo] = useState('')
  const [countdown, setCountdown] = useState(0)

  useEffect(() => {
    if (countdown <= 0) return
    const t = setTimeout(() => setCountdown((c) => c - 1), 1000)
    return () => clearTimeout(t)
  }, [countdown])

  const sendCode = async () => {
    const email = form.email.trim().toLowerCase()
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) { toast.error('Enter a valid email address first.'); return }
    setSending(true)
    try {
      await api.post('/auth/send-otp', { email })
      setCodeSentTo(email); setCountdown(60)
      toast.success('Verification code sent. Check your email inbox.')
    } catch (err) { toast.error(errMsg(err, 'Could not send the code. Try again.')) }
    finally { setSending(false) }
  }

  const submit = async (e) => {
    e.preventDefault()
    if (!codeSentTo) { toast.error('Tap "Send code" and enter the code from your email first.'); return }
    if (codeSentTo !== form.email.trim().toLowerCase()) { toast.error('Email changed — send a new code to this email.'); return }
    if (!/^\d{6}$/.test(form.otp.trim())) { toast.error('Enter the 6-digit code sent to your email.'); return }
    setBusy(true)
    try {
      const payload = { name: form.name.trim(), email: form.email.trim(), password: form.password, otp: form.otp.trim() }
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
        <div><label className="label">Email</label>
          <div className="flex gap-2">
            <input type="email" required className="input flex-1" placeholder="you@example.com" value={form.email} onChange={set('email')} />
            <button type="button" onClick={sendCode} disabled={sending || countdown > 0} className="btn-ghost shrink-0 whitespace-nowrap">
              {sending && <Loader2 size={15} className="animate-spin" />}
              {countdown > 0 ? `Resend in ${countdown}s` : codeSentTo ? 'Resend code' : 'Send code'}
            </button>
          </div>
          {codeSentTo && <p className="mt-1.5 text-xs text-slate-500">Code sent to {codeSentTo}. It expires in 10 minutes.</p>}
        </div>
        <div><label className="label">Verification code</label>
          <input required inputMode="numeric" autoComplete="one-time-code" maxLength={6} className="input tracking-[0.3em]" placeholder="6-digit code" value={form.otp}
            onChange={(e) => setForm({ ...form, otp: e.target.value.replace(/\D/g, '').slice(0, 6) })} /></div>
        <div><label className="label">Phone <span className="normal-case text-slate-400">(optional)</span></label><input className="input" placeholder="+91 …" value={form.phone} onChange={set('phone')} /></div>
        <div><label className="label">Password</label><input type="password" required minLength={8} className="input" placeholder="At least 8 characters, letters + numbers" value={form.password} onChange={set('password')} /></div>
        <button disabled={busy} className="btn-green w-full !py-3">{busy && <Loader2 size={17} className="animate-spin" />} Create account</button>
      </form>
      <GoogleButton />
    </Shell>
  )
}
