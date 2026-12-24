import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import api, { TOKEN_KEY } from '../api/client'

const AuthCtx = createContext(null)
export const useAuth = () => useContext(AuthCtx)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const refreshUser = useCallback(async () => {
    const { data } = await api.get('/auth/me')
    setUser(data)
    return data
  }, [])

  useEffect(() => {
    if (!localStorage.getItem(TOKEN_KEY)) { setLoading(false); return }
    // Keep the session: only log out on a real 401. Network/server-wake
    // failures (free backend sleeping) retry instead of clearing the token.
    const cached = localStorage.getItem('roommate_user')
    if (cached) { try { setUser(JSON.parse(cached)) } catch { /* ignore */ } }
    let tries = 0
    const attempt = () => refreshUser()
      .then((u) => localStorage.setItem('roommate_user', JSON.stringify(u)))
      .catch((err) => {
        if (err?.response?.status === 401) {
          localStorage.removeItem(TOKEN_KEY); localStorage.removeItem('roommate_user'); setUser(null)
        } else if (tries++ < 4) {
          setTimeout(attempt, 4000)
        }
      })
      .finally(() => setLoading(false))
    attempt()
  }, [refreshUser])

  const handleAuth = async (data) => {
    localStorage.setItem(TOKEN_KEY, data.token)
    localStorage.setItem('roommate_user', JSON.stringify(data.user))
    setUser(data.user)
    try {
      const u = await refreshUser()
      localStorage.setItem('roommate_user', JSON.stringify(u))
      return u
    } catch { return data.user }
  }
  const login = async (payload) => handleAuth((await api.post('/auth/login', payload)).data)
  const register = async (payload) => handleAuth((await api.post('/auth/register', payload)).data)
  const googleLogin = async (credential) => handleAuth((await api.post('/auth/google', { credential })).data)
  const logout = () => { localStorage.removeItem(TOKEN_KEY); localStorage.removeItem('roommate_user'); setUser(null) }

  const hasRoom = Boolean(user?.room_id || user?.room?.id)
  const isAdmin = user?.role === 'admin'
  return (
    <AuthCtx.Provider value={{ user, setUser, loading, login, register, googleLogin, logout, refreshUser, hasRoom, isAdmin }}>
      {children}
    </AuthCtx.Provider>
  )
}
