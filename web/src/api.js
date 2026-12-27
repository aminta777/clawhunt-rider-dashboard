// API client for the ClawHunt task 4/5 MVP backend.
// Contract: base URL from VITE_API_BASE_URL (default http://localhost:8000),
// every request sends `Authorization: Bearer <VITE_STAFF_TOKEN>`.
// Error body: {"code": "...", "message": "..."} — surfaced to the UI, never thrown raw.

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
const TOKEN = import.meta.env.VITE_STAFF_TOKEN || 'demo-staff-token'

export const API_BASE_URL = BASE_URL

function buildQuery(params) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params || {})) {
    if (v !== undefined && v !== null && v !== '') q.set(k, v)
  }
  const s = q.toString()
  return s ? `?${s}` : ''
}

async function get(path, params) {
  const url = `${BASE_URL}${path}${buildQuery(params)}`
  let res
  try {
    res = await fetch(url, {
      headers: { Authorization: `Bearer ${TOKEN}` },
    })
  } catch (e) {
    // Network failure (backend down, CORS, DNS, ...): normalised error.
    throw new Error(`请求失败：无法连接后端 ${BASE_URL}（${e.message}）`)
  }
  let body = null
  try {
    body = await res.json()
  } catch {
    body = null
  }
  if (!res.ok) {
    const msg = (body && body.message) || `请求失败（HTTP ${res.status}）`
    const err = new Error(msg)
    err.code = body && body.code
    err.status = res.status
    throw err
  }
  return body
}

// `filters` = { channel, city, station_id, date_from, date_to } — empty
// values ("全部") are omitted from the query string.
export const api = {
  overview: (filters) => get('/api/v1/metrics/overview', filters),
  funnel: (filters) => get('/api/v1/metrics/funnel', filters),
  channels: (filters) => get('/api/v1/metrics/channels', filters),
  concurrency: (filters) => get('/api/v1/metrics/concurrency', filters),
  qa: () => get('/api/v1/metrics/qa'),
}
