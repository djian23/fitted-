const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

async function req(path, opts = {}) {
  const r = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...opts.headers },
    ...opts,
  })
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`)
  return r.json()
}

export const api = {
  // Stats & pipeline
  stats:           () => req('/api/stats'),
  pipelineBrands:  () => req('/api/pipeline/brands'),
  pipelineCreators:() => req('/api/pipeline/creators'),

  // Brands
  brands:  (params = {}) => req('/api/brands?'  + new URLSearchParams(params)),
  brand:   (id)          => req(`/api/brands/${id}`),

  // Creators
  creators:(params = {}) => req('/api/creators?' + new URLSearchParams(params)),
  creator: (id)          => req(`/api/creators/${id}`),

  // Messages
  messages:(params = {}) => req('/api/messages?' + new URLSearchParams(params)),

  // Sequences
  sequences:() => req('/api/sequences'),
  createSequence: (data) => req('/api/sequences', { method: 'POST', body: JSON.stringify(data) }),

  // Jobs (triggers)
  triggerJob: (job) => req(`/api/jobs/${job}`, { method: 'POST' }),
}
