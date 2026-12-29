const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || ''
const STORAGE_KEY = 'prepos:auth-session'

const listeners = new Set()

function readStoredSession() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (!parsed?.access_token || !parsed?.user) return null
    return parsed
  } catch {
    return null
  }
}

function writeStoredSession(session) {
  if (session) {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session))
  } else {
    window.localStorage.removeItem(STORAGE_KEY)
  }
  listeners.forEach((cb) => {
    try {
      cb(session ? 'SIGNED_IN' : 'SIGNED_OUT', session)
    } catch {
      // Ignore listener errors
    }
  })
}

async function authFetch(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
  })
  const text = await response.text()
  let data = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = { detail: text }
  }
  if (!response.ok) {
    const msg =
      (Array.isArray(data?.detail) ? data.detail[0]?.msg : data?.detail) ||
      data?.message ||
      'Authentication request failed'
    throw new Error(msg)
  }
  return data
}

export const authClient = {
  async getSession() {
    const session = readStoredSession()
    return { data: { session }, error: null }
  },

  async signUp({ email, password, fullName }) {
    try {
      const data = await authFetch('/auth/signup', {
        method: 'POST',
        body: JSON.stringify({
          email,
          password,
          ...(fullName ? { full_name: fullName } : {}),
        }),
      })
      const session = { access_token: data.access_token, user: data.user }
      writeStoredSession(session)
      return { data: { session, user: data.user }, error: null }
    } catch (error) {
      return { data: { session: null, user: null }, error }
    }
  },

  async signInWithPassword({ email, password }) {
    try {
      const data = await authFetch('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      })
      const session = { access_token: data.access_token, user: data.user }
      writeStoredSession(session)
      return { data: { session, user: data.user }, error: null }
    } catch (error) {
      return { data: { session: null, user: null }, error }
    }
  },

  async refreshSession() {
    const current = readStoredSession()
    if (!current?.access_token) {
      return { data: { session: null }, error: null }
    }
    try {
      const data = await authFetch('/auth/refresh', {
        method: 'POST',
        headers: { Authorization: `Bearer ${current.access_token}` },
      })
      const session = { access_token: data.access_token, user: data.user }
      writeStoredSession(session)
      return { data: { session }, error: null }
    } catch (error) {
      writeStoredSession(null)
      return { data: { session: null }, error }
    }
  },

  async forgotPassword({ email }) {
    try {
      const data = await authFetch('/auth/forgot-password', {
        method: 'POST',
        body: JSON.stringify({ email }),
      })
      return { data, error: null }
    } catch (error) {
      return { data: null, error }
    }
  },

  async resetPassword({ token, newPassword }) {
    try {
      const data = await authFetch('/auth/reset-password', {
        method: 'POST',
        body: JSON.stringify({ token, new_password: newPassword }),
      })
      const session = { access_token: data.access_token, user: data.user }
      writeStoredSession(session)
      return { data: { session, user: data.user }, error: null }
    } catch (error) {
      return { data: { session: null, user: null }, error }
    }
  },

  async signOut() {
    writeStoredSession(null)
    return { error: null }
  },

  onAuthStateChange(callback) {
    listeners.add(callback)
    return {
      data: {
        subscription: {
          unsubscribe() {
            listeners.delete(callback)
          },
        },
      },
    }
  },
}

