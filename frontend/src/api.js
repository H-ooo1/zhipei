import axios from 'axios'

const TOKEN_KEY = 'zhipei_token'
const USER_KEY = 'zhipei_user'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function getStoredUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || 'null')
  } catch {
    return null
  }
}

export function saveSession(data) {
  localStorage.setItem(TOKEN_KEY, data.token)
  localStorage.setItem(USER_KEY, JSON.stringify({
    user_id: data.user_id,
    username: data.username,
    nickname: data.nickname,
    is_reviewer: data.is_reviewer,
  }))
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE || "/api", timeout: 30000 })  // 全局30s硬超时，防悬挂

// 请求自动携带 Token
api.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// 401 统一处理：清会话并跳登录
api.interceptors.response.use(
  (resp) => resp,
  (error) => {
    if (error.response?.status === 401) {
      clearSession()
      if (!location.pathname.startsWith('/login')) {
        location.href = '/login'
      }
    }
    return Promise.reject(error)
  },
)

export default api
