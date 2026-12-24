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

const FullSpinner = () => (
  <div className="flex min-h-screen items-center justify-center bg-slate-50"><Spinner label="Loading RoomMate…" /></div>
)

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
      <Route path="/login" element={<PublicOnly><LoginPage /></PublicOnly>} />
      <Route path="/register" element={<PublicOnly><RegisterPage /></PublicOnly>} />
      <Route path="/setup" element={<Protected requireRoom={false}><SetupPage /></Protected>} />
      <Route element={<Protected><Layout /></Protected>}>
        <Route index element={<DashboardPage />} />
        <Route path="members" element={<MembersPage />} />
        <Route path="contributions" element={<ContributionsPage />} />
        <Route path="expenses" element={<ExpensesPage />} />
        <Route path="cooking" element={<CookingPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </>
  )
}