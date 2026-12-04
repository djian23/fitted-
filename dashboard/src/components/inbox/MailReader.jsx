// Lecteur de la boîte mail : un email reçu (ou envoyé), ses pièces jointes, et les actions
// Répondre, Créer la fiche, Rattacher, Ouvrir la fiche, Archiver, Marquer non lu, Catégorie, Exclure l'expéditeur.
import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from 'react'
import { notifyChanged } from '../../api'
import { MAIL_CATEGORIES, mailboxApi } from '../../lib/mailbox-api'
import { useProspect } from '../prospect-context'
import { Alert, Modal, Seg, Spinner, fmtDate, useDebounced } from '../ui'
import { Avatar } from './Shell'

const typing = (el) => el && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))
const KIND_LABEL = { brand: 'Marque', creator: 'Créateur' }
const SEND_STATE = {
  queued: 'En file d’attente : part dans la minute', sent: 'Envoyé', bounced: 'Rejeté par le serveur du destinataire', failed: 'Échec de l’envoi',
}

function fileSize(n) {
  if (!n) return ''
  if (n < 1024) return `${n} o`
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} Ko`
  return `${(n / 1024 / 1024).toFixed(1).replace('.', ',')} Mo`
}

export default function MailReader({ id, multi, onClose, onChanged, onNext }) {
  const sent = id.startsWith('s:')
  const realId = sent ? id.slice(2) : id
  const { open } = useProspect()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [flash, setFlash] = useState(null)
  const [busy, setBusy] = useState('')
  const [modal, setModal] = useState('')
  const composerRef = useRef(null)
  const marked = useRef(false)

  const load = useCallback(() => {
    (sent ? mailboxApi.sent(realId) : mailboxApi.get(realId))
      .then(d => { setData(d); setError('') })
      .catch(e => setError(e.message))
  }, [sent, realId])
  useEffect(() => { load() }, [load])

  // Ouvert = lu (une seule fois : « Marquer non lu » doit tenir).
  useEffect(() => {
    if (!data || sent || data.read || marked.current) return
    marked.current = true
    mailboxApi.read(realId, true).then(() => { setData(d => ({ ...d, read: true })); onChanged(); notifyChanged() }).catch(() => {})
  }, [data, sent, realId, onChanged])

  // Mobile : le lecteur s'ouvre en plein écran, la page derrière ne défile plus.
  useEffect(() => {
    if (window.matchMedia('(min-width: 1024px)').matches) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = prev }
  }, [])

  async function act(name, fn, ok, { next = false } = {}) {
    setBusy(name); setFlash(null)
    try {
      const r = await fn()
      const text = typeof ok === 'function' ? ok(r) : ok
      if (text) setFlash({ tone: 'success', text })
      notifyChanged(); onChanged()
      if (next) onNext(); else load()
      return r || true
    } catch (e) {
      setFlash({ tone: 'error', text: e.message })
      return false
    } finally {
      setBusy('')
    }
  }

  const archive = () => act('archive', () => mailboxApi.archive(realId, !data.archived),
    data.archived ? 'Email remis dans « Reçus ».' : 'Email archivé.', { next: !data.archived })
  const markUnread = () => {
    marked.current = true
    return act('unread', () => mailboxApi.read(realId, !data.read), data.read ? 'Email marqué non lu.' : 'Email marqué lu.')
  }

  useEffect(() => {
    const onKey = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey || typing(document.activeElement) || document.querySelector('[aria-modal="true"]')) return
      if (e.key === 'Escape' && !window.matchMedia('(min-width: 1024px)').matches) onClose()
      if (!data || sent) return
      if (e.key === 'r' && !data.reply?.reason) { e.preventDefault(); composerRef.current?.focus() }
      if (e.key === 'e' && !busy) { e.preventDefault(); archive() }
      if (e.key === 'u' && !busy) { e.preventDefault(); markUnread() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const p = data?.prospect
  const cat = data && !sent ? MAIL_CATEGORIES[data.category] : null

  return (
    <section
      aria-label={data ? `Email : ${data.subject || 'sans objet'}` : 'Email'}
      className="fixed inset-0 z-40 bg-bg flex flex-col lg:z-auto lg:inset-auto lg:bg-transparent lg:static lg:h-full lg:min-h-0 lg:overflow-hidden"
    >
      {/* Barre d'actions (comme la barre d'outils de Gmail au-dessus d'un email ouvert) */}
      <header className="shrink-0 border-b border-white/8 bg-s1 lg:bg-transparent px-2 sm:px-4 py-2 flex items-center gap-1.5 min-w-0">
        <button type="button" onClick={onClose} className="lg:hidden p-2 text-tx2 hover:text-white shrink-0" aria-label="Retour à la liste">
          <BackIcon />
        </button>
        <div className="min-w-0 flex-1">
          {data && !sent && (
            <Actions data={data} busy={busy} onReply={() => composerRef.current?.focus()} onOpen={() => open(p.kind, p.id)}
              onModal={setModal} onArchive={archive} onUnread={markUnread}
              onCategory={(c) => act('category', () => mailboxApi.category(realId, c), `Catégorie : ${MAIL_CATEGORIES[c].one}.`)} />
          )}
          {data && sent && p && <button type="button" className="btn-ghost btn-sm" onClick={() => open(p.kind, p.id)}>Ouvrir la fiche</button>}
        </div>
      </header>

      <div className="flex-1 overflow-y-auto overscroll-contain">
        {error ? (
          <div className="p-4"><Alert tone="error">Impossible de charger l’email : {error}</Alert></div>
        ) : !data ? (
          <div className="py-14 flex items-center justify-center gap-2 text-sm text-tx3"><Spinner /> Chargement…</div>
        ) : (
          <article className="px-4 sm:px-6 lg:px-8 py-5 lg:py-6 space-y-5 max-w-4xl">
            <div className="space-y-2">
              <h2 className="text-xl sm:text-2xl font-bold text-white tracking-tight leading-snug break-words">{data.subject || '(sans objet)'}</h2>
              <div className="flex flex-wrap items-center gap-1.5">
                {cat && <span className={`badge ${cat.cls}`}>{cat.one}</span>}
                {sent && <span className="badge bg-white/8 text-tx2">{SEND_STATE[data.status] || data.status}</span>}
                {!sent && data.archived && <span className="badge bg-white/5 text-tx3">Archivé</span>}
                {p && (
                  <button type="button" onClick={() => open(p.kind, p.id)} className="badge bg-white/5 text-tx2 hover:text-white max-w-full truncate"
                    title="Ouvrir la fiche">
                    {KIND_LABEL[p.kind]} · {p.name}
                  </button>
                )}
              </div>
            </div>
            <Sender data={data} sent={sent} multi={multi} />
            {!sent && data.exclusion && (
              <Alert tone="warn">Expéditeur dans la liste d’exclusion ({data.exclusion.reason} : {data.exclusion.value}) : aucun email ne peut lui être envoyé.</Alert>
            )}
            {sent && data.error && (data.status === 'failed' || data.status === 'bounced') && <Alert tone="error">{data.error}</Alert>}
            <div className="text-[15px] text-tx whitespace-pre-wrap break-words leading-7 sm:pl-12">{data.body || <span className="text-tx3">(message vide)</span>}</div>
            {!sent && data.attachments?.length > 0 && (
              <div className="space-y-2 sm:pl-12">
                <p className="label">Pièces jointes ({data.attachments.length})</p>
                <ul className="flex flex-wrap gap-2">
                  {data.attachments.map((a, i) => (
                    <li key={i} className="min-w-0 max-w-full flex items-center gap-2 rounded-xl border border-white/10 bg-s2 px-3 py-2 text-sm">
                      <ClipIcon />
                      <span className="truncate text-tx">{a.name}</span>
                      {a.size > 0 && <span className="shrink-0 font-mono text-[11px] text-tx3">{fileSize(a.size)}</span>}
                    </li>
                  ))}
                </ul>
                <p className="text-xs text-tx3">Le CRM garde le nom et la taille des fichiers : ouvre-les depuis ta messagerie.</p>
              </div>
            )}
          </article>
        )}
      </div>

      {flash && <div className="shrink-0 px-3 sm:px-5 pt-3"><Alert tone={flash.tone}>{flash.text}</Alert></div>}
      {data && !sent && (
        <Composer ref={composerRef} id={realId} data={data}
          onSent={() => { setFlash({ tone: 'success', text: 'Réponse mise en file d’attente dans le même fil : elle part dans la minute.' }); notifyChanged(); onChanged(); load() }} />
      )}

      {modal === 'create' && data && (
        <CreateModal data={data} onClose={() => setModal('')}
          onDone={(r) => { setModal(''); setFlash({ tone: 'success', text: r.created ? `Fiche créée : ${r.prospect.name}. L’email est dans sa conversation.` : `Fiche déjà existante : email rattaché à ${r.prospect.name}.` }); notifyChanged(); onChanged(); load() }} />
      )}
      {modal === 'attach' && data && (
        <AttachModal id={realId} onClose={() => setModal('')}
          onDone={(r) => { setModal(''); setFlash({ tone: 'success', text: `Email rattaché à ${r.prospect.name} : il apparaît dans sa conversation.` }); notifyChanged(); onChanged(); load() }} />
      )}
      {modal === 'exclude' && data && (
        <ExcludeModal id={realId} data={data} onClose={() => setModal('')}
          onDone={(r) => { setModal(''); setFlash({ tone: 'success', text: `${r.value} ajouté à la liste d’exclusion${r.stopped ? ` · ${r.stopped} séquence${r.stopped > 1 ? 's' : ''} arrêtée${r.stopped > 1 ? 's' : ''}` : ''}.` }); notifyChanged(); onChanged(); load() }} />
      )}
    </section>
  )
}

function Sender({ data, sent, multi }) {
  const [details, setDetails] = useState(false)
  const name = sent ? 'Toi' : (data.from_name || data.from_email || 'Expéditeur inconnu')
  const to = sent ? data.to_email : (data.to || []).join(', ')
  const line = (label, value) => value ? (
    <div className="flex gap-2 min-w-0"><dt className="text-tx3 shrink-0 w-12">{label}</dt><dd className="min-w-0 break-words text-tx2">{value}</dd></div>
  ) : null
  return (
    <div className="flex gap-3 min-w-0">
      <Avatar name={sent ? (data.from_email || 'F') : name} size={40} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 min-w-0">
          <span className="font-bold text-white break-words">{name}</span>
          {(sent ? data.from_email : data.from_name && data.from_email) && <span className="text-[13px] text-tx3 break-all">&lt;{sent ? data.from_email : data.from_email}&gt;</span>}
          <time className="ml-auto text-[12px] text-tx3 shrink-0" dateTime={data.at}>{fmtDate(data.at, true)}</time>
        </div>
        <button type="button" onClick={() => setDetails(d => !d)} aria-expanded={details}
          className="text-[13px] text-tx3 hover:text-tx inline-flex items-center gap-1 max-w-full">
          <span className="truncate">à {to || '—'}</span>
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className={`shrink-0 transition-transform ${details ? 'rotate-180' : ''}`} aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg>
        </button>
        {details && (
          <dl className="mt-2 rounded-xl border border-white/8 bg-white/[0.02] px-3.5 py-3 space-y-1 text-[13px]">
            {line('De', sent ? data.from_email : (data.from_name ? `${data.from_name} <${data.from_email}>` : data.from_email))}
            {line('À', to)}
            {!sent && line('Cc', (data.cc || []).join(', '))}
            {!sent && (multi || data.boxes?.length > 1) && line('Boîte', data.boxes?.join(' · '))}
            {line('Le', <time dateTime={data.at}>{fmtDate(data.at, true)}</time>)}
          </dl>
        )}
      </div>
    </div>
  )
}

function Actions({ data, busy, onReply, onOpen, onModal, onArchive, onUnread, onCategory }) {
  const p = data.prospect
  return (
    <div className="flex items-center gap-2 overflow-x-auto -mx-3 px-3 pb-0.5 sm:mx-0 sm:px-0 sm:flex-wrap sm:overflow-visible [&>*]:shrink-0">
      {!data.reply?.reason && (
        <button type="button" className="btn-blue btn-sm" onClick={onReply} aria-keyshortcuts="r"><ReplyIcon /> Répondre</button>
      )}
      {p ? (
        <button type="button" className="btn-ghost btn-sm" onClick={onOpen}>Ouvrir la fiche</button>
      ) : data.from_email && (
        <>
          <button type="button" className="btn-ghost btn-sm" onClick={() => onModal('create')} disabled={!!busy}>Créer la fiche</button>
          <button type="button" className="btn-ghost btn-sm" onClick={() => onModal('attach')} disabled={!!busy}>Rattacher</button>
        </>
      )}
      {p && <button type="button" className="btn-ghost btn-sm" onClick={() => onModal('attach')} disabled={!!busy}>Changer de fiche</button>}
      <button type="button" className="btn-ghost btn-sm" onClick={onArchive} disabled={!!busy} aria-keyshortcuts="e">
        {busy === 'archive' ? <Spinner /> : null} {data.archived ? 'Désarchiver' : 'Archiver'}
      </button>
      <button type="button" className="btn-ghost btn-sm" onClick={onUnread} disabled={!!busy} aria-keyshortcuts="u">
        {busy === 'unread' ? <Spinner /> : null} {data.read ? 'Marquer non lu' : 'Marquer lu'}
      </button>
      <select className="select !py-1.5 !text-sm w-auto" value={data.category} aria-label="Changer la catégorie" disabled={!!busy}
        onChange={e => onCategory(e.target.value)}>
        {Object.entries(MAIL_CATEGORIES).map(([c, m]) => <option key={c} value={c}>{m.one}</option>)}
      </select>
      {data.from_email && !data.exclusion && (
        <button type="button" className="btn-ghost btn-sm !text-red" onClick={() => onModal('exclude')} disabled={!!busy}>Exclure l’expéditeur</button>
      )}
    </div>
  )
}

/* ───────── Réponse ───────── */
// Réponse repliée sous l'email (comme Gmail) : « Répondre » ou la touche r l'ouvre et place le curseur.
const Composer = forwardRef(function Composer({ id, data, onSent }, ref) {
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [open, setOpen] = useState(false)
  const area = useRef(null)
  const reply = data.reply || {}
  useImperativeHandle(ref, () => ({ focus: () => { setOpen(true); setTimeout(() => area.current?.focus(), 0) } }), [])

  if (reply.reason) {
    return <div className="shrink-0 border-t border-white/8 bg-s1 px-3 sm:px-5 py-3"><p className="text-sm text-tx3">{reply.reason}</p></div>
  }

  async function send() {
    if (!text.trim() || sending) return
    setSending(true); setError('')
    try {
      await mailboxApi.reply(id, { body: text })
      setText('')
      setOpen(false)
      onSent()
    } catch (e) {
      setError(e.message)
    } finally {
      setSending(false)
    }
  }

  if (!open) {
    return (
      <div className="shrink-0 border-t border-white/8 px-3 sm:px-6 lg:px-8 py-3 flex flex-wrap items-center gap-2">
        <button type="button" className="btn-ghost rounded-full min-h-[44px] sm:min-h-0 px-5" onClick={() => { setOpen(true); setTimeout(() => area.current?.focus(), 0) }}
          aria-keyshortcuts="r">
          <ReplyIcon /> Répondre
        </button>
        <span className="text-[11px] text-tx3 min-w-0 truncate">à {reply.to}{reply.from ? ` · depuis ${reply.from}` : ''}</span>
      </div>
    )
  }

  return (
    <div className="shrink-0 border-t border-white/8 bg-s1 px-3 sm:px-5 py-3 space-y-2.5">
      <label htmlFor={`mail-reply-${id}`} className="sr-only">Ta réponse</label>
      <textarea
        id={`mail-reply-${id}`} ref={area} rows={5} value={text} onChange={e => setText(e.target.value)} aria-keyshortcuts="r"
        onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send() } }}
        placeholder="Ta réponse…" className="input w-full resize-y min-h-[120px] max-h-[45vh] text-[15px] leading-relaxed"
      />
      {error && <p className="text-xs text-red">{error}</p>}
      <div className="flex items-center justify-between gap-3">
        {!text.trim() && <button type="button" className="btn-ghost btn-sm shrink-0" onClick={() => setOpen(false)}>Annuler</button>}
        <p className="text-[11px] text-tx3 min-w-0 truncate" title={`${reply.subject} · à ${reply.to}${reply.from ? ` · depuis ${reply.from}` : ''}`}>
          {reply.subject} · à {reply.to}{reply.from ? ` · depuis ${reply.from}` : ''}
        </p>
        <button type="button" className="btn-blue btn-sm shrink-0" onClick={send} disabled={!text.trim() || sending} aria-keyshortcuts="Control+Enter">
          {sending ? <Spinner /> : <SendIcon />} Envoyer
        </button>
      </div>
    </div>
  )
})

/* ───────── Fenêtres ───────── */
function CreateModal({ data, onClose, onDone }) {
  const s = data.suggestion || { kind: data.webmail ? 'creator' : 'brand', nom: '' }
  const [kind, setKind] = useState(s.kind)
  const [nom, setNom] = useState(s.nom || '')
  const [handle, setHandle] = useState(s.instagram_handle || '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(e) {
    e?.preventDefault()
    setBusy(true); setError('')
    try {
      onDone(await mailboxApi.createProspect(data.id, { kind, nom: nom.trim() || null, instagram_handle: kind === 'creator' ? handle.trim() || null : null }))
    } catch (err) {
      setError(err.message); setBusy(false)
    }
  }

  return (
    <Modal title="Créer la fiche de l’expéditeur" onClose={onClose} footer={<>
      <button type="button" className="btn-ghost" onClick={onClose}>Annuler</button>
      <button type="button" className="btn-blue" onClick={submit} disabled={busy || (kind === 'creator' && !handle.trim())}>
        {busy ? <Spinner /> : null} {s.existing ? 'Rattacher à cette fiche' : 'Créer la fiche'}
      </button>
    </>}>
      {s.existing ? (
        <Alert tone="info">
          Une fiche existe déjà pour cet expéditeur : <b className="font-bold">{s.existing.name}</b> ({KIND_LABEL[s.existing.kind]}).
          Aucune fiche en double : l’email y sera rattaché.
        </Alert>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <p className="text-sm text-tx2 break-words">
            Expéditeur : <b className="text-white font-semibold">{data.from_name ? `${data.from_name} · ` : ''}{data.from_email}</b>
          </p>
          <Seg value={kind} onChange={setKind} label="Type de fiche" options={[['brand', 'Marque'], ['creator', 'Créateur']]} />
          <label className="block space-y-1.5">
            <span className="label">{kind === 'brand' ? 'Nom de la marque' : 'Nom du créateur'}</span>
            <input className="input w-full" value={nom} onChange={e => setNom(e.target.value)} maxLength={120} autoFocus />
          </label>
          {kind === 'creator' && (
            <label className="block space-y-1.5">
              <span className="label">Compte Instagram</span>
              <input className="input w-full font-mono !text-sm" value={handle} onChange={e => setHandle(e.target.value)} maxLength={60}
                placeholder="lea.style" autoCapitalize="none" spellCheck={false} />
              <span className="text-xs text-tx3">Obligatoire : c’est lui qui identifie un créateur dans le CRM.</span>
            </label>
          )}
          <p className="text-xs text-tx3">
            {kind === 'brand'
              ? (data.webmail ? 'Adresse de messagerie grand public : le domaine ne sera pas utilisé pour la marque.' : `Le domaine ${data.from_email.split('@')[1]} est ajouté à la fiche.`)
              : 'L’adresse de l’expéditeur est ajoutée à la fiche.'}
            {' '}L’email apparaîtra dans la conversation de la fiche.
          </p>
        </form>
      )}
      {error && <Alert tone="error">{error}</Alert>}
    </Modal>
  )
}

function AttachModal({ id, onClose, onDone }) {
  const [q, setQ] = useState('')
  const term = useDebounced(q.trim(), 250)
  const [results, setResults] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    if (term.length < 2) { setResults(null); return }
    let alive = true
    mailboxApi.fiches(term).then(r => alive && setResults(r.data)).catch(e => alive && setError(e.message))
    return () => { alive = false }
  }, [term])

  async function pick(f) {
    setBusy(f.id); setError('')
    try { onDone(await mailboxApi.attach(id, f.kind, f.id)) } catch (e) { setError(e.message); setBusy('') }
  }

  return (
    <Modal title="Rattacher à une fiche" onClose={onClose}>
      <input type="search" className="input w-full" value={q} onChange={e => setQ(e.target.value)} autoFocus
        placeholder="Nom, domaine, email ou @compte" aria-label="Chercher une fiche" />
      {results === null ? (
        <p className="text-sm text-tx3">Tape au moins deux lettres.</p>
      ) : results.length === 0 ? (
        <p className="text-sm text-tx3">Aucune fiche trouvée.</p>
      ) : (
        <ul className="divide-y divide-white/8 rounded-xl border border-white/10 overflow-hidden">
          {results.map(f => (
            <li key={`${f.kind}:${f.id}`}>
              <button type="button" onClick={() => pick(f)} disabled={!!busy}
                className="w-full text-left px-3.5 py-3 flex items-center gap-3 hover:bg-white/[0.04] min-w-0">
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-semibold text-white">{f.name}</span>
                  {f.detail && <span className="block truncate text-xs text-tx3">{f.detail}</span>}
                </span>
                <span className="badge bg-white/5 text-tx2 shrink-0">{KIND_LABEL[f.kind]}</span>
                {busy === f.id && <Spinner />}
              </button>
            </li>
          ))}
        </ul>
      )}
      <p className="text-xs text-tx3">L’email entre dans la conversation de la fiche, et l’adresse de l’expéditeur y est ajoutée pour reconnaître ses prochains emails.</p>
      {error && <Alert tone="error">{error}</Alert>}
    </Modal>
  )
}

function ExcludeModal({ id, data, onClose, onDone }) {
  const domain = data.from_email.split('@')[1]
  const [scope, setScope] = useState('email')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit() {
    setBusy(true); setError('')
    try { onDone(await mailboxApi.exclude(id, scope)) } catch (e) { setError(e.message); setBusy(false) }
  }
  return (
    <Modal title="Exclure l’expéditeur" onClose={onClose} footer={<>
      <button type="button" className="btn-ghost" onClick={onClose}>Annuler</button>
      <button type="button" className="btn-danger" onClick={submit} disabled={busy}>{busy ? <Spinner /> : null} Exclure</button>
    </>}>
      <p className="text-sm text-tx2">Plus aucun email ne lui sera envoyé, et ses séquences en cours s’arrêtent.</p>
      <fieldset className="space-y-2">
        <legend className="sr-only">Que veux-tu exclure ?</legend>
        <Radio checked={scope === 'email'} onChange={() => setScope('email')} label="Cette adresse" detail={data.from_email} />
        <Radio checked={scope === 'domain'} onChange={() => setScope('domain')} disabled={data.webmail} label="Tout le domaine"
          detail={data.webmail ? `${domain} est une messagerie grand public : impossible d’exclure tout le domaine.` : `Toutes les adresses en @${domain}`} />
      </fieldset>
      {error && <Alert tone="error">{error}</Alert>}
    </Modal>
  )
}

function Radio({ checked, onChange, label, detail, disabled }) {
  return (
    <label className={`flex items-start gap-3 rounded-xl border px-3.5 py-3 ${checked ? 'border-white/30 bg-white/[0.04]' : 'border-white/10'} ${disabled ? 'opacity-50' : 'cursor-pointer'}`}>
      <input type="radio" className="mt-1 accent-blue" checked={checked} onChange={onChange} disabled={disabled} />
      <span className="min-w-0">
        <span className="block text-sm font-semibold text-white">{label}</span>
        <span className="block text-xs text-tx3 break-words">{detail}</span>
      </span>
    </label>
  )
}

/* ───────── Icônes ───────── */
const Svg = ({ children, size = 15 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">{children}</svg>
)
const BackIcon = () => <Svg size={20}><path d="M15 18 9 12l6-6" /></Svg>
const SendIcon = () => <Svg><path d="m22 2-7 20-4-9-9-4Z" /><path d="M22 2 11 13" /></Svg>
const ReplyIcon = () => <Svg><path d="M9 17 4 12l5-5" /><path d="M20 18v-2a4 4 0 0 0-4-4H4" /></Svg>
const ClipIcon = () => <Svg size={13}><path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" /></Svg>
