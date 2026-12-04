// Boîte mail : tous les emails reçus par les boîtes connectées (quel que soit leur type) et les envoyés.
import { req } from '../api'

const post = (path, data) => req(path, { method: 'POST', body: data === undefined ? undefined : JSON.stringify(data) })
const qs = (params = {}) => new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null && v !== false)).toString()
const one = (id) => `/api/mailbox/${id}`

export const mailboxApi = {
  list:          (params) => req(`/api/mailbox?${qs(params)}`),     // folder, category, unread, q, account, limit
  summary:       () => req('/api/mailbox/summary'),
  get:           (id) => req(one(id)),
  sent:          (id) => req(`/api/mailbox/sent/${id}`),
  read:          (id, value = true) => post(`${one(id)}/read`, { value }),
  archive:       (id, value = true) => post(`${one(id)}/archive`, { value }),
  category:      (id, category) => post(`${one(id)}/category`, { category }),
  reply:         (id, data) => post(`${one(id)}/reply`, data),
  attach:        (id, kind, prospectId) => post(`${one(id)}/attach`, { kind, id: prospectId }),
  createProspect:(id, data) => post(`${one(id)}/create-prospect`, data),
  exclude:       (id, scope = 'email') => post(`${one(id)}/exclude`, { scope }),
  fiches:        (q) => req(`/api/mailbox/fiches?${qs({ q })}`),
}

// Boîtes connectées (Réglages → Boîte mail)
export const accountsApi = {
  list:       () => req('/api/settings/mail/accounts'),
  addSmtp:    (data) => post('/api/settings/mail/accounts/smtp', data),
  update:     (id, data) => req(`/api/settings/mail/accounts/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
  setDefault: (id) => post(`/api/settings/mail/accounts/${id}/default`),
  disconnect: (id) => req(`/api/settings/mail/accounts/${id}`, { method: 'DELETE' }),
  googleUrl:  (account = 'new') => req(`/api/settings/google/url?${qs({ account })}`),
}

export const MAIL_CATEGORIES = {
  prospect:     { label: 'Prospects',      one: 'Prospect',      cls: 'bg-green/15 text-green' },
  nouveau:      { label: 'Nouveaux',       one: 'Nouveau',       cls: 'bg-blue/20 text-blue-t' },
  automatique:  { label: 'Automatiques',   one: 'Automatique',   cls: 'bg-white/8 text-tx2' },
  rejet:        { label: 'Rejets',         one: 'Rejet',         cls: 'bg-amber/15 text-amber' },
  notification: { label: 'Notifications',  one: 'Notification',  cls: 'bg-white/5 text-tx3' },
  autre:        { label: 'Autres',         one: 'Autre',         cls: 'bg-white/5 text-tx3' },
}
