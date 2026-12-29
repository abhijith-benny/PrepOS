import { authClient } from './authClient'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || ''

async function currentAccessToken(fallbackToken) {
  const { data } = await authClient.getSession()
  return data.session?.access_token || fallbackToken
}

async function request(path, options, fallbackToken, hasRetried) {
  const token = await currentAccessToken(fallbackToken)
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  }

  if (token) {
    headers.Authorization = `Bearer ${token}`
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  })

  if (response.status === 401 && !hasRetried) {
    const { data } = await authClient.refreshSession()
    if (data.session?.access_token) {
      return request(path, options, data.session.access_token, true)
    }
    await authClient.signOut()
    window.location.assign('/')
  }

  if (!response.ok) {
    const errorText = await response.text()
    let message = errorText || 'Request failed'
    try {
      const parsed = JSON.parse(errorText)
      if (parsed?.detail) {
        message = Array.isArray(parsed.detail)
          ? parsed.detail[0]?.msg || message
          : String(parsed.detail)
      }
    } catch {
      // Keep raw errorText
    }
    throw new Error(message)
  }

  return response.status === 204 ? null : response.json()
}

export function apiRequest(path, options = {}, token) {
  return request(path, options, token, false)
}
