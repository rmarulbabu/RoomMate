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
    refreshUser().catch(() => { localStorage.removeItem(TOKEN_KEY); setUser(null) }).finally(() => setLoading(false))
  }, [refreshUser])

  const handleAuth = async (data) => {
    localStorage.setItem(TOKEN_KEY, data.token)
    setUser(data.user)
    try { return await refreshUser() } catch { return data.user }
  }
  const login = async (payload) => handleAuth((await api.post('/auth/login', payload)).data)
  const register = async (payload) => handleAuth((await api.post('/auth/register', payload)).data)
  const googleLogin = async (credential) => handleAuth((await api.post('/auth/google', { credential })).data)
  const logout = () => { localStorage.removeItem(TOKEN_KEY); setUser(null) }

  const hasRoom = Boolean(user?.room_id || user?.room?.id)
  const isAdmin = user?.role === 'admin'
  return (
    <AuthCtx.Provider value={{ user, setUser, loading, login, register, googleLogin, logout, refreshUser, hasRoom, isAdmin }}>
      {children}
    </AuthCtx.Provider>
  )
}
