import { useEffect, useState } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './context/AuthContext'
import Layout from './components/Layout'
import { Spinner } from './components/ui'
import { LoginPage, RegisterPage } from './pages/AuthPages'
import SetupPage from './pages/SetupPage'
import DashboardPage from './pages/DashboardPage'
import MembersPage from './pages/MembersPage'
import ContributionsPage from './pages/ContributionsPage'
import ExpensesPage from './pages/ExpensesPage'
import CookingPage from './pages/CookingPage'
import ReportsPage from './pages/ReportsPage'
import SettingsPage from './pages/SettingsPage'
import AiPage from './pages/AiPage'
import ShoppingPage from './pages/ShoppingPage'

const FullSpinner = () => (
  <div className="flex min-h-screen items-center justify-center bg-slate-50"><Spinner label="Loading RoomMate…" /></div>
)


function PrivacyPage() {
  return (
    <div className="mx-auto max-w-2xl px-5 py-12 text-slate-700">
      <div className="flex items-center gap-3">
        <img src="/logo.png" alt="RoomMate" className="h-12 w-12 rounded-2xl" />
        <div><h1 className="text-2xl font-extrabold text-navy-900">RoomMate</h1>
        <p className="text-sm text-slate-500">Smart Food &amp; Expense Tracker</p></div>
      </div>
      <h2 className="mt-8 text-lg font-bold text-navy-900">Privacy Policy</h2>
      <p className="mt-3 text-sm leading-6">RoomMate helps roommates track shared food funds, contributions and daily expenses. We collect only the information needed to run your room: your name, email address, and the contributions, expenses and schedules you add. If you sign in with Google, we receive your name and email address from Google to create your account.</p>
      <p className="mt-3 text-sm leading-6">Your data is visible only to members of your room. We do not sell your data or use it for advertising. You can request deletion of your account and data by contacting the developer.</p>
      <p className="mt-3 text-sm leading-6">Developer: R. Arulbabu · rmarulbabu@gmail.com</p>
      <p className="mt-6 text-sm"><a href="/login" className="font-semibold text-brand-700 hover:underline">Open RoomMate</a></p>
    </div>
  )
}

function Protected({ children, requireRoom = true }) {
  const { user, loading, hasRoom } = useAuth()
  if (loading) return <FullSpinner />
  if (!user) return <Navigate to="/login" replace />
  if (requireRoom && !hasRoom) return <Navigate to="/setup" replace />
  if (!requireRoom && hasRoom) return <Navigate to="/" replace />
  return children
}

function PublicOnly({ children }) {
  const { user, loading, hasRoom } = useAuth()
  if (loading) return <FullSpinner />
  if (user) return <Navigate to={hasRoom ? '/' : '/setup'} replace />
  return children
}

function Splash() {
  const [hide, setHide] = useState(false)
  const [gone, setGone] = useState(false)
  useEffect(() => {
    const t1 = setTimeout(() => setHide(true), 2400)
    const t2 = setTimeout(() => setGone(true), 2950)
    return () => { clearTimeout(t1); clearTimeout(t2) }
  }, [])
  if (gone) return null
  return (
    <div className={`splash ${hide ? 'hide' : ''}`} aria-hidden="true">
      <div className="splash-logo-wrap">
        <div className="splash-ring" />
        <img src="/logo.png" alt="" className="splash-logo" />
        <div className="splash-shine" />
      </div>
      <p className="splash-title">Room<span>Mate</span></p>
      <p className="splash-sub">Smart Food &amp; Expense Tracker</p>
      <div className="splash-bar"><i /></div>
      <p className="splash-dev">Developed by R. Arulbabu</p>
    </div>
  )
}

export default function App() {
  return (
    <>
    <Splash />
    <Routes>
      <Route path="/privacy" element={<PrivacyPage />} />
      <Route path="/login" element={<PublicOnly><LoginPage /></PublicOnly>} />
      <Route path="/register" element={<PublicOnly><RegisterPage /></PublicOnly>} />
      <Route path="/setup" element={<Protected requireRoom={false}><SetupPage /></Protected>} />
      <Route element={<Protected><Layout /></Protected>}>
        <Route index element={<DashboardPage />} />
        <Route path="members" element={<MembersPage />} />
        <Route path="contributions" element={<ContributionsPage />} />
        <Route path="expenses" element={<ExpensesPage />} />
        <Route path="cooking" element={<CookingPage />} />
        <Route path="shopping" element={<ShoppingPage />} />
        <Route path="ai" element={<AiPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </>
  )
}