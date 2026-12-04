const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const KEY_STORAGE = 'fitted_admin_key'

export const auth = {
  get: () => localStorage.getItem(KEY_STORAGE) || '',
  set: (k) => localStorage.setItem(KEY_STORAGE, k),
  clear: () => {
    localStorage.removeItem(KEY_STORAGE)
    window.dispatchEvent(new Event('fitted:logout'))
  },
}

async function req(path, opts = {}) {
  const r = await fetch(`${BASE}${path}`, {
    ...opts,
    headers: { 'Content-Type': 'application/json', 'x-api-key': auth.get(), ...opts.headers },
  })
  if (r.status === 401) {
    auth.clear()
    throw new Error('Clé admin invalide')
  }
  if (!r.ok) {
    const body = await r.json().catch(() => ({}))
    throw new Error(body.detail || `${r.status} ${r.statusText}`)
  }
  return r.json()
}

const qs = (params) => {
  const clean = Object.fromEntries(Object.entries(params).filter(([, v]) => v !== '' && v != null))
  return new URLSearchParams(clean).toString()
}

export const api = {
  stats:            () => req('/api/stats'),
  pipelineBrands:   () => req('/api/pipeline/brands'),
  pipelineCreators: () => req('/api/pipeline/creators'),

  brands:   (params = {}) => req('/api/brands?' + qs(params)),
  creators: (params = {}) => req('/api/creators?' + qs(params)),
  messages: (params = {}) => req('/api/messages?' + qs(params)),

  sequences:      () => req('/api/sequences'),
  createSequence: (data) => req('/api/sequences', { method: 'POST', body: JSON.stringify(data) }),

  jobs:       () => req('/api/jobs'),
  triggerJob: (job) => req(`/api/jobs/${job}`, { method: 'POST' }),
}
