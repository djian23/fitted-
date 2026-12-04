// Contrats : fonctions d'API du CRM (clé admin) et de la page publique de signature (sans clé).
import { BASE, demo, raw, req } from '../api'

const send = (method) => (path, data) => req(path, { method, body: data === undefined ? undefined : JSON.stringify(data) })
const post = send('POST'), put = send('PUT'), patch = send('PATCH'), del = send('DELETE')
const qs = (params = {}) => new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null)).toString()

export const contractsApi = {
  templates:       (archived = false) => req(`/api/contracts/templates?archived=${archived}`),
  createTemplate:  (data) => post('/api/contracts/templates', data),
  updateTemplate:  (id, data) => patch(`/api/contracts/templates/${id}`, data),
  archiveTemplate: (id) => del(`/api/contracts/templates/${id}`),
  restoreTemplate: (id) => post(`/api/contracts/templates/${id}/restore`),
  identity:        () => req('/api/contracts/identity'),
  saveIdentity:    (data) => put('/api/contracts/identity', data),

  summary:  () => req('/api/contracts/summary'),
  realised: (year) => req(`/api/contracts/realises?${qs({ year })}`),
  list:     (params) => req(`/api/contracts?${qs(params)}`),
  get:      (id) => req(`/api/contracts/${id}`),
  create:   (data) => post('/api/contracts', data),
  update:   (id, data) => patch(`/api/contracts/${id}`, data),
  remove:   (id) => del(`/api/contracts/${id}`),
  preview:  (id, data) => post(`/api/contracts/${id}/preview`, data),
  send:     (id) => post(`/api/contracts/${id}/send`),
  remind:   (id, signerId, sendEmail = true) => post(`/api/contracts/${id}/signers/${signerId}/remind`, { send_email: sendEmail }),
  cancel:   (id, motif) => post(`/api/contracts/${id}/cancel`, { motif }),
  signFitted: (id, data) => post(`/api/contracts/${id}/sign-fitted`, data),
  documentHtml: async (id) => (await raw(`/api/contracts/${id}/document`)).text(),
}

// Page publique : aucune clé admin n'est envoyée. En démo (?demo=1 mémorisé par api.js), l'en-tête x-demo suit.
async function pub(path, opts = {}) {
  const r = await fetch(`${BASE}/api/sign/${path}`, {
    ...opts,
    headers: { 'Content-Type': 'application/json', ...(demo.on() ? { 'x-demo': '1' } : {}) },
  })
  if (!r.ok) {
    const body = await r.json().catch(() => ({}))
    const detail = Array.isArray(body.detail) ? body.detail.map(d => d.msg).join(' · ') : body.detail
    const err = new Error(detail || `Erreur ${r.status}`)
    err.status = r.status
    throw err
  }
  return r
}
const pubJson = async (path, data) => (await pub(path, data === undefined ? {} : { method: 'POST', body: JSON.stringify(data) })).json()
const t = (token) => encodeURIComponent(token)

export const signApi = {
  read:     (token) => pubJson(t(token)),
  sendCode: (token) => pubJson(`${t(token)}/otp`, {}),
  verify:   (token, code) => pubJson(`${t(token)}/verify`, { code }),
  sign:     (token, data) => pubJson(`${t(token)}/sign`, data),
  decline:  (token, motif) => pubJson(`${t(token)}/decline`, { motif }),
  documentHtml: async (token) => (await pub(`${t(token)}/document`)).text(),
}

/** Ouvre un document HTML (contrat + certificat) dans un nouvel onglet ; la fenêtre est ouverte tout de suite
 *  pour ne pas être bloquée par le navigateur, puis remplie quand le document est arrivé. */
export async function openDocument(load) {
  const w = window.open('', '_blank')
  try {
    const html = await load()
    const url = URL.createObjectURL(new Blob([html], { type: 'text/html;charset=utf-8' }))
    if (w) w.location.href = url
    else window.location.href = url
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (e) {
    w?.close()
    throw e
  }
}

/** Télécharge le document HTML (à ouvrir puis « Enregistrer en PDF »). */
export async function downloadDocument(load, name = 'contrat-signe') {
  const html = await load()
  const url = URL.createObjectURL(new Blob([html], { type: 'text/html;charset=utf-8' }))
  const a = Object.assign(document.createElement('a'), { href: url, download: `${name}.html` })
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
