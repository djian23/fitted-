const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

async function req(path, opts = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...opts.headers },
    ...opts,
  })
  if (!res.ok) throw new Error(`${res.status} ${path}`)
  return res.json()
}

export const api = {
  stats:          () => req('/api/stats'),
  pipelineBrands: () => req('/api/pipeline/brands'),
  pipelineCreators: () => req('/api/pipeline/creators'),

  brands: (params = {}) => {
    const q = new URLSearchParams(params).toString()
    return req(`/api/brands${q ? '?' + q : ''}`)
  },
  updateBrand: (id, data) => req(`/api/brands/${id}`, {
    method: 'PATCH', body: JSON.stringify(data),
  }),

  creators: (params = {}) => {
    const q = new URLSearchParams(params).toString()
    return req(`/api/creators${q ? '?' + q : ''}`)
  },
  updateCreator: (id, data) => req(`/api/creators/${id}`, {
    method: 'PATCH', body: JSON.stringify(data),
  }),

  inbox: () => req('/api/messages/inbox'),
  messages: (params = {}) => {
    const q = new URLSearchParams(params).toString()
    return req(`/api/messages${q ? '?' + q : ''}`)
  },
}
