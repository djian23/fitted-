// WhatsApp sans automatisation : on n'interroge jamais WhatsApp pour savoir si un numéro y est inscrit
// (contraire à ses conditions) et on n'envoie rien tout seul. Le bouton ouvre wa.me avec un message prérempli,
// l'humain relit et envoie depuis son téléphone.
// Copie de worker/textutils.py (phone_e164, is_fr_mobile, wa_link) : toute modification se fait dans les deux.

/** « 06 12 34 56 78 », « +33 (0)6… », « 0033 6… » → « +33612345678 » ; null si illisible. */
export function toE164(raw) {
  let s = String(raw ?? '').trim()
  if (!s) return null
  s = s.replace(/\(0\)/g, '')
  let plus = s.startsWith('+') || s.startsWith('%2B')
  let digits = (s.startsWith('%2B') ? s.slice(3) : s).replace(/\D/g, '')
  if (!plus && digits.startsWith('00')) { digits = digits.slice(2); plus = true }
  if (!plus) {
    if (digits.length === 10 && digits.startsWith('0')) digits = '33' + digits.slice(1)
    else if (!(digits.length === 11 && digits.startsWith('33')) && digits.length < 10) return null
  }
  if (digits.startsWith('330') && digits.length === 12) digits = '33' + digits.slice(3)
  if (digits.length < 8 || digits.length > 15 || digits.startsWith('0')) return null
  if (digits.startsWith('33') && digits.length !== 11) return null
  return '+' + digits
}

/** Mobile français (06 / 07) : WhatsApp possible, jamais certain. */
export const isFrMobile = (raw) => /^\+33[67]\d{8}$/.test(toE164(raw) || '')

/** « +33612345678 » → « +33 6 12 34 56 78 » (affichage). */
export function fmtPhone(raw) {
  const n = toE164(raw)
  if (!n) return String(raw ?? '')
  if (n.startsWith('+33')) return `+33 ${n.slice(3, 4)} ${n.slice(4).replace(/(\d{2})(?=\d)/g, '$1 ')}`
  return n
}

/** https://wa.me/33612345678?text=… (texte encodé comme encodeURIComponent). */
export function waLink(number, text = '') {
  const n = toE164(number)
  if (!n) return null
  return `https://wa.me/${n.slice(1)}` + (text ? `?text=${encodeURIComponent(text)}` : '')
}

/**
 * Numéro à utiliser pour le bouton « Écrire sur WhatsApp » d'une fiche, et pourquoi le bouton serait bloqué.
 * Priorité : WhatsApp publié (fiche, puis contact principal, puis autres contacts), puis un mobile français
 * (fiche ou contacts), signalé « non vérifié ».
 * → { number, published, source, label, disabled, reason }
 */
export function whatsappTarget(kind, p, contacts = [], exclusion = null) {
  const sorted = [...(contacts || [])].sort((a, b) => Number(Boolean(b.principal)) - Number(Boolean(a.principal)))
  const published = [
    p.whatsapp && { number: p.whatsapp, source: p.whatsapp_source || 'fiche', who: null },
    ...sorted.filter(c => c.whatsapp).map(c => ({ number: c.whatsapp, source: c.source ? `contact (${c.source})` : 'contact', who: c.nom })),
  ].filter(x => x && toE164(x.number))
  const mobiles = [
    p.telephone && { number: p.telephone, who: null },
    ...sorted.filter(c => c.telephone).map(c => ({ number: c.telephone, who: c.nom })),
  ].filter(x => x && isFrMobile(x.number))

  let target = null
  if (published.length) target = { ...published[0], published: true, label: 'WhatsApp publié' }
  else if (mobiles.length) target = { ...mobiles[0], published: false, source: 'mobile', label: 'Mobile, WhatsApp non vérifié' }

  if (exclusion) {
    return { ...(target || {}), number: target ? toE164(target.number) : null, disabled: true,
      reason: `Dans la liste d’exclusion (${exclusion.reason_label || exclusion.reason || 'exclu'} : ${exclusion.value}) : ne pas contacter.` }
  }
  if (!target) {
    return { number: null, disabled: true,
      reason: kind === 'brand'
        ? 'Aucun WhatsApp publié ni mobile connu pour cette marque.'
        : 'Aucun WhatsApp publié par ce créateur. Écris-lui plutôt par email ou en DM.' }
  }
  return { ...target, number: toE164(target.number), disabled: false, reason: '' }
}
