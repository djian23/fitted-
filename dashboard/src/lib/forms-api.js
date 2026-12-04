// Formulaires : fonctions d'API du CRM (clé admin) et des pages publiques /f/… (sans clé).
import { BASE, demo, req } from '../api'

const send = (method) => (path, data) => req(path, { method, body: data === undefined ? undefined : JSON.stringify(data) })
const post = send('POST'), patch = send('PATCH'), del = send('DELETE')
const qs = (params = {}) => new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null && v !== false)).toString()

export const formsApi = {
  list:        (archived = false) => req(`/api/forms?archived=${archived}`),
  get:         (id) => req(`/api/forms/${id}`),
  catalog:     () => req('/api/forms/catalog'),
  create:      (data) => post('/api/forms', data),
  update:      (id, data) => patch(`/api/forms/${id}`, data),
  archive:     (id) => del(`/api/forms/${id}`),
  restore:     (id) => post(`/api/forms/${id}/restore`),
  submissions: (params) => req(`/api/forms/submissions?${qs(params)}`),
  alerts:      () => req('/api/forms/alerts'),
  seen:        (id) => post(`/api/forms/submissions/${id}/seen`),
  seenAll:     () => post('/api/forms/seen-all'),
  forProspect: (kind, id, formId) => req(`/api/forms/prospect/${kind}/${id}?${qs({ form_id: formId })}`),
  link:        (formId, kind, id, purpose = 'copie') => post(`/api/forms/${formId}/link?purpose=${purpose}`, { kind, prospect_id: id }),
  send:        (formId, kind, id, subject, body) => post(`/api/forms/${formId}/send`, { kind, prospect_id: id, subject, body }),
}

// Pages publiques : aucune clé admin n'est envoyée. En démo (?demo=1 mémorisé par api.js), l'en-tête x-demo suit.
async function pub(path, data) {
  const r = await fetch(`${BASE}/api/f/${path}`, {
    method: data === undefined ? 'GET' : 'POST',
    body: data === undefined ? undefined : JSON.stringify(data),
    headers: { 'Content-Type': 'application/json', ...(demo.on() ? { 'x-demo': '1' } : {}) },
  })
  const body = await r.json().catch(() => ({}))
  if (!r.ok) {
    const d = body.detail
    const message = typeof d === 'string' ? d : d?.message || (Array.isArray(d) ? d.map(x => x.msg).join(' · ') : `Erreur ${r.status}`)
    const err = new Error(message)
    err.status = r.status
    err.question = d?.question || null
    throw err
  }
  return body
}
const t = (token) => encodeURIComponent(token)

export const publicFormApi = {
  read:   (token) => pub(t(token)),
  start:  (token) => pub(`${t(token)}/start`, {}),
  submit: (token, data) => pub(t(token), data),
  readPublic:   (slug) => pub(`public/${t(slug)}`),
  submitPublic: (slug, data) => pub(`public/${t(slug)}`, data),
}

/** Écrans d'un formulaire : les questions qui se suivent avec le même « groupe » s'affichent ensemble. */
export function screensOf(questions = []) {
  const screens = []
  for (const q of questions) {
    const last = screens[screens.length - 1]
    if (q.groupe && last && last[0].groupe === q.groupe) last.push(q)
    else screens.push([q])
  }
  return screens
}

export const isEmpty = (v) => v == null || v === '' || v === false || (Array.isArray(v) && v.length === 0)

export const TYPE_LABEL = {
  text: 'Texte court', textarea: 'Texte long', single: 'Choix unique', multiple: 'Choix multiple', number: 'Nombre',
  range: 'Tranche', date: 'Date', email: 'Email', phone: 'Téléphone', url: 'Lien', consent: 'Consentement',
}
