import { useCallback, useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard, Users, Wallet, Receipt, ChefHat, BarChart3, Bot, Settings, ShoppingCart,
  Bell, Menu, X, LogOut, ChevronsLeft, ChevronsRight, Home, CheckCheck,
} from 'lucide-react'
import api from '../api/client'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { Avatar } from './ui'
import { errMsg, fmtDateTime } from '../utils/format'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/members', label: 'Members', icon: Users },
  { to: '/contributions', label: 'Contributions', icon: Wallet },
  { to: '/expenses', label: 'Expenses', icon: Receipt },
  { to: '/cooking', label: 'Cooking', icon: ChefHat },
  { to: '/shopping', label: 'Shopping', icon: ShoppingCart },
  { to: '/ai', label: 'AI Assistant', icon: Bot },
  { to: '/reports', label: 'Reports', icon: BarChart3 },
  { to: '/settings', label: 'Settings', icon: Settings },
]

function Notifications() {
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(false)
  const ref = useRef(null)
  const toast = useToast()
  const unread = items.filter((n) => !n.is_read).length

  const load = useCallback(async () => {
    setLoading(true)
    try { setItems((await api.get('/notifications')).data || []) }
    catch { /* bell stays quiet on background load */ }
    finally { setLoading(false) }
  }, [])
  useEffect(() => { load() }, [load])
  useEffect(() => {
    const fn = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', fn)
    return () => document.removeEventListener('mousedown', fn)
  }, [])

  const markRead = async (n) => {
    if (n.is_read) return
    setItems((xs) => xs.map((x) => (x.id === n.id ? { ...x, is_read: true } : x)))
    try { await api.patch(`/notifications/${n.id}/read`) } catch (e) { toast.error(errMsg(e)) }
  }
  const markAll = async () => {
    setItems((xs) => xs.map((x) => ({ ...x, is_read: true })))
    try { await api.post('/notifications/read-all') } catch (e) { toast.error(errMsg(e)); load() }
  }

  return (
    <div className="relative" ref={ref}>
      <button onClick={() => { setOpen((o) => !o); if (!open) load() }} className="icon-btn relative !h-10 !w-10 rounded-xl border border-slate-200 bg-white" aria-label="Notifications">
        <Bell size={19} />
        {unread > 0 && <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">{unread > 9 ? '9+' : unread}</span>}
      </button>
      {open && (
        <div className="fade-in absolute right-0 z-50 mt-2 w-[min(22rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
            <p className="text-sm font-bold text-navy-900">Notifications</p>
            {unread > 0 && <button onClick={markAll} className="flex items-center gap-1 text-xs font-semibold text-brand-700 hover:underline"><CheckCheck size={14} /> Mark all read</button>}
          </div>
          <div className="max-h-96 overflow-y-auto">
            {loading && items.length === 0 ? <p className="px-4 py-8 text-center text-sm text-slate-500">Loading…</p>
              : items.length === 0 ? <p className="px-4 py-8 text-center text-sm text-slate-500">No notifications yet.</p>
              : items.map((n) => (
                <button key={n.id} onClick={() => markRead(n)} className={`block w-full border-b border-slate-50 px-4 py-3 text-left transition hover:bg-slate-50 ${n.is_read ? 'opacity-60' : ''}`}>
                  <div className="flex items-start gap-2">
                    {!n.is_read && <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-brand-500" />}
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-navy-900">{n.title}</p>
                      <p className="mt-0.5 text-sm text-slate-600">{n.message}</p>
                      <p className="mt-1 text-xs text-slate-400">{fmtDateTime(n.created_at)}</p>
                    </div>
                  </div>
                </button>
              ))}
          </div>
        </div>
      )}
    </div>
  )
}

export default function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  useEffect(() => setMobileOpen(false), [location.pathname])

  const doLogout = () => { logout(); navigate('/login') }
  const roomName = user?.room?.name || 'My Room'

  const sidebar = (mobile = false) => (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 px-5 py-5">
        <img src="/logo.png" alt="RoomMate logo" className="h-10 w-10 shrink-0 rounded-xl" />
        {(!collapsed || mobile) && (
          <div className="min-w-0">
            <p className="truncate text-base font-extrabold tracking-tight text-white">RoomMate</p>
            <p className="truncate text-xs text-slate-400">{roomName}</p>
          </div>
        )}
        {mobile && <button onClick={() => setMobileOpen(false)} className="ml-auto text-slate-400 hover:text-white"><X size={20} /></button>}
      </div>
      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-2">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === '/'} title={label}
            className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${isActive ? 'bg-white/10 text-white' : 'text-slate-400 hover:bg-white/5 hover:text-white'} ${collapsed && !mobile ? 'justify-center' : ''}`}>
            <Icon size={19} className="shrink-0" />
            {(!collapsed || mobile) && label}
          </NavLink>
        ))}
      </nav>
      <div className="border-t border-white/10 p-3">
        {(!collapsed || mobile) && (
          <div className="mb-2 flex items-center gap-3 px-2 py-1">
            <Avatar name={user?.name} size="h-9 w-9 text-xs" />
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-white">{user?.name}</p>
              <p className="truncate text-xs capitalize text-slate-400">{user?.role || 'member'}</p>
            </div>
          </div>
        )}
        {(!collapsed || mobile) && (
          <p className="px-2 pb-2 pt-1 text-[11px] text-slate-500">© 2026 RoomMate · by R. Arulbabu</p>
        )}
        <button onClick={doLogout} className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-slate-400 transition hover:bg-red-500/10 hover:text-red-400 ${collapsed && !mobile ? 'justify-center' : ''}`}>
          <LogOut size={19} /> {(!collapsed || mobile) && 'Logout'}
        </button>
        {!mobile && (
          <button onClick={() => setCollapsed((c) => !c)} className="mt-1 hidden w-full items-center justify-center rounded-xl px-3 py-2 text-slate-500 transition hover:bg-white/5 hover:text-white lg:flex" aria-label="Toggle sidebar">
            {collapsed ? <ChevronsRight size={18} /> : <ChevronsLeft size={18} />}
          </button>
        )}
      </div>
    </div>
  )

  return (
    <div className="min-h-screen">
      {/* Desktop sidebar */}
      <aside className={`no-print fixed inset-y-0 left-0 z-40 hidden bg-navy-900 transition-all duration-200 lg:block ${collapsed ? 'w-[4.5rem]' : 'w-64'}`}>
        {sidebar()}
      </aside>
      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="no-print fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-navy-900/50" onClick={() => setMobileOpen(false)} />
          <aside className="fade-in absolute inset-y-0 left-0 w-72 bg-navy-900">{sidebar(true)}</aside>
        </div>
      )}

      <div className={`transition-all duration-200 ${collapsed ? 'lg:pl-[4.5rem]' : 'lg:pl-64'}`}>
        <header className="no-print sticky top-0 z-30 flex items-center gap-3 border-b border-slate-200/80 bg-white/85 px-4 py-3 backdrop-blur sm:px-6">
          <button onClick={() => setMobileOpen(true)} className="icon-btn lg:hidden" aria-label="Open menu"><Menu size={21} /></button>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-bold text-navy-900 lg:hidden">RoomMate</p>
            <p className="hidden truncate text-sm text-slate-500 lg:block">{roomName} · Smart Food &amp; Expense Tracker</p>
          </div>
          <Notifications />
          <Avatar name={user?.name} size="h-10 w-10 text-sm" />
        </header>

        <main className="mx-auto w-full max-w-7xl px-4 pb-24 pt-6 sm:px-6 lg:pb-10">
          <Outlet />
        </main>
      </div>

      {/* Mobile bottom nav */}
      <nav className="no-print fixed inset-x-0 bottom-0 z-40 grid grid-cols-5 border-t border-slate-200 bg-white/95 backdrop-blur lg:hidden">
        {NAV.slice(0, 5).map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === '/'}
            className={({ isActive }) => `flex flex-col items-center gap-0.5 py-2.5 text-[10px] font-semibold transition ${isActive ? 'text-brand-700' : 'text-slate-400'}`}>
            <Icon size={20} />{label}
          </NavLink>
        ))}
      </nav>
    </div>
  )
}
