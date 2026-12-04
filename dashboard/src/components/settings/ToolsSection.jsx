import { useEffect, useState } from 'react'
import { api } from '../../api'
import { Alert, Field, Spinner } from '../ui'
import { ConfirmButton, Ext, SM, SaveBar, SecretInput, SectionHead, StatePill, errText, useSave } from './common'

const NO_VAULT = 'Impossible tant que SECRETS_KEY n’est pas définie (voir en haut de page).'
const STILL_SEEN = 'Effacée du CRM. Elle apparaît encore « Configurée » parce que le robot la voit toujours : soit son état n’est pas encore à jour (il se rafraîchit chaque minute), soit elle est aussi définie dans les variables Railway.'

const TOOLS = [
  {
    key: 'hiker_api_key', name: 'HikerAPI', field: 'Clé HikerAPI',
    use: 'Recherche Instagram : trouve les créateurs et les comptes de marques, avec leurs abonnés et leur engagement.',
    without: 'Sans elle, aucune recherche Instagram ne peut tourner.',
    link: ['https://hikerapi.com', 'hikerapi.com'],
  },
  {
    key: 'apify_api_token', name: 'Apify (TikTok)', field: 'Jeton Apify',
    use: 'Recherche TikTok : trouve les créateurs TikTok d’un domaine avec leurs abonnés, leurs vues et leur engagement. '
      + 'Payé à l’usage : environ 1,50 $ au plus par recherche, dans la limite du plafond du jour ci-dessous. '
      + 'Crée le jeton dans la console Apify, rubrique Settings puis API & Integrations.',
    without: 'Sans lui, la source « TikTok » ne peut pas tourner.',
    link: ['https://console.apify.com/settings/integrations', 'console.apify.com'],
    masculine: true,
  },
  {
    key: 'outscraper_api_key', name: 'Outscraper', field: 'Clé Outscraper',
    use: 'Recherche Google Maps : trouve les boutiques et les marques d’une ville, avec leur site et leur note.',
    without: 'Sans elle, la source « Google Maps » échoue.',
    link: ['https://outscraper.com', 'outscraper.com'],
  },
  {
    key: 'meta_access_token', name: 'Meta', field: 'Jeton d’accès Meta',
    use: 'Bibliothèque publicitaire Meta : repère les marques qui font de la publicité sur Facebook et Instagram en ce moment.',
    without: 'Sans lui, la source « Publicités Meta » échoue.',
    link: ['https://www.facebook.com/ads/library/api', 'Bibliothèque publicitaire Meta'],
    masculine: true,
  },
]

export default function ToolsSection({ settings, reload }) {
  const { integrations, secrets_ready: ready } = settings
  const missing = TOOLS.filter(t => !integrations[t.key]).length
  return (
    <div className="space-y-4">
      <SectionHead title="Outils de recherche" right={<StatePill tone={missing ? 'amber' : 'green'}>{missing ? `${missing} à configurer` : 'Tout est configuré'}</StatePill>}>
        Les services qui alimentent tes recherches de prospects. Chacun demande une clé, à créer sur son site.
        Une clé enregistrée n’est plus jamais affichée : tu peux seulement la remplacer ou l’effacer.
      </SectionHead>
      <div className="grid gap-4 lg:grid-cols-2">
        {TOOLS.map(t => <KeyCard key={t.key} tool={t} configured={integrations[t.key]} ready={ready} reload={reload} />)}
        <TiktokBudgetCard tiktok={settings.tiktok} reload={reload} />
        <InstagramCard integrations={integrations} ready={ready} reload={reload} />
      </div>
      <AiSection settings={settings} reload={reload} />
    </div>
  )
}

function CardHead({ name, pill, children }) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-base font-bold text-white">{name}</h3>
        {pill}
      </div>
      <p className="text-sm text-tx2">{children}</p>
    </div>
  )
}

function KeyCard({ tool, configured, ready, reload }) {
  const [value, setValue] = useState('')
  const save = useSave()
  const [erasing, setErasing] = useState(false)
  const e_ = tool.masculine ? '' : 'e'

  async function submit(e) {
    e.preventDefault()
    if (!value.trim()) return save.fail(`Colle d’abord ${tool.masculine ? 'le jeton' : 'la clé'} dans le champ.`)
    const ok = await save.run(() => api.saveIntegrations({ [tool.key]: value.trim() }), `${tool.field} enregistré${e_}.`)
    if (ok) { setValue(''); reload() }
  }

  async function erase() {
    setErasing(true)
    await save.run(async () => {
      await api.saveIntegrations({ [tool.key]: '' })
      return reload()
    }, (fresh) => (fresh?.integrations?.[tool.key] ? { warn: STILL_SEEN } : `${tool.field} effacé${e_}.`))
    setErasing(false)
  }

  return (
    <form onSubmit={submit} noValidate className="card p-4 sm:p-5 space-y-4 flex flex-col">
      <CardHead name={tool.name} pill={<StatePill tone={configured ? 'green' : 'amber'}>{configured ? `Configuré${e_}` : `Manquant${e_}`}</StatePill>}>
        {tool.use} {!configured && <span className="text-tx3">{tool.without}</span>}
      </CardHead>
      <Field label={configured ? `Remplacer ${tool.masculine ? 'le jeton' : 'la clé'}` : tool.field} className="flex-1">
        <SecretInput value={value} onChange={setValue} disabled={!ready}
          placeholder={configured ? (tool.masculine ? 'Coller le nouveau jeton' : 'Coller la nouvelle clé') : `Coller ${tool.masculine ? 'le jeton' : 'la clé'} ici`} />
      </Field>
      <SaveBar state={save} label={configured ? 'Remplacer' : 'Enregistrer'} disabled={!ready} why={NO_VAULT} holding={erasing}>
        {configured && ready && (
          <ConfirmButton label="Effacer" confirmLabel="Oui, effacer" question={`Effacer ${tool.masculine ? 'ce jeton' : 'cette clé'} ?`}
            onConfirm={erase} busy={erasing} busyLabel="Effacement…" />
        )}
        <span className="text-xs sm:ml-auto"><Ext href={tool.link[0]}>{tool.link[1]}</Ext></span>
      </SaveBar>
    </form>
  )
}

/** Plafond de dépense Apify par jour : au-delà, plus aucune recherche TikTok ne part jusqu'au lendemain. */
function TiktokBudgetCard({ tiktok, reload }) {
  const t = tiktok || { daily_budget_usd: 5, spent_today_usd: 0, remaining_usd: 5, results_today: 0 }
  const [value, setValue] = useState(String(t.daily_budget_usd))
  const save = useSave()
  useEffect(() => { setValue(String(t.daily_budget_usd)) }, [t.daily_budget_usd])
  const usd = (n) => `${Number(n || 0).toFixed(2).replace('.', ',')} $`
  const reached = t.remaining_usd <= 0.01

  async function submit(e) {
    e.preventDefault()
    const n = Number(String(value).replace(',', '.'))
    if (!Number.isFinite(n) || n < 0 || n > 500) return save.fail('Indique un montant entre 0 et 500 dollars.')
    const ok = await save.run(() => api.saveTiktok({ daily_budget_usd: n }), 'Plafond TikTok enregistré.')
    if (ok) reload()
  }

  return (
    <form onSubmit={submit} noValidate className="card p-4 sm:p-5 space-y-4 flex flex-col">
      <CardHead name="Plafond TikTok du jour" pill={<StatePill tone={reached ? 'amber' : 'green'}>{reached ? 'Atteint' : `${usd(t.remaining_usd)} restants`}</StatePill>}>
        Dépense Apify estimée aujourd’hui : <span className="text-white font-semibold tabular-nums">{usd(t.spent_today_usd)}</span> sur{' '}
        <span className="tabular-nums">{usd(t.daily_budget_usd)}</span> ({t.results_today || 0} résultats). Une fois le plafond atteint,
        les recherches TikTok s’arrêtent proprement et reprennent le lendemain.
      </CardHead>
      <Field label="Plafond par jour, en dollars" className="flex-1">
        <input className="input" inputMode="decimal" value={value} onChange={e => setValue(e.target.value)} aria-describedby="tiktok-budget-hint" />
      </Field>
      <p id="tiktok-budget-hint" className="text-xs text-tx3">Une recherche coûte au plus 1,60 $ environ (0,60 $ pour les vidéos des hashtags, 1 $ pour les profils analysés).</p>
      <SaveBar state={save} label="Enregistrer le plafond" />
    </form>
  )
}

function InstagramCard({ integrations, ready, reload }) {
  const hasUser = integrations.instagram_username, hasPass = integrations.instagram_password
  const state = hasUser && hasPass ? 'ok' : hasUser || hasPass ? 'partial' : 'none'
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const save = useSave()
  const [erasing, setErasing] = useState(false)

  async function submit(e) {
    e.preventDefault()
    const body = {}
    if (username.trim()) body.instagram_username = username.trim().replace(/^@/, '')
    if (password) body.instagram_password = password
    if (!Object.keys(body).length) return save.fail('Remplis au moins un des deux champs.')
    if (state === 'none' && Object.keys(body).length < 2) return save.fail('Il faut l’identifiant et le mot de passe du compte.')
    const ok = await save.run(() => api.saveIntegrations(body), 'Compte Instagram enregistré.')
    if (ok) { setUsername(''); setPassword(''); reload() }
  }

  async function erase() {
    setErasing(true)
    await save.run(async () => {
      await api.saveIntegrations({ instagram_username: '', instagram_password: '' })
      return reload()
    }, (fresh) => (fresh?.integrations?.instagram_username ? { warn: STILL_SEEN.replace('Effacée', 'Effacé').replace('Elle apparaît encore « Configurée »', 'L’identifiant apparaît encore') } : 'Compte Instagram effacé.'))
    setErasing(false)
  }

  return (
    <form onSubmit={submit} noValidate className="card p-4 sm:p-5 space-y-4 flex flex-col">
      <CardHead name="Compte Instagram d’envoi" pill={
        <StatePill tone={state === 'ok' ? 'green' : 'amber'}>{state === 'ok' ? 'Configuré' : state === 'partial' ? 'Incomplet' : 'Manquant'}</StatePill>
      }>
        Le compte depuis lequel partent les messages privés (DM) de tes séquences Instagram, vers les créateurs. 20 messages par jour au maximum.
      </CardHead>
      <Alert tone="warn">
        Instagram peut bloquer un compte qui envoie des messages automatiques. N’utilise pas ton compte personnel ni celui de Fitted :
        crée un compte dédié à la prospection.
      </Alert>
      <div className="grid gap-4 sm:grid-cols-2 flex-1">
        <Field label="Identifiant" hint={hasUser ? 'Un identifiant est déjà enregistré.' : 'Sans le @.'}>
          <input className="input" autoComplete="off" autoCapitalize="none" spellCheck={false} value={username} onChange={e => setUsername(e.target.value)}
            placeholder={hasUser ? 'Laisse vide pour le garder' : 'nom_du_compte'} disabled={!ready} />
        </Field>
        <Field label="Mot de passe" hint={hasPass ? 'Un mot de passe est déjà enregistré.' : undefined}>
          <SecretInput value={password} onChange={setPassword} saved={hasPass} placeholder="Mot de passe du compte" disabled={!ready} />
        </Field>
      </div>
      <SaveBar state={save} label={state === 'none' ? 'Enregistrer' : 'Mettre à jour'} disabled={!ready} why={NO_VAULT} holding={erasing}>
        {state !== 'none' && ready && (
          <ConfirmButton label="Effacer" confirmLabel="Oui, effacer" question="Effacer ce compte ?" onConfirm={erase} busy={erasing} busyLabel="Effacement…" />
        )}
        <span className="text-xs sm:ml-auto"><Ext href="https://www.instagram.com/accounts/emailsignup/">Créer un compte Instagram</Ext></span>
      </SaveBar>
    </form>
  )
}

/* ───────── IA gratuites ───────── */

// D'après worker/llm.py (PROVIDERS) et docs/equipe/ia-gratuites.md. Quotas relevés en décembre 2026 : ils changent souvent.
const AI = {
  groq: {
    name: 'Groq', fields: [['groq_api_key', 'Clé Groq']],
    quota: '1 000 requêtes et 200 000 tokens par jour et par modèle (3 modèles), 30 par minute.',
    host: 'États-Unis', link: ['https://console.groq.com/keys', 'console.groq.com'],
    how: 'Crée un compte gratuit, puis « API Keys » › « Create API Key ». Aucune carte demandée.',
  },
  gemini: {
    name: 'Google Gemini', fields: [['gemini_api_key', 'Clé Gemini']],
    quota: 'Modèles Flash, Flash-Lite et Gemma gratuits, avec un quota par modèle affiché dans AI Studio.',
    host: 'Google (États-Unis, UE)', link: ['https://aistudio.google.com/apikey', 'aistudio.google.com'],
    how: 'Connecte-toi avec un compte Google, puis « Get API key » › « Create API key ». N’active pas la facturation : le palier reste gratuit.',
    note: 'Pas d’entraînement sur tes données pour un compte situé dans l’Union européenne (conditions de l’API Gemini).',
  },
  cloudflare: {
    name: 'Cloudflare Workers AI', fields: [['cloudflare_account_id', 'Identifiant de compte', true], ['cloudflare_api_token', 'Jeton d’API']],
    quota: '10 000 « neurons » par jour pour le compte, soit de 55 à 300 analyses selon le modèle.',
    host: 'Réseau mondial Cloudflare', link: ['https://dash.cloudflare.com/profile/api-tokens', 'dash.cloudflare.com'],
    how: 'Compte gratuit. L’identifiant de compte est dans l’adresse du tableau de bord (« Account ID »). Crée un jeton avec le modèle « Workers AI ».',
  },
  ovhcloud: {
    name: 'OVHcloud AI Endpoints', keyless: true,
    quota: '2 requêtes par minute et par modèle, sans clé ni compte.',
    host: 'France (UE)', link: ['https://endpoints.ai.cloud.ovh.net', 'endpoints.ai.cloud.ovh.net'],
    how: 'Rien à créer : active l’accès sans clé. Les données ne sont pas conservées.',
  },
  sambanova: {
    name: 'SambaNova', fields: [['sambanova_api_key', 'Clé SambaNova']],
    quota: '20 requêtes par jour et par modèle (2 modèles), tant qu’aucun moyen de paiement n’est lié.',
    host: 'États-Unis', link: ['https://cloud.sambanova.ai/apis', 'cloud.sambanova.ai'],
    how: 'Crée un compte, puis « APIs » › « Create API key ». N’ajoute pas de carte.',
  },
  nvidia: {
    name: 'NVIDIA NIM', fields: [['nvidia_api_key', 'Clé NVIDIA']],
    quota: '40 requêtes par minute, sans quota du jour publié. Accès d’essai, prévu pour l’évaluation.',
    host: 'États-Unis', link: ['https://build.nvidia.com/settings/api-keys', 'build.nvidia.com'],
    how: 'Crée un compte développeur NVIDIA (avec vérification par téléphone), puis « Generate API Key ».',
  },
  zai: {
    name: 'Z.ai (GLM)', fields: [['zai_api_key', 'Clé Z.ai']],
    quota: 'Modèles GLM Flash gratuits. Limites non publiées, environ une requête à la fois.',
    host: 'Singapour, Chine', link: ['https://z.ai/manage-apikey/apikey-list', 'z.ai'],
    how: 'Crée un compte sur z.ai, puis « API Keys » › « Create a new API key ».',
  },
  openrouter: {
    name: 'OpenRouter', fields: [['openrouter_api_key', 'Clé OpenRouter']],
    quota: '50 requêtes par jour pour tout le compte, 1 000 après un achat unique de 10 $ de crédits.',
    host: 'Selon le modèle', link: ['https://openrouter.ai/settings/keys', 'openrouter.ai'],
    how: 'Crée un compte, puis « Keys » › « Create Key ».',
  },
}

const TRAINS = 'Peut utiliser tes données pour l’entraînement. Le robot n’envoie que des infos publiques nettoyées (jamais d’email ni de téléphone), et ce service passe après les autres.'
const short = (m = '') => m.split('/').pop().replace(':free', '')
const plural = (n, word) => `${n} ${word}${n > 1 ? 's' : ''}`

/** Heure de reprise lisible : « à 9 h 05 » aujourd'hui, « demain à 1 h 05 » sinon. */
function resume(iso) {
  const d = new Date(iso)
  const time = d.toLocaleTimeString('fr-FR', { hour: 'numeric', minute: '2-digit' }).replace(':', '\u00a0h\u00a0')
  return d.toDateString() === new Date().toDateString() ? `à ${time}` : `demain à ${time}`
}

function AiSection({ settings, reload }) {
  const llm = settings.llm || {}
  const providers = (llm.providers || []).filter(p => AI[p.id])
  const active = providers.filter(p => p.configured && !p.excluded)
  return (
    <div className="space-y-4 pt-6">
      <SectionHead title="IA gratuites" right={
        <StatePill tone={active.length ? 'green' : 'amber'}>{active.length ? `${plural(active.length, 'service')} branché${active.length > 1 ? 's' : ''}` : 'Aucune branchée'}</StatePill>
      }>
        Le robot fait noter chaque prospect par une IA gratuite : avis sur 100, raison, première phrase de message personnalisée.
        Chaque service a son propre quota gratuit : plus tu en branches, plus il analyse de fiches par jour.
        Quand l’un atteint sa limite, le robot passe tout seul au suivant.
      </SectionHead>
      <AiSummary llm={llm} providers={providers} active={active} reload={reload} />
      <div className="grid gap-4 lg:grid-cols-2">
        {providers.map(p => <AiCard key={p.id} p={p} meta={AI[p.id]} llm={llm} have={settings.integrations || {}} ready={settings.secrets_ready} reload={reload} />)}
      </div>
    </div>
  )
}

function AiSummary({ llm, providers, active, reload }) {
  const [order, setOrder] = useState(llm.order || providers.map(p => p.id))
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  useEffect(() => { setOrder(llm.order || providers.map(p => p.id)) }, [llm.order]) // eslint-disable-line react-hooks/exhaustive-deps
  const byId = Object.fromEntries(providers.map(p => [p.id, p]))
  const rows = order.filter(id => byId[id])
  const today = active.reduce((n, p) => n + (p.budget || 0), 0)
  const potential = providers.filter(p => !p.excluded).reduce((n, p) => n + (p.budget || 0), 0)
  const used = providers.reduce((n, p) => n + (p.requests_today || 0), 0)

  async function change(what, body) {
    setBusy(what); setError('')
    try {
      await api.saveLlm(body)
      await reload()
    } catch (e) {
      setError(errText(e))
    }
    setBusy('')
  }

  function move(i, dir) {
    const next = [...rows]
    ;[next[i], next[i + dir]] = [next[i + dir], next[i]]
    setOrder(next)
    change(`move-${rows[i]}`, { order: next })
  }

  return (
    <div className="card p-4 sm:p-5 space-y-4">
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
        <div className="kpi"><span>Requêtes gratuites par jour</span><b>{today.toLocaleString('fr-FR')}</b></div>
        <div className="kpi"><span>Avec toutes les clés</span><b>{potential.toLocaleString('fr-FR')}</b></div>
        <div className="kpi col-span-2 sm:col-span-1"><span>Utilisées aujourd’hui</span><b>{used.toLocaleString('fr-FR')}</b></div>
      </div>
      <p className="text-xs text-tx3">
        Une requête analyse 5 fiches. L’analyse automatique en fait au plus 6 toutes les 20 minutes, soit environ 430 par jour.
        {llm.last_model && <> Dernière réponse : <span className="font-mono text-tx2 break-all">{short(llm.last_model)}</span>{llm.last_provider && AI[llm.last_provider] ? ` (${AI[llm.last_provider].name})` : ''}.</>}
      </p>
      {llm.paused_until && <Alert tone="warn">Quotas gratuits du jour atteints partout : l’analyse reprend {resume(llm.paused_until)}.</Alert>}

      <label className="flex items-start gap-3 cursor-pointer">
        <input type="checkbox" className="mt-0.5 h-[18px] w-[18px] shrink-0 accent-blue cursor-pointer disabled:opacity-40"
          checked={Boolean(llm.exclude_training)} disabled={busy === 'train'}
          onChange={e => change('train', { exclude_training: e.target.checked })} />
        <span className="text-sm text-tx2">
          <span className="text-tx font-semibold">N’utiliser que les services qui n’entraînent pas leurs modèles sur tes données</span>
          {busy === 'train' && <span className="inline-flex align-middle ml-2"><Spinner size={12} /></span>}
          <span className="block text-xs text-tx3">Écarte NVIDIA, Z.ai et OpenRouter. Sinon, ils servent seulement de secours, après les autres.</span>
        </span>
      </label>

      <div className="space-y-2">
        <p className="label">Ordre d’essai</p>
        <ol className="divide-y divide-white/8 rounded-xl border border-white/8">
          {rows.map((id, i) => {
            const p = byId[id]
            const prev = byId[rows[i - 1]], next = byId[rows[i + 1]]
            const canUp = prev && prev.trains === p.trains, canDown = next && next.trains === p.trains
            const tone = p.excluded ? 'muted' : p.paused_until ? 'amber' : p.configured ? 'green' : 'muted'
            const label = p.excluded ? 'Exclu' : p.paused_until ? 'En pause' : p.configured ? 'Branché' : 'Non branché'
            return (
              <li key={id} className="flex items-center gap-2 sm:gap-3 px-3 py-2 min-w-0">
                <span className="font-mono text-xs text-tx3 w-4 shrink-0 tabular-nums">{i + 1}</span>
                <span className="min-w-0 flex-1 text-sm text-tx truncate">{AI[id].name}</span>
                <span className="hidden sm:inline-flex"><StatePill tone={tone}>{label}</StatePill></span>
                <span className={`sm:hidden w-2 h-2 rounded-full shrink-0 ${tone === 'green' ? 'bg-green' : tone === 'amber' ? 'bg-amber' : 'bg-tx3'}`} title={label} aria-label={label} />
                <button type="button" className={`btn-ghost ${SM} !px-2.5`} disabled={!canUp || Boolean(busy)} onClick={() => move(i, -1)} aria-label={`Monter ${AI[id].name}`}>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m18 15-6-6-6 6" /></svg>
                </button>
                <button type="button" className={`btn-ghost ${SM} !px-2.5`} disabled={!canDown || Boolean(busy)} onClick={() => move(i, 1)} aria-label={`Descendre ${AI[id].name}`}>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg>
                </button>
              </li>
            )
          })}
        </ol>
        <p className="text-xs text-tx3">Le robot essaie les services branchés dans cet ordre. Ceux qui peuvent entraîner sur tes données restent toujours en dernier.</p>
      </div>
      {error && <Alert tone="error">{error}</Alert>}
    </div>
  )
}

function AiCard({ p, meta, llm, have, ready, reload }) {
  const fields = meta.fields || []
  const [values, setValues] = useState({})
  const save = useSave()
  const [erasing, setErasing] = useState(false)
  const [state, tone] = p.excluded ? ['Exclu', 'muted'] : p.paused_until && p.configured ? ['En pause', 'amber']
    : p.configured ? ['Branché', 'green'] : p.partial ? ['Incomplet', 'amber'] : ['Non branché', 'muted']

  async function submit(e) {
    e.preventDefault()
    const body = Object.fromEntries(fields.map(([k]) => [k, (values[k] || '').trim()]).filter(([, v]) => v))
    if (!Object.keys(body).length) return save.fail(fields.length > 1 ? 'Remplis au moins un des deux champs.' : 'Colle d’abord la clé dans le champ.')
    if (!p.configured && !p.partial && Object.keys(body).length < fields.length) return save.fail('Il faut l’identifiant de compte et le jeton.')
    const ok = await save.run(() => api.saveIntegrations(body), `${meta.name} : enregistré.`)
    if (ok) { setValues({}); reload() }
  }

  async function erase() {
    setErasing(true)
    await save.run(async () => {
      await api.saveIntegrations(Object.fromEntries(fields.map(([k]) => [k, ''])))
      return reload()
    }, (fresh) => (fresh?.integrations?.[fields[fields.length - 1][0]] ? { warn: STILL_SEEN } : `${meta.name} : clé effacée.`))
    setErasing(false)
  }

  async function toggle(e) {
    e.preventDefault()
    const keyless = llm.keyless || []
    await save.run(async () => {
      await api.saveLlm({ keyless: p.configured ? keyless.filter(x => x !== p.id) : [...keyless, p.id] })
      return reload()
    }, p.configured ? 'Accès sans clé désactivé.' : 'Accès sans clé activé.')
  }

  return (
    <form onSubmit={meta.keyless ? toggle : submit} noValidate className="card p-4 sm:p-5 space-y-4 flex flex-col min-w-0">
      <CardHead name={meta.name} pill={<StatePill tone={tone}>{state}</StatePill>}>{meta.quota}</CardHead>
      {p.trains && <Alert tone="warn">{TRAINS}</Alert>}
      <div className="text-xs text-tx3 space-y-1">
        {meta.note && <p>{meta.note}</p>}
        <p>Hébergement : {meta.host}. {meta.how}</p>
        {p.excluded && <p className="text-amber">Exclu par ton réglage « N’utiliser que les services qui n’entraînent pas… ».</p>}
      </div>
      {p.configured && <LlmStatus p={p} />}
      <div className="flex-1 space-y-3">
        {fields.map(([k, label, plain]) => {
          const saved = fields.length > 1 && Boolean(have[k])
          return (
            <Field key={k} label={have[k] && fields.length === 1 ? `Remplacer : ${label.toLowerCase()}` : label}>
              {plain
                ? <input className="input font-mono placeholder:font-sans" autoComplete="off" spellCheck={false} value={values[k] || ''} disabled={!ready}
                    onChange={e => setValues(v => ({ ...v, [k]: e.target.value }))} placeholder={have[k] ? 'Déjà enregistré (laisse vide)' : 'Ex. 0123456789abcdef…'} />
                : <SecretInput value={values[k] || ''} onChange={x => setValues(v => ({ ...v, [k]: x }))} disabled={!ready}
                    placeholder={saved ? 'Déjà enregistré (laisse vide)' : p.configured ? 'Coller la nouvelle clé' : 'Coller la clé ici'} />}
            </Field>
          )
        })}
      </div>
      {meta.keyless
        ? <SaveBar state={save} label={p.configured ? 'Désactiver l’accès sans clé' : 'Activer l’accès sans clé'}>
            <span className="text-xs sm:ml-auto"><Ext href={meta.link[0]}>{meta.link[1]}</Ext></span>
          </SaveBar>
        : <SaveBar state={save} label={p.configured || p.partial ? 'Remplacer' : 'Enregistrer'} disabled={!ready} why={NO_VAULT} holding={erasing}>
            {(p.configured || p.partial) && ready && (
              <ConfirmButton label="Effacer" confirmLabel="Oui, effacer" question="Effacer cette clé ?"
                onConfirm={erase} busy={erasing} busyLabel="Effacement…" />
            )}
            <span className="text-xs sm:ml-auto"><Ext href={meta.link[0]}>Créer la clé sur {meta.link[1]}</Ext></span>
          </SaveBar>}
    </form>
  )
}

/** État d'un service d'IA gratuite, tel que le robot le rapporte. */
function LlmStatus({ p }) {
  const cooling = p.cooling || []
  const pct = p.budget ? Math.min(100, Math.round((p.requests_today || 0) * 100 / p.budget)) : 0
  return (
    <div className="rounded-xl bg-white/[0.03] border border-white/8 p-3 text-xs text-tx2 space-y-1.5 min-w-0">
      <p>
        <span className="text-tx font-semibold tabular-nums">{p.requests_today || 0}</span> / {p.budget} requêtes aujourd’hui ·{' '}
        {plural(p.models_count || (p.models || []).length || 0, 'modèle')}
        {p.last_model && <> · dernier : <span className="font-mono text-tx break-all">{short(p.last_model)}</span></>}
      </p>
      <div className="h-1 rounded-full bg-white/8 overflow-hidden" aria-hidden="true">
        <div className={`h-full rounded-full ${pct >= 100 ? 'bg-amber' : 'bg-blue'}`} style={{ width: `${pct}%` }} />
      </div>
      {cooling.length > 0 && (
        <p className="break-words">En pause (relais pris par les suivants) : <span className="font-mono">{cooling.map(short).join(', ')}</span></p>
      )}
      {p.paused_until && <p className="text-amber">Quota gratuit du jour atteint : reprise {resume(p.paused_until)}. Les autres services prennent le relais.</p>}
      {!p.calls_today && p.last_error && <p className="text-tx3 break-words">Dernière erreur : {p.last_error}</p>}
    </div>
  )
}
