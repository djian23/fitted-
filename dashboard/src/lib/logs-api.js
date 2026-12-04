// Journal d'erreurs : erreurs du robot et de l'API (regroupées), alertes en cours, export.
import { qs, raw, req } from '../api'

const post = (path, data) => req(path, { method: 'POST', body: data === undefined ? undefined : JSON.stringify(data) })

export const logsApi = {
  list:       (params) => req(`/api/logs?${qs(params)}`),      // source, level, category, status, period, q, page, limit
  summary:    () => req('/api/logs/summary'),
  alerts:     () => req('/api/logs/alerts'),
  get:        (id) => req(`/api/logs/${id}`),
  event:      (id, eventId) => req(`/api/logs/${id}/events/${eventId}`),   // trace d'une occurrence précise
  resolve:    (id) => post(`/api/logs/${id}/resolve`),
  reopen:     (id) => post(`/api/logs/${id}/reopen`),
  resolveAll: (filters) => post('/api/logs/resolve-all', filters),
  exportCsv: async (params) => {
    const r = await raw(`/api/logs/export?${qs(params)}`)
    const url = URL.createObjectURL(await r.blob())
    const a = Object.assign(document.createElement('a'), { href: url, download: 'journal-erreurs-fitted.csv' })
    a.click()
    URL.revokeObjectURL(url)
  },
}
