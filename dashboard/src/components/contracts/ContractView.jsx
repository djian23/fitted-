import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { notifyChanged } from '../../api'
import { contractsApi, openDocument } from '../../lib/contracts-api'
import { useProspect } from '../prospect-context'
import { Alert, CopyButton, Modal, Notice, Seg, Spinner, timeAgo, useOnChanged } from '../ui'
import { missingIn, renderContract, variablesIn } from './markdown'
import SignaturePad from './SignaturePad'
import { ContractBadge, DOC_CLS, KIND, LegalNote, Progress, ROLE, fmtDateTime } from './shared'
import { creatorLabel } from '../../lib/tiktok.js'

const EVENT = {
  created: 'Contrat créé', sent: 'Envoyé pour signature', viewed: 'Contrat consulté', otp_sent: 'Code envoyé par email',
  otp_verified: 'Code validé', otp_failed: 'Code incorrect', locked: 'Signature bloquée', signed: 'Signé', declined: 'Refusé',
  cancelled: 'Annulé', completed: 'Terminé : toutes les parties ont signé', expired: 'Expiré', reminded: 'Relance envoyée',
  link: 'Nouveau lien créé',
}
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

/** Un contrat : éditeur tant que c'est un brouillon, puis suivi des signatures. */
export default function ContractView({ id, onBack }) {
  const [c, setC]         = useState(null)
  const [error, setError] = useState('')
  const [links, setLinks] = useState([])          // liens à copier (envoi, nouveau lien)

  const load = useCallback(() => {
    contractsApi.get(id).then(d => { setC(d); setError('') }).catch(e => setError(e.message))
  }, [id])
  useEffect(load, [load])
  useOnChanged(load)

  const back = <button type="button" className="text-sm text-tx2 hover:text-white min-h-[40px]" onClick={onBack}>← Tous les contrats</button>
  if (!c) {
    return (
      <div className="space-y-4">
        {back}
        {error ? <Alert tone="error">Impossible d’ouvrir ce contrat : {error}</Alert>
          : <Notice><span className="inline-flex items-center gap-2"><Spinner /> Chargement du contrat…</span></Notice>}
      </div>
    )
  }
  return (
    <div className="space-y-5">
      {back}
      <Header c={c} />
      {error && <Alert tone="error">{error}</Alert>}
      {c.status === 'draft'
        ? <Editor key={c.id} c={c} onSaved={setC} onSent={(r) => { setLinks(r.links); setC(r.contract); notifyChanged() }} onDeleted={onBack} />
        : <Tracking c={c} links={links} setLinks={setLinks} onChange={setC} />}
      <LegalNote />
    </div>
  )
}

function Header({ c }) {
  const { open } = useProspect()
  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center gap-2">
        <ContractBadge status={c.status} />
        <span className="chip">{KIND[c.kind] || c.kind}</span>
        {c.status !== 'draft' && <Progress signed={c.progress.signed} total={c.progress.total} />}
      </div>
      <h1 className="text-xl sm:text-[26px] font-extrabold text-white tracking-tight leading-tight break-words">{c.titre}</h1>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
        {c.brand && <button type="button" className="link" onClick={() => open('brand', c.brand.id)}>{c.brand.nom}</button>}
        {c.creator && <button type="button" className="link" onClick={() => open('creator', c.creator.id)}>{creatorLabel(c.creator)}</button>}
        {c.match && <span className="text-tx3">Lié à un match</span>}
      </div>
    </div>
  )
}

/* ───────── Brouillon : éditeur avec aperçu en direct ───────── */
function Editor({ c, onSaved, onSent, onDeleted }) {
  const [titre, setTitre]     = useState(c.titre)
  const [body, setBody]       = useState(c.body)
  const [values, setValues]   = useState(() => Object.fromEntries(c.vars.map(v => [v.key, v.value || ''])))
  const [parties, setParties] = useState(c.parties)
  const [view, setView]       = useState('edit')      // mobile : edit | preview
  const [showText, setShowText] = useState(false)
  const [busy, setBusy]       = useState('')
  const [error, setError]     = useState('')
  const [confirm, setConfirm] = useState(false)
  const [catalog, setCatalog] = useState({})
  const fields = useRef({})

  useEffect(() => {
    contractsApi.templates().then(r => setCatalog(Object.fromEntries(r.catalog.map(x => [x.key, x])))).catch(() => {})
  }, [])

  const keys = useMemo(() => variablesIn(body), [body])
  const missing = useMemo(() => missingIn(body, values), [body, values])
  const html = useMemo(() => renderContract(body, values), [body, values])
  const label = (k) => catalog[k]?.label || c.vars.find(v => v.key === k)?.label || k
  const hint = (k) => catalog[k]?.hint || c.vars.find(v => v.key === k)?.hint
  const badParties = parties.filter(p => (p.nom || '').trim().length < 2 || !EMAIL_RE.test((p.email || '').trim()))
  const dirty = titre !== c.titre || body !== c.body || JSON.stringify(parties) !== JSON.stringify(c.parties)
    || keys.some(k => (values[k] || '') !== (c.variables?.[k] || ''))
  const blockers = [
    missing.length > 0 && `${missing.length} information${missing.length > 1 ? 's' : ''} à compléter`,
    badParties.length > 0 && `nom ou email de ${badParties.map(p => ROLE[p.role]).join(', ')}`,
  ].filter(Boolean)

  async function save() {
    const d = await contractsApi.update(c.id, {
      titre: titre.trim(), body, parties,
      variables: Object.fromEntries(keys.map(k => [k, values[k] || ''])),
    })
    setParties(d.parties); setTitre(d.titre)
    onSaved(d)
    return d
  }

  async function run(what, fn) {
    setBusy(what); setError('')
    try { await fn() } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const sendNow = () => run('send', async () => {
    await save()
    const r = await contractsApi.send(c.id)
    setConfirm(false)
    onSent(r)
  })

  const remove = () => {
    if (!window.confirm('Supprimer ce brouillon ?')) return
    run('delete', async () => { await contractsApi.remove(c.id); notifyChanged(); onDeleted() })
  }

  const focusVar = (k) => { setView('edit'); setTimeout(() => fields.current[k]?.focus(), 50) }

  const form = (
    <div className="space-y-5">
      {missing.length > 0 ? (
        <div className="rounded-xl border border-amber/30 bg-amber/10 px-3.5 py-3 space-y-2">
          <p className="text-sm text-amber font-semibold">Il manque {missing.length} information{missing.length > 1 ? 's' : ''} avant l’envoi :</p>
          <div className="flex flex-wrap gap-1.5">
            {missing.map(k => (
              <button key={k} type="button" onClick={() => focusVar(k)} className="chip !border-amber/30 !text-amber hover:!border-amber/60 min-h-[32px]">{label(k)}</button>
            ))}
          </div>
        </div>
      ) : <Alert tone="success">Toutes les informations sont remplies.</Alert>}

      <section className="card p-4 sm:p-5 space-y-4">
        <h2 className="text-sm font-bold text-white">Titre et signataires</h2>
        <label className="block space-y-1.5">
          <span className="label">Titre du contrat</span>
          <input className="input" value={titre} maxLength={200} onChange={e => setTitre(e.target.value)} />
        </label>
        {parties.map((p, i) => (
          <div key={p.role} className="grid sm:grid-cols-2 gap-2.5">
            <label className="block space-y-1.5">
              <span className="label">{ROLE[p.role]} · nom du signataire</span>
              <input className={`input ${(p.nom || '').trim().length < 2 ? '!border-amber/50' : ''}`} value={p.nom}
                onChange={e => setParties(ps => ps.map((x, j) => (j === i ? { ...x, nom: e.target.value } : x)))} />
            </label>
            <label className="block space-y-1.5">
              <span className="label">Email</span>
              <input className={`input ${!EMAIL_RE.test((p.email || '').trim()) ? '!border-amber/50' : ''}`} type="email" value={p.email}
                onChange={e => setParties(ps => ps.map((x, j) => (j === i ? { ...x, email: e.target.value } : x)))} />
            </label>
          </div>
        ))}
        {parties.some(p => p.role === 'fitted') && <p className="text-xs text-tx3">Fitted signe depuis le CRM, sans code par email.</p>}
      </section>

      <section className="card p-4 sm:p-5 space-y-4">
        <h2 className="text-sm font-bold text-white">Informations du contrat <span className="font-mono text-xs text-tx3 tabular-nums">{keys.length - missing.length}/{keys.length}</span></h2>
        <div className="grid sm:grid-cols-2 gap-3">
          {keys.map(k => {
            const long = /description|supports|dates|adresse|avantages|exclusivite/.test(k)
            const empty = !String(values[k] || '').trim()
            return (
              <label key={k} className={`block space-y-1.5 min-w-0 ${long ? 'sm:col-span-2' : ''}`}>
                <span className="label flex items-center gap-1.5">{label(k)}{empty && <span className="h-1.5 w-1.5 rounded-full bg-amber" aria-label="à compléter" />}</span>
                {long
                  ? <textarea ref={el => (fields.current[k] = el)} className={`input h-[68px] resize-y ${empty ? '!border-amber/50' : ''}`} value={values[k] || ''}
                      onChange={e => setValues(v => ({ ...v, [k]: e.target.value }))} />
                  : <input ref={el => (fields.current[k] = el)} className={`input ${empty ? '!border-amber/50' : ''}`} value={values[k] || ''}
                      onChange={e => setValues(v => ({ ...v, [k]: e.target.value }))} />}
                {hint(k) && <span className="block text-xs text-tx3">{hint(k)}</span>}
              </label>
            )
          })}
        </div>
      </section>

      <section className="card p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-white">Texte du contrat</h2>
          <button type="button" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={() => setShowText(s => !s)}>
            {showText ? 'Masquer le texte' : 'Modifier le texte'}
          </button>
        </div>
        {showText ? (
          <>
            <textarea className="input font-mono !text-[13px] h-[420px] resize-y leading-relaxed" value={body} onChange={e => setBody(e.target.value)} spellCheck />
            <p className="text-xs text-tx3"># titre, ## section, - liste, **gras**. Variables entre doubles accolades : {'{{marque.nom}}'}. Le modèle d’origine n’est pas modifié.</p>
          </>
        ) : <p className="text-xs text-tx3">Tu peux adapter le texte pour ce contrat seulement : clauses particulières, livrables précis…</p>}
      </section>
    </div>
  )

  const preview = (
    <section className="card overflow-hidden">
      <div className="px-4 sm:px-5 py-3 border-b border-white/8 flex items-center justify-between gap-2">
        <h2 className="text-sm font-bold text-white">Aperçu</h2>
        <span className="text-xs text-tx3">Les manques sont <mark className="bg-amber/20 text-amber rounded px-1 font-mono text-[11px]">surlignés</mark></span>
      </div>
      <div className="px-4 sm:px-6 py-5 lg:max-h-[calc(100vh-180px)] lg:overflow-y-auto">
        <div className={DOC_CLS} dangerouslySetInnerHTML={{ __html: html }} />
      </div>
    </section>
  )

  return (
    <div className="space-y-4">
      <div className="lg:hidden">
        <Seg value={view} onChange={setView} label="Affichage" options={[['edit', 'Modifier'], ['preview', `Aperçu${missing.length ? ` · ${missing.length} manque${missing.length > 1 ? 's' : ''}` : ''}`]]} />
      </div>
      <div className="grid lg:grid-cols-2 gap-5 items-start">
        <div className={view === 'edit' ? '' : 'hidden lg:block'}>{form}</div>
        <div className={`lg:sticky lg:top-4 ${view === 'preview' ? '' : 'hidden lg:block'}`}>{preview}</div>
      </div>

      {error && <Alert tone="error">{error}</Alert>}
      <div className="flex justify-end">
        <button type="button" className="text-xs text-tx3 hover:text-red underline underline-offset-2 min-h-[40px]" onClick={remove} disabled={Boolean(busy)}>
          {busy === 'delete' ? 'Suppression…' : 'Supprimer ce brouillon'}
        </button>
      </div>
      <div className="sticky bottom-0 z-10 -mx-4 sm:mx-0 px-4 py-2.5 sm:py-3 bg-bg/90 backdrop-blur border-t border-white/8 sm:rounded-[14px] sm:border sm:bg-s1/95">
        {(() => {
          const status = blockers.length ? `Avant l’envoi : ${blockers.join(' · ')}.` : dirty ? 'Modifications non enregistrées.' : 'Brouillon enregistré.'
          return (
            <>
              <p className={`sm:hidden text-[11px] mb-2 truncate ${blockers.length ? 'text-amber' : 'text-tx3'}`}>{status}</p>
              <div className="flex items-center gap-2">
                <p className={`hidden sm:block flex-1 text-xs ${blockers.length ? 'text-amber' : 'text-tx3'}`}>{status}</p>
                <button type="button" className="btn-ghost flex-1 sm:flex-none min-h-[44px] sm:min-h-0" onClick={() => run('save', save)} disabled={!dirty || Boolean(busy)}>
                  {busy === 'save' ? 'Enregistrement…' : 'Enregistrer'}
                </button>
                <button type="button" className="btn-blue flex-[2] sm:flex-none min-h-[44px] sm:min-h-0" onClick={() => setConfirm(true)} disabled={blockers.length > 0 || Boolean(busy)}
                  title={blockers.length ? `Avant l’envoi : ${blockers.join(', ')}` : ''}>
                  Envoyer pour signature
                </button>
              </div>
            </>
          )
        })()}
      </div>

      {confirm && (
        <Modal title="Envoyer pour signature" onClose={() => setConfirm(false)} footer={<>
          <button type="button" className="btn-ghost min-h-[44px] sm:min-h-0" onClick={() => setConfirm(false)} disabled={busy === 'send'}>Retour</button>
          <button type="button" className="btn-blue min-h-[44px] sm:min-h-0" onClick={sendNow} disabled={busy === 'send'}>
            {busy === 'send' ? <><Spinner /> Envoi…</> : 'Figer et envoyer'}
          </button>
        </>}>
          <p className="text-sm text-tx2">Le texte sera figé et son empreinte calculée : il ne pourra plus être modifié. Chaque signataire reçoit un lien personnel, valable 30 jours.</p>
          <ul className="space-y-2">
            {parties.map(p => (
              <li key={p.role} className="rounded-xl border border-white/8 bg-s2 px-3.5 py-2.5 text-sm">
                <span className="label !text-[10px] block">{ROLE[p.role]}</span>
                <span className="text-white font-semibold">{p.nom}</span> <span className="text-tx3 break-all">· {p.email}</span>
                {p.role === 'fitted' && <span className="block text-xs text-tx3">Signe ensuite depuis le CRM</span>}
              </li>
            ))}
          </ul>
          {error && <Alert tone="error">{error}</Alert>}
        </Modal>
      )}
    </div>
  )
}

/* ───────── Envoyé : suivi, relances, signature Fitted, document ───────── */
function Tracking({ c, links, setLinks, onChange }) {
  const [busy, setBusy]       = useState('')
  const [error, setError]     = useState('')
  const [signing, setSigning] = useState(false)
  const [cancelling, setCancelling] = useState(false)

  async function run(what, fn) {
    setBusy(what); setError('')
    try { await fn() } catch (e) { setError(e.message) } finally { setBusy('') }
  }
  const newLink = (s, email) => run(`${email ? 'remind' : 'link'}-${s.id}`, async () => {
    const r = await contractsApi.remind(c.id, s.id, email)
    setLinks(ls => [...ls.filter(l => l.signer_id !== s.id), { signer_id: s.id, role: s.role, nom: s.nom, email: s.email, url: r.url }])
    onChange(r.contract)
  })

  const fitted = c.signers.find(s => s.role === 'fitted')
  const open = c.status === 'sent'

  return (
    <div className="grid lg:grid-cols-[1fr_340px] gap-5 items-start">
      <div className="space-y-5 min-w-0">
        {links.length > 0 && open && (
          <section className="card p-4 sm:p-5 space-y-3 border-blue/40">
            <h2 className="text-sm font-bold text-white">Liens de signature à copier</h2>
            <p className="text-xs text-tx2">Un email part avec chaque lien si une boîte mail est connectée. Tu peux aussi copier le lien et l’envoyer toi-même. Il n’est affiché qu’une fois.</p>
            {links.map(l => (
              <div key={l.signer_id} className="rounded-xl border border-white/8 bg-s2 p-3 space-y-2">
                <p className="text-sm"><span className="label !text-[10px] mr-2">{ROLE[l.role]}</span><span className="text-white font-semibold">{l.nom}</span></p>
                <div className="flex items-center gap-2">
                  <input className="input !py-2 font-mono !text-xs" readOnly value={l.url} onFocus={e => e.target.select()} aria-label={`Lien de ${l.nom}`} />
                  <CopyButton text={l.url} className="btn-white btn-sm min-h-[40px] shrink-0" />
                </div>
              </div>
            ))}
          </section>
        )}

        <section className="card p-4 sm:p-5 space-y-3">
          <h2 className="text-sm font-bold text-white">Signataires</h2>
          {c.signers.map(s => (
            <Signer key={s.id} s={s} open={open} busy={busy}
              onRemind={() => newLink(s, true)} onLink={() => newLink(s, false)} onSign={() => setSigning(true)} />
          ))}
        </section>

        <section className="card p-4 sm:p-5 space-y-3">
          <h2 className="text-sm font-bold text-white">Journal</h2>
          <ol className="space-y-2.5">
            {c.events.map(e => (
              <li key={e.id} className="flex gap-3 text-sm">
                <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${['signed', 'completed'].includes(e.type) ? 'bg-green' : ['declined', 'locked', 'otp_failed', 'cancelled'].includes(e.type) ? 'bg-red' : 'bg-white/25'}`} />
                <span className="min-w-0">
                  <span className="text-white font-semibold">{EVENT[e.type] || e.type}</span>
                  {e.detail && <span className="text-tx2 break-words"> · {e.detail}</span>}
                  <span className="block font-mono text-[11px] text-tx3">{fmtDateTime(e.created_at)}{e.ip ? ` · IP ${e.ip}` : ''}</span>
                </span>
              </li>
            ))}
          </ol>
        </section>
      </div>

      <aside className="space-y-4 order-first lg:order-none lg:sticky lg:top-4">
        <section className="card p-4 sm:p-5 space-y-3">
          <dl className="space-y-2.5 text-sm">
            <Row k="Envoyé le" v={fmtDateTime(c.sent_at)} />
            {c.status === 'signed' && <Row k="Signé par tous le" v={fmtDateTime(c.signed_at)} />}
            {open && <Row k="À signer avant le" v={fmtDateTime(c.expires_at)} />}
            {c.status === 'cancelled' && <Row k="Annulé le" v={`${fmtDateTime(c.cancelled_at)}${c.cancel_reason ? ` · ${c.cancel_reason}` : ''}`} />}
            {c.status === 'declined' && <Row k="Refusé le" v={fmtDateTime(c.declined_at)} />}
          </dl>
          <div className="space-y-1">
            <p className="label !text-[10px]">Empreinte SHA-256</p>
            <p className="font-mono text-[11px] text-tx2 break-all">{c.sha256}</p>
          </div>
          <div className="flex flex-col gap-2 pt-1">
            {fitted && fitted.status !== 'signed' && open && (
              <button type="button" className="btn-blue min-h-[44px] sm:min-h-0" onClick={() => setSigning(true)}>Signer pour Fitted</button>
            )}
            <button type="button" className={`${c.status === 'signed' ? 'btn-white' : 'btn-ghost'} min-h-[44px] sm:min-h-0`} disabled={busy === 'doc'}
              onClick={() => run('doc', () => openDocument(() => contractsApi.documentHtml(c.id)))}>
              {busy === 'doc' ? <><Spinner /> Ouverture…</> : c.status === 'signed' ? 'Ouvrir le document signé et le certificat' : 'Voir le document et le journal'}
            </button>
            {open && <button type="button" className="btn-danger min-h-[44px] sm:min-h-0" onClick={() => setCancelling(true)}>Annuler le contrat</button>}
          </div>
          {error && <Alert tone="error">{error}</Alert>}
        </section>
        <details className="card p-4 sm:p-5 group">
          <summary className="text-sm font-bold text-white cursor-pointer min-h-[24px]">Relire le texte figé</summary>
          <div className={`${DOC_CLS} mt-4 max-h-[60vh] overflow-y-auto`} dangerouslySetInnerHTML={{ __html: renderContract(c.body) }} />
        </details>
      </aside>

      {signing && fitted && <FittedSign c={c} signer={fitted} onClose={() => setSigning(false)} onDone={(d) => { setSigning(false); onChange(d); notifyChanged() }} />}
      {cancelling && <CancelModal c={c} onClose={() => setCancelling(false)} onDone={(d) => { setCancelling(false); onChange(d); notifyChanged() }} />}
    </div>
  )
}

function Row({ k, v }) {
  return <div className="flex justify-between gap-3"><dt className="text-tx3">{k}</dt><dd className="text-tx text-right font-mono text-xs tabular-nums pt-0.5">{v || '—'}</dd></div>
}

function Signer({ s, open, busy, onRemind, onLink, onSign }) {
  const mail = s.last_mail
  const state = s.status === 'signed' ? ['Signé', 'bg-green/20 text-green'] : s.status === 'declined' ? ['Refusé', 'bg-red/15 text-red']
    : s.locked ? ['Bloqué', 'bg-red/15 text-red'] : s.status === 'viewed' ? ['Consulté', 'bg-blue/15 text-blue-t'] : ['En attente', 'bg-amber/15 text-amber']
  const waiting = open && !['signed', 'declined'].includes(s.status)
  return (
    <div className="rounded-[14px] border border-white/8 bg-s2 p-3.5 space-y-2.5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="label !text-[10px]">{ROLE[s.role]}</p>
          <p className="text-white font-bold break-words">{s.nom}</p>
          <p className="text-xs text-tx3 break-all">{s.email}</p>
        </div>
        <span className={`badge ${state[1]}`}>{state[0]}</span>
      </div>
      {s.status === 'signed' && (
        <div className="flex flex-wrap items-center gap-3">
          {s.signature_png && <img src={s.signature_png} alt={`Signature de ${s.nom_saisi}`} className="h-12 max-w-[160px] rounded-lg bg-white px-2 object-contain" />}
          <p className="text-xs text-tx2">
            Signé le {fmtDateTime(s.signed_at)} par « {s.nom_saisi} »<br />
            <span className="font-mono text-tx3">{s.method === 'crm' ? 'Depuis le CRM' : 'Code email vérifié'} · IP {s.ip}</span>
          </p>
        </div>
      )}
      {s.status === 'declined' && <p className="text-sm text-red">Motif : {s.decline_reason}</p>}
      {s.locked && waiting && <p className="text-xs text-red">5 codes incorrects : un nouveau lien lève le blocage.</p>}
      {s.role !== 'fitted' && mail && waiting && (
        <p className={`text-xs ${mail.status === 'failed' ? 'text-red' : 'text-tx3'}`}>
          {mail.status === 'sent' ? `Email ${mail.kind === 'reminder' ? 'de relance ' : ''}envoyé ${timeAgo(mail.sent_at)}`
            : mail.status === 'queued' ? 'Email en file d’envoi…'
            : `Email non envoyé : ${mail.error || 'erreur inconnue'}. Copie un nouveau lien pour l’envoyer toi-même.`}
        </p>
      )}
      {waiting && (
        <div className="flex flex-wrap gap-2">
          {s.role === 'fitted' ? (
            <button type="button" className="btn-blue btn-sm min-h-[40px]" onClick={onSign}>Signer pour Fitted</button>
          ) : (
            <>
              <button type="button" className="btn-ghost btn-sm min-h-[40px]" onClick={onRemind} disabled={Boolean(busy)}>
                {busy === `remind-${s.id}` ? 'Envoi…' : 'Relancer par email'}
              </button>
              <button type="button" className="btn-ghost btn-sm min-h-[40px]" onClick={onLink} disabled={Boolean(busy)}
                title="Crée un nouveau lien à copier ; l’ancien ne fonctionnera plus">
                {busy === `link-${s.id}` ? 'Création…' : 'Copier un nouveau lien'}
              </button>
            </>
          )}
        </div>
      )}
    </div>
  )
}

function FittedSign({ c, signer, onClose, onDone }) {
  const pad = useRef(null)
  const [nom, setNom]         = useState(signer.nom || '')
  const [drawn, setDrawn]     = useState(false)
  const [consent, setConsent] = useState(false)
  const [busy, setBusy]       = useState(false)
  const [error, setError]     = useState('')
  const [consentText, setConsentText] = useState('')
  useEffect(() => { contractsApi.templates().then(r => setConsentText(r.consent)).catch(() => {}) }, [])

  async function submit() {
    setBusy(true); setError('')
    try { onDone(await contractsApi.signFitted(c.id, { nom: nom.trim(), signature: pad.current.toDataURL(), consent })) }
    catch (e) { setError(e.message); setBusy(false) }
  }
  const ok = nom.trim().length >= 2 && drawn && consent
  return (
    <Modal title="Signer pour Fitted" onClose={onClose} footer={<>
      <button type="button" className="btn-ghost min-h-[44px] sm:min-h-0" onClick={onClose} disabled={busy}>Annuler</button>
      <button type="button" className="btn-blue min-h-[44px] sm:min-h-0" onClick={submit} disabled={!ok || busy}>{busy ? <><Spinner /> Signature…</> : 'Signer'}</button>
    </>}>
      <p className="text-sm text-tx2">Tu es connecté au CRM : pas de code par email. L’heure est inscrite dans le certificat ; ton adresse IP reste dans le journal interne du CRM.</p>
      <label className="block space-y-1.5">
        <span className="label">Nom et prénom</span>
        <input className="input" value={nom} onChange={e => setNom(e.target.value)} />
      </label>
      <SignaturePad ref={pad} onChange={setDrawn} height={160} />
      <label className="flex items-start gap-3 rounded-[14px] border border-white/10 bg-s2 p-3.5 cursor-pointer">
        <input type="checkbox" className="mt-1 h-5 w-5 shrink-0 accent-[#2E44FF]" checked={consent} onChange={e => setConsent(e.target.checked)} />
        <span className="text-sm text-tx leading-snug">{consentText || 'J’ai lu le contrat et je le signe électroniquement.'}</span>
      </label>
      {error && <Alert tone="error">{error}</Alert>}
    </Modal>
  )
}

function CancelModal({ c, onClose, onDone }) {
  const [motif, setMotif] = useState('')
  const [busy, setBusy]   = useState(false)
  const [error, setError] = useState('')
  async function submit() {
    setBusy(true); setError('')
    try { onDone(await contractsApi.cancel(c.id, motif.trim() || null)) } catch (e) { setError(e.message); setBusy(false) }
  }
  return (
    <Modal title="Annuler le contrat" onClose={onClose} footer={<>
      <button type="button" className="btn-ghost min-h-[44px] sm:min-h-0" onClick={onClose} disabled={busy}>Retour</button>
      <button type="button" className="btn-danger min-h-[44px] sm:min-h-0" onClick={submit} disabled={busy}>{busy ? 'Annulation…' : 'Annuler le contrat'}</button>
    </>}>
      <p className="text-sm text-tx2">Les liens de signature ne fonctionneront plus. Les signatures déjà faites restent dans le journal.</p>
      <label className="block space-y-1.5">
        <span className="label">Motif (facultatif)</span>
        <input className="input" value={motif} maxLength={500} onChange={e => setMotif(e.target.value)} placeholder="Ex. erreur sur le montant, nouveau contrat à venir" />
      </label>
      {error && <Alert tone="error">{error}</Alert>}
    </Modal>
  )
}
