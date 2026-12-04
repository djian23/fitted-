import { useState } from 'react'
import { api } from '../../api'
import { Alert, CopyButton, Field, Seg, Spinner, fmtDate, timeAgo } from '../ui'
import { ConfirmButton, Ext, SM, SaveBar, SecretInput, SectionHead, StatePill, errText, useSave } from './common'

const MODES = { google: 'Gmail / Google Workspace', smtp: 'Autre boîte (SMTP / IMAP)' }

const PRESETS = {
  gmail:      { label: 'Gmail',                   smtp_host: 'smtp.gmail.com',      smtp_port: 587, imap_host: 'imap.gmail.com',        imap_port: 993 },
  outlook:    { label: 'Outlook / Microsoft 365', smtp_host: 'smtp.office365.com',  smtp_port: 587, imap_host: 'outlook.office365.com', imap_port: 993 },
  ovh:        { label: 'OVH',                     smtp_host: 'ssl0.ovh.net',        smtp_port: 587, imap_host: 'ssl0.ovh.net',          imap_port: 993 },
  infomaniak: { label: 'Infomaniak',              smtp_host: 'mail.infomaniak.com', smtp_port: 587, imap_host: 'mail.infomaniak.com',   imap_port: 993 },
  other:      { label: 'Autre',                   smtp_host: '',                    smtp_port: 587, imap_host: '',                      imap_port: 993 },
}
const presetOf = (host) => Object.keys(PRESETS).find(k => k !== 'other' && PRESETS[k].smtp_host === host) || 'other'

export default function MailSection({ settings, reload }) {
  const { mail, google, worker, secrets_ready: ready } = settings
  const [mode, setMode] = useState(mail.mode === 'smtp' ? 'smtp' : 'google')
  const [changing, setChanging] = useState(false)

  return (
    <div className="space-y-4">
      <SectionHead title="Boîte mail" right={<StatePill tone={mail.connected ? 'green' : 'amber'}>{mail.connected ? 'Connectée' : 'Non connectée'}</StatePill>}>
        Les emails partent de ta propre boîte, comme si tu les écrivais toi-même. Aucun service d’envoi extérieur :
        tes prospects voient ton adresse et te répondent directement.
      </SectionHead>

      {mail.connected
        ? <Connected mail={mail} reload={reload} changing={changing} onChange={() => setChanging(c => !c)} />
        : worker.online && worker.mail && (
          <Alert tone="info">
            Le robot envoie déjà depuis une boîte définie dans les variables Railway (<code className="font-mono text-xs">SMTP_EMAIL</code>).
            Connecte ta boîte ici pour la gérer depuis le CRM : c’est elle qui sera utilisée.
          </Alert>
        )}

      {(!mail.connected || changing) && (
        <div className="card p-4 sm:p-5 space-y-5">
          <div className="space-y-2">
            <p className="label">{mail.connected ? 'Changer de boîte' : 'Comment veux-tu la connecter ?'}</p>
            <Seg
              value={mode} onChange={setMode} label="Façon de connecter la boîte mail"
              className="flex w-full sm:inline-flex sm:w-auto [&>button]:flex-1 sm:[&>button]:flex-none [&>button]:px-2 sm:[&>button]:px-3.5"
              options={[
                ['google', <><span className="sm:hidden">Gmail / Google</span><span className="hidden sm:inline">{MODES.google}</span></>],
                ['smtp',   <><span className="sm:hidden">Autre boîte</span><span className="hidden sm:inline">{MODES.smtp}</span></>],
              ]}
            />
            <p className="text-sm text-tx2">
              {mode === 'google'
                ? 'Recommandé. Fonctionne avec une adresse Gmail ou Google Workspace, quelle que soit l’offre Railway.'
                : 'Pour une adresse hébergée ailleurs (OVH, Infomaniak, Outlook…), avec l’adresse et son mot de passe.'}
            </p>
          </div>
          {mode === 'google'
            ? <GoogleConnect google={google} ready={ready} reload={reload} />
            : <SmtpForm mail={mail} ready={ready} reload={reload} onDone={() => setChanging(false)} />}
        </div>
      )}

      <Prefs mail={mail} reload={reload} />
    </div>
  )
}

/* ───────── Boîte connectée ───────── */
function Connected({ mail, reload, changing, onChange }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function disconnect() {
    setBusy(true); setError('')
    try { await api.disconnectMail(); await reload() }
    catch (e) { setError(errText(e)) }
    finally { setBusy(false) }
  }

  return (
    <div className="card p-4 sm:p-5 space-y-4">
      <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-3">
        <div className="min-w-0">
          <dt className="label">Adresse</dt>
          <dd className="text-sm font-semibold text-white break-all">{mail.email}</dd>
        </div>
        <div>
          <dt className="label">Connexion</dt>
          <dd className="text-sm text-tx">{MODES[mail.mode] || mail.mode}</dd>
        </div>
        <div>
          <dt className="label">Connectée le</dt>
          <dd className="text-sm text-tx font-mono tabular-nums">
            {mail.connected_at ? <>{fmtDate(mail.connected_at)} <span className="text-tx3">· {timeAgo(mail.connected_at)}</span></> : '—'}
          </dd>
        </div>
      </dl>
      {mail.mode === 'smtp' && !mail.imap_host && (
        <Alert tone="warn">Aucun serveur de réception n’est renseigné : les réponses de tes prospects ne seront pas détectées.</Alert>
      )}
      <div className="flex flex-wrap items-center gap-2 pt-1">
        <button type="button" className={`btn-ghost ${SM}`} onClick={onChange}>
          {changing ? 'Fermer' : mail.mode === 'google' ? 'Reconnecter ou changer de boîte' : 'Modifier ou changer de boîte'}
        </button>
        <ConfirmButton
          label="Déconnecter la boîte" confirmLabel="Oui, déconnecter" busy={busy} busyLabel="Déconnexion…"
          question="Les envois automatiques s’arrêteront. Déconnecter ?" onConfirm={disconnect}
        />
      </div>
      {error && <Alert tone="error">{error}</Alert>}
    </div>
  )
}

/* ───────── Google ───────── */
function GoogleConnect({ google, ready, reload }) {
  const appReady = Boolean(google.client_id && google.has_secret)
  const [clientId, setClientId] = useState(google.client_id || '')
  const [secret, setSecret] = useState('')
  const save = useSave()
  const [opening, setOpening] = useState(false)
  const [openError, setOpenError] = useState('')

  async function submit(e) {
    e.preventDefault()
    const id = clientId.trim()
    if (id.length < 10) return save.fail('Colle l’identifiant client complet (il se termine par « .apps.googleusercontent.com »).')
    if (!secret.trim() && !google.has_secret) return save.fail('Colle aussi le code secret du client.')
    const ok = await save.run(
      () => api.saveGoogleApp({ client_id: id, ...(secret.trim() ? { client_secret: secret.trim() } : {}) }),
      'Identifiants enregistrés. Tu peux maintenant connecter Gmail.')
    if (ok) { setSecret(''); reload() }
  }

  async function connect() {
    setOpening(true); setOpenError('')
    try {
      const { url } = await api.googleUrl()
      window.location.href = url
    } catch (e) {
      setOpenError(errText(e)); setOpening(false)
    }
  }

  return (
    <div className="space-y-5">
      <details className="card2 group" open={!appReady}>
        <summary className="flex items-center justify-between gap-3 px-4 py-3 cursor-pointer list-none [&::-webkit-details-marker]:hidden">
          <span className="text-sm font-bold text-white">Créer l’identifiant Google (une seule fois, 5 minutes)</span>
          <svg className="shrink-0 text-tx3 transition-transform group-open:rotate-180" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg>
        </summary>
        <ol className="px-4 pb-4 space-y-3 text-sm text-tx2">
          <Step n={1}>Ouvre <Ext href="https://console.cloud.google.com/projectcreate">Google Cloud</Ext> avec ton compte Google et crée un projet, par exemple « Fitted CRM ».</Step>
          <Step n={2}>Menu « API et services » → « Bibliothèque » : cherche <b className="text-tx">Gmail API</b> et clique sur « Activer ».</Step>
          <Step n={3}>
            « Écran de consentement OAuth » : choisis « Interne » si tu as Google Workspace. Sinon « Externe », puis publie l’application
            (« En production ») : tant qu’elle reste en mode test, Google coupe la connexion au bout de 7 jours.
          </Step>
          <Step n={4}>« Identifiants » → « Créer des identifiants » → « ID client OAuth » → type <b className="text-tx">Application Web</b>.</Step>
          <Step n={5}>
            Dans « URI de redirection autorisés », colle exactement cette adresse :
            <span className="mt-2 flex flex-col sm:flex-row sm:items-center gap-2">
              <code className="flex-1 min-w-0 font-mono text-xs text-tx bg-bg border border-white/10 rounded-[10px] px-3 py-2.5 break-all">{google.redirect_uri}</code>
              <CopyButton text={google.redirect_uri} label="Copier l’adresse" className={`btn-ghost ${SM} shrink-0`} />
            </span>
          </Step>
          <Step n={6}>Google affiche un identifiant client et un code secret : colle-les ci-dessous et enregistre.</Step>
        </ol>
      </details>

      <form onSubmit={submit} noValidate className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Identifiant client" hint="Se termine par .apps.googleusercontent.com">
            <input className="input font-mono !text-sm" autoComplete="off" spellCheck={false} value={clientId}
              onChange={e => setClientId(e.target.value)} placeholder="1234…apps.googleusercontent.com" disabled={!ready} />
          </Field>
          <Field label="Code secret du client" hint={google.has_secret ? 'Un code secret est déjà enregistré.' : 'Commence souvent par GOCSPX-'}>
            <SecretInput value={secret} onChange={setSecret} saved={google.has_secret} placeholder="Coller le code secret" disabled={!ready} />
          </Field>
        </div>
        <SaveBar state={save} label="Enregistrer les identifiants" disabled={!ready} why="Impossible tant que SECRETS_KEY n’est pas définie (voir en haut de page)." />
      </form>

      <div className="border-t border-white/8 pt-5 space-y-3">
        <p className="text-sm text-tx2">
          Google te demandera d’autoriser deux choses : <b className="text-tx">envoyer des emails</b> et <b className="text-tx">lire la boîte de réception</b>
          {' '}(pour repérer les réponses de tes prospects). Si Google affiche « application non validée », clique sur « Paramètres avancés » puis continue : c’est ta propre application.
        </p>
        <div className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-3">
          <button type="button" className="btn-white w-full sm:w-auto disabled:opacity-40 disabled:cursor-not-allowed" onClick={connect} disabled={!appReady || !ready || opening}>
            {opening && <Spinner />}
            {opening ? 'Ouverture de Google…' : 'Connecter Gmail'}
          </button>
          {!appReady && <p className="text-xs text-tx3">Enregistre d’abord l’identifiant client et le code secret.</p>}
        </div>
        {openError && <Alert tone="error">{openError}</Alert>}
      </div>
    </div>
  )
}

function Step({ n, children }) {
  return (
    <li className="flex gap-3">
      <span className="shrink-0 w-6 h-6 rounded-full bg-blue/15 text-blue-t font-mono text-xs font-bold flex items-center justify-center tabular-nums" aria-hidden="true">{n}</span>
      <span className="min-w-0 flex-1 pt-0.5">{children}</span>
    </li>
  )
}

/* ───────── SMTP / IMAP ───────── */
function SmtpForm({ mail, ready, reload, onDone }) {
  const known = mail.mode === 'smtp'
  const [preset, setPreset] = useState(known ? presetOf(mail.smtp_host) : 'gmail')
  const [form, setForm] = useState(known
    ? { email: mail.email || '', smtp_host: mail.smtp_host || '', smtp_port: mail.smtp_port || 587, imap_host: mail.imap_host || '', imap_port: mail.imap_port || 993 }
    : { email: '', ...hosts(PRESETS.gmail) })
  const [password, setPassword] = useState('')
  const save = useSave()
  const set = (k) => (e) => setForm(f => ({ ...f, [k]: e.target.value }))

  function choose(key) {
    setPreset(key)
    setForm(f => ({ ...f, ...hosts(PRESETS[key]) }))
  }

  async function submit(e) {
    e.preventDefault()
    const email = form.email.trim()
    if (!/^\S+@\S+\.\S+$/.test(email)) return save.fail('Indique une adresse email valide.')
    if (!password && !(known && mail.connected)) return save.fail('Le mot de passe est obligatoire.')
    if (form.smtp_host.trim().length < 3) return save.fail('Indique le serveur d’envoi (SMTP).')
    const ports = [Number(form.smtp_port), Number(form.imap_port)]
    if (ports.some(p => !Number.isInteger(p) || p < 1 || p > 65535)) return save.fail('Les ports doivent être des nombres entre 1 et 65535.')
    const ok = await save.run(
      () => api.saveSmtp({
        email, smtp_host: form.smtp_host.trim(), smtp_port: ports[0], imap_host: form.imap_host.trim(), imap_port: ports[1],
        ...(password ? { password } : {}),
      }),
      (r) => ({ ok: 'Connexion vérifiée : la boîte est connectée.', warn: r?.warning || '' }))
    if (ok) { setPassword(''); await reload(); onDone?.() }
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <Alert tone="warn">
        À savoir : Railway, l’hébergeur du CRM, bloque l’envoi SMTP sur toutes ses offres sauf l’offre Pro.
        Si le test échoue avec une erreur de connexion, utilise plutôt la connexion Google.
      </Alert>

      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Fournisseur" hint="Remplit les serveurs pour toi.">
          <select className="select" value={preset} onChange={e => choose(e.target.value)}>
            {Object.entries(PRESETS).map(([k, p]) => <option key={k} value={k}>{p.label}</option>)}
          </select>
        </Field>
        <Field label="Adresse email">
          <input type="email" className="input" autoComplete="off" inputMode="email" value={form.email} onChange={set('email')} placeholder="toi@tamarque.fr" disabled={!ready} />
        </Field>
      </div>

      <Field
        label="Mot de passe"
        hint={preset === 'gmail' || preset === 'outlook'
          ? `Avec ${preset === 'gmail' ? 'Gmail' : 'Outlook'}, ton mot de passe habituel est refusé : crée un « mot de passe d’application » dans les réglages de sécurité de ton compte (validation en deux étapes activée).`
          : 'Avec Gmail ou Outlook, il faut un « mot de passe d’application », pas ton mot de passe habituel.'}
      >
        <SecretInput value={password} onChange={setPassword} saved={known && mail.connected} placeholder="Mot de passe de la boîte" disabled={!ready} />
      </Field>
      {preset === 'gmail' && <p className="text-xs text-tx3 -mt-2"><Ext href="https://myaccount.google.com/apppasswords">Créer un mot de passe d’application Google</Ext></p>}
      {preset === 'outlook' && (
        <p className="text-xs text-tx3 -mt-2">
          Microsoft ferme peu à peu ce type de connexion par mot de passe : si elle est refusée, elle n’est plus possible pour ta boîte.
        </p>
      )}

      <div className="grid gap-4 grid-cols-[minmax(0,1fr)_92px] sm:grid-cols-[minmax(0,1fr)_110px]">
        <Field label="Envoi (SMTP)">
          <input className="input font-mono !text-sm" autoComplete="off" spellCheck={false} autoCapitalize="none" value={form.smtp_host} onChange={set('smtp_host')} placeholder="smtp.exemple.fr" disabled={!ready} />
        </Field>
        <Field label="Port">
          <input type="number" className="input font-mono !text-sm tabular-nums" inputMode="numeric" min="1" max="65535" value={form.smtp_port} onChange={set('smtp_port')} disabled={!ready} />
        </Field>
        <Field label="Réception (IMAP)">
          <input className="input font-mono !text-sm" autoComplete="off" spellCheck={false} autoCapitalize="none" value={form.imap_host} onChange={set('imap_host')} placeholder="imap.exemple.fr" disabled={!ready} />
        </Field>
        <Field label="Port">
          <input type="number" className="input font-mono !text-sm tabular-nums" inputMode="numeric" min="1" max="65535" value={form.imap_port} onChange={set('imap_port')} disabled={!ready} />
        </Field>
      </div>
      <p className="text-xs text-tx3">
        Ce sont les adresses des serveurs de ta boîte. Ports habituels : 587 ou 465 pour l’envoi, 993 pour la réception. Le serveur de réception sert à repérer les réponses :
        sans lui, elles ne seront pas détectées.
      </p>

      <SaveBar
        state={save} label="Tester et enregistrer" busy="Test de la connexion…"
        disabled={!ready} why="Impossible tant que SECRETS_KEY n’est pas définie (voir en haut de page)."
      >
        {save.saving && <p className="text-xs text-tx3">Le test peut prendre jusqu’à 30 secondes.</p>}
      </SaveBar>
      {/connexion au serveur d.envoi impossible/i.test(save.error) && (
        <p className="text-xs text-tx3">
          Ce message apparaît aussi quand le nom du serveur ou le port est faux : vérifie-les avant de conclure que Railway bloque l’envoi.
        </p>
      )}
    </form>
  )
}
const hosts = ({ smtp_host, smtp_port, imap_host, imap_port }) => ({ smtp_host, smtp_port, imap_host, imap_port })

/* ───────── Préférences d'envoi ───────── */
function Prefs({ mail, reload }) {
  const [form, setForm] = useState({ from_name: mail.from_name ?? 'Fitted', signature: mail.signature ?? '', daily_limit: mail.daily_limit ?? 40 })
  const save = useSave()
  const set = (k) => (e) => setForm(f => ({ ...f, [k]: e.target.value }))
  const limit = Number(form.daily_limit)

  async function submit(e) {
    e.preventDefault()
    if (!Number.isInteger(limit) || limit < 1 || limit > 300) return save.fail('La limite doit être un nombre entre 1 et 300.')
    const ok = await save.run(
      () => api.saveMailPrefs({ from_name: form.from_name.trim() || 'Fitted', signature: form.signature.trim(), daily_limit: limit }),
      'Préférences enregistrées.')
    if (ok) reload()
  }

  return (
    <form onSubmit={submit} noValidate className="card p-4 sm:p-5 space-y-4">
      <div>
        <h3 className="text-sm font-bold text-white">Préférences d’envoi</h3>
        <p className="text-sm text-tx2 mt-1">Ce que voient tes prospects, et le rythme des envois automatiques.</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Nom d’expéditeur" hint="Le nom affiché à côté de ton adresse. Exemple : « Léa de Fitted ».">
          <input className="input" maxLength={80} autoComplete="off" value={form.from_name} onChange={set('from_name')} placeholder="Fitted" />
        </Field>
        <Field
          label="Limite d’emails par jour"
          hint={limit > 50
            ? <span className="text-amber">Au-delà de 50 par jour, tes emails risquent davantage de finir en indésirables.</span>
            : 'Conseillé : entre 20 et 50. Rester raisonnable protège la réputation de ta boîte.'}
        >
          <input type="number" className="input font-mono tabular-nums" inputMode="numeric" min="1" max="300" value={form.daily_limit} onChange={set('daily_limit')} />
        </Field>
      </div>
      <Field label="Signature" hint={`Ajoutée à la fin de chaque email. ${form.signature.length} / 1000 caractères.`}>
        <textarea className="input min-h-[112px] resize-y" maxLength={1000} value={form.signature} onChange={set('signature')}
          placeholder={'Léa Martin\nFitted · fitted.fr\n06 12 34 56 78'} />
      </Field>
      <SaveBar state={save} label="Enregistrer les préférences" />
    </form>
  )
}
