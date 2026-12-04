// Liste d'exclusion (adresses, domaines, comptes Instagram à ne plus jamais contacter).
// Fichier autonome en attendant d'être fusionné dans api.js (mêmes en-têtes, même gestion d'erreur).
import { auth, demo, qs } from '../api'

const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

async function call(path, { method = 'GET', data } = {}) {
  const r = await fetch(`${BASE}${path}`, {
    method,
    body: data === undefined ? undefined : JSON.stringify(data),
    headers: { 'Content-Type': 'application/json', 'x-api-key': auth.get(), ...(demo.on() ? { 'x-demo': '1' } : {}) },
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
  return r.status === 204 ? null : r.json()
}

export const suppressionsApi = {
  /** { data, total, counts: { email, domain, instagram } } — params : search, kind, limit, offset */
  list:   (params = {}) => call(`/api/suppressions?${qs(params)}`),
  /** kind : 'email' | 'domain' | 'instagram' (deviné par l'API si absent) */
  add:    (value, kind) => call('/api/suppressions', { method: 'POST', data: { value, kind, reason: 'manuel' } }),
  remove: (id) => call(`/api/suppressions/${id}`, { method: 'DELETE' }),
  /** { excluded, match } : cette adresse / ce domaine / ce compte est-il exclu ? */
  check:  (value) => call(`/api/suppressions/check?${qs({ value })}`),
  /** Supprimer une fiche ET l'exclure pour toujours (kind = 'brand' | 'creator'). */
  deleteProspectAndExclude: (kind, id) =>
    call(`${kind === 'brand' ? '/api/brands' : '/api/creators'}/${id}?exclude=true`, { method: 'DELETE' }),
}
