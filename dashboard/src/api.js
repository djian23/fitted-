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

// Mode démo : propre à l'onglet (sessionStorage). L'API sert alors un CRM rempli de données fictives.
const DEMO_STORAGE = 'fitted_demo'
export const demo = {
  on: () => sessionStorage.getItem(DEMO_STORAGE) === '1',
  enter: () => sessionStorage.setItem(DEMO_STORAGE, '1'),
  leave: () => sessionStorage.removeItem(DEMO_STORAGE),
  /** Ouvre le CRM en démo dans un nouvel onglet (l'onglet actuel reste sur les vraies données). */
  open: () => window.open(`${window.location.origin}/?demo=1`, '_blank', 'noopener'),
}
if (new URLSearchParams(window.location.search).get('demo') === '1') {
  demo.enter()
  const url = new URL(window.location.href)
  url.searchParams.delete('demo')
  window.history.replaceState(null, '', url.pathname + url.search + url.hash)
}

async function raw(path, opts = {}) {
  const r = await fetch(`${BASE}${path}`, {
    ...opts,
    headers: { 'Content-Type': 'application/json', 'x-api-key': auth.get(), ...(demo.on() ? { 'x-demo': '1' } : {}), ...opts.headers },
  })
  if (r.status === 401) {
    auth.clear()
    throw new Error('Clé admin invalide')
  }
  if (!r.ok) {
    const body = await r.json().catch(() => ({}))
    const detail = Array.isArray(body.detail) ? body.detail.map(d => d.msg).join(' · ') : body.detail
    throw new Error(detail || `Erreur ${r.status}`)
  }
  return r
}

const req  = async (path, opts) => { const r = await raw(path, opts); return r.status === 204 ? null : r.json() }
const send = (method) => (path, data) => req(path, { method, body: data === undefined ? undefined : JSON.stringify(data) })
const post = send('POST'), put = send('PUT'), patch = send('PATCH'), del = send('DELETE')

export const qs = (params = {}) => {
  const clean = Object.fromEntries(Object.entries(params).filter(([, v]) => v !== '' && v != null && v !== false))
  return new URLSearchParams(clean).toString()
}

// kind = 'brand' | 'creator'
const base = (kind) => (kind === 'brand' ? '/api/brands' : '/api/creators')

export const api = {
  // Tableau de bord
  // days = nombre de jours glissants, ou { period: 'day'|'week'|'month'|'year', offset } pour une période calendaire
  stats:       (days = 30) => req(`/api/stats?${typeof days === 'object' ? qs(days) : `days=${days}`}`),
  sourceStats: (days = 30) => req(`/api/stats/sources?${typeof days === 'object' ? qs(days) : `days=${days}`}`),
  pipeline:    (kind) => req(`/api/pipeline/${kind === 'brand' ? 'brands' : 'creators'}`),

  // Prospects & clients
  prospects:      (kind, params) => req(`${base(kind)}?${qs(params)}`),
  facets:         (kind, scope) => req(`${base(kind)}/facets?${qs({ scope })}`),
  prospect:       (kind, id) => req(`${base(kind)}/${id}`),
  createProspect: (kind, data) => post(base(kind), data),
  updateProspect: (kind, id, data) => patch(`${base(kind)}/${id}`, data),
  deleteProspect: (kind, id) => del(`${base(kind)}/${id}`),
  bulkStatus:     (kind, ids, status) => post(`${base(kind)}/bulk`, { ids, status }),
  addNote:        (kind, id, body) => post(`${base(kind)}/${id}/notes`, { body }),
  sendEmail:      (kind, id, subject, body) => post(`${base(kind)}/${id}/email`, { subject, body }),
  // WhatsApp : rien n'est envoyé d'ici, on note l'ouverture du lien wa.me puis le message envoyé à la main
  whatsapp:       (kind, id, data) => post(`${base(kind)}/${id}/whatsapp`, data),
  tiktok:         (id, data) => post(`/api/creators/${id}/tiktok`, data),

  // Contacts d'une fiche (le principal d'une marque est son décideur)
  contacts:       (kind, prospectId) => req(`/api/contacts?${qs({ kind, prospect_id: prospectId })}`),
  createContact:  (data) => post('/api/contacts', data),
  updateContact:  (id, data) => patch(`/api/contacts/${id}`, data),
  deleteContact:  (id) => del(`/api/contacts/${id}`),
  exportCsv: async (kind, params) => {
    const r = await raw(`${base(kind)}/export?${qs(params)}`)
    const url = URL.createObjectURL(await r.blob())
    const a = Object.assign(document.createElement('a'), { href: url, download: `${kind === 'brand' ? 'marques' : 'createurs'}-fitted.csv` })
    a.click()
    URL.revokeObjectURL(url)
  },

  // Recherches
  searches:     () => req('/api/searches'),
  createSearch: (data) => post('/api/searches', data),
  rerunSearch:  (id) => post(`/api/searches/${id}/rerun`),
  updateSearch: (id, data) => patch(`/api/searches/${id}`, data),
  deleteSearch: (id) => del(`/api/searches/${id}`),

  // Séquences
  sequences:      () => req('/api/sequences'),
  createSequence: (data) => post('/api/sequences', data),
  updateSequence: (id, data) => patch(`/api/sequences/${id}`, data),
  deleteSequence: (id) => del(`/api/sequences/${id}`),
  enroll:         (id, ids) => post(`/api/sequences/${id}/enroll`, { ids }),
  stopEnrollment: (id) => post(`/api/sequences/enrollments/${id}/stop`),

  // Messages
  messages:      (params) => req(`/api/messages?${qs(params)}`),
  setSentiment:  (id, sentiment) => patch(`/api/messages/${id}`, { sentiment }),
  setHandled:    (id, handled) => patch(`/api/messages/${id}`, { handled }),

  // Relances
  tasks:      (done = false) => req(`/api/tasks?done=${done}`),
  createTask: (data) => post('/api/tasks', data),
  updateTask: (id, data) => patch(`/api/tasks/${id}`, data),
  deleteTask: (id) => del(`/api/tasks/${id}`),

  // Matching
  suggestMatches: (params) => req(`/api/matching/suggest?${qs(params)}`),
  matches:        (status) => req(`/api/matching?${qs({ status })}`),
  createMatch:    (data) => post('/api/matching', data),
  updateMatch:    (id, data) => patch(`/api/matching/${id}`, data),
  deleteMatch:    (id) => del(`/api/matching/${id}`),

  // Réglages
  settings:         () => req('/api/settings'),
  saveSmtp:         (data) => put('/api/settings/mail/smtp', data),
  saveMailPrefs:    (data) => put('/api/settings/mail/prefs', data),
  disconnectMail:   () => del('/api/settings/mail'),
  saveGoogleApp:    (data) => put('/api/settings/google', data),
  googleUrl:        () => req('/api/settings/google/url'),
  saveIntegrations: (data) => put('/api/settings/integrations', data),
  saveLlm:          (data) => put('/api/settings/llm', data),
  saveTiktok:       (data) => put('/api/settings/tiktok', data),
  jobs:             () => req('/api/jobs'),
  triggerJob:       (job) => post(`/api/jobs/${job}`),

  // Messageries (Unipile) : LinkedIn, Instagram, WhatsApp
  unipile:            () => req('/api/unipile'),
  saveUnipileKeys:    (data) => put('/api/unipile/keys', data),
  deleteUnipileKeys:  () => del('/api/unipile/keys'),
  connectUnipile:     (provider) => post('/api/unipile/connect', { provider }),
  reconnectUnipile:   (id) => post(`/api/unipile/accounts/${encodeURIComponent(id)}/reconnect`),
  syncUnipile:        () => post('/api/unipile/sync'),
  saveUnipileQuotas:  (id, quotas) => put(`/api/unipile/accounts/${encodeURIComponent(id)}/quotas`, { quotas }),
  resumeUnipile:      (id) => post(`/api/unipile/accounts/${encodeURIComponent(id)}/resume`),
  linkedinDecideurs:  (brandId) => post(`/api/unipile/decideurs/${brandId}`),

  // Démo
  resetDemo:        () => post('/api/demo/reset'),
}

// Les écrans qui affichent des prospects se rafraîchissent quand une fiche change.
export const notifyChanged = () => window.dispatchEvent(new Event('fitted:changed'))

// Réutilisés par lib/contracts-api.js
export { BASE, raw, req }
