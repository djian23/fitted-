import { useCallback, useEffect, useState } from 'react'
import { notifyChanged } from '../../api'
import { formsApi } from '../../lib/forms-api'
import { Alert, Field, Modal, ScoreDots, Section, fmtDate, timeAgo, useOnChanged } from '../ui'

const LINK_STATUS = {
  sent:      { label: 'Envoyé',   cls: 'bg-white/8 text-tx2' },
  opened:    { label: 'Ouvert',   cls: 'bg-blue/10 text-blue-t' },
  started:   { label: 'Commencé', cls: 'bg-blue/15 text-blue-t' },
  completed: { label: 'Complété', cls: 'bg-green/15 text-green' },
}
const CHANNEL = { email: 'par email', sequence: 'dans une séquence', copie: 'lien copié', contact: 'formulaire du site' }

/** Bloc « Formulaire » de la fiche : envoi par email, lien à copier, formulaire de contact du site, réponses reçues. */
export default function ProspectForms({ kind, id }) {
  const [data, setData]     = useState(null)
  const [formId, setFormId] = useState(null)
  const [error, setError]   = useState('')
  const [info, setInfo]     = useState('')
  const [busy, setBusy]     = useState('')
  const [sending, setSending] = useState(false)

  const load = useCallback(() => {
    formsApi.forProspect(kind, id, formId).then(r => { setData(r); setError('') }).catch(e => setError(e.message))
  }, [kind, id, formId])
  useEffect(load, [load])
  useOnChanged(load)

  if (!data) return error ? <Alert tone="error">Formulaires : {error}</Alert> : null
  if (!data.forms.length) return null

  const fid = data.form_id
  const blocked = Boolean(data.excluded)

  async function copyLink() {
    setBusy('copie'); setError(''); setInfo('')
    try {
      const r = await formsApi.link(fid, kind, id, 'copie')
      await copy(r.url)
      setInfo(`Lien personnel copié, valable jusqu’au ${fmtDate(r.expires_at)}.`)
      notifyChanged()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }
  async function copyContactMessage() {
    setBusy('contact'); setError(''); setInfo('')
    try {
      const r = await formsApi.link(fid, kind, id, 'contact')
      await copy(r.message)
      setInfo('Message copié : colle-le dans le formulaire de contact du site, puis envoie-le toi-même.')
      notifyChanged()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  return (
    <Section
      title={<>Formulaire{data.submissions.length > 0 && <span className="ml-2 font-mono text-xs font-medium text-green tabular-nums">{data.submissions.length} réponse{data.submissions.length > 1 ? 's' : ''}</span>}</>}
      right={data.forms.length > 1 && (
        <select className="select !w-auto !py-1.5 text-sm max-w-[220px]" value={fid || ''} onChange={e => setFormId(e.target.value)} aria-label="Formulaire à envoyer">
          {data.forms.map(f => <option key={f.id} value={f.id}>{f.titre}</option>)}
        </select>
      )}>
      <div className="space-y-3">
        {blocked && <Alert tone="warn">Liste d’exclusion ({data.excluded}) : aucun formulaire ne peut lui être envoyé.</Alert>}
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-blue btn-sm min-h-[40px]" disabled={blocked || !data.email} onClick={() => setSending(true)}
            title={data.email ? `Envoyer à ${data.email}` : 'Aucune adresse email sur cette fiche'}>Envoyer le formulaire</button>
          <button type="button" className="btn-ghost btn-sm min-h-[40px]" disabled={blocked || busy === 'copie'} onClick={copyLink}>
            {busy === 'copie' ? 'Création du lien…' : 'Copier le lien'}
          </button>
        </div>
        {!data.email && !blocked && <p className="text-xs text-tx3">Pas d’adresse email : copie le lien pour l’envoyer par DM ou WhatsApp.</p>}

        {data.contact_url && !blocked && (
          <div className="rounded-xl border border-white/8 p-3 space-y-2">
            <p className="text-xs text-tx2">Le site a un formulaire de contact. Rien n’est envoyé automatiquement : copie le message (avec le lien du questionnaire), puis colle-le sur le site.</p>
            <div className="flex flex-wrap gap-2">
              <a className="btn-ghost btn-sm min-h-[40px]" href={data.contact_url} target="_blank" rel="noreferrer noopener">Ouvrir le formulaire de contact du site</a>
              <button type="button" className="btn-ghost btn-sm min-h-[40px]" disabled={busy === 'contact'} onClick={copyContactMessage}>
                {busy === 'contact' ? 'Préparation…' : 'Copier le message'}
              </button>
            </div>
          </div>
        )}

        {info && <Alert tone="success">{info}</Alert>}
        {error && <Alert tone="error">{error}</Alert>}

        {data.links.length > 0 && (
          <ul className="space-y-1.5" aria-label="Liens envoyés">
            {data.links.slice(0, 4).map(l => {
              const st = LINK_STATUS[l.status] || LINK_STATUS.sent
              const expired = l.status !== 'completed' && l.expires_at && new Date(l.expires_at) < new Date()
              return (
                <li key={l.id} className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
                  <span className={`badge ${expired ? 'bg-white/5 text-tx3' : st.cls}`}>{expired ? 'Expiré' : st.label}</span>
                  <span className="text-tx2 min-w-0 truncate">{l.form_titre}</span>
                  <span className="text-tx3">· {CHANNEL[l.channel] || l.channel} · {timeAgo(l.sent_at)}</span>
                </li>
              )
            })}
          </ul>
        )}

        {data.submissions.map(s => <Submission key={s.id} s={s} />)}
      </div>

      {sending && (
        <SendModal formId={fid} kind={kind} id={id} to={data.email} draft={data.draft}
          onClose={() => setSending(false)}
          onSent={() => { setSending(false); setInfo('Email ajouté à la file d’envoi, avec le lien personnel.'); notifyChanged() }} />
      )}
    </Section>
  )
}

async function copy(text) {
  try { await navigator.clipboard.writeText(text) } catch { window.prompt('Copie ce texte :', text) }
}

function Submission({ s }) {
  const [open, setOpen] = useState(s.hot && !s.seen_at)
  const filled = (s.applied || []).filter(a => a.status === 'rempli')
  const kept = (s.applied || []).filter(a => a.status === 'conservé')
  function toggle() {
    setOpen(o => !o)
    if (s.hot && !s.seen_at) formsApi.seen(s.id).then(notifyChanged).catch(() => {})
  }
  return (
    <article className="rounded-xl border border-white/8 overflow-hidden">
      <button type="button" className="w-full text-left px-3 py-2.5 flex items-center gap-3 hover:bg-white/[0.03]" onClick={toggle} aria-expanded={open}>
        <span className="flex-1 min-w-0">
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="text-sm font-bold text-white">Réponses au formulaire</span>
            {s.hot && <span className="badge bg-blue/15 text-blue-t">{s.score == null ? 'À lire' : 'Lead chaud'}</span>}
            {s.source === 'public' && <span className="badge bg-white/8 text-tx2">Lien public</span>}
          </span>
          <span className="block text-xs text-tx3 truncate">{s.form_titre} · {fmtDate(s.created_at, true)}</span>
        </span>
        {s.score != null && <ScoreDots score={s.score} />}
      </button>
      {open && (
        <div className="px-3 pb-3 pt-1 space-y-3 border-t border-white/8">
          <dl className="space-y-1.5 pt-2">
            {(s.items || []).map(it => (
              <div key={it.id} className="text-sm">
                <dt className="text-xs text-tx3">{it.label}</dt>
                <dd className="text-tx break-words whitespace-pre-line">{it.text}</dd>
              </div>
            ))}
          </dl>
          {(filled.length > 0 || kept.length > 0) && (
            <div className="text-xs space-y-1">
              {filled.length > 0 && <p className="text-green">Fiche complétée : {filled.map(a => a.label).join(', ')}.</p>}
              {kept.length > 0 && <p className="text-tx3">Saisie existante gardée : {kept.map(a => `${a.label} (réponse : ${a.value})`).join(', ')}.</p>}
            </div>
          )}
        </div>
      )}
    </article>
  )
}

function SendModal({ formId, kind, id, to, draft, onClose, onSent }) {
  const [subject, setSubject] = useState(draft?.subject || '')
  const [body, setBody]       = useState(draft?.body || '')
  const [busy, setBusy]       = useState(false)
  const [error, setError]     = useState('')
  const hasVar = body.includes('{lien_formulaire}')

  async function send() {
    setBusy(true); setError('')
    try { await formsApi.send(formId, kind, id, subject.trim(), body); onSent() } catch (e) { setError(e.message); setBusy(false) }
  }
  return (
    <Modal title="Envoyer le formulaire" onClose={onClose} width="max-w-xl"
      footer={<>
        <button type="button" className="btn-ghost" onClick={onClose}>Annuler</button>
        <button type="button" className="btn-blue" onClick={send} disabled={busy || !subject.trim() || !body.trim()}>{busy ? 'Envoi…' : 'Envoyer'}</button>
      </>}>
      <div className="space-y-4">
        <p className="text-sm text-tx2">À <span className="font-mono text-tx">{to}</span>, par la file d’envoi habituelle.</p>
        <Field label="Objet"><input className="input" value={subject} maxLength={200} onChange={e => setSubject(e.target.value)} /></Field>
        <Field label="Message" hint={hasVar ? '{lien_formulaire} sera remplacé par son lien personnel.' : 'Le lien personnel sera ajouté à la fin du message.'}>
          <textarea className="input h-56 resize-y" value={body} maxLength={10000} onChange={e => setBody(e.target.value)} />
        </Field>
        {error && <Alert tone="error">{error}</Alert>}
      </div>
    </Modal>
  )
}
