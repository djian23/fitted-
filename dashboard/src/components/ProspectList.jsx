import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { CITIES, CLIENT_STATUS, SIZES, SOURCE_LABELS, domainLabel, statusesOf } from '../lib/domains'
import { useProspect } from './prospect-context'
import {
  Alert, DomainChip, Notice, Pagination, ScoreDots, Seg, StatusBadge,
  fmtDate, fmtInt, fmtNum, fmtPct, prospectName, statusLabel, useDebounced, useOnChanged,
} from './ui'
import { ENGAGEMENT_FORMULA, PLATFORMS, isTiktokOnly, tiktokUrl } from '../lib/tiktok.js'

/* Liste de marques / créateurs partagée par les pages Prospects et Clients :
   filtres dans l'URL, chargement, tableau (grand écran) et cartes (mobile). */

export const PER_PAGE = 25

export const WORDS = {
  brand:   { one: 'marque',   many: 'marques',   label: 'Marques' },
  creator: { one: 'créateur', many: 'créateurs', label: 'Influenceurs' },
}
export const countLabel = (kind, n) => `${fmtInt(n)} ${n > 1 ? WORDS[kind].many : WORDS[kind].one}`

// Tris acceptés par l'API pour chaque type
export const SORTS = {
  brand: [
    ['score', 'Meilleur score'], ['recent', 'Plus récents'], ['domaine', 'Domaine'],
    ['nom', 'Nom (A → Z)'], ['followers', 'Abonnés Instagram'],
  ],
  creator: [
    ['score', 'Meilleur score'], ['recent', 'Plus récents'], ['domaine', 'Domaine'],
    ['nom', 'Compte (A → Z)'], ['followers', 'Abonnés'], ['engagement', 'Engagement'],
  ],
}

/** Statuts d'un prospect qui n'est pas encore client. */
export const prospectStatuses = (kind) => statusesOf(kind).filter(s => s !== CLIENT_STATUS[kind])
export const emailOf = (kind, p) => (kind === 'brand' ? p.email_decideur || p.email_contact : p.email)

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const FILTER_KEYS = ['search', 'domaine', 'status', 'has_email', 'score_min', 'ville', 'source', 'taille', 'plateforme', 'search_id']

function readFilters(sp, kind, scope) {
  const get = (k) => sp.get(k) || ''
  return {
    search:    get('search'),
    domaine:   get('domaine'),
    status:    scope === 'prospects' && prospectStatuses(kind).includes(get('status')) ? get('status') : '',
    has_email: get('has_email') === '1',
    score_min: Math.min(100, Math.max(0, parseInt(get('score_min'), 10) || 0)),
    ville:     get('ville'),
    source:    kind === 'brand' ? get('source') : '',
    taille:    kind === 'creator' && SIZES.some(s => s.id === get('taille')) ? get('taille') : '',
    plateforme: kind === 'creator' && PLATFORMS.some(x => x.value && x.value === get('plateforme')) ? get('plateforme') : '',
    search_id: UUID.test(get('search_id')) ? get('search_id') : '',
    sort:      SORTS[kind].some(([v]) => v === get('sort')) ? get('sort') : 'score',
    page:      Math.max(1, parseInt(get('page'), 10) || 1),
  }
}

/**
 * État d'une liste : type (marques / créateurs), filtres lus dans l'URL, résultats, compteurs.
 * scope = 'prospects' | 'clients'
 */
export function useProspectList(scope) {
  const [sp, setSp] = useSearchParams()
  const kind = sp.get('type') === 'creator' ? 'creator' : 'brand'
  const url = sp.toString()
  const f = useMemo(() => readFilters(new URLSearchParams(url), kind, scope), [url, kind, scope])

  /** Modifie des filtres. Revient en page 1 sauf si on change la page elle-même. */
  const set = useCallback((patch, replace = false) => {
    setSp(prev => {
      const next = new URLSearchParams(prev)
      if (!('page' in patch)) next.delete('page')
      for (const [k, v] of Object.entries(patch)) {
        const isDefault = v === '' || v == null || v === false || v === 0 || (k === 'page' && v === 1) || (k === 'sort' && v === 'score')
        if (isDefault) next.delete(k)
        else next.set(k, v === true ? '1' : String(v))
      }
      return next
    }, { replace })
  }, [setSp])

  const setKind = useCallback((k) => {
    setSp(prev => {
      const next = new URLSearchParams(prev)
      if (k === 'creator') next.set('type', 'creator'); else next.delete('type')
      // ce qui n'a pas de sens pour l'autre type est retiré
      for (const key of ['page', 'source', 'taille', 'plateforme', 'search_id']) next.delete(key)
      if (!statusesOf(k).includes(next.get('status'))) next.delete('status')
      if (!SORTS[k].some(([v]) => v === next.get('sort'))) next.delete('sort')
      return next
    })
  }, [setSp])

  const reset = useCallback(() => setSp(kind === 'creator' ? { type: 'creator' } : {}), [setSp, kind])

  // Paramètres envoyés à l'API (liste et export CSV)
  const query = useMemo(() => {
    const size = SIZES.find(s => s.id === f.taille)
    return {
      scope, search: f.search, domaine: f.domaine, status: f.status, has_email: f.has_email,
      score_min: f.score_min || '', ville: f.ville, source: f.source, search_id: f.search_id,
      followers_min: size?.min, followers_max: size?.max, plateforme: f.plateforme,
    }
  }, [f, scope])

  const [result, setResult]   = useState({ kind: null, rows: null, total: 0 })
  const [loading, setLoading] = useState(true)
  const [error, setError]     = useState('')
  const [facets, setFacets]   = useState({ brand: null, creator: null })
  const seq = useRef(0)

  const load = useCallback(() => {
    const id = ++seq.current
    setLoading(true)
    api.prospects(kind, { ...query, sort: f.sort, limit: PER_PAGE, offset: (f.page - 1) * PER_PAGE })
      .then(d => {
        if (id !== seq.current) return
        setError('')
        // page devenue vide (changement de statut, suppression) : on revient à la dernière page
        if (!d.data.length && d.total > 0 && f.page > 1) return set({ page: Math.ceil(d.total / PER_PAGE) }, true)
        setResult({ kind, rows: d.data, total: d.total })
      })
      .catch(e => id === seq.current && setError(e.message))
      .finally(() => id === seq.current && setLoading(false))
  }, [kind, query, f.sort, f.page, set])

  const loadFacets = useCallback(() => {
    Promise.all([api.facets('brand', scope), api.facets('creator', scope)])
      .then(([brand, creator]) => setFacets({ brand, creator }))
      .catch(() => {}) // les compteurs sont un confort : l'erreur utile est celle de la liste
  }, [scope])

  useEffect(() => { load() }, [load])
  useEffect(() => { loadFacets() }, [loadFacets])
  const reload = useCallback(() => { load(); loadFacets() }, [load, loadFacets])
  useOnChanged(reload)

  const current = result.kind === kind
  return {
    scope, kind, f, query, set, setKind, reset, reload,
    rows: current ? result.rows : null,
    total: current ? result.total : 0,
    pages: current ? Math.ceil(result.total / PER_PAGE) : 0,
    loading, error, facets,
    activeCount: FILTER_KEYS.filter(k => f[k]).length,
  }
}

/* ───────── Icônes (trait 2) ───────── */
const Svg = ({ size = 14, children, ...p }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...p}>{children}</svg>
)
const IconSearch   = (p) => <Svg {...p}><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></Svg>
const IconInsta    = (p) => <Svg {...p}><rect x="3" y="3" width="18" height="18" rx="5" /><circle cx="12" cy="12" r="4" /><path d="M17.5 6.5h.01" /></Svg>
const IconStar     = (p) => <Svg {...p}><path d="m12 3 2.7 5.6 6.1.8-4.5 4.3 1.1 6.1L12 16.9l-5.4 2.9 1.1-6.1-4.5-4.3 6.1-.8z" /></Svg>
const IconVerified = (p) => <Svg {...p}><circle cx="12" cy="12" r="9" /><path d="m8.5 12.5 2.5 2.5 4.5-5" /></Svg>
const IconClose    = (p) => <Svg {...p}><path d="M18 6 6 18M6 6l12 12" /></Svg>
const IconSliders  = (p) => <Svg {...p}><path d="M4 6h10M18 6h2M4 12h2M10 12h10M4 18h8M16 18h4" /><circle cx="16" cy="6" r="2" /><circle cx="8" cy="12" r="2" /><circle cx="14" cy="18" r="2" /></Svg>
const IconSort     = (p) => <Svg {...p}><path d="M12 5v14M6 13l6 6 6-6" /></Svg>
const IconTiktok   = (p) => <Svg {...p}><path d="M14 3v11.5a3.5 3.5 0 1 1-3.5-3.5" /><path d="M14 3c.4 2.6 2.4 4.6 5 5" /></Svg>

/* ───────── Sélecteur Marques / Influenceurs ───────── */
export function KindSeg({ list }) {
  const option = (k) => [k, (
    <>
      {WORDS[k].label}
      {list.facets[k] && <span className="ml-1.5 font-mono text-xs font-medium tabular-nums opacity-60">{fmtInt(list.facets[k].total)}</span>}
    </>
  )]
  return (
    <Seg
      label="Marques ou influenceurs" value={list.kind} onChange={list.setKind}
      options={[option('brand'), option('creator')]}
      className="w-full sm:w-auto [&>button]:flex-1 sm:[&>button]:flex-none"
    />
  )
}

/* ───────── Filtres ───────── */
function Select({ label, value, onChange, children, className = '' }) {
  return (
    <select
      aria-label={label} value={value} onChange={e => onChange(e.target.value)}
      className={`select ${value ? '!border-blue/50 !text-white' : ''} ${className}`}
    >{children}</select>
  )
}

/** Recherche texte : écrit dans l'URL après une courte pause de frappe. */
function SearchBox({ value, onChange, placeholder }) {
  const [text, setText] = useState(value)
  const debounced = useDebounced(text, 350)
  const sent = useRef(value)

  // l'URL a changé ailleurs (retour arrière, réinitialisation) : on suit
  useEffect(() => {
    if (value !== sent.current) { sent.current = value; setText(value) }
  }, [value])
  useEffect(() => {
    const v = debounced.trim()
    if (v !== sent.current) { sent.current = v; onChange(v) }
  }, [debounced]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="relative w-full sm:w-auto sm:flex-1 sm:min-w-[200px]">
      <IconSearch size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-tx3 pointer-events-none" />
      <input
        type="search" className="input !pl-9 !pr-9 [&::-webkit-search-cancel-button]:hidden" placeholder={placeholder} aria-label="Rechercher"
        value={text} onChange={e => setText(e.target.value)}
      />
      {text && (
        <button type="button" onClick={() => setText('')} className="absolute right-1 top-1/2 -translate-y-1/2 p-2 text-tx3 hover:text-white" aria-label="Effacer la recherche">
          <IconClose />
        </button>
      )}
    </div>
  )
}

function Toggle({ pressed, onChange, children }) {
  return (
    <button
      type="button" aria-pressed={pressed} onClick={() => onChange(!pressed)}
      className={`inline-flex items-center gap-2 rounded-xl border px-3 py-2.5 text-sm font-semibold whitespace-nowrap transition-colors ${
        pressed ? 'border-blue/60 bg-blue/15 text-white' : 'border-white/10 bg-s2 text-tx2 hover:text-white hover:border-white/20'}`}
    >
      <span className={`flex h-4 w-4 items-center justify-center rounded-[5px] border ${pressed ? 'border-blue bg-blue' : 'border-white/25'}`}>
        {pressed && <Svg size={10} strokeWidth="3.5"><path d="m5 12.5 4.5 4.5L19 7.5" /></Svg>}
      </span>
      {children}
    </button>
  )
}

/** Options « Domaine » avec le nombre de fiches de chaque domaine. */
function DomainOptions({ list }) {
  const domains = list.facets[list.kind]?.domaines || []
  const missing = list.f.domaine && !domains.some(d => d.value === list.f.domaine)
  return (
    <>
      <option value="">Tous les domaines</option>
      {domains.map(d => <option key={d.value} value={d.value}>{domainLabel(d.value)} ({d.count})</option>)}
      {missing && <option value={list.f.domaine}>{domainLabel(list.f.domaine)} (0)</option>}
    </>
  )
}

/** Barre de filtres. simple = version courte de la page Clients (recherche, domaine, tri). */
export function Filters({ list, simple = false }) {
  const { kind, f, set, facets, activeCount } = list
  const [open, setOpen] = useState(false)
  const statusCount = (s) => facets[kind]?.statuses.find(x => x.value === s)?.count || 0
  const hidden = activeCount - (f.search ? 1 : 0) - (f.has_email ? 1 : 0) - (f.search_id ? 1 : 0)

  const search = (
    <SearchBox
      value={f.search} onChange={v => set({ search: v }, true)}
      placeholder={kind === 'brand' ? 'Nom, site, email, ville…' : 'Compte, nom, bio, ville…'}
    />
  )
  const domain = <Select label="Domaine" value={f.domaine} onChange={v => set({ domaine: v })}><DomainOptions list={list} /></Select>
  const sort = (
    <Select label="Trier par" value={f.sort === 'score' ? '' : f.sort} onChange={v => set({ sort: v || 'score' })}>
      {SORTS[kind].map(([v, l]) => <option key={v} value={v === 'score' ? '' : v}>Tri : {l.toLowerCase()}</option>)}
    </Select>
  )

  if (simple) {
    return (
      <div className="card p-3 sm:p-4 flex flex-wrap gap-2">
        {search}
        <div className="grid grid-cols-1 min-[480px]:grid-cols-2 gap-2 w-full sm:w-auto sm:grid-cols-[185px_185px]">{domain}{sort}</div>
        {activeCount > 0 && <button type="button" className="btn-ghost w-full sm:w-auto" onClick={list.reset}>Réinitialiser</button>}
      </div>
    )
  }

  return (
    <div className="card p-3 sm:p-4 space-y-2">
      <div className="flex flex-wrap gap-2">
        {search}
        <Toggle pressed={f.has_email} onChange={v => set({ has_email: v })}>Avec email</Toggle>
        <button type="button" className="btn-ghost sm:hidden !font-semibold" aria-expanded={open} onClick={() => setOpen(o => !o)}>
          <IconSliders size={16} /> Filtres{hidden > 0 && <span className="font-mono text-xs px-1.5 rounded-full bg-blue text-white tabular-nums">{hidden}</span>}
        </button>
        {activeCount > 0 && <button type="button" className="btn-ghost ml-auto sm:ml-0" onClick={list.reset}>Réinitialiser</button>}
      </div>

      <div className={`${open ? 'grid' : 'hidden'} sm:grid grid-cols-1 min-[480px]:grid-cols-2 ${kind === 'creator' ? 'lg:grid-cols-4 min-[1440px]:grid-cols-7' : 'lg:grid-cols-3 min-[1440px]:grid-cols-6'} gap-2`}>
        {domain}
        <Select label="Statut" value={f.status} onChange={v => set({ status: v })}>
          <option value="">Tous les statuts</option>
          {prospectStatuses(kind).map(s => <option key={s} value={s}>{statusLabel(s)} ({statusCount(s)})</option>)}
        </Select>
        <Select label="Ville" value={f.ville} onChange={v => set({ ville: v })}>
          <option value="">Toutes les villes</option>
          {[...new Set([...CITIES, f.ville].filter(Boolean))].map(c => <option key={c} value={c}>{c}</option>)}
        </Select>
        {kind === 'brand' ? (
          <Select label="Source" value={f.source} onChange={v => set({ source: v })}>
            <option value="">Toutes les sources</option>
            {['instagram', 'linkedin', 'google_maps', 'meta_ads', 'registre', 'formulaire', 'manuel'].map(s => <option key={s} value={s}>{SOURCE_LABELS[s]}</option>)}
          </Select>
        ) : (
          <>
            <Select label="Plateforme" value={f.plateforme} onChange={v => set({ plateforme: v })}>
              {PLATFORMS.map(x => <option key={x.value} value={x.value}>{x.label}{x.value && facets.creator?.plateformes?.[x.value] != null ? ` (${facets.creator.plateformes[x.value]})` : ''}</option>)}
            </Select>
            <Select label="Taille d’audience" value={f.taille} onChange={v => set({ taille: v })}>
              <option value="">Toutes les tailles</option>
              {SIZES.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}
            </Select>
          </>
        )}
        <Select label="Score minimum" value={f.score_min || ''} onChange={v => set({ score_min: Number(v) })}>
          <option value="">Tous les scores</option>
          {[40, 50, 60, 70, 80, 90].map(n => <option key={n} value={n}>Score {n} et plus</option>)}
        </Select>
        {sort}
      </div>
    </div>
  )
}

/* ───────── Briques d'affichage ───────── */
const Dot = () => <span className="text-tx3" aria-hidden="true"> · </span>
const NoEmail = () => <span className="text-tx3">pas d’email</span>

/** Nom cliquable : ouvre la fiche. */
function NameButton({ kind, p, className = '' }) {
  const { open } = useProspect()
  return (
    <button
      type="button" onClick={() => open(kind, p.id)} title="Ouvrir la fiche"
      className={`text-left font-bold text-white hover:text-blue-t hover:underline underline-offset-2 [overflow-wrap:anywhere] ${className}`}
    >{prospectName(kind, p)}</button>
  )
}

const SiteLink = ({ domaine }) => <a href={`https://${domaine}`} target="_blank" rel="noopener noreferrer" className="link font-semibold [overflow-wrap:anywhere]">{domaine}</a>
const MailLink = ({ email, className = 'block truncate' }) => <a href={`mailto:${email}`} className={`link ${className}`} title={email}>{email}</a>
const TelLink = ({ tel }) => <a href={`tel:${tel.replace(/[^\d+]/g, '')}`} className="link whitespace-nowrap tabular-nums">{tel}</a>
const InstaLink = ({ handle, className = '[overflow-wrap:anywhere]' }) => <a href={`https://instagram.com/${handle}`} target="_blank" rel="noreferrer" className={`link ${className}`} title={`@${handle}`}>@{handle}</a>

function InSequence() {
  return <span className="badge whitespace-nowrap bg-blue/15 text-blue-t"><span className="h-1.5 w-1.5 rounded-full bg-blue-l" />En séquence</span>
}

const Tag = ({ children, tone }) => (
  <span className={`badge !px-2 ${tone === 'blue' ? 'bg-blue/15 text-blue-t' : 'bg-white/5 text-tx2'}`}>{children}</span>
)

function GoogleNote({ p }) {
  if (p.note_google == null) return null
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap tabular-nums" title="Note Google">
      <IconStar size={12} className="text-amber" />
      <span className="text-tx">{Number(p.note_google).toLocaleString('fr-FR')}</span>
      {p.avis_google != null && <span className="text-tx3">({fmtInt(p.avis_google)} avis)</span>}
    </span>
  )
}

// 1 250 000 → « 1,25 M€ »
function euros(n) {
  n = Number(n)
  if (n >= 1_000_000) return `${(n / 1_000_000).toLocaleString('fr-FR', { maximumFractionDigits: 2 })} M€`
  return n >= 1_000 ? `${Math.round(n / 1_000).toLocaleString('fr-FR')} k€` : `${n.toLocaleString('fr-FR')} €`
}
const hasSignals = (p) => Boolean(p.est_ecommerce || p.a_pub_meta || p.note_google != null || p.chiffre_affaires || p.effectif || p.tiktok_handle)

/** Signaux d'une marque : boutique en ligne, publicité Meta, taille, TikTok, note Google. */
function BrandSignals({ p }) {
  if (!hasSignals(p)) return <span className="text-tx3">—</span>
  return (
    <span className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs">
      {p.est_ecommerce && <Tag>{p.plateforme && p.plateforme !== 'WordPress' ? p.plateforme : 'E-commerce'}</Tag>}
      {p.a_pub_meta && <Tag tone="blue">Pub Meta{p.nb_pubs_meta > 1 ? ` · ${p.nb_pubs_meta}` : ''}</Tag>}
      {p.chiffre_affaires ? <Tag>CA {euros(p.chiffre_affaires)}</Tag> : p.effectif ? <Tag>{p.effectif}</Tag> : null}
      {p.tiktok_handle && <Tag>TikTok</Tag>}
      <GoogleNote p={p} />
    </span>
  )
}

/** Rythme de publication d'un créateur ; signale un compte qui ne publie plus. */
function Activity({ p }) {
  if (p.posts_par_semaine == null && !p.dernier_post_at) return null
  const idle = p.dernier_post_at && Date.now() - new Date(p.dernier_post_at) > 45 * 86_400_000
  if (idle) return <span className="text-amber">Inactif depuis {fmtDate(p.dernier_post_at)}</span>
  return p.posts_par_semaine != null
    ? <span className="tabular-nums">{Number(p.posts_par_semaine).toLocaleString('fr-FR')} publi. / sem.</span>
    : null
}

/** Chiffres d'audience affichés : Instagram, ou TikTok pour un créateur TikTok sans Instagram. */
function audience(p) {
  if (isTiktokOnly(p)) {
    return { followers: p.tiktok_followers, engagement: p.tiktok_engagement, views: p.tiktok_avg_views, tiktok: true }
  }
  return { followers: p.followers, engagement: p.engagement_rate, views: p.avg_views, tiktok: false }
}

/** Activité TikTok : dernière vidéo, ou alerte si plus de 60 jours. */
function TiktokActivity({ p }) {
  if (!p.tiktok_last_post_at) return null
  const idle = Date.now() - new Date(p.tiktok_last_post_at) > 60 * 86_400_000
  return idle ? <span className="text-amber">Inactif depuis {fmtDate(p.tiktok_last_post_at)}</span>
    : <span>Dernière vidéo {fmtDate(p.tiktok_last_post_at)}</span>
}

const decideur = (p) => [p.prenom_decideur, p.nom_decideur].filter(Boolean).join(' ')
const partners = (p) => (p.marques_partenaires || []).join(', ')

function CreatorHandle({ p, className }) {
  return (
    <span className="inline-flex items-center gap-1.5 min-w-0">
      <NameButton kind="creator" p={p} className={className} />
      {p.est_verifie && <span className="text-blue-l shrink-0" title="Compte vérifié"><IconVerified /><span className="sr-only">Compte vérifié</span></span>}
      {p.instagram_handle && (
        <a
          href={`https://instagram.com/${p.instagram_handle}`} target="_blank" rel="noreferrer"
          className="shrink-0 p-2 -m-2 text-tx3 hover:text-white" title="Voir le compte Instagram" aria-label={`Voir le compte Instagram de @${p.instagram_handle}`}
        ><IconInsta /></a>
      )}
      {p.tiktok_handle && (
        <a
          href={tiktokUrl(p)} target="_blank" rel="noreferrer"
          className="shrink-0 p-2 -m-2 text-tx3 hover:text-white" title="Voir le compte TikTok" aria-label={`Voir le compte TikTok de @${p.tiktok_handle}`}
        ><IconTiktok /></a>
      )}
    </span>
  )
}

function MatchLink({ kind, p, className = 'btn-ghost btn-sm' }) {
  return (
    <Link to={`/matching?${kind === 'brand' ? 'brand_id' : 'creator_id'}=${p.id}`} className={className}>
      {kind === 'brand' ? 'Trouver des créateurs' : 'Trouver des marques'}
    </Link>
  )
}

function Checkbox({ checked, onChange, label, className = '' }) {
  return (
    <label className={`inline-flex cursor-pointer items-center justify-center p-3 -m-3 ${className}`}>
      <input type="checkbox" className="h-4 w-4 cursor-pointer accent-[#2E44FF] [color-scheme:dark]" checked={checked} onChange={e => onChange(e.target.checked)} aria-label={label} />
    </label>
  )
}

/* ───────── Tableau (à partir de lg) ─────────
   Les colonnes arrivent quand l'écran s'élargit. Tant qu'une colonne n'a pas la place,
   son contenu est replié sous le nom (ou sous le statut) : aucune info ne disparaît. */
const TD = 'table-td !px-2.5 xl:!px-3 first:!pl-4 xl:first:!pl-4 last:!pr-4 xl:last:!pr-4 align-top'
const TH = 'table-th !px-2.5 xl:!px-3 first:!pl-4 xl:first:!pl-4 last:!pr-4 xl:last:!pr-4'
const COL = {
  x1: ['hidden min-[1360px]:table-cell', 'min-[1360px]:hidden'], // [la colonne, son repli]
  x2: ['hidden min-[1440px]:table-cell', 'min-[1440px]:hidden'],
  x3: ['hidden min-[1600px]:table-cell', 'min-[1600px]:hidden'],
}
const SUB = 'mt-0.5 text-xs text-tx3'

function Th({ list, sort, children, className = '' }) {
  if (!sort) return <th className={`${TH} ${className}`}>{children}</th>
  const active = list.f.sort === sort
  return (
    <th className={`${TH} ${className}`}>
      <button
        type="button" onClick={() => list.set({ sort })} title="Trier par cette colonne"
        className={`inline-flex items-center gap-1 font-mono uppercase tracking-widest hover:text-white ${active ? 'text-white' : ''}`}
      >
        {children}{active && <IconSort size={11} className="text-blue-l" />}
      </button>
    </th>
  )
}

/** Statut, « en séquence », et le score tant que sa colonne est repliée. */
function StatusCell({ p }) {
  return (
    <td className={TD}>
      <StatusBadge status={p.status} />
      {p.in_sequence && <div className="mt-1.5"><InSequence /></div>}
      <div className={`mt-2 ${COL.x1[1]}`}><ScoreDots score={p.score} /></div>
    </td>
  )
}
const ScoreCell = ({ p }) => <td className={`${TD} ${COL.x1[0]}`}><div className="pt-1.5"><ScoreDots score={p.score} /></div></td>
const DateCell = ({ p }) => <td className={`${TD} ${COL.x3[0]} whitespace-nowrap font-mono text-xs text-tx3 tabular-nums`}>{fmtDate(p.created_at)}</td>

function BrandRow({ p, client }) {
  const email = emailOf('brand', p)
  const who = decideur(p)
  const source = SOURCE_LABELS[p.source] || p.source
  const signals = hasSignals(p)
  return (
    <>
      <td className={`${TD} min-w-[180px] max-w-[280px]`}>
        <NameButton kind="brand" p={p} />
        {p.domaine && <div className="mt-0.5 text-[13px] leading-snug"><SiteLink domaine={p.domaine} /></div>}
        {p.ville && <div className={SUB}>{p.ville}</div>}
        {p.instagram_handle && (
          <div className={`mt-1 text-xs ${COL.x1[1]}`}>
            <InstaLink handle={p.instagram_handle} />
            {p.instagram_followers != null && <span className="text-tx3 tabular-nums"> · {fmtNum(p.instagram_followers)} abonnés</span>}
          </div>
        )}
        {!client && signals && <div className={`mt-1.5 ${COL.x2[1]}`}><BrandSignals p={p} /></div>}
        <div className={`${SUB} !mt-1 ${COL.x3[1]}`}>
          {!client && source && <>{source}<Dot /></>}<span className="whitespace-nowrap">{client ? 'ajoutée le ' : ''}{fmtDate(p.created_at)}</span>
        </div>
      </td>
      <td className={TD}>
        <DomainChip slug={p.secteur} />
        {p.categorie && <div className={`${SUB} !mt-1`}>{p.categorie}</div>}
      </td>
      <td className={`${TD} max-w-[190px] min-[1360px]:max-w-[230px]`}>
        <div className="truncate text-tx">{email ? <MailLink email={email} /> : <NoEmail />}</div>
        {(who || p.telephone) && (
          <div className={SUB}>{who}{who && p.telephone && <Dot />}{p.telephone && <TelLink tel={p.telephone} />}</div>
        )}
      </td>
      <td className={`${TD} ${COL.x1[0]}`}>
        {p.instagram_handle ? (
          <>
            <InstaLink handle={p.instagram_handle} className="block max-w-[140px] truncate" />
            {p.instagram_followers != null && <div className={`${SUB} whitespace-nowrap tabular-nums`}>{fmtNum(p.instagram_followers)} abonnés</div>}
          </>
        ) : <span className="text-tx3">—</span>}
      </td>
      {client ? (
        <>
          <DateCell p={p} />
          <td className={`${TD} text-right`}><MatchLink kind="brand" p={p} /></td>
        </>
      ) : (
        <>
          <td className={`${TD} ${COL.x2[0]} max-w-[200px]`}><BrandSignals p={p} /></td>
          <ScoreCell p={p} />
          <StatusCell p={p} />
          <td className={`${TD} ${COL.x3[0]}`}>
            <div className="whitespace-nowrap">{source || '—'}</div>
            <div className={`${SUB} whitespace-nowrap font-mono tabular-nums`}>{fmtDate(p.created_at)}</div>
          </td>
        </>
      )}
    </>
  )
}

function CreatorRow({ p, client }) {
  const count = p.partenariats_count || 0
  const a = audience(p)
  return (
    <>
      <td className={`${TD} min-w-[165px] xl:min-w-[200px] max-w-[280px]`}>
        <CreatorHandle p={p} />
        <div className={SUB}>{p.nom}{p.nom && p.ville && <Dot />}{p.ville}</div>
        <div className={`mt-1 truncate text-xs ${COL.x1[1]}`}>{p.email ? <MailLink email={p.email} /> : <NoEmail />}</div>
        <div className={`${SUB} ${COL.x2[1]}`}>
          {count > 0 ? <>{count} partenariat{count > 1 ? 's' : ''}{partners(p) && ` : ${partners(p)}`}</> : 'Aucun partenariat repéré'}
        </div>
      </td>
      <td className={`${TD} text-right font-mono tabular-nums text-tx`}>
        {fmtNum(a.followers)}
        {a.tiktok && <div className={`${SUB} font-sans`}>TikTok</div>}
        {!a.tiktok && p.tiktok_followers != null && <div className={`${SUB} whitespace-nowrap`}>TikTok {fmtNum(p.tiktok_followers)}</div>}
      </td>
      <td className={`${TD} whitespace-nowrap tabular-nums`}>
        <span className="font-mono text-tx" title={a.tiktok ? ENGAGEMENT_FORMULA : undefined}>{fmtPct(a.engagement)}</span>
        {a.views != null && <div className={SUB}>{fmtNum(a.views)} vues moy.</div>}
        {!a.tiktok && p.tiktok_engagement != null && <div className={SUB} title={ENGAGEMENT_FORMULA}>TikTok {fmtPct(p.tiktok_engagement)}</div>}
        <div className={`${SUB} ${a.tiktok ? 'whitespace-normal max-w-[8.5rem]' : ''}`}>{a.tiktok ? <TiktokActivity p={p} /> : <Activity p={p} />}</div>
      </td>
      <td className={TD}>
        <DomainChip slug={p.niche} />
        {p.source_tag && <div className={`${SUB} !mt-1 font-mono [overflow-wrap:anywhere]`} title="Hashtag d’origine">{p.source_tag}</div>}
      </td>
      <td className={`${TD} ${COL.x1[0]} max-w-[190px] min-[1680px]:max-w-[240px]`}>
        <div className="truncate text-tx">{p.email ? <MailLink email={p.email} /> : <NoEmail />}</div>
      </td>
      <td className={`${TD} ${COL.x2[0]} max-w-[190px]`}>
        {count > 0 ? (
          <>
            <span className="font-mono tabular-nums text-tx">{count}</span>
            {partners(p) && <div className={`${SUB} [overflow-wrap:anywhere]`}>{partners(p)}</div>}
          </>
        ) : <span className="text-tx3">Aucun</span>}
      </td>
      {client ? (
        <td className={`${TD} text-right`}><MatchLink kind="creator" p={p} /></td>
      ) : (
        <>
          <ScoreCell p={p} />
          <StatusCell p={p} />
          <DateCell p={p} />
        </>
      )}
    </>
  )
}

function Table({ list, rows, client, selection, groups }) {
  const { kind } = list
  const Row = kind === 'brand' ? BrandRow : CreatorRow
  const allChecked = selection && rows.every(p => selection.ids.has(p.id))
  return (
    <div className="hidden lg:block card overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr>
              {selection && (
                <th className={`${TH} w-10`}>
                  <Checkbox checked={allChecked} onChange={on => selection.setMany(rows.map(p => p.id), on)} label="Tout sélectionner sur cette page" />
                </th>
              )}
              {kind === 'brand' ? (
                <>
                  <Th list={list} sort="nom">Marque</Th>
                  <Th list={list} sort="domaine">Domaine</Th>
                  <Th list={list}>Contact</Th>
                  <Th list={list} sort="followers" className={COL.x1[0]}>Instagram</Th>
                  {client ? (
                    <>
                      <Th list={list} sort="recent" className={COL.x3[0]}>Ajoutée</Th>
                      <Th list={list}><span className="sr-only">Actions</span></Th>
                    </>
                  ) : (
                    <>
                      <Th list={list} className={COL.x2[0]}>Signaux</Th>
                      <Th list={list} sort="score" className={COL.x1[0]}>Score</Th>
                      <Th list={list}>Statut</Th>
                      <Th list={list} sort="recent" className={COL.x3[0]}>Origine</Th>
                    </>
                  )}
                </>
              ) : (
                <>
                  <Th list={list} sort="nom">Créateur</Th>
                  <Th list={list} sort="followers" className="text-right">Abonnés</Th>
                  <Th list={list} sort="engagement">Engagement</Th>
                  <Th list={list} sort="domaine">Domaine</Th>
                  <Th list={list} className={COL.x1[0]}>Email</Th>
                  <Th list={list} className={COL.x2[0]}>Partenariats</Th>
                  {client ? <Th list={list}><span className="sr-only">Actions</span></Th> : (
                    <>
                      <Th list={list} sort="score" className={COL.x1[0]}>Score</Th>
                      <Th list={list}>Statut</Th>
                      <Th list={list} sort="recent" className={COL.x3[0]}>Ajouté</Th>
                    </>
                  )}
                </>
              )}
            </tr>
          </thead>
          <tbody className="[&>tr:last-child>td]:border-b-0">
            {rows.map((p, i) => {
              const checked = selection?.ids.has(p.id)
              return (
                <Fragment key={p.id}>
                  {groups[i] && (
                    <tr><td colSpan={12} className="border-b border-white/5 bg-white/[0.03] px-4 py-2 label !text-tx2">{groups[i]}</td></tr>
                  )}
                  <tr className={`transition-colors ${checked ? 'bg-blue/[0.07]' : 'hover:bg-white/[0.025]'}`}>
                    {selection && (
                      <td className={`${TD} w-10`}>
                        <Checkbox checked={checked} onChange={() => selection.toggle(p.id)} label={`Sélectionner ${prospectName(kind, p)}`} />
                      </td>
                    )}
                    <Row p={p} client={client} />
                  </tr>
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

/* ───────── Cartes (mobile et tablette, une colonne) ───────── */
function Info({ label, children }) {
  return (
    <div className="flex gap-3">
      <dt className="label !text-[10px] w-[98px] shrink-0 pt-[3px]">{label}</dt>
      <dd className="min-w-0 flex-1 text-tx2 [overflow-wrap:anywhere]">{children}</dd>
    </div>
  )
}

function Stat({ value, label }) {
  return (
    <div className="min-w-0 rounded-xl bg-white/[0.04] px-2.5 py-2">
      <div className="font-mono text-sm font-bold text-white tabular-nums">{value}</div>
      <div className="text-[11px] leading-tight text-tx3">{label}</div>
    </div>
  )
}

function Card({ kind, p, client, selection }) {
  const checked = selection?.ids.has(p.id)
  const brand = kind === 'brand'
  const email = emailOf(kind, p)
  const who = brand ? decideur(p) : ''
  const count = p.partenariats_count || 0
  const a = audience(p)
  return (
    <li className={`card p-4 ${checked ? '!border-blue/60 bg-blue/[0.06]' : ''}`}>
      <div className="flex items-start gap-3">
        {selection && (
          <Checkbox className="mt-1 shrink-0" checked={checked} onChange={() => selection.toggle(p.id)} label={`Sélectionner ${prospectName(kind, p)}`} />
        )}
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-3">
            {brand ? <NameButton kind="brand" p={p} className="py-2 -my-2" /> : <CreatorHandle p={p} className="py-2 -my-2" />}
            {!client && <span className="shrink-0 pt-2"><ScoreDots score={p.score} /></span>}
          </div>
          <p className="mt-0.5 text-[13px] text-tx3">
            {brand
              ? <>{p.domaine && <span className="text-[14px]"><SiteLink domaine={p.domaine} /></span>}{p.domaine && p.ville && <Dot />}{p.ville}</>
              : <>{p.nom}{p.nom && p.ville && <Dot />}{p.ville}</>}
          </p>
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
            <DomainChip slug={brand ? p.secteur : p.niche} />
            {!client && <StatusBadge status={p.status} />}
            {!client && p.in_sequence && <InSequence />}
          </div>
        </div>
      </div>

      {!brand && (
        <div className="mt-3 grid grid-cols-3 gap-2">
          <Stat value={fmtNum(a.followers)} label={a.tiktok ? 'abonnés TikTok' : 'abonnés'} />
          <Stat value={fmtPct(a.engagement)} label={a.tiktok ? 'engag. TikTok' : 'engagement'} />
          <Stat value={fmtNum(a.views)} label="vues moy." />
        </div>
      )}

      <dl className="mt-3 space-y-1.5 border-t border-white/8 pt-3 text-[13px]">
        <Info label="Email">{email ? <MailLink email={email} className="[overflow-wrap:anywhere]" /> : <NoEmail />}</Info>
        {brand ? (
          <>
            {(who || p.telephone) && (
              <Info label="Contact">
                {who}{who && p.telephone && <Dot />}
                {p.telephone && <TelLink tel={p.telephone} />}
              </Info>
            )}
            {p.instagram_handle && (
              <Info label="Instagram">
                <InstaLink handle={p.instagram_handle} />
                {p.instagram_followers != null && <span className="tabular-nums"><Dot />{fmtNum(p.instagram_followers)} abonnés</span>}
              </Info>
            )}
            {p.categorie && <Info label="Catégorie">{p.categorie}</Info>}
            {!client && hasSignals(p) && <Info label="Signaux"><BrandSignals p={p} /></Info>}
            <Info label={client ? 'Ajoutée' : 'Origine'}>
              {!client && <>{SOURCE_LABELS[p.source] || p.source || 'Inconnue'}<Dot /></>}
              <span className="font-mono text-xs tabular-nums whitespace-nowrap">{fmtDate(p.created_at)}</span>
            </Info>
          </>
        ) : (
          <>
            <Info label="Partenariats">
              {count > 0 ? <><span className="font-mono tabular-nums text-tx">{count}</span>{partners(p) && <><Dot />{partners(p)}</>}</> : <span className="text-tx3">Aucun repéré</span>}
            </Info>
            {(p.posts_par_semaine != null || p.dernier_post_at) && <Info label="Activité"><Activity p={p} /></Info>}
            {a.tiktok && p.tiktok_last_post_at && <Info label="Activité"><TiktokActivity p={p} /></Info>}
            {p.tiktok_handle && (
              <Info label="TikTok">
                <a href={tiktokUrl(p)} target="_blank" rel="noreferrer" className="link">@{p.tiktok_handle}</a>
                {!a.tiktok && p.tiktok_followers != null && <span className="tabular-nums"><Dot />{fmtNum(p.tiktok_followers)} abonnés</span>}
                {!a.tiktok && p.tiktok_engagement != null && <span className="tabular-nums"><Dot />{fmtPct(p.tiktok_engagement)}</span>}
              </Info>
            )}
            {p.source_tag && <Info label="Hashtag"><span className="font-mono text-xs">{p.source_tag}</span></Info>}
          </>
        )}
      </dl>

      {client && <MatchLink kind={kind} p={p} className="btn-ghost w-full mt-3.5" />}
    </li>
  )
}

/* ───────── Liste complète : états, résumé, tableau + cartes, pagination ───────── */
/**
 * selection = { ids: Set, toggle(id), setMany(ids, on) } pour activer les cases à cocher.
 * client = affichage simplifié de la page Clients. empty = contenu de l'état vide (sans filtre actif).
 * chips = puces affichées à côté du total.
 */
export function ProspectRows({ list, selection, client = false, empty, chips }) {
  const { kind, rows, total, loading, error, f, activeCount } = list

  // tri par domaine : un intertitre à chaque changement de domaine
  const groups = useMemo(() => {
    if (!rows || f.sort !== 'domaine') return []
    const dom = (p) => (kind === 'brand' ? p.secteur : p.niche)
    return rows.map((p, i) => (i === 0 || dom(p) !== dom(rows[i - 1]) ? (dom(p) ? domainLabel(dom(p)) : 'Sans domaine') : null))
  }, [rows, f.sort, kind])

  if (error) {
    return (
      <div className="space-y-3">
        <Alert tone="error">Impossible de charger la liste : {error}</Alert>
        <button type="button" className="btn-ghost btn-sm" onClick={list.reload}>Réessayer</button>
      </div>
    )
  }
  if (!rows) return <Notice>Chargement…</Notice>

  const allChecked = selection && rows.length > 0 && rows.every(p => selection.ids.has(p.id))
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 min-h-[32px]">
        <div className="flex flex-wrap items-center gap-2">
          <p className="font-mono text-sm text-tx2 tabular-nums" aria-live="polite">
            <span className="text-white font-bold">{fmtInt(total)}</span> {total > 1 ? WORDS[kind].many : WORDS[kind].one}
            {activeCount > 0 && ` trouvé${kind === 'brand' ? 'e' : ''}${total > 1 ? 's' : ''}`}
          </p>
          {chips}
        </div>
        {selection && rows.length > 0 && (
          <label className="lg:hidden inline-flex items-center gap-2.5 py-2 text-sm text-tx2 cursor-pointer">
            <input type="checkbox" className="h-4 w-4 accent-[#2E44FF] [color-scheme:dark]" checked={allChecked} onChange={e => selection.setMany(rows.map(p => p.id), e.target.checked)} />
            Tout sélectionner
          </label>
        )}
      </div>

      {rows.length === 0 ? (
        activeCount > 0 ? (
          <div className="card py-12 px-4 text-center space-y-3">
            <p className="text-sm text-tx2">Aucun résultat avec ces filtres.</p>
            <button type="button" className="btn-ghost btn-sm" onClick={list.reset}>Réinitialiser les filtres</button>
          </div>
        ) : empty
      ) : (
        <div className={`transition-opacity ${loading ? 'opacity-60' : ''}`}>
          <Table list={list} rows={rows} client={client} selection={selection} groups={groups} />
          <ul className="lg:hidden space-y-2.5">
            {rows.map((p, i) => (
              <Fragment key={p.id}>
                {groups[i] && <li className="label !text-tx2 pt-2">{groups[i]}</li>}
                <Card kind={kind} p={p} client={client} selection={selection} />
              </Fragment>
            ))}
          </ul>
        </div>
      )}

      <div className="pt-2">
        <Pagination page={f.page} pages={list.pages} onChange={p => { list.set({ page: p }); window.scrollTo({ top: 0 }) }} />
      </div>
    </div>
  )
}

/** Bouton « Exporter CSV » : exporte ce que les filtres courants affichent. */
export function ExportButton({ list, onError, className = 'btn-ghost' }) {
  const [busy, setBusy] = useState(false)
  const none = list.rows && list.total === 0
  async function run() {
    setBusy(true); onError('')
    try { await api.exportCsv(list.kind, list.query) }
    catch (e) { onError(`L’export n’a pas marché : ${e.message}`) }
    finally { setBusy(false) }
  }
  return (
    <button type="button" className={className} onClick={run} disabled={busy || none} title={none ? 'Rien à exporter avec ces filtres' : 'Télécharger la liste filtrée (ouvrable dans Excel)'}>
      {busy ? 'Export…' : 'Exporter CSV'}
    </button>
  )
}
