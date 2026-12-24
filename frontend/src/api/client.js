import axios from 'axios'

export const TOKEN_KEY = 'roommate_token'
const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000/api' })

api.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (res) => res,
  (error) => {
    if (error.response?.status === 401 && !error.config?.url?.includes('/auth/')) {
      localStorage.removeItem(TOKEN_KEY)
      if (!['/login', '/register'].includes(window.location.pathname)) window.location.href = '/login'
    }
    return Promise.reject(error)
  }
)
export default api
