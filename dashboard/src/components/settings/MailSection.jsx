import { useState } from 'react'
import { api } from '../../api'
import { accountsApi } from '../../lib/mailbox-api'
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
  const { google, worker, secrets_ready: ready } = settings
  const accounts = settings.mail_accounts || []
  const connected = accounts.filter(a => a.connected)
  // panneau d'ajout ouvert (null = fermé) : { account: null } pour une nouvelle boîte, { account } pour la reconnecter
  const [panel, setPanel] = useState(null)
  const open = panel || (accounts.length === 0 ? { account: null } : null)

  return (
    <div className="space-y-4">
      <SectionHead title="Boîtes mail" right={
        <StatePill tone={connected.length ? 'green' : 'amber'}>
          {connected.length ? `${connected.length} connectée${connected.length > 1 ? 's' : ''}` : 'Non connectée'}
        </StatePill>
      }>
        Les emails partent de vos propres boîtes, comme si vous les écriviez vous-mêmes. Connecte une boîte par personne
        ou par adresse : chacune garde sa signature et sa limite d’envoi, et tous leurs emails arrivent dans la même inbox.
      </SectionHead>

      {!connected.length && worker.online && worker.mail && (
        <Alert tone="info">
          Le robot envoie déjà depuis une boîte définie dans les variables Railway (<code className="font-mono text-xs">SMTP_EMAIL</code>).
          Connecte ta boîte ici pour la gérer depuis le CRM : c’est elle qui sera utilisée.
        </Alert>
      )}

      {accounts.map(a => (
        <AccountCard key={a.id} a={a} reload={reload} multi={accounts.length > 1}
          reconnecting={panel?.account?.id === a.id} onReconnect={() => setPanel(p => (p?.account?.id === a.id ? null : { account: a }))} />
      ))}

      {open ? (
        <AddPanel key={open.account?.id || 'new'} account={open.account} first={accounts.length === 0} google={google} ready={ready}
          reload={reload} onClose={accounts.length ? () => setPanel(null) : null} />
      ) : (
        <button type="button" className="btn-ghost w-full sm:w-auto" onClick={() => setPanel({ account: null })}>+ Ajouter une boîte</button>
      )}

      {accounts.length > 0 && (
        <p className="text-xs text-tx3 max-w-2xl">
          Le CRM ne lit que les boîtes connectées ici, une par une. Une adresse de groupe ou un alias redirigé vers une boîte
          connectée apparaît aussi dans l’inbox. Mode d’emploi : docs/equipe/boites-mail.md.
        </p>
      )}

      {accounts.length === 0 && <Prefs mail={settings.mail} reload={reload} />}
    </div>
  )
}

/* ───────── Une boîte connectée ───────── */
function AccountCard({ a, reload, multi, reconnecting, onReconnect }) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(false)
  const until = (iso) => new Date(iso).toLocaleString('fr-FR', { weekday: 'short', hour: '2-digit', minute: '2-digit' })
  const state = !a.connected ? ['muted', 'Déconnectée'] : a.pause ? ['red', 'En pause'] : ['green', 'Connectée']

  async function run(name, fn) {
    setBusy(name); setError('')
    try { await fn(); await reload() }
    catch (e) { setError(errText(e)) }
    finally { setBusy('') }
  }

  return (
    <div className={`card p-4 sm:p-5 space-y-4 ${a.connected ? '' : 'opacity-80'}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-base font-bold text-white break-all">{a.email}</p>
          <p className="mt-1 flex flex-wrap items-center gap-1.5">
            {a.label && <span className="chip !py-0.5">{a.label}</span>}
            {a.is_default && <span className="badge bg-blue/15 text-blue-t">Par défaut</span>}
            <span className="text-xs text-tx3">{MODES[a.mode] || a.mode}</span>
          </p>
        </div>
        <StatePill tone={state[0]}>{state[1]}</StatePill>
      </div>

      {a.connected && (
        <dl className="grid gap-x-6 gap-y-3 grid-cols-2 sm:grid-cols-3">
          <div>
            <dt className="label">Envoyés aujourd’hui</dt>
            <dd className="text-sm text-tx font-mono tabular-nums">{a.sent_today} / {a.daily_limit}</dd>
          </div>
          <div>
            <dt className="label">Dernier relevé</dt>
            <dd className="text-sm text-tx">{a.last_poll_at ? timeAgo(a.last_poll_at) : 'Pas encore'}</dd>
          </div>
          <div className="col-span-2 sm:col-span-1">
            <dt className="label">Connectée le</dt>
            <dd className="text-sm text-tx font-mono tabular-nums">{a.connected_at ? fmtDate(a.connected_at) : '—'}</dd>
          </div>
        </dl>
      )}
      {!a.connected && (
        <p className="text-sm text-tx2">
          {a.disconnected_at ? `Déconnectée le ${fmtDate(a.disconnected_at)}. ` : ''}Plus aucun envoi ni relevé : ses emails déjà reçus restent dans l’inbox.
        </p>
      )}
      {a.pause && (
        <Alert tone="error">
          <b className="font-bold">Envois depuis {a.email} en pause jusqu’à {until(a.pause.until)}.</b> {a.pause.message}
          {multi ? ' Les autres boîtes continuent d’envoyer.' : ''}
        </Alert>
      )}
      {a.connected && a.last_poll_error && <Alert tone="warn">Dernier relevé en erreur : {a.last_poll_error}</Alert>}
      {a.connected && a.mode === 'smtp' && !a.imap_host && (
        <Alert tone="warn">Aucun serveur de réception n’est renseigné : les emails reçus par cette boîte ne seront pas relevés.</Alert>
      )}

      <div className="flex flex-wrap items-center gap-2">
        {a.connected && (
          <button type="button" className={`btn-ghost ${SM}`} onClick={() => setEditing(v => !v)} aria-expanded={editing}>
            {editing ? 'Fermer' : 'Signature et limite'}
          </button>
        )}
        {a.connected && !a.is_default && (
          <button type="button" className={`btn-ghost ${SM}`} disabled={!!busy} onClick={() => run('default', () => accountsApi.setDefault(a.id))}>
            {busy === 'default' && <Spinner size={12} />} Utiliser par défaut
          </button>
        )}
        <button type="button" className={`btn-ghost ${SM}`} onClick={onReconnect} aria-expanded={reconnecting}>
          {reconnecting ? 'Fermer' : 'Reconnecter'}
        </button>
        {a.connected && (
          <ConfirmButton
            label="Déconnecter" confirmLabel="Oui, déconnecter" busy={busy === 'off'} busyLabel="Déconnexion…"
            question={a.is_default ? 'Les envois partiront de la prochaine boîte connectée. Déconnecter ?' : 'Plus aucun envoi depuis cette boîte. Déconnecter ?'}
            onConfirm={() => run('off', () => accountsApi.disconnect(a.id))}
          />
        )}
      </div>
      {error && <Alert tone="error">{error}</Alert>}
      {editing && <AccountPrefs a={a} reload={reload} />}
    </div>
  )
}

function AccountPrefs({ a, reload }) {
  const [form, setForm] = useState({ label: a.label || '', from_name: a.from_name || 'Fitted', signature: a.signature || '', daily_limit: a.daily_limit || 40 })
  const save = useSave()
  const set = (k) => (e) => setForm(f => ({ ...f, [k]: e.target.value }))
  const limit = Number(form.daily_limit)

  async function submit(e) {
    e.preventDefault()
    if (!Number.isInteger(limit) || limit < 1 || limit > 300) return save.fail('La limite doit être un nombre entre 1 et 300.')
    const ok = await save.run(() => accountsApi.update(a.id, {
      label: form.label.trim(), from_name: form.from_name.trim() || 'Fitted', signature: form.signature.trim(), daily_limit: limit,
    }), 'Préférences de la boîte enregistrées.')
    if (ok) reload()
  }

  return (
    <form onSubmit={submit} noValidate className="border-t border-white/8 pt-4 space-y-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Nom de la boîte" hint="Pour toi seulement. Ex. : « Hugo », « Partenariats ».">
          <input className="input" maxLength={80} value={form.label} onChange={set('label')} placeholder="Hugo" />
        </Field>
        <Field label="Nom d’expéditeur" hint="Affiché à côté de l’adresse.">
          <input className="input" maxLength={80} value={form.from_name} onChange={set('from_name')} placeholder="Fitted" />
        </Field>
        <Field label="Limite par jour" hint={limit > 50 ? <span className="text-amber">Au-delà de 50, risque d’indésirables.</span> : 'Conseillé : entre 20 et 50.'}>
          <input type="number" className="input font-mono tabular-nums" inputMode="numeric" min="1" max="300" value={form.daily_limit} onChange={set('daily_limit')} />
        </Field>
      </div>
      <Field label="Signature" hint={`Ajoutée à la fin de chaque email envoyé depuis cette boîte. ${form.signature.length} / 1000 caractères.`}>
        <textarea className="input min-h-[96px] resize-y" maxLength={1000} value={form.signature} onChange={set('signature')}
          placeholder={'Hugo Martin\nFitted · fitted.fr'} />
      </Field>
      <SaveBar state={save} label="Enregistrer" />
    </form>
  )
}

/* ───────── Ajouter ou reconnecter une boîte ───────── */
function AddPanel({ account, first, google, ready, reload, onClose }) {
  const [mode, setMode] = useState(account?.mode === 'smtp' ? 'smtp' : 'google')
  return (
    <div className="card p-4 sm:p-5 space-y-5">
      <div className="space-y-2">
        <div className="flex items-start justify-between gap-3">
          <p className="label">{account ? `Reconnecter ${account.email}` : first ? 'Comment veux-tu connecter ta boîte ?' : 'Ajouter une boîte'}</p>
          {onClose && <button type="button" className="text-xs font-semibold text-tx2 hover:text-white" onClick={onClose}>Fermer</button>}
        </div>
        {!account && (
          <Seg
            value={mode} onChange={setMode} label="Façon de connecter la boîte mail"
            className="flex w-full sm:inline-flex sm:w-auto [&>button]:flex-1 sm:[&>button]:flex-none [&>button]:px-2 sm:[&>button]:px-3.5"
            options={[
              ['google', <><span className="sm:hidden">Gmail / Google</span><span className="hidden sm:inline">{MODES.google}</span></>],
              ['smtp',   <><span className="sm:hidden">Autre boîte</span><span className="hidden sm:inline">{MODES.smtp}</span></>],
            ]}
          />
        )}
        <p className="text-sm text-tx2">
          {account
            ? 'Reconnecte-toi avec la même adresse : ses réglages et ses emails sont gardés.'
            : mode === 'google'
              ? 'Recommandé. Une adresse Gmail ou Google Workspace : chaque personne se connecte avec sa propre boîte, une fois.'
              : 'Pour une adresse hébergée ailleurs (OVH, Infomaniak, Outlook…), avec l’adresse et son mot de passe.'}
        </p>
      </div>
      {mode === 'google'
        ? <GoogleConnect google={google} ready={ready} reload={reload} account={account ? account.id : first ? undefined : 'new'} />
        : <SmtpForm account={account} ready={ready} reload={reload} onDone={onClose} />}
    </div>
  )
}

/* ───────── Google ───────── */
function GoogleConnect({ google, ready, reload, account }) {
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
      const { url } = account ? await accountsApi.googleUrl(account) : await api.googleUrl()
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
function SmtpForm({ account, ready, reload, onDone }) {
  const mail = account || {}
  const known = mail.mode === 'smtp'
  const [label, setLabel] = useState('')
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
      () => accountsApi.addSmtp({
        email, smtp_host: form.smtp_host.trim(), smtp_port: ports[0], imap_host: form.imap_host.trim(), imap_port: ports[1],
        ...(password ? { password } : {}), ...(account ? { account_id: account.id } : { label: label.trim() || null }),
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
          <input type="email" className="input" autoComplete="off" inputMode="email" value={form.email} onChange={set('email')} placeholder="toi@tamarque.fr" disabled={!ready || !!account} />
        </Field>
      </div>
      {!account && (
        <Field label="Nom de la boîte (facultatif)" hint="Pour toi seulement. Ex. : « Hugo », « Partenariats ».">
          <input className="input" maxLength={80} value={label} onChange={e => setLabel(e.target.value)} placeholder="Hugo" disabled={!ready} />
        </Field>
      )}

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
