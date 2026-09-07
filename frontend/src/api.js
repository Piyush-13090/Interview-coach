import axios from 'axios'

const BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

/** Stable per-browser id so session history is scoped without requiring accounts. */
function clientId() {
  if (typeof window === 'undefined') return ''
  try {
    let id = localStorage.getItem('careerpilot:client-id')
    if (!id) {
      id = (crypto.randomUUID?.() || Math.random().toString(36).slice(2)).replace(/-/g, '')
      localStorage.setItem('careerpilot:client-id', id)
    }
    return id
  } catch {
    return ''
  }
}

const http = axios.create({ baseURL: BASE, timeout: 180000 })

http.interceptors.request.use(cfg => {
  const id = clientId()
  if (id) cfg.headers['X-Client-Id'] = id
  return cfg
})

/** Turns axios failures into a single readable message for the UI. */
export function describeError(err) {
  if (err?.response?.data?.detail) return err.response.data.detail
  if (err?.response?.status === 429) return 'Too many requests. Wait a moment and try again.'
  if (err?.code === 'ECONNABORTED') return 'The request timed out. The model may be busy — try again.'
  if (err?.request) return 'Could not reach the backend. Is the API running on port 8000?'
  return err?.message || 'Something went wrong.'
}

// --- Session lifecycle -------------------------------------------------------
export async function createSession(payload) {
  const { data } = await http.post('/api/session', payload)
  return data
}

export async function readSession(sessionId) {
  const { data } = await http.get(`/api/session/${sessionId}`)
  return data
}

export async function submitAnswer(sessionId, payload) {
  const { data } = await http.post(`/api/session/${sessionId}/answer`, payload)
  return data
}

export async function skipQuestion(sessionId) {
  const { data } = await http.post(`/api/session/${sessionId}/skip`)
  return data
}

export async function finishSession(sessionId) {
  const { data } = await http.post(`/api/session/${sessionId}/finish`)
  return data
}

export async function getReport(sessionId) {
  const { data } = await http.get(`/api/session/${sessionId}/report`)
  return data
}

export async function listSessions(limit = 25) {
  const { data } = await http.get('/api/sessions', { params: { limit } })
  return data
}

export async function deleteSession(sessionId) {
  const { data } = await http.delete(`/api/session/${sessionId}`)
  return data
}

// --- Speech ------------------------------------------------------------------
export async function transcribeAudio(blob, filename = 'recording.webm') {
  const form = new FormData()
  form.append('file', blob, filename)
  const { data } = await http.post('/api/transcribe', form)
  return data
}

// --- Meta --------------------------------------------------------------------
export async function getConfig() {
  const { data } = await http.get('/api/config')
  return data
}

export async function getHealth() {
  const { data } = await http.get('/api/health')
  return data
}
