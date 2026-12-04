import { useCallback, useEffect, useState } from 'react'
import { api } from '../../api'
import { Alert, Field, Notice, Spinner, fmtDate } from '../ui'
import { ConfirmButton, Ext, SM, SaveBar, SecretInput, SectionHead, StatePill, errText, useSave } from './common'

const NETWORKS = [
  ['LINKEDIN', 'LinkedIn', 'Messages et invitations aux décideurs des marques, prospecteur LinkedIn.'],
  ['INSTAGRAM', 'Instagram', 'DM aux créateurs, à la place du compte Instagram d’envoi.'],
  ['WHATSAPP', 'WhatsApp', 'Réponses dans l’inbox ; envoi automatique seulement si tu le coches dans une étape (marques).'],
]
const STATUS = {
  OK: ['green', 'Connecté'], CONNECTING: ['blue', 'Connexion en cours'], CREDENTIALS: ['red', 'À reconnecter'],
  ERROR: ['red', 'En erreur'], STOPPED: ['red', 'Arrêté'], PERMISSIONS: ['red', 'Autorisations manquantes'],
}
const RETURN = {
  ok: ['success', 'Compte connecté. Il apparaît ci-dessous dès qu’Unipile a fini sa première synchronisation (quelques secondes).'],
  echec: ['error', 'La connexion n’a pas abouti. Réessaie : le lien de connexion n’est valable qu’une heure.'],
}

export default function MessagingSection({ settings, reload }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [back, setBack] = useState(() => RETURN[new URLSearchParams(window.location.search).get('connexion')] || null)

  const load = useCallback(async () => {
    try { setData(await api.unipile()); setError('') } catch (e) { setError(errText(e)) }
  }, [])
  useEffect(() => { load() }, [load])
  useEffect(() => {                                   // retour du lien Unipile : le message reste, l'adresse est nettoyée
    if (new URLSearchParams(window.location.search).has('connexion')) {
      window.history.replaceState(window.history.state, '', `${window.location.pathname}#messageries`)
    }
  }, [])

  const refresh = async () => { await load(); reload?.() }
  const accounts = data?.accounts || []
  const ok = accounts.filter(a => a.status === 'OK').length
  const pill = !data ? null
    : !data.configured ? <StatePill tone="amber">À configurer</StatePill>
    : accounts.some(a => a.needs_reconnect) ? <StatePill tone="red">Compte à reconnecter</StatePill>
    : <StatePill tone={ok ? 'green' : 'amber'}>{ok ? `${ok} compte${ok > 1 ? 's' : ''} connecté${ok > 1 ? 's' : ''}` : 'Aucun compte'}</StatePill>

  return (
    <div className="space-y-4">
      <SectionHead title="Messageries (Unipile)" right={pill}>
        Unipile relie le CRM à LinkedIn, Instagram et WhatsApp : tes séquences envoient des messages, les réponses arrivent
        dans l’inbox et le prospecteur trouve des marques et leurs décideurs sur LinkedIn.
      </SectionHead>

      {back && (
        <div className="relative">
          <Alert tone={back[0]}><span className="block pr-8">{back[1]}</span></Alert>
          <button type="button" onClick={() => setBack(null)} aria-label="Fermer le message"
            className="absolute top-0 right-0 h-10 w-10 flex items-center justify-center text-tx2 hover:text-white">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12" /></svg>
          </button>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <About />
        <Risks />
      </div>

      {error && <Alert tone="error">Impossible de lire l’état d’Unipile : {error}</Alert>}
      {!data && !error && <Notice><span className="inline-flex items-center gap-2"><Spinner /> Chargement…</span></Notice>}
      {data && (
        <>
          <KeysCard data={data} ready={settings.secrets_ready} onSaved={(d) => { setData(d); reload?.() }} onErased={refresh} />
          <ConnectCard data={data} />
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-base font-bold text-white">Comptes connectés</h3>
              {data.configured && !data.demo && <SyncButton onDone={setData} />}
            </div>
            {accounts.length
              ? <div className="grid gap-4 lg:grid-cols-2">{accounts.map(a => <AccountCard key={a.account_id} account={a} onChange={refresh} />)}</div>
              : <Notice>Aucun compte pour l’instant. Connecte LinkedIn, Instagram ou WhatsApp avec les boutons ci-dessus.</Notice>}
          </div>
        </>
      )}
    </div>
  )
}

function About() {
  return (
    <div className="card2 p-4 sm:p-5 space-y-2 min-w-0">
      <h3 className="text-base font-bold text-white">Coût et essai</h3>
      <p className="text-sm text-tx2">
        Unipile coûte <b className="text-tx">49 € HT par mois jusqu’à 10 comptes connectés</b>, avec un essai gratuit de 7 jours.
        Crée ton espace sur <Ext href="https://www.unipile.com">unipile.com</Ext>, puis copie le DSN et une clé d’accès
        depuis son tableau de bord.
      </p>
      <p className="text-xs text-tx3">Le pas-à-pas complet est dans docs/equipe/unipile.md.</p>
    </div>
  )
}

function Risks() {
  return (
    <div className="card2 p-4 sm:p-5 space-y-2 min-w-0">
      <h3 className="text-base font-bold text-white">Risque de restriction</h3>
      <p className="text-sm text-tx2">
        Unipile passe par des accès non officiels : LinkedIn, Instagram et WhatsApp peuvent restreindre un compte qui envoie
        trop ou trop vite. Le CRM reste prudent :
      </p>
      <ul className="text-sm text-tx2 list-disc pl-5 space-y-1">
        <li>quotas par jour, divisés par deux pendant les 7 jours qui suivent la connexion ;</li>
        <li>jours ouvrés seulement, de 9 h à 18 h, envois espacés au hasard ;</li>
        <li>messages courts et personnels, jamais d’InMail, liste d’exclusion vérifiée avant chaque envoi.</li>
      </ul>
      <p className="text-xs text-tx3">Bonnes pratiques : un compte réel et ancien, un profil complet, pas d’autre outil d’automatisation sur le même compte.</p>
    </div>
  )
}

function KeysCard({ data, ready, onSaved, onErased }) {
  const [dsn, setDsn] = useState(data.dsn || '')
  const [key, setKey] = useState('')
  const save = useSave()
  const [erasing, setErasing] = useState(false)
  const hooks = data.webhooks || {}

  async function submit(e) {
    e.preventDefault()
    if (!dsn.trim()) return save.fail('Colle d’abord le DSN (par exemple api12.unipile.com:14205).')
    if (!data.has_key && !key.trim()) return save.fail('Colle la clé d’accès Unipile.')
    const ok = await save.run(async () => {
      const fresh = await api.saveUnipileKeys({ dsn: dsn.trim(), api_key: key.trim() || null })
      onSaved(fresh)
      return fresh
    }, (fresh) => (fresh?.webhooks?.warning ? { warn: `Clé vérifiée et enregistrée. ${fresh.webhooks.warning}` }
      : 'Clé vérifiée et enregistrée. Les réponses arriveront dans l’inbox.'))
    if (ok) setKey('')
  }

  async function erase() {
    setErasing(true)
    await save.run(async () => { await api.deleteUnipileKeys(); await onErased() }, 'Clés Unipile effacées : plus rien ne part par Unipile.')
    setErasing(false)
  }

  return (
    <form onSubmit={submit} noValidate className="card p-4 sm:p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-bold text-white">Accès à Unipile</h3>
        <StatePill tone={data.configured ? 'green' : 'amber'}>{data.configured ? 'Configuré' : 'Manquant'}</StatePill>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        <Field label="DSN" hint="Tableau de bord Unipile, en haut à droite.">
          <input className="input" value={dsn} onChange={e => setDsn(e.target.value)} placeholder="api12.unipile.com:14205"
            autoComplete="off" spellCheck={false} disabled={data.demo} />
        </Field>
        <Field label={data.has_key ? 'Remplacer la clé d’accès' : 'Clé d’accès'}>
          <SecretInput value={key} onChange={setKey} saved={data.has_key} placeholder="Coller la clé ici" disabled={!ready || data.demo} />
        </Field>
      </div>
      {data.configured && (
        <p className="text-xs text-tx3 break-words">
          {hooks.ok ? 'Réception en temps réel active (webhooks messages, invitations acceptées et état des comptes). '
            : 'Réception en temps réel pas encore en place : enregistre à nouveau la clé pour créer les webhooks. '}
          Le robot interroge aussi Unipile toutes les 10 minutes, au cas où.
        </p>
      )}
      {hooks.warning && data.configured && <Alert tone="warn">{hooks.warning}</Alert>}
      {data.demo && <Notice>Mode démo : comptes fictifs, rien n’est enregistré ni envoyé.</Notice>}
      <SaveBar state={save} label={data.configured ? 'Vérifier et enregistrer' : 'Enregistrer'} busy="Vérification…"
        disabled={!ready || data.demo} why={data.demo ? undefined : 'Impossible tant que SECRETS_KEY n’est pas définie (voir en haut de page).'} holding={erasing}>
        {data.configured && !data.demo && (
          <ConfirmButton label="Effacer les clés" confirmLabel="Oui, effacer" question="Plus rien ne partira par Unipile."
            onConfirm={erase} busy={erasing} busyLabel="Effacement…" />
        )}
      </SaveBar>
    </form>
  )
}

function ConnectCard({ data }) {
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState(null)

  async function connect(provider) {
    setBusy(provider); setMsg(null)
    try {
      const r = await api.connectUnipile(provider)
      if (r.url) { window.location.href = r.url; return }
      setMsg(['info', r.message || 'Lien indisponible.'])
    } catch (e) {
      setMsg(['error', errText(e)])
    }
    setBusy('')
  }

  return (
    <div className="card p-4 sm:p-5 space-y-3">
      <h3 className="text-base font-bold text-white">Connecter un compte</h3>
      <p className="text-sm text-tx2">
        Tu es redirigé vers la page sécurisée d’Unipile : tu t’y connectes au réseau (le CRM ne voit jamais ton mot de passe),
        puis tu reviens ici. Un compte à la fois.
      </p>
      <div className="grid gap-2 sm:grid-cols-3">
        {NETWORKS.map(([id, label, hint]) => (
          <div key={id} className="card2 p-3 space-y-2 min-w-0 flex flex-col">
            <button type="button" className="btn-blue w-full" disabled={!data.configured || Boolean(busy)} onClick={() => connect(id)}>
              {busy === id && <Spinner />} Connecter {label}
            </button>
            <p className="text-xs text-tx3">{hint}</p>
          </div>
        ))}
      </div>
      {!data.configured && <p className="text-xs text-tx3">Enregistre d’abord le DSN et la clé d’accès.</p>}
      {msg && <Alert tone={msg[0]}>{msg[1]}</Alert>}
    </div>
  )
}

function SyncButton({ onDone }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      {err && <span className="text-xs text-red">{err}</span>}
      <button type="button" className={`btn-ghost ${SM}`} disabled={busy}
        onClick={async () => { setBusy(true); setErr(''); try { onDone(await api.syncUnipile()) } catch (e) { setErr(errText(e)) } setBusy(false) }}>
        {busy && <Spinner size={12} />} Actualiser
      </button>
    </span>
  )
}

function AccountCard({ account: a, onChange }) {
  const [tone, label] = a.paused_until && a.status === 'OK' ? ['amber', 'En pause'] : (STATUS[a.status] || ['muted', a.status])
  const [values, setValues] = useState(() => Object.fromEntries(a.quotas.map(q => [q.action, q.value ?? ''])))
  const save = useSave()
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState(null)

  async function reconnect() {
    setBusy('reconnect'); setMsg(null)
    try {
      const r = await api.reconnectUnipile(a.account_id)
      if (r.url) { window.location.href = r.url; return }
      setMsg(['info', r.message])
    } catch (e) { setMsg(['error', errText(e)]) }
    setBusy('')
  }

  async function resume() {
    setBusy('resume'); setMsg(null)
    try { await api.resumeUnipile(a.account_id); await onChange() } catch (e) { setMsg(['error', errText(e)]) }
    setBusy('')
  }

  async function submit(e) {
    e.preventDefault()
    const quotas = Object.fromEntries(Object.entries(values).map(([k, v]) => [k, v === '' ? null : Number(v)]))
    const ok = await save.run(() => api.saveUnipileQuotas(a.account_id, quotas), 'Quotas enregistrés.')
    if (ok) onChange()
  }

  return (
    <form onSubmit={submit} noValidate className="card p-4 sm:p-5 space-y-4 min-w-0">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="label">{a.label}</p>
          <p className="text-base font-bold text-white break-words">{a.name || a.username || a.account_id}</p>
          {a.username && a.username !== a.name && <p className="text-xs text-tx3 break-all">{a.username}</p>}
        </div>
        <StatePill tone={tone}>{label}</StatePill>
      </div>
      {a.needs_reconnect && (
        <Alert tone="error">Ses envois sont en pause. Reconnecte-le : tes séquences reprennent toutes seules ensuite.</Alert>
      )}
      {a.paused_until && !a.needs_reconnect && (
        <Alert tone="warn">{a.pause_reason} Reprise prévue le {fmtDate(a.paused_until, true)}.</Alert>
      )}
      {a.ramping && a.ramp_until && (
        <p className="text-xs text-amber">Montée en charge jusqu’au {fmtDate(a.ramp_until)} : quotas divisés par deux.</p>
      )}
      {a.premium?.length > 0 && <p className="text-xs text-tx3">Abonnement : {a.premium.map(p => p.replace('_', ' ')).join(', ')}</p>}

      <div className="space-y-3">
        {a.quotas.map(q => (
          <div key={q.action} className="grid grid-cols-[minmax(0,1fr)_6rem] items-center gap-3">
            <div className="min-w-0">
              <p className="text-sm text-tx">{q.label}</p>
              <p className="text-xs text-tx3">
                {q.hourly ? 'Dernière heure' : 'Aujourd’hui'} : {q.used} / {q.effective} · défaut {q.default}, {q.max} au plus
              </p>
            </div>
            <input type="number" inputMode="numeric" min="0" max={q.max} className="input !py-2 text-right" aria-label={q.label}
              value={values[q.action]} placeholder={String(q.default)}
              onChange={e => setValues(v => ({ ...v, [q.action]: e.target.value }))} />
          </div>
        ))}
        {a.limits.map(l => (
          <div key={l.label} className="flex items-center justify-between gap-3 text-xs text-tx3">
            <span>{l.label} aujourd’hui</span><span className="tabular-nums">{l.used} / {l.max}</span>
          </div>
        ))}
      </div>

      <SaveBar state={save} label="Enregistrer les quotas">
        <button type="button" className={`${a.needs_reconnect ? 'btn-blue' : 'btn-ghost'} ${SM}`} onClick={reconnect} disabled={Boolean(busy)}>
          {busy === 'reconnect' && <Spinner size={12} />} Reconnecter
        </button>
        {a.paused_until && !a.needs_reconnect && (
          <button type="button" className={`btn-ghost ${SM}`} onClick={resume} disabled={Boolean(busy)}>
            {busy === 'resume' && <Spinner size={12} />} Reprendre maintenant
          </button>
        )}
      </SaveBar>
      {msg && <Alert tone={msg[0]}>{msg[1]}</Alert>}
    </form>
  )
}
