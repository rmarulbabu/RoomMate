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

export default function App() {
  return (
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
  )
}
