import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, notifyChanged } from '../api'
import { Page, PageHeader, Seg, Field, Alert, Spinner, fmtInt, fmtNum, timeAgo } from '../components/ui'
import { DOMAINS, DOMAIN_GROUPS, domainLabel, domainWarning, searchDomains, CITIES, SOURCES, SIZES } from '../lib/domains'

const TARGETS = [['brand', 'Marques'], ['creator', 'Influenceurs']]
const TARGET_LABEL = { brand: 'Marques', creator: 'Influenceurs' }
const TARGET_HINT = {
  brand: 'Marques et sociétés du domaine, trouvées avec les outils que tu coches.',
  creator: 'Influenceurs français du domaine, sur Instagram, TikTok ou les deux, dans la taille d’audience choisie.',
}
const SOURCE_NAME = { ...Object.fromEntries(SOURCES.map(s => [s.id, s.label])), tiktok: 'TikTok' }
const MAX_KEYWORDS = 8
const HIKER = 'hiker_api_key'
const APIFY = 'apify_api_token'
// Créateurs : deux plateformes, chacune avec son outil
const PLATFORMS = [
  { id: 'instagram', label: 'Instagram', key: HIKER, hint: 'Comptes des hashtags du domaine, avec abonnés, engagement et partenariats (HikerAPI).' },
  { id: 'tiktok', label: 'TikTok', key: APIFY,
    hint: 'Créateurs des vidéos récentes des hashtags du domaine, vus depuis la France (Apify, payé à l’usage : environ 1,50 $ au plus par recherche).' },
]
const ACTIVE_DAYS = [[30, '30 jours'], [60, '60 jours'], [90, '90 jours']]

const SEARCH_STATUS = {
  pending: { label: 'En attente', cls: 'bg-white/8 text-tx2' },
  running: { label: 'En cours',   cls: 'bg-blue/15 text-blue-t' },
  done:    { label: 'Terminée',   cls: 'bg-green/15 text-green' },
  failed:  { label: 'Échec',      cls: 'bg-red/15 text-red' },
}
const isActive = (s) => s.status === 'pending' || s.status === 'running'

/* ───────── Textes ───────── */
const plural = (n, one, many) => `${fmtInt(n)} ${Number(n) > 1 ? many : one}`

function duration(from, to) {
  if (!from) return ''
  const s = Math.max(0, Math.round((new Date(to || Date.now()) - new Date(from)) / 1000))
  if (s < 60) return `${s} s`
  if (s < 3600) return `${Math.round(s / 60)} min`
  if (s < 86_400) return `${Math.floor(s / 3600)} h ${String(Math.round((s % 3600) / 60)).padStart(2, '0')}`
  return `${Math.floor(s / 86_400)} j`
}

/** Les messages de validation de l'API arrivent en anglais : on les rend lisibles. */
function apiError(e) {
  const msg = e?.message || ''
  if (e instanceof TypeError || /failed to fetch|networkerror|load failed/i.test(msg)) {
    return 'Impossible de joindre le serveur. Vérifie ta connexion puis réessaie.'
  }
  return msg.split(' · ').map(m => m
    .replace(/^Input should be less than or equal to (\d+)$/, 'Valeur trop grande (maximum $1)')
    .replace(/^Input should be greater than or equal to (\d+)$/, 'Valeur trop petite (minimum $1)')
    .replace(/^String should have at least (\d+) characters?$/, 'Texte trop court (au moins $1 caractères)')
    .replace(/^String should have at most (\d+) characters?$/, 'Texte trop long (au plus $1 caractères)')
    .replace(/^List should have at most (\d+) items?.*$/, 'Trop de mots-clés (au plus $1)')
    .replace(/^Input should be a valid (integer|number).*$/, 'Nombre invalide')
    .replace(/^Field required$/, 'Il manque une information obligatoire')
  ).join(' · ') || 'Une erreur est survenue. Réessaie.'
}

/** Erreurs écrites par le robot : déjà en français, on retire juste le vocabulaire technique. */
function readableError(msg) {
  if (!msg) return ''
  if (/^Erreur inattendue/i.test(msg)) return 'Erreur inattendue pendant la recherche. Relance-la ; si le problème revient, préviens ton développeur.'
  if (/^réseau\s*:/i.test(msg)) return 'Service injoignable pour le moment. Relance la recherche un peu plus tard.'
  return String(msg).replace(/\b(du|le) worker\b/gi, '$1 robot de recherche').replace(/\bworker\b/gi, 'robot de recherche')
}
const mentionsSettings = (msg) => /réglages|clé|jeton/i.test(msg || '')

/* ───────── Petits composants ───────── */
function Group({ label, hint, right, children }) {
  return (
    <div className="flex flex-col gap-2 min-w-0">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="label">{label}</span>
        {right}
      </div>
      {children}
      {hint && <p className="text-xs text-tx3 leading-relaxed">{hint}</p>}
    </div>
  )
}

function Switch({ checked, onChange, disabled, label }) {
  return (
    <button
      type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled}
      onClick={() => onChange(!checked)}
      className={`relative inline-flex h-6 w-11 shrink-0 rounded-full border transition-colors disabled:opacity-40 disabled:cursor-not-allowed
        ${checked ? 'bg-blue border-blue' : 'bg-white/8 border-white/10'}`}
    >
      <span className={`absolute top-[3px] left-[3px] h-4 w-4 rounded-full bg-white transition-transform ${checked ? 'translate-x-5' : ''}`} />
    </button>
  )
}

/** Bouton-puce à choix unique (domaines, tailles). */
function Choice({ active, onClick, children, className = '' }) {
  return (
    <button
      type="button" aria-pressed={active} onClick={onClick}
      className={`min-h-[42px] rounded-xl border px-3 py-2 text-sm font-semibold leading-tight text-left transition-colors
        ${active ? 'border-blue bg-blue/15 text-white' : 'border-white/10 bg-s2 text-tx2 hover:border-white/25 hover:text-white'} ${className}`}
    >
      {children}
    </button>
  )
}

/** Choix du domaine : filtre rapide, domaines rangés par groupe dans une zone qui défile, rappel du choix. */
function DomainPicker({ value, onChange, invalid }) {
  const [query, setQuery] = useState('')
  const [more, setMore] = useState(false)       // il reste des domaines plus bas dans la zone
  const zone = useRef(null)
  const groups = searchDomains(query)
  const count = groups.reduce((n, g) => n + g.domains.length, 0)
  const filtering = count < DOMAINS.length
  const chosen = DOMAINS.find(d => d.slug === value)

  const measure = useCallback(() => {
    const el = zone.current
    if (el) setMore(el.scrollHeight - el.scrollTop - el.clientHeight > 12)
  }, [])
  // Nouveau filtre : la zone repart du haut
  useEffect(() => { if (zone.current) zone.current.scrollTop = 0; measure() }, [query, measure])
  useEffect(() => {
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [measure])

  return (
    <div className="flex flex-col gap-2 min-w-0">
      <div className="relative">
        <svg className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-tx3" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" />
        </svg>
        <input
          className="input !pl-10 !pr-11" type="text" inputMode="search" enterKeyHint="search" autoComplete="off" autoCorrect="off" spellCheck={false}
          value={query} maxLength={40} onChange={e => setQuery(e.target.value)}
          placeholder="Chercher un domaine…" aria-label="Chercher un domaine"
        />
        {query && (
          <button
            type="button" aria-label="Effacer la recherche" onClick={() => setQuery('')}
            className="absolute right-1 top-1/2 -translate-y-1/2 grid place-items-center w-10 h-10 rounded-lg text-tx3 hover:text-white"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12" /></svg>
          </button>
        )}
      </div>

      {/* Rappel du choix : toujours là, même quand le domaine choisi est masqué par le filtre ou sorti de la zone */}
      <div
        aria-live="polite"
        className={`flex items-center gap-2.5 min-h-[48px] rounded-xl border pl-3.5 pr-1 py-1 transition-colors
          ${chosen ? 'border-blue/50 bg-blue/10' : invalid ? 'border-dashed border-red/50' : 'border-dashed border-white/10'}`}
      >
        {chosen ? (
          <>
            <span className="min-w-0 flex-1 py-1 leading-tight">
              <span className="label !text-blue-t block">Choisi</span>
              <span className="block text-sm font-bold text-white break-words mt-0.5">{chosen.label}</span>
            </span>
            {chosen.warning && <span className="badge bg-amber/15 text-amber shrink-0">Encadré</span>}
            <button
              type="button" aria-label={`Retirer le domaine ${chosen.label}`} onClick={() => onChange('')}
              className="grid place-items-center w-10 h-10 shrink-0 rounded-lg text-tx2 hover:text-white hover:bg-white/10"
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12" /></svg>
            </button>
          </>
        ) : (
          <span className={`text-sm ${invalid ? 'text-red' : 'text-tx3'}`}>Aucun domaine choisi pour l’instant.</span>
        )}
      </div>

      <div className={`relative rounded-xl border bg-bg overflow-hidden ${invalid ? 'border-red/40' : 'border-white/8'}`}>
        <div
          ref={zone} onScroll={measure} role="group" aria-label="Domaine"
          className="max-h-[min(420px,52vh)] overflow-y-auto px-2.5 pb-3"
        >
          {groups.map(g => (
            <section key={g.name} aria-label={g.name}>
              <h3 className="sticky top-0 z-10 -mx-2.5 flex items-baseline justify-between gap-3 bg-bg px-3.5 pt-3 pb-2">
                <span className="label !text-tx2">{g.name}</span>
                <span className="font-mono text-[11px] text-tx3 tabular-nums">{g.domains.length}</span>
              </h3>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {g.domains.map(d => (
                  <Choice key={d.slug} active={value === d.slug} onClick={() => onChange(d.slug)} className="relative min-w-0 break-words">
                    {d.label}
                    {d.warning && <span className="absolute top-1.5 right-1.5 h-1.5 w-1.5 rounded-full bg-amber" title="Secteur encadré" />}
                  </Choice>
                ))}
              </div>
            </section>
          ))}
          {count === 0 && (
            <div className="px-2 py-8 text-center space-y-2">
              <p className="text-sm text-tx2">Aucun domaine ne correspond à « {query.trim()} ».</p>
              <button type="button" className="btn-ghost btn-sm min-h-[40px]" onClick={() => setQuery('')}>Revoir toute la liste</button>
            </div>
          )}
        </div>
        {more && <div className="pointer-events-none absolute inset-x-0 bottom-0 h-9 bg-gradient-to-t from-bg to-transparent" aria-hidden="true" />}
      </div>

      <p className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-tx3">
        <span className="tabular-nums">
          {filtering
            ? `${count} ${count > 1 ? 'domaines trouvés' : 'domaine trouvé'} sur ${DOMAINS.length}`
            : `${DOMAINS.length} domaines dans ${DOMAIN_GROUPS.length} groupes${more ? ' · fais défiler pour tout voir' : ''}`}
        </span>
        {groups.some(g => g.domains.some(d => d.warning)) && (
          <span className="inline-flex items-center gap-1.5"><span className="h-1.5 w-1.5 rounded-full bg-amber" aria-hidden="true" />Secteur encadré par la loi</span>
        )}
      </p>
    </div>
  )
}

function Keywords({ value, onChange, draft, setDraft, placeholder }) {
  const full = value.length >= MAX_KEYWORDS
  const add = (raw) => {
    const next = [...value]
    for (const k of raw.split(',').map(x => x.trim().slice(0, 40)).filter(Boolean)) {
      if (next.length < MAX_KEYWORDS && !next.some(x => x.toLowerCase() === k.toLowerCase())) next.push(k)
    }
    onChange(next)
    setDraft('')
  }
  return (
    <div className="flex flex-wrap items-center gap-1.5 bg-s2 border border-white/8 rounded-xl px-2 py-1.5 min-h-[46px] transition focus-within:border-blue/60 focus-within:ring-1 focus-within:ring-blue/40">
      {value.map(k => (
        <span key={k} className="inline-flex items-center gap-1 max-w-full rounded-full bg-white/8 pl-3 pr-1 py-0.5 text-sm text-tx">
          <span className="truncate">{k}</span>
          <button
            type="button" aria-label={`Retirer ${k}`} onClick={() => onChange(value.filter(x => x !== k))}
            className="grid place-items-center w-7 h-7 rounded-full text-tx3 hover:text-white hover:bg-white/10"
          >
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>
          </button>
        </span>
      ))}
      <input
        className="flex-1 min-w-[140px] bg-transparent px-1.5 py-1.5 text-base md:text-sm text-tx placeholder-tx3 focus:outline-none disabled:cursor-not-allowed"
        value={draft} maxLength={41} disabled={full} enterKeyHint="done" aria-label="Ajouter un mot-clé"
        placeholder={full ? `${MAX_KEYWORDS} mots-clés au maximum` : value.length ? 'Ajouter…' : placeholder}
        onChange={e => (e.target.value.includes(',') ? add(e.target.value) : setDraft(e.target.value))}
        onKeyDown={e => {
          if (e.key === 'Enter') { e.preventDefault(); add(draft) }
          else if (e.key === 'Backspace' && !draft && value.length) onChange(value.slice(0, -1))
        }}
        onBlur={() => draft.trim() && add(draft)}
      />
    </div>
  )
}

function MissingKey({ what }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-1">
      <span className="badge bg-amber/15 text-amber">Clé manquante</span>
      <Link to="/settings" className="link text-xs py-1">{what || 'Ajouter dans Réglages'}</Link>
    </span>
  )
}

const HEADCOUNTS = [['1-10', '1 à 10'], ['11-50', '11 à 50'], ['51-200', '51 à 200'], ['201-500', '201 à 500'], ['501-1000', '501 à 1 000']]

function LinkedinOptions({ effectif, setEffectif, decideurs, setDecideurs }) {
  const toggle = (id) => setEffectif(effectif.includes(id) ? effectif.filter(x => x !== id) : [...effectif, id])
  return (
    <div className="card2 px-3.5 py-3 space-y-3">
      <div className="space-y-2">
        <p className="text-sm font-bold text-white">LinkedIn : effectif</p>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Effectif des entreprises">
          {HEADCOUNTS.map(([id, label]) => <Choice key={id} active={effectif.includes(id)} onClick={() => toggle(id)}>{label}</Choice>)}
        </div>
        <p className="text-xs text-tx3">Aucune tranche cochée : toutes les tailles d’entreprise.</p>
      </div>
      <label className="flex items-start gap-3 cursor-pointer">
        <input type="checkbox" className="mt-0.5 h-[18px] w-[18px] shrink-0 accent-blue cursor-pointer" checked={decideurs}
          onChange={e => setDecideurs(e.target.checked)} />
        <span className="min-w-0">
          <span className="block text-sm text-tx">Trouver aussi leurs décideurs</span>
          <span className="block text-xs text-tx3 leading-snug">Fondateur, CEO, marketing, communication, partenariats, influence : ajoutés comme contacts de chaque marque.</span>
        </span>
      </label>
      <p className="text-xs text-tx3">Plafonds LinkedIn : environ 80 pages entreprise et 1 000 résultats de recherche par jour (2 500 avec Sales Navigator).</p>
    </div>
  )
}

/** Source TikTok : pays, activité récente, formule de l'engagement et coût. */
function TiktokOptions({ pays, setPays, actif, setActif, budget }) {
  const usd = (n) => `${Number(n || 0).toFixed(2).replace('.', ',')} $`
  return (
    <div className="card2 px-3.5 py-3 space-y-3">
      <div className="space-y-2">
        <p className="text-sm font-bold text-white">TikTok : pays</p>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Pays des créateurs TikTok">
          <Choice active={pays === 'FR'} onClick={() => setPays('FR')}>France seulement</Choice>
          <Choice active={pays === 'all'} onClick={() => setPays('all')}>Tous pays</Choice>
        </div>
        <p className="text-xs text-tx3 leading-snug">France : région du compte, pays de publication des vidéos, langue des légendes et de la bio. Les vidéos sont lues depuis la France.</p>
      </div>
      <div className="space-y-2">
        <p className="text-sm font-bold text-white">TikTok : dernière vidéo il y a moins de</p>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Activité récente">
          {ACTIVE_DAYS.map(([d, label]) => <Choice key={d} active={actif === d} onClick={() => setActif(d)}>{label}</Choice>)}
        </div>
      </div>
      <p className="text-xs text-tx3 leading-relaxed">
        Pour chaque créateur : abonnés, nombre de vidéos, vues moyennes et engagement TikTok, c’est-à-dire la médiane, sur
        ses 8 dernières vidéos, de (j’aime + commentaires + partages) ÷ vues. Email et compte Instagram sont repris de sa bio
        ou de son lien en bio.
      </p>
      <p className="text-xs text-tx3 leading-relaxed">
        Coût : environ 1,50 $ au plus par recherche.
        {budget && <> Aujourd’hui : {usd(budget.spent_today_usd)} dépensés sur un plafond de {usd(budget.daily_budget_usd)} (<Link to="/settings" className="link">Réglages</Link>).</>}
      </p>
    </div>
  )
}

/* ───────── Formulaire ───────── */
function SearchForm({ settings, onCreated }) {
  const [target, setTarget]         = useState('brand')
  const [domaine, setDomaine]       = useState('')
  const [keywords, setKeywords]     = useState([])
  const [draft, setDraft]           = useState('')
  const [ville, setVille]           = useState('')
  const [picked, setPicked]         = useState(null)       // null = pas encore touché : tous les outils disponibles
  const [fmin, setFmin]             = useState(String(SIZES[0].min))
  const [fmax, setFmax]             = useState(String(SIZES[0].max))
  const [maxResults, setMaxResults] = useState('30')
  const [recurrente, setRecurrente] = useState(false)
  const [effectif, setEffectif]     = useState([])         // source LinkedIn : tranches d'effectif
  const [decideurs, setDecideurs]   = useState(true)       // source LinkedIn : chercher aussi les décideurs
  const [platforms, setPlatforms]   = useState(null)       // créateurs : null = pas encore touché
  const [pays, setPays]             = useState('FR')       // TikTok : France seulement ou tous pays
  const [actif, setActif]           = useState(60)         // TikTok : dernière vidéo il y a moins de N jours
  const [tried, setTried]           = useState(false)
  const [sending, setSending]       = useState(false)
  const [error, setError]           = useState('')
  const [done, setDone]             = useState(false)

  const brand = target === 'brand'
  const has = (key) => !key || settings?.integrations?.[key] !== false
  const available = SOURCES.filter(s => has(s.key)).map(s => s.id)
  // LinkedIn n'est jamais coché d'office : il consomme les quotas du compte LinkedIn connecté
  const sources = (picked ?? available.filter(id => id !== 'linkedin')).filter(id => available.includes(id))
  const hikerMissing = !has(HIKER)
  const apifyMissing = !has(APIFY)
  // plateformes cochées : par défaut Instagram, ou TikTok si seule la clé Apify est là
  const creatorSources = (platforms ?? (hikerMissing && !apifyMissing ? ['tiktok'] : ['instagram']))
    .filter(id => has(PLATFORMS.find(x => x.id === id).key))
  const withTiktok = !brand && creatorSources.includes('tiktok')
  const tiktok = settings?.tiktok
  const min = Number(fmin), max = Number(fmax), wanted = Number(maxResults)
  const size = SIZES.find(s => s.min === min && s.max === max)
  const cityUnknown = ville.trim() && !CITIES.some(c => c.toLowerCase() === ville.trim().toLowerCase())

  const problems = []
  if (!domaine) problems.push('Choisis un domaine.')
  if (brand && !sources.length) problems.push('Coche au moins un outil de recherche.')
  if (!brand && !creatorSources.length && !(hikerMissing && apifyMissing)) problems.push('Coche Instagram, TikTok ou les deux.')
  if (!brand) {
    if (!fmin || !fmax || !Number.isInteger(min) || !Number.isInteger(max) || min < 1) problems.push('Indique un minimum et un maximum d’abonnés.')
    else if (min >= max) problems.push('Le minimum d’abonnés doit être inférieur au maximum.')
    else if (max > 50_000_000) problems.push('Le maximum d’abonnés est trop grand.')
  }
  if (!Number.isInteger(wanted) || wanted < 5 || wanted > 200) problems.push('Le nombre de résultats doit être compris entre 5 et 200.')
  const blocked = !brand && hikerMissing && apifyMissing

  const edit = (setter) => (v) => { setter(v); setDone(false); setError('') }
  const toggleSource = (id) => edit(setPicked)(sources.includes(id) ? sources.filter(x => x !== id) : [...sources, id])
  const togglePlatform = (id) => edit(setPlatforms)(creatorSources.includes(id) ? creatorSources.filter(x => x !== id) : [...creatorSources, id])

  async function submit(e) {
    e.preventDefault()
    setTried(true); setDone(false); setError('')
    if (problems.length || blocked || sending) return
    // Un mot-clé tapé mais pas encore validé part quand même
    const kw = [...keywords]
    const pending = draft.trim().slice(0, 40)
    if (pending && kw.length < MAX_KEYWORDS && !kw.some(k => k.toLowerCase() === pending.toLowerCase())) kw.push(pending)
    setSending(true)
    try {
      const created = await api.createSearch({
        target, domaine, keywords: kw, max_results: wanted, recurrente,
        ...(brand ? { ville: ville.trim() || null, sources } : { followers_min: min, followers_max: max, sources: creatorSources }),
        ...(brand && sources.includes('linkedin') ? { options: { effectif, decideurs } } : {}),
        ...(withTiktok ? { options: { pays, actif_jours: actif } } : {}),
      })
      setKeywords(kw); setDraft(''); setTried(false); setDone(true)
      onCreated(created)
    } catch (err) {
      setError(apiError(err))
    } finally {
      setSending(false)
    }
  }

  return (
    <form
      onSubmit={submit} noValidate className="card p-4 sm:p-6 space-y-6"
      // Entrée dans un champ ne lance pas la recherche par accident
      onKeyDown={e => e.key === 'Enter' && e.target.tagName === 'INPUT' && e.preventDefault()}
    >
      <h2 className="text-base font-bold text-white">Nouvelle recherche</h2>

      <Group label="Cible" hint={TARGET_HINT[target]}>
        <Seg value={target} onChange={edit(setTarget)} options={TARGETS} label="Cible de la recherche" className="self-start" />
      </Group>

      <Group
        label="Domaine"
        right={<span className={`text-xs ${tried && !domaine ? 'text-red' : 'text-tx3'}`}>{domaine ? '' : 'Obligatoire · un seul choix'}</span>}
      >
        <DomainPicker value={domaine} onChange={edit(setDomaine)} invalid={tried && !domaine} />
        {domainWarning(domaine) && <Alert tone="warn">{domainWarning(domaine)}</Alert>}
      </Group>

      <Group
        label="Mots-clés"
        right={<span className="text-xs text-tx3 tabular-nums">{keywords.length ? `${keywords.length} / ${MAX_KEYWORDS}` : 'Facultatif'}</span>}
        hint={brand
          ? 'Ils s’ajoutent aux mots-clés du domaine et sont cherchés en premier. Valide avec Entrée ou une virgule.'
          : 'Ils s’ajoutent aux hashtags du domaine et sont explorés en premier. Valide avec Entrée ou une virgule.'}
      >
        <Keywords
          value={keywords} onChange={edit(setKeywords)} draft={draft} setDraft={setDraft}
          placeholder={brand ? 'ex. créateur français, éco-responsable' : 'ex. modeethique, grande taille'}
        />
      </Group>

      {brand ? (
        <>
          <Field label="Ville" hint="Facultatif. Sans ville, la recherche couvre toute la France.">
            <input
              className="input" list="search-cities" value={ville} maxLength={60} autoComplete="off"
              onChange={e => edit(setVille)(e.target.value)} placeholder="ex. Paris, Lyon, Annecy…"
            />
            <datalist id="search-cities">{CITIES.map(c => <option key={c} value={c} />)}</datalist>
          </Field>

          <Group
            label="Outils de recherche"
            hint={sources.length > 1 ? `Le nombre de résultats est partagé entre les ${sources.length} outils cochés.` : null}
          >
            <div className="grid gap-2">
              {SOURCES.map(s => {
                const ok = has(s.key), on = ok && sources.includes(s.id)
                return (
                  <div key={s.id} className={`card2 flex items-start gap-3 px-3.5 py-3 transition-colors ${on ? '!border-blue/50' : ''}`}>
                    <input
                      id={`source-${s.id}`} type="checkbox" className="mt-0.5 h-[18px] w-[18px] shrink-0 accent-blue cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                      checked={on} disabled={!ok} onChange={() => toggleSource(s.id)}
                    />
                    <div className="min-w-0 flex-1">
                      <label htmlFor={`source-${s.id}`} className={`block ${ok ? 'cursor-pointer' : ''}`}>
                        <span className={`block text-sm font-bold ${ok ? 'text-white' : 'text-tx2'}`}>{s.label}</span>
                        <span className="block text-xs text-tx3 leading-snug mt-0.5">{s.hint}</span>
                      </label>
                      {!ok && <div className="mt-1.5">{s.id === 'linkedin'
                        ? <MissingKey what="Connecter Unipile et un compte LinkedIn" />
                        : <MissingKey />}</div>}
                    </div>
                    {!s.key && <span className="badge bg-green/15 text-green shrink-0">Gratuit</span>}
                  </div>
                )
              })}
            </div>
            {sources.includes('linkedin') && (
              <LinkedinOptions effectif={effectif} setEffectif={edit(setEffectif)} decideurs={decideurs} setDecideurs={edit(setDecideurs)} />
            )}
            {ville.trim() && sources.includes('meta_ads') && (
              <p className="text-xs text-tx3">Meta Ad Library ne filtre pas par ville : il cherche dans toute la France.</p>
            )}
            {cityUnknown && sources.includes('registre') && (
              <p className="text-xs text-amber">Le Registre ne filtre que sur les villes proposées : pour « {ville.trim()} », il cherchera dans toute la France.</p>
            )}
          </Group>
        </>
      ) : (
        <>
        <Group label="Plateformes" hint={creatorSources.length > 1 ? 'Le nombre de résultats est partagé entre Instagram et TikTok.' : null}>
          <div className="grid gap-2 sm:grid-cols-2">
            {PLATFORMS.map(x => {
              const ok = has(x.key), on = ok && creatorSources.includes(x.id)
              return (
                <div key={x.id} className={`card2 flex items-start gap-3 px-3.5 py-3 transition-colors ${on ? '!border-blue/50' : ''}`}>
                  <input
                    id={`platform-${x.id}`} type="checkbox" className="mt-0.5 h-[18px] w-[18px] shrink-0 accent-blue cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                    checked={on} disabled={!ok} onChange={() => togglePlatform(x.id)}
                  />
                  <div className="min-w-0 flex-1">
                    <label htmlFor={`platform-${x.id}`} className={`block ${ok ? 'cursor-pointer' : ''}`}>
                      <span className={`block text-sm font-bold ${ok ? 'text-white' : 'text-tx2'}`}>{x.label}</span>
                      <span className="block text-xs text-tx3 leading-snug mt-0.5">{x.hint}</span>
                    </label>
                    {!ok && <div className="mt-1.5"><MissingKey what={x.id === 'tiktok' ? 'Ajouter le jeton Apify dans Réglages' : 'Ajouter la clé HikerAPI dans Réglages'} /></div>}
                  </div>
                </div>
              )
            })}
          </div>
          {withTiktok && (
            <TiktokOptions pays={pays} setPays={edit(setPays)} actif={actif} setActif={edit(setActif)} budget={tiktok} />
          )}
        </Group>
        <Group label="Taille d’audience">
          <div className="flex flex-wrap gap-2" role="group" aria-label="Taille d’audience">
            {SIZES.map(s => (
              <Choice key={s.id} active={size?.id === s.id} onClick={() => { edit(setFmin)(String(s.min)); setFmax(String(s.max)) }}>{s.label}</Choice>
            ))}
          </div>
          <p className="text-xs text-tx3 leading-relaxed">Le cœur de cible Fitted : les micro-influenceurs, de 5 000 à 100 000 abonnés. Tu peux aussi saisir ta propre tranche.</p>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Abonnés min.">
              <input className="input tabular-nums" type="number" inputMode="numeric" min="1" step="500" value={fmin} onChange={e => edit(setFmin)(e.target.value)} />
            </Field>
            <Field label="Abonnés max.">
              <input className="input tabular-nums" type="number" inputMode="numeric" min="1" step="500" value={fmax} onChange={e => edit(setFmax)(e.target.value)} />
            </Field>
          </div>
          {hikerMissing && apifyMissing && (
            <Alert tone="warn">
              La recherche d’influenceurs passe par Instagram (clé HikerAPI) ou TikTok (jeton Apify) : aucun des deux n’est configuré.{' '}
              <Link to="/settings" className="underline font-semibold whitespace-nowrap">Ajouter une clé</Link>
            </Alert>
          )}
        </Group>
        </>
      )}

      <div className="grid gap-5 sm:grid-cols-2 sm:items-start">
        <Field
          label="Résultats visés"
          hint={brand ? 'Entre 5 et 200.' : withTiktok
            ? 'Entre 5 et 200. TikTok analyse au plus 40 profils par recherche, pour borner son coût.'
            : 'Entre 5 et 200. Plus tu en demandes, plus la recherche consomme de crédit HikerAPI.'}
        >
          <input
            className="input tabular-nums" type="number" inputMode="numeric" min="5" max="200" step="5"
            value={maxResults} onChange={e => edit(setMaxResults)(e.target.value)}
          />
        </Field>
        <div className="flex flex-col gap-1.5">
          <span className="label">Répétition</span>
          <label className="flex items-center gap-3 min-h-[46px] cursor-pointer">
            <Switch checked={recurrente} onChange={edit(setRecurrente)} label="Relancer chaque nuit" />
            <span className="text-sm font-semibold text-tx">Relancer chaque nuit</span>
          </label>
          <span className="text-xs text-tx3">Le robot refait cette recherche toutes les nuits pour ramener les nouveaux profils.</span>
        </div>
      </div>

      <div className="space-y-3">
        {tried && problems.length > 0 && (
          <Alert tone="error">{problems.length === 1 ? problems[0] : <ul className="list-disc pl-4 space-y-0.5">{problems.map(p => <li key={p}>{p}</li>)}</ul>}</Alert>
        )}
        {error && <Alert tone="error">Recherche non lancée : {error}</Alert>}
        {done && <Alert tone="success">Recherche lancée. Elle apparaît dans l’historique, tu peux suivre son avancement en direct.</Alert>}
        <button type="submit" className="btn-blue w-full !py-3" disabled={sending || blocked}>
          {sending && <Spinner />}
          {sending ? 'Lancement…' : 'Lancer la recherche'}
        </button>
        {blocked && <p className="text-xs text-tx3 text-center">Bouton désactivé : ajoute d’abord la clé HikerAPI ou le jeton Apify dans Réglages.</p>}
      </div>
    </form>
  )
}

/* ───────── Historique ───────── */
function StatusPill({ status }) {
  const s = SEARCH_STATUS[status] || { label: status, cls: 'bg-white/5 text-tx3' }
  return (
    <span className={`badge shrink-0 ${s.cls}`}>
      {status === 'running' && (
        <span className="relative flex h-2 w-2" aria-hidden="true">
          <span className="absolute inline-flex h-full w-full rounded-full bg-blue-l opacity-75 animate-ping" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-blue-l" />
        </span>
      )}
      {status === 'pending' && <span className="h-2 w-2 rounded-full border border-current" aria-hidden="true" />}
      {s.label}
    </span>
  )
}

function Counter({ label, value, tone }) {
  return (
    <div className="rounded-xl bg-s2 border border-white/8 px-3 py-2.5 min-w-0">
      <p className={`text-xl font-extrabold tracking-tight tabular-nums leading-tight ${tone || 'text-white'}`}>{fmtInt(value)}</p>
      <p className="text-xs text-tx3 leading-snug mt-0.5">{label}</p>
    </div>
  )
}

/** Détail par outil, tel que le robot l'écrit en fin de recherche : { outil: { checked, found, new } | { error } }. */
function sourceRows(s) {
  const d = s.details || {}
  return [...new Set([...(s.sources || []), ...Object.keys(d)])]
    .filter(id => d[id] && typeof d[id] === 'object')
    .map(id => ({ id, label: SOURCE_NAME[id] || id, ...d[id] }))
}

function SearchCard({ s, fresh, onPatched, onDeleted }) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const ref = useRef(null)
  const brand = s.target === 'brand'
  const rows = sourceRows(s)
  const insta = !brand ? s.details?.instagram : null
  const tt = !brand ? s.details?.tiktok : null
  const rowErrors = rows.some(r => r.error)
  const ran = Boolean(s.started_at)
  const what = brand ? 'marques' : 'profils'

  useEffect(() => { if (fresh) ref.current?.scrollIntoView({ behavior: 'smooth', block: 'center' }) }, [fresh])

  async function act(name, fn) {
    setBusy(name); setError('')
    try { await fn() } catch (e) { setError(apiError(e)) } finally { setBusy('') }
  }
  const rerun  = () => act('rerun', async () => onPatched(await api.rerunSearch(s.id)))
  const toggle = (v) => act('night', async () => onPatched(await api.updateSearch(s.id, { recurrente: v })))
  const remove = () => {
    if (!window.confirm('Supprimer cette recherche de l’historique ? Les prospects déjà trouvés restent dans ta base.')) return
    act('delete', async () => { await api.deleteSearch(s.id); onDeleted(s.id) })
  }

  const dates = s.status === 'pending' ? `Demandée ${timeAgo(s.created_at)}${s.finished_at ? ` · dernier passage ${timeAgo(s.finished_at)}` : ''}`
    : s.status === 'running' ? `Démarrée ${timeAgo(s.started_at)} · en cours depuis ${duration(s.started_at)}`
    : `${s.status === 'failed' ? 'Arrêtée' : 'Terminée'} ${timeAgo(s.finished_at || s.created_at)}${s.started_at && s.finished_at ? ` · durée ${duration(s.started_at, s.finished_at)}` : ''}`

  return (
    <article ref={ref} className={`card p-4 sm:p-5 space-y-4 transition-shadow duration-700 ${fresh ? 'ring-2 ring-blue/60' : ''}`}>
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="label mb-1">{TARGET_LABEL[s.target] || s.target}{!brand && s.followers_min != null && ` · ${fmtNum(s.followers_min)}–${fmtNum(s.followers_max)}`}</p>
          <h3 className="text-lg font-extrabold text-white tracking-tight leading-tight break-words">
            {domainLabel(s.domaine)}{s.ville && <span className="text-tx2 font-bold"> · {s.ville}</span>}
          </h3>
        </div>
        <StatusPill status={s.status} />
      </header>

      {(s.keywords?.length > 0 || brand || s.sources?.includes('tiktok')) && (
        <div className="flex flex-wrap gap-1.5">
          {(brand || s.sources?.includes('tiktok')) && s.sources?.map(id => <span key={id} className="chip">{SOURCE_NAME[id] || id}</span>)}
          {s.keywords?.map(k => <span key={k} className="chip !border-blue/30 !text-blue-t max-w-full"><span className="truncate">{k}</span></span>)}
        </div>
      )}

      {s.status === 'pending' && (
        <p className="text-sm text-tx2">
          {ran
            ? 'Nouveau passage demandé : le robot la reprend dès qu’il est disponible. Les chiffres ci-dessous sont ceux du dernier passage.'
            : 'Le robot la prend en charge dès qu’il est disponible.'}
        </p>
      )}

      {s.status === 'running' && (
        <div className="space-y-1.5" aria-label="Avancement">
          <div className="h-1.5 rounded-full bg-white/8 overflow-hidden">
            <div className="h-full rounded-full bg-blue animate-pulse transition-all duration-700" style={{ width: `${Math.max(4, Math.min(100, (s.found_count / s.max_results) * 100))}%` }} />
          </div>
          <p className="text-xs text-tx3 tabular-nums">{fmtInt(s.found_count)} sur {fmtInt(s.max_results)} {what} visés</p>
        </div>
      )}

      {(ran || s.status === 'running') && (
        <div className="grid grid-cols-3 gap-2">
          <Counter label={<><span className="sm:hidden">Vérifiés</span><span className="hidden sm:inline">Profils vérifiés</span></>} value={s.checked_count} />
          <Counter label="Trouvés" value={s.found_count} />
          <Counter label="Nouveaux" value={s.new_count} tone={s.new_count > 0 ? 'text-green' : null} />
        </div>
      )}

      {(brand || rows.length > 1) && (rows.length > 1 || rowErrors) && (
        <ul className="rounded-xl border border-white/8 divide-y divide-white/5 text-sm">
          {rows.map(r => (
            <li key={r.id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 px-3 py-2">
              <span className="font-semibold text-tx">{r.label}</span>
              {r.error
                ? <span className="text-red text-[13px] min-w-0 break-words" title={r.error}>{readableError(r.error)}</span>
                : <span className="text-tx2 tabular-nums text-[13px]">{plural(r.found ?? 0, 'trouvé', 'trouvés')} · {plural(r.new ?? 0, 'nouveau', 'nouveaux')}</span>}
            </li>
          ))}
        </ul>
      )}

      {insta && insta.candidats != null && (
        <p className="text-xs text-tx3 tabular-nums leading-relaxed">
          {plural(insta.candidats, 'compte repéré', 'comptes repérés')}
          {insta.deja_connus != null && ` · ${plural(insta.deja_connus, 'déjà connu', 'déjà connus')}`}
          {insta.appels_api != null && ` · ${plural(insta.appels_api, 'appel', 'appels')} à HikerAPI`}
        </p>
      )}

      {tt && tt.candidats != null && (
        <p className="text-xs text-tx3 tabular-nums leading-relaxed">
          TikTok : {plural(tt.candidats, 'compte repéré', 'comptes repérés')}
          {tt.deja_connus != null && ` · ${plural(tt.deja_connus, 'déjà connu', 'déjà connus')}`}
          {tt.fusionnes > 0 && ` · ${plural(tt.fusionnes, 'fiche Instagram complétée', 'fiches Instagram complétées')}`}
          {tt.resultats_apify != null && ` · ${plural(tt.resultats_apify, 'résultat Apify', 'résultats Apify')}`}
          {tt.cout_usd != null && ` · coût estimé ${Number(tt.cout_usd).toFixed(2).replace('.', ',')} $`}
        </p>
      )}

      {s.error && !rowErrors && (
        <Alert tone={s.status === 'failed' ? 'error' : 'warn'}>
          <span title={s.error}>{s.status === 'failed' ? '' : 'Résultats partiels : '}{readableError(s.error)}</span>
          {mentionsSettings(s.error) && <> <Link to="/settings" className="underline font-semibold whitespace-nowrap">Ouvrir les réglages</Link></>}
        </Alert>
      )}
      {rowErrors && rows.some(r => mentionsSettings(r.error)) && (
        <p className="text-xs text-tx3">Un outil n’a pas pu tourner. <Link to="/settings" className="link">Vérifier les clés dans Réglages</Link></p>
      )}

      {error && <Alert tone="error">{error}</Alert>}

      <footer className="pt-3 border-t border-white/8 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <p className="font-mono text-xs text-tx3">{dates}</p>
          <label className="flex items-center gap-2.5 min-h-[40px] cursor-pointer" title="Le robot refait cette recherche toutes les nuits">
            <span className="text-xs font-semibold text-tx2">Chaque nuit</span>
            <Switch checked={s.recurrente} onChange={toggle} disabled={busy === 'night'} label="Relancer chaque nuit" />
          </label>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {s.found_count > 0 && (
            <Link to={`/prospects?type=${s.target}&search_id=${s.id}`} className="btn-blue btn-sm min-h-[40px] flex-1 sm:flex-none">
              Voir les résultats
            </Link>
          )}
          {!isActive(s) && (
            <button type="button" className="btn-ghost btn-sm min-h-[40px] flex-1 sm:flex-none" onClick={rerun} disabled={Boolean(busy)}>
              {busy === 'rerun' && <Spinner size={12} />}Relancer
            </button>
          )}
          <button
            type="button" className="btn-ghost btn-sm min-h-[40px] sm:ml-auto !border-white/10 !text-tx2 hover:!border-red/40 hover:!text-red" onClick={remove}
            disabled={Boolean(busy) || s.status === 'running'}
          >
            {busy === 'delete' && <Spinner size={12} />}Supprimer
          </button>
        </div>
        {s.status === 'running' && <p className="text-xs text-tx3">Suppression possible une fois la recherche terminée.</p>}
      </footer>
    </article>
  )
}

/* ───────── Page ───────── */
export default function Search() {
  const [searches, setSearches] = useState(null)      // null = premier chargement
  const [settings, setSettings] = useState(null)
  const [error, setError]       = useState('')
  const [freshId, setFreshId]   = useState(null)
  const [, setTick]             = useState(0)
  const last = useRef({ list: '', settings: '', statuses: {} })

  // Rechargements silencieux : l'écran ne change que si les données ont changé.
  const show = useCallback((data) => {
    const sig = JSON.stringify(data)
    if (sig !== last.current.list) { last.current.list = sig; setSearches(data) }
    // Une recherche qui avance ou se termine a créé des prospects : le reste de l'application se met à jour.
    const prev = last.current.statuses
    if (data.some(s => prev[s.id] && prev[s.id] !== `${s.status}/${s.found_count}` && s.found_count > 0)) notifyChanged()
    last.current.statuses = Object.fromEntries(data.map(s => [s.id, `${s.status}/${s.found_count}`]))
  }, [])

  const load = useCallback(async () => {
    try {
      show((await api.searches()).data)
      setError('')
    } catch (e) {
      setError(apiError(e))
    }
  }, [show])

  const loadSettings = useCallback(() => {
    api.settings().then(d => {
      const sig = JSON.stringify([d.integrations, d.worker])
      if (sig !== last.current.settings) { last.current.settings = sig; setSettings(d) }
    }).catch(() => {})       // sans réglages, on considère tous les outils disponibles
  }, [])

  useEffect(() => { load(); loadSettings() }, [load, loadSettings])

  const active = Boolean(searches?.some(isActive))
  useEffect(() => {
    if (!active) return
    const t = setInterval(() => {
      if (document.hidden) return
      load(); loadSettings(); setTick(n => n + 1)      // le compteur rafraîchit les durées affichées
    }, 5000)
    return () => clearInterval(t)
  }, [active, load, loadSettings])

  useEffect(() => {
    if (!freshId) return
    const t = setTimeout(() => setFreshId(null), 4000)
    return () => clearTimeout(t)
  }, [freshId])

  const mutate = (fn) => show(fn(searches || []))
  const onCreated = (row) => { mutate(list => [row, ...list.filter(x => x.id !== row.id)]); setFreshId(row.id) }
  const onPatched = (row) => mutate(list => list.map(x => (x.id === row.id ? row : x)))
  const onDeleted = (id) => { mutate(list => list.filter(x => x.id !== id)); load() }

  const offline = settings?.worker?.online === false
  const waiting = searches?.filter(s => s.status === 'pending').length || 0
  const running = searches?.filter(s => s.status === 'running').length || 0

  return (
    <Page>
      <PageHeader eyebrow="Prospection" title="Recherche">
        <p className="text-sm text-tx2 mt-1.5 max-w-3xl">
          Trouve des marques, des sociétés ou des influenceurs par domaine. Les profils trouvés arrivent dans{' '}
          <Link to="/prospects" className="link">Prospects</Link>.
        </p>
      </PageHeader>

      {offline && (
        <Alert tone="warn">
          <b className="font-bold">Le robot de recherche est hors ligne.</b> Tu peux lancer des recherches : elles resteront en attente et démarreront dès son retour.{' '}
          <span className="opacity-80">{settings.worker.seen_at ? `Vu pour la dernière fois ${timeAgo(settings.worker.seen_at)}.` : 'Il n’a encore jamais été vu en ligne.'}</span>{' '}
          <Link to="/settings" className="underline font-semibold whitespace-nowrap">Voir les réglages</Link>
        </Alert>
      )}

      <div className="grid gap-5 sm:gap-6 xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] xl:items-start">
        <SearchForm settings={settings} onCreated={onCreated} />

        <section className="space-y-3 min-w-0" aria-label="Historique des recherches">
          <div className="flex flex-wrap items-center justify-between gap-2 min-h-[28px]">
            <h2 className="text-base font-bold text-white">Historique</h2>
            {searches?.length > 0 && (
              <p className="font-mono text-xs text-tx3 tabular-nums flex items-center gap-2">
                {active && <span className="text-blue-l"><Spinner size={12} /></span>}
                {active
                  ? [running && `${running} en cours`, waiting && `${waiting} en attente`].filter(Boolean).join(' · ') + ' · mise à jour auto'
                  : plural(searches.length, 'recherche', 'recherches')}
              </p>
            )}
          </div>

          {error && (
            <Alert tone="error">
              {searches ? 'Mise à jour impossible : ' : 'Impossible de charger l’historique : '}{error}{' '}
              <button type="button" className="underline font-semibold" onClick={load}>Réessayer</button>
            </Alert>
          )}

          {searches === null && !error && (
            <div className="card py-14 flex items-center justify-center gap-2.5 text-sm text-tx3"><Spinner /> Chargement de l’historique…</div>
          )}

          {searches?.length === 0 && (
            <div className="card px-5 py-10 text-center space-y-2">
              <p className="text-base font-bold text-white">Aucune recherche pour l’instant</p>
              <p className="text-sm text-tx2 max-w-md mx-auto">
                Choisis une cible et un domaine, puis lance la recherche : le robot parcourt les outils choisis et range les profils trouvés dans Prospects.
              </p>
              <p className="text-sm text-tx3 max-w-md mx-auto">Tu suis son avancement ici, en direct, et tu peux la relancer quand tu veux.</p>
            </div>
          )}

          {searches?.map(s => (
            <SearchCard key={s.id} s={s} fresh={s.id === freshId} onPatched={onPatched} onDeleted={onDeleted} />
          ))}
        </section>
      </div>
    </Page>
  )
}
