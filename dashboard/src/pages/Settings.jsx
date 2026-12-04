import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, auth } from '../api'
import { Alert, Notice, Page, PageHeader, Seg, Spinner, timeAgo } from '../components/ui'
import { SectionHead, StatePill, errText } from '../components/settings/common'
import MailSection from '../components/settings/MailSection'
import ToolsSection from '../components/settings/ToolsSection'
import AutomationsSection from '../components/settings/AutomationsSection'
import SuppressionSection from '../components/settings/SuppressionSection'
import MessagingSection from '../components/settings/MessagingSection'

const SECTIONS = [['mail', 'Boîte mail', 'Mail'], ['messageries', 'Messageries (Unipile)', 'DM'], ['outils', 'Outils de recherche', 'Outils'], ['automatisations', 'Automatisations', 'Auto'], ['exclusions', 'Liste d’exclusion', 'Exclus'], ['acces', 'Accès', 'Accès']]
const IDS = SECTIONS.map(s => s[0])

// Retour de la connexion Google : /settings?mail=ok|refuse|expire|erreur|autre
const MAIL_RETURN = {
  ok:     ['success', 'Gmail est connecté : tes emails partent maintenant de ta boîte.'],
  refuse: ['error', 'Connexion refusée : tu as annulé, ou Google n’a pas reçu ton autorisation. Clique à nouveau sur « Connecter Gmail » et accepte les deux autorisations.'],
  expire: ['warn', 'Le lien a expiré : il faut terminer la connexion en moins de 15 minutes. Clique à nouveau sur « Connecter Gmail ».'],
  erreur: ['error', 'Google n’a pas pu terminer la connexion. Vérifie l’identifiant client, le code secret et l’adresse de redirection, puis réessaie.'],
  autre:  ['warn', 'Tu t’es connecté avec une autre adresse que celle de la boîte à reconnecter : rien n’a changé. Reconnecte-toi avec la bonne adresse, ou ajoute-la comme nouvelle boîte.'],
}

export default function Settings() {
  const navigate = useNavigate()
  const [settings, setSettings] = useState(null)
  const [error, setError] = useState('')
  const [back] = useState(() => MAIL_RETURN[new URLSearchParams(window.location.search).get('mail')] || null)
  const [backOpen, setBackOpen] = useState(true)
  const [tab, setTab] = useState(() => {
    const hash = window.location.hash.slice(1)
    return IDS.includes(hash) ? hash : 'mail'
  })

  const reload = useCallback(async () => {
    try {
      const data = await api.settings()
      setSettings(data); setError('')
      return data
    } catch (e) {
      setError(errText(e))
      return null
    }
  }, [])

  useEffect(() => { reload() }, [reload])

  // Le message de retour est gardé à l'écran, l'adresse est nettoyée.
  useEffect(() => {
    if (new URLSearchParams(window.location.search).has('mail')) navigate('/settings', { replace: true })
  }, [navigate])

  // Lien direct vers une section (/settings#outils) : on y descend une fois la page chargée.
  const loaded = Boolean(settings)
  useEffect(() => {
    const hash = window.location.hash.slice(1)
    if (loaded && IDS.includes(hash)) document.getElementById(hash)?.scrollIntoView({ block: 'start' })
  }, [loaded])

  // Téléphone : en changeant de section depuis le bas d'une autre, on revient au début de la nouvelle.
  useEffect(() => {
    const el = document.getElementById(tab)
    if (el && window.innerWidth < 768 && el.getBoundingClientRect().top < 120) el.scrollIntoView({ block: 'start' })
  }, [tab])

  function go(id, scroll) {
    setTab(id)
    window.history.replaceState(window.history.state, '', `#${id}`)
    if (scroll) document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  if (!settings) {
    return (
      <Page width="max-w-5xl">
        <PageHeader eyebrow="Configuration" title="Réglages" />
        {error
          ? <div className="space-y-3">
              <Alert tone="error">Impossible de charger les réglages : {error}</Alert>
              <button type="button" className="btn-ghost" onClick={reload}>Réessayer</button>
            </div>
          : <Notice><span className="inline-flex items-center gap-2"><Spinner /> Chargement des réglages…</span></Notice>}
      </Page>
    )
  }

  const show = (id) => (tab === id ? 'scroll-mt-36 md:scroll-mt-20' : 'hidden md:block md:scroll-mt-20')

  return (
    <Page width="max-w-5xl">
      <PageHeader eyebrow="Configuration" title="Réglages">
        <p className="text-sm text-tx2 mt-1.5 max-w-2xl">Connecte ta boîte mail, branche tes outils de recherche et garde un œil sur ce qui tourne tout seul.</p>
      </PageHeader>

      {back && backOpen && (
        <div className="relative">
          <Alert tone={back[0]}><span className="block pr-8">{back[1]}</span></Alert>
          <button type="button" onClick={() => setBackOpen(false)} aria-label="Fermer le message"
            className="absolute top-0 right-0 h-10 w-10 flex items-center justify-center text-tx2 hover:text-white">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12" /></svg>
          </button>
        </div>
      )}
      {error && <Alert tone="error">Les réglages n’ont pas pu être actualisés : {error}</Alert>}

      <Overview settings={settings} />

      {/* Téléphone : une section à la fois. Ordinateur : tout est affiché, les liens font défiler. */}
      <div className="sticky top-14 md:top-0 z-20 -mx-4 px-4 sm:-mx-6 sm:px-6 lg:-mx-8 lg:px-8 py-2.5 bg-bg/90 backdrop-blur border-b border-white/8">
        <Seg value={tab} onChange={(id) => go(id, false)} label="Section des réglages"
          className="md:hidden flex w-full [&>button]:flex-auto [&>button]:px-2"
          options={SECTIONS.map(([id, , short]) => [id, short])} />
        <nav className="hidden md:flex flex-wrap gap-2" aria-label="Sections des réglages">
          {SECTIONS.map(([id, label]) => (
            <a key={id} href={`#${id}`} onClick={(e) => { e.preventDefault(); go(id, true) }}
              className="chip !text-sm !px-3.5 !py-1.5 font-semibold hover:text-white hover:border-white/30 transition-colors">{label}</a>
          ))}
        </nav>
      </div>

      <section id="mail" className={show('mail')}><MailSection settings={settings} reload={reload} /></section>
      <section id="messageries" className={show('messageries')}><MessagingSection settings={settings} reload={reload} /></section>
      <section id="outils" className={show('outils')}><ToolsSection settings={settings} reload={reload} /></section>
      <section id="automatisations" className={show('automatisations')}><AutomationsSection settings={settings} /></section>
      <section id="exclusions" className={show('exclusions')}><SuppressionSection /></section>
      <section id="acces" className={show('acces')}><Access /></section>
    </Page>
  )
}

/* ───────── État général ───────── */
function Overview({ settings }) {
  const { mail, worker, secrets_ready: ready } = settings
  const pauses = settings.pauses || {}
  const envMail = !mail.connected && worker.online && worker.mail
  const boxes = (settings.mail_accounts || []).filter(a => a.connected).length
  const until = (p) => new Date(p.until).toLocaleString('fr-FR', { weekday: 'short', hour: '2-digit', minute: '2-digit' })
  const sending = !worker.online ? ['red', 'À l’arrêt', 'Le robot est hors ligne : rien ne part.']
    : pauses.mail && (pauses.mail_accounts?.length || 1) >= Math.max(boxes, 1) ? ['red', 'En pause', `Reprise ${until(pauses.mail)}.`]
    : pauses.mail ? ['amber', 'En partie', `${pauses.mail_accounts.length} boîte${pauses.mail_accounts.length > 1 ? 's' : ''} en pause, les autres envoient.`]
    : !(mail.connected || worker.mail) ? ['amber', 'En attente', 'Connecte une boîte mail pour démarrer.']
    : ['green', 'Prêts', `Du lundi au vendredi, de 9 h à 18 h. ${boxes > 1 ? 'Chaque boîte a sa limite par jour.' : `${mail.daily_limit} emails par jour au plus.`}`]

  return (
    <div className="space-y-3">
      {!ready && (
        <Alert tone="warn">
          <b className="font-bold">Les mots de passe et les clés ne peuvent pas être enregistrés pour l’instant.</b>{' '}
          Il manque la variable <code className="font-mono text-xs">SECRETS_KEY</code> sur Railway. Ajoute-la, avec la même valeur,
          dans les services <code className="font-mono text-xs">api</code> et <code className="font-mono text-xs">worker</code>
          {' '}(une longue phrase secrète de ton choix), puis recharge cette page.
        </Alert>
      )}
      {(pauses.mail_accounts?.length ? pauses.mail_accounts : pauses.mail ? [pauses.mail] : []).map(p => (
        <Alert key={p.email || 'mail'} tone="error">
          <b className="font-bold">Envois d’emails{p.email ? ` depuis ${p.email}` : ''} en pause jusqu’à {until(p)}.</b>{' '}
          {p.message} Les prospects ne sont pas pénalisés : les envois reprennent tout seuls.
        </Alert>
      ))}
      {(pauses.unipile || []).map(p => (
        <Alert key={`${p.provider}-${p.name}`} tone={p.state === 'reconnect' ? 'error' : 'warn'}>
          <b className="font-bold">{p.state === 'reconnect' ? 'Compte à reconnecter' : 'Compte en pause'}{p.name ? ` (${p.name})` : ''}.</b>{' '}
          {p.message}{p.until ? ` Reprise ${until(p)}.` : ''}{' '}
          <a href="#messageries" className="link" onClick={() => document.getElementById('messageries')?.scrollIntoView({ behavior: 'smooth' })}>Voir les messageries</a>
        </Alert>
      ))}
      {pauses.dm && (
        <Alert tone="warn">
          <b className="font-bold">Messages Instagram en pause jusqu’à {until(pauses.dm)}.</b> {pauses.dm.message}
        </Alert>
      )}
      <div className="grid gap-3 lg:grid-cols-3">
        <Tile label="Boîte mail" tone={mail.connected ? 'green' : envMail ? 'blue' : 'amber'}
          state={mail.connected ? 'Connectée' : envMail ? 'Via Railway' : 'Non connectée'}>
          {mail.connected ? <span className="break-all">{mail.email}{boxes > 1 ? ` et ${boxes - 1} autre${boxes > 2 ? 's' : ''}` : ''}</span>
            : envMail ? 'Définie dans les variables Railway.' : 'Aucun email ne peut partir.'}
        </Tile>
        <Tile label="Robot" tone={worker.online ? 'green' : 'red'} state={worker.online ? 'En ligne' : 'Hors ligne'}>
          {worker.seen_at ? `Vu pour la dernière fois ${timeAgo(worker.seen_at)}.` : 'Jamais vu : vérifie le service worker sur Railway.'}
        </Tile>
        <Tile label="Envois automatiques" tone={sending[0]} state={sending[1]}>{sending[2]}</Tile>
      </div>
      <p className="text-xs text-tx3">
        Le robot est le service <span className="font-mono">worker</span> sur Railway : c’est lui qui lance les recherches, envoie les emails et lit les réponses.
        {' '}Ses erreurs et ce qu’il faut faire sont dans le <Link to="/logs" className="link">journal d’erreurs</Link>.
      </p>
    </div>
  )
}

function Tile({ label, tone, state, children }) {
  return (
    <div className="card2 p-4 space-y-2 min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1.5">
        <span className="label">{label}</span>
        <StatePill tone={tone}>{state}</StatePill>
      </div>
      <p className="text-sm text-tx2">{children}</p>
    </div>
  )
}

/* ───────── Accès ───────── */
function Access() {
  return (
    <div className="space-y-4">
      <SectionHead title="Accès">
        La clé d’accès du CRM est la variable <code className="font-mono text-xs text-tx">API_SECRET_KEY</code> du service{' '}
        <code className="font-mono text-xs text-tx">api</code> sur Railway. Pour la changer, modifie cette variable :
        chaque personne devra alors se reconnecter avec la nouvelle clé.
      </SectionHead>
      <div className="card p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <p className="text-sm text-tx2">Se déconnecter efface la clé de cet appareil. Il faudra la saisir à nouveau pour revenir.</p>
        <button type="button" className="btn-ghost w-full sm:w-auto shrink-0" onClick={() => auth.clear()}>Se déconnecter</button>
      </div>
    </div>
  )
}
