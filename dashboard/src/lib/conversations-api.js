// Messagerie : une conversation = un prospect (emails, DM, WhatsApp, notes, formulaires, contrats).
import { req } from '../api'

const post = (path, data) => req(path, { method: 'POST', body: data === undefined ? undefined : JSON.stringify(data) })
const qs = (params = {}) => new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null)).toString()
const one = (kind, id) => `/api/conversations/${kind}/${id}`

export const conversationsApi = {
  list:         (params) => req(`/api/conversations?${qs(params)}`),
  get:          (kind, id) => req(one(kind, id)),
  reply:        (kind, id, data) => post(`${one(kind, id)}/reply`, data),
  handled:      (kind, id, handled = true) => post(`${one(kind, id)}/handled`, { handled }),
  snooze:       (kind, id, until) => post(`${one(kind, id)}/snooze`, { until }),   // until = 'AAAA-MM-JJ' ou null
  stopSequence: (kind, id) => post(`${one(kind, id)}/stop-sequence`),
  lost:         (kind, id, motif) => post(`${one(kind, id)}/lost`, { motif }),
  suggest:      (kind, id) => post(`${one(kind, id)}/suggest`),
  suggestion:   (kind, id) => req(`${one(kind, id)}/suggestion`),
}
