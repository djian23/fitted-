import { Fragment, useState } from 'react'
import { api, notifyChanged } from '../../api'
import { SOURCE_LABELS, domainLabel } from '../../lib/domains'
import DomainOptions from '../DomainOptions'
import { Alert, CopyButton, Field, Kpi, Section, fmtDate, fmtInt, fmtNum, fmtPct, timeAgo } from '../ui'
import { fmtPhone, toE164 } from '../../lib/whatsapp'
import { MobileChip } from './Identite'
import { CopyIcon, ExtLink, Icon, dayShort, instaUrl, sirenUrl, telUrl, tiktokUrl, webLabel, webUrl } from './outils'

const has = (v) => v !== null && v !== undefined && v !== '' && !(Array.isArray(v) && v.length === 0)
const yesNo = (v) => (v == null ? null : v ? 'Oui' : 'Non')
// 1 250 000 → « 1,25 M€ », 800 000 → « 800 k€ »
function euros(n) {
  n = Number(n)
  if (n >= 1_000_000) return `${(n / 1_000_000).toLocaleString('fr-FR', { maximumFractionDigits: 2 })} M€`
  if (n >= 1_000) return `${Math.round(n / 1_000).toLocaleString('fr-FR')} k€`
  return `${n.toLocaleString('fr-FR')} €`
}
const adsLibraryUrl = (pageId) => `https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=FR&view_all_page_id=${pageId}`

function country(code) {
  try { return new Intl.DisplayNames(['fr'], { type: 'region' }).of(code) || code } catch { return code }
}

/* ───────── Chiffres clés ───────── */
export function KeyFigures({ kind, p, timeline }) {
  const last = timeline.find(t => t.kind === 'message' && (t.status === 'sent' || t.status === 'received'))
  const items = kind === 'brand'
    ? [
        has(p.instagram_followers) && { label: 'Abonnés Instagram', value: fmtNum(p.instagram_followers) },
        has(p.note_google) && { label: 'Note Google', value: Number(p.note_google).toLocaleString('fr-FR'), sub: has(p.avis_google) ? `${fmtInt(p.avis_google)} avis` : null },
        has(p.chiffre_affaires) && { label: 'Chiffre d’affaires', value: euros(p.chiffre_affaires), sub: has(p.annee_ca) ? `Exercice ${p.annee_ca}` : null },
        { label: 'Score', value: `${p.score ?? 0}/100`, tone: p.score >= 70 ? 'blue' : undefined,
          sub: has(p.score_ia) ? `Avis IA : ${p.score_ia}/100` : null },
      ]
    : !p.instagram_handle && p.tiktok_handle ? [   // créateur TikTok seul : ses chiffres TikTok
        { label: 'Score', value: `${p.score ?? 0}/100`, tone: p.score >= 70 ? 'blue' : undefined,
          sub: has(p.score_ia) ? `Avis IA : ${p.score_ia}/100` : null },
        { label: 'Abonnés TikTok', value: fmtNum(p.tiktok_followers) },
        { label: 'Engagement TikTok', value: fmtPct(p.tiktok_engagement), tone: Number(p.tiktok_engagement) >= 8 ? 'green' : undefined,
          sub: 'par vue, médiane' },
        { label: 'Vues moyennes', value: fmtNum(p.tiktok_avg_views) },
        has(p.tiktok_posts_semaine) && { label: 'Vidéos', value: `${Number(p.tiktok_posts_semaine).toLocaleString('fr-FR')} / sem.`,
          sub: has(p.tiktok_last_post_at) ? `Dernière ${timeAgo(p.tiktok_last_post_at)}` : null },
      ]
    : [
        { label: 'Score', value: `${p.score ?? 0}/100`, tone: p.score >= 70 ? 'blue' : undefined,
          sub: has(p.score_ia) ? `Avis IA : ${p.score_ia}/100` : null },
        { label: 'Abonnés', value: fmtNum(p.followers) },
        { label: 'Engagement', value: fmtPct(p.engagement_rate), tone: Number(p.engagement_rate) >= 3 ? 'green' : undefined },
        { label: 'Vues moyennes', value: fmtNum(p.avg_views) },
        { label: 'Likes moyens', value: fmtNum(p.avg_likes) },
        { label: 'Partenariats', value: fmtInt(p.partenariats_count ?? 0) },
        has(p.posts_par_semaine) && { label: 'Publications', value: `${Number(p.posts_par_semaine).toLocaleString('fr-FR')} / sem.`,
          sub: has(p.dernier_post_at) ? `Dernière ${timeAgo(p.dernier_post_at)}` : null },
      ]
  items.push(last
    ? { label: 'Dernier échange', value: dayShort(last.at), tone: last.direction === 'inbound' ? 'green' : undefined,
        sub: `${last.direction === 'inbound' ? 'Reçu' : 'Envoyé'} ${timeAgo(last.at)}` }
    : { label: 'Dernier échange', value: '—', sub: 'Jamais contacté' })
  const list = items.filter(Boolean)
  const cols = list.length === 4 || list.length >= 7 ? 'sm:grid-cols-4' : list.length === 2 ? 'sm:grid-cols-2' : 'sm:grid-cols-3'
  return (
    <div className={`grid grid-cols-2 ${cols} gap-2.5`}>
      {list.map(k => <Kpi key={k.label} {...k} />)}
    </div>
  )
}

/* ───────── Coordonnées et infos (lecture) ───────── */
function Mail({ value }) {
  return <><a href={`mailto:${value}`} className="link break-all">{value}</a><CopyIcon text={value} label="Copier l’email" /></>
}
function Phone({ value }) {
  return <><a href={telUrl(value)} className="link tabular-nums">{fmtPhone(value)}</a><MobileChip value={value} /><CopyIcon text={value} label="Copier le téléphone" /></>
}
function WhatsApp({ value, source }) {
  return (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
      <span className="tabular-nums">{fmtPhone(value)}</span>
      {source && <span className="text-xs text-tx3">publié · {source}</span>}
    </span>
  )
}
// Lignes facultatives : leur absence n'est pas signalée dans « Infos manquantes »
const OPTIONAL = new Set(['WhatsApp', 'YouTube', 'Pinterest', 'TikTok', 'Facebook', 'Page contact', 'SIRET', 'Siège', 'Dirigeant',
  'Raison sociale', 'Engagement Instagram', 'Autres liens', 'Code NAF', 'Date de création', 'Effectif', 'Site réalisé avec'])

function brandGroups(p) {
  return [
    ['Affaire', [
      ['Montant estimé', p.montant_estime, v => `${fmtInt(v)} € HT`],
      ['Commission Fitted', p.commission_pct, v => `${Number(v).toLocaleString('fr-FR')} %${has(p.montant_estime) ? ` · ${fmtInt(Math.round(p.montant_estime * v / 100))} €` : ''}`],
      ['Probabilité', p.probabilite, v => `${v} %`],
      ['Signature visée', p.signature_prevue, v => fmtDate(v)],
      ['Motif de perte', p.motif_perte],
    ]],
    ['Contact', [
      ['Site web', p.domaine, v => <ExtLink href={webUrl(v)}>{webLabel(v)}</ExtLink>],
      ['Email de contact', p.email_contact, v => <Mail value={v} />],
      ['Téléphone', p.telephone, v => <Phone value={v} />],
      ['WhatsApp', p.whatsapp, v => <WhatsApp value={v} source={p.whatsapp_source} />],
      ['Instagram', p.instagram_handle || (has(p.instagram_followers) ? '' + p.instagram_followers : null), () => (
        <span>
          {p.instagram_handle && <ExtLink href={instaUrl(p.instagram_handle)}>@{p.instagram_handle}</ExtLink>}
          {has(p.instagram_followers) && <span className="text-tx2 tabular-nums">{p.instagram_handle && ' · '}{fmtInt(p.instagram_followers)} abonnés</span>}
        </span>
      )],
      ['Engagement Instagram', p.instagram_engagement, v => (
        <span className="tabular-nums">
          {fmtPct(v)} sur les dernières publications
          {has(p.instagram_dernier_post_at) && <span className="text-tx2"> · dernière {timeAgo(p.instagram_dernier_post_at)}</span>}
        </span>
      )],
      ['TikTok', p.tiktok_handle, v => <ExtLink href={tiktokUrl(v)}>@{v}</ExtLink>],
      ['Facebook', p.facebook_url, v => <ExtLink href={webUrl(v)}>{webLabel(v)}</ExtLink>],
      ['LinkedIn', p.linkedin_url, v => <ExtLink href={webUrl(v)}>{webLabel(v)}</ExtLink>],
      ['YouTube', p.youtube_url, v => <ExtLink href={webUrl(v)}>{webLabel(v)}</ExtLink>],
      ['Pinterest', p.pinterest_url, v => <ExtLink href={webUrl(v)}>{webLabel(v)}</ExtLink>],
      ['Page contact', p.contact_url, v => <ExtLink href={webUrl(v)}>{webLabel(v)}</ExtLink>],
    ]],
    ['Entreprise', [
      ['Raison sociale', p.raison_sociale],
      ['SIREN', p.siren, v => (
        <a href={sirenUrl(v)} target="_blank" rel="noopener noreferrer" className="link font-mono tabular-nums"
          title="Voir l’entreprise sur l’annuaire des entreprises (data.gouv.fr)">{v}</a>
      )],
      ['SIRET', p.siret, v => <span className="font-mono tabular-nums">{v}</span>],
      ['Siège', p.adresse_siege],
      ['Dirigeant', p.dirigeant],
      ['Ville', [p.code_postal, p.ville].filter(Boolean).join(' ') || null],
      ['Adresse', p.adresse, v => <ExtLink href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(v)}`}>{v}</ExtLink>],
      ['Catégorie', p.categorie],
      ['Description', p.description],
      ['Note Google', p.note_google, v => (
        <span className="tabular-nums">
          {Number(v).toLocaleString('fr-FR')} / 5{has(p.avis_google) && ` · ${fmtInt(p.avis_google)} avis`}
          {has(p.google_maps_url) && <> · <ExtLink href={p.google_maps_url}>Voir la fiche</ExtLink></>}
        </span>
      )],
      ['Vente en ligne', p.est_ecommerce == null ? null : p.est_ecommerce ? `Oui${p.plateforme ? ` · ${p.plateforme}` : ''}` : 'Non'],
      ['Site réalisé avec', p.est_ecommerce ? null : p.plateforme],
      ['Pub Meta', p.a_pub_meta == null ? null : p.a_pub_meta ? 'Oui' : 'Non', v => (
        <span>
          {v}{p.a_pub_meta && has(p.nb_pubs_meta) && <span className="text-tx2 tabular-nums"> · {fmtInt(p.nb_pubs_meta)} pub{p.nb_pubs_meta > 1 ? 's' : ''} active{p.nb_pubs_meta > 1 ? 's' : ''} repérée{p.nb_pubs_meta > 1 ? 's' : ''}</span>}
          {p.a_pub_meta && has(p.meta_page_id) && <> · <ExtLink href={adsLibraryUrl(p.meta_page_id)}>Voir ses pubs</ExtLink></>}
        </span>
      )],
      ['Effectif', p.effectif],
      ['Chiffre d’affaires', p.chiffre_affaires, v => <span className="tabular-nums">{euros(v)}{has(p.annee_ca) && ` (${p.annee_ca})`}</span>],
      ['Code NAF', p.code_naf, v => <span className="font-mono">{v}</span>],
      ['Date de création', p.date_creation, v => fmtDate(v)],
    ]],
    ['Suivi', [
      ['Source', p.source, v => SOURCE_LABELS[v] || v],
      ['Ajoutée le', p.created_at, v => fmtDate(v)],
      ['Dernier enrichissement', p.enriched_at, v => fmtDate(v)],
      ['Note', p.notes, v => <span className="whitespace-pre-wrap">{v}</span>],
    ]],
  ]
}

function creatorGroups(p) {
  return [
    ['Suivi', [['Motif de perte', p.motif_perte]]],
    ['Contact', [
      ['Instagram', p.instagram_handle, v => <ExtLink href={instaUrl(v)}>@{v}</ExtLink>],
      ['Email', p.email, v => <Mail value={v} />],
      ['Téléphone', p.telephone, v => <Phone value={v} />],
      ['WhatsApp', p.whatsapp, v => <WhatsApp value={v} source={p.whatsapp_source} />],
      ['Site ou lien', p.website, v => <ExtLink href={webUrl(v)}>{webLabel(v)}</ExtLink>],
      ['Autres liens', (p.liens || []).filter(l => l !== p.website), list => (
        <span className="flex flex-col gap-0.5 min-w-0">{list.map(l => <ExtLink key={l} href={webUrl(l)}>{webLabel(l)}</ExtLink>)}</span>
      )],
      ['TikTok', p.tiktok_handle, v => <ExtLink href={tiktokUrl(v)}>@{v}</ExtLink>],
      ['YouTube', p.youtube_url, v => <ExtLink href={webUrl(v)}>{webLabel(v)}</ExtLink>],
      ['Ville', p.ville],
      ['Pays', p.pays, v => country(v)],
    ]],
    ['Audience Instagram', [
      ['Abonnés', p.followers, v => <span className="tabular-nums">{fmtInt(v)}</span>],
      ['Abonnements', p.following, v => <span className="tabular-nums">{fmtInt(v)}</span>],
      ['Publications', p.media_count, v => <span className="tabular-nums">{fmtInt(v)}</span>],
      ['Taux d’engagement', p.engagement_rate, v => <span className="tabular-nums">{fmtPct(v)}</span>],
      ['Likes moyens', p.avg_likes, v => <span className="tabular-nums">{fmtInt(v)}</span>],
      ['Commentaires moyens', p.avg_comments, v => <span className="tabular-nums">{fmtInt(v)}</span>],
      ['Vues moyennes', p.avg_views, v => <span className="tabular-nums">{fmtInt(v)}</span>],
      ['Rythme', p.posts_par_semaine, v => <span className="tabular-nums">{Number(v).toLocaleString('fr-FR')} publication{v > 1 ? 's' : ''} par semaine</span>],
      ['Dernière publication', p.dernier_post_at, v => <span>{fmtDate(v)} · {timeAgo(v)}</span>],
      ['Part de vidéos', p.part_reels, v => <span className="tabular-nums">{v} % des dernières publications</span>],
    ]],
    ['Profil', [
      ['Bio', p.bio, v => <span className="whitespace-pre-wrap">{v}</span>],
      ['Catégorie', p.categorie],
      ['Compte pro', yesNo(p.est_business)],
      ['Compte vérifié', yesNo(p.est_verifie)],
      ['Hashtags favoris', p.hashtags, list => (
        <span className="flex flex-wrap gap-1.5">{list.map(h => <span key={h} className="chip">{h}</span>)}</span>
      )],
      ['Partenariats', p.partenariats_count ?? 0, n => (
        <span className="flex flex-wrap items-center gap-1.5">
          <span className="tabular-nums">{n > 0 ? `${fmtInt(n)} repéré${n > 1 ? 's' : ''}` : 'Aucun repéré'}</span>
          {(p.marques_partenaires || []).map(m => (
            <a key={m} href={instaUrl(m)} target="_blank" rel="noopener noreferrer" className="chip hover:text-white hover:border-white/30">@{String(m).replace(/^@/, '')}</a>
          ))}
        </span>
      )],
    ]],
    ['Suivi', [
      ['Trouvé par', p.source === 'tiktok' ? 'Recherche TikTok' : null],
      ['Hashtag d’origine', p.source_tag],
      ['Ajouté le', p.created_at, v => fmtDate(v)],
      ['Dernière mise à jour', p.last_scraped_at, v => fmtDate(v)],
    ]],
  ]
}

/** Avis de l'IA : score, raison et première phrase personnalisée (utilisée par les séquences). */
export function AiInsight({ kind, p }) {
  if (!p.analysed_at || (!p.analyse_ia && !p.accroche_ia)) return null
  return (
    <Section title="Avis de l’IA" right={<span className="text-xs text-tx3">{timeAgo(p.analysed_at)}</span>}>
      <div className="space-y-3">
        {p.analyse_ia && (
          <p className="text-sm text-tx leading-relaxed">
            {p.score_ia != null && <span className="font-mono text-blue-l font-semibold mr-2">{p.score_ia}/100</span>}
            {p.analyse_ia}
          </p>
        )}
        {p.accroche_ia && (
          <div className="rounded-xl bg-white/[0.03] border border-white/8 p-3 space-y-2">
            <p className="label !text-[11px]">Première phrase proposée</p>
            <p className="text-sm text-tx">« {p.accroche_ia}. »</p>
            <div className="flex items-center justify-between gap-3">
              <p className="text-xs text-tx3">Remplace {'{accroche}'} dans les séquences {kind === 'brand' ? 'de cette marque' : 'de ce créateur'}.</p>
              <CopyButton text={`${p.accroche_ia}.`} />
            </div>
          </div>
        )}
      </div>
    </Section>
  )
}

export function Infos({ kind, p, onEdit }) {
  const groups = kind === 'brand' ? brandGroups(p) : creatorGroups(p)
  const missing = groups.filter(([title]) => title !== 'Affaire' && title !== 'Suivi').flatMap(([, rows]) => rows.filter(([label, v]) => !has(v) && label !== 'Note' && !OPTIONAL.has(label)).map(([label]) => label))
  return (
    <Section title="Coordonnées et infos" right={
      <button className="btn-ghost btn-sm" onClick={onEdit}><Icon name="pencil" size={13} />Modifier</button>
    }>
      <div className="space-y-4">
        {groups.map(([title, rows]) => {
          const filled = rows.filter(([, v]) => has(v))
          if (!filled.length) return null
          return (
            <div key={title}>
              <h3 className="text-[13px] font-bold text-tx2 mb-1">{title}</h3>
              <dl className={title.startsWith('Audience') ? 'grid grid-cols-2 gap-x-4 sm:block' : ''}>
                {filled.map(([label, value, render]) => (
                  <div key={label} className="py-2 border-b border-white/5 last:border-0 sm:grid sm:grid-cols-[168px_minmax(0,1fr)] sm:gap-3">
                    <dt className="label !text-[11px] sm:pt-[3px]">{label}</dt>
                    <dd className="text-sm text-tx min-w-0 break-words flex items-center gap-1">{render ? render(value) : value}</dd>
                  </div>
                ))}
              </dl>
            </div>
          )
        })}
        {missing.length > 0 && (
          <p className="text-xs text-tx3 leading-relaxed">
            <span className="font-bold text-tx2">Infos manquantes : </span>{missing.join(' · ')}.
          </p>
        )}
      </div>
    </Section>
  )
}

/* ───────── Modification ───────── */
const FIELDS = {
  brand: [
    { key: 'nom', label: 'Nom de la marque' },
    { key: 'secteur', label: 'Domaine', type: 'domain' },
    { key: 'domaine', label: 'Site web', placeholder: 'marque.fr', mode: 'url' },
    { key: 'instagram_handle', label: 'Instagram', placeholder: '@marque' },
    { key: 'email_contact', label: 'Email de contact', type: 'email' },
    { key: 'telephone', label: 'Téléphone', type: 'tel' },
    { key: 'whatsapp', label: 'WhatsApp publié', type: 'tel', placeholder: '+33 6…' },
    { key: 'linkedin_url', label: 'LinkedIn', placeholder: 'linkedin.com/company/…', mode: 'url' },
    { key: 'tiktok_handle', label: 'TikTok', placeholder: '@marque' },
    { key: 'facebook_url', label: 'Facebook', placeholder: 'facebook.com/…', mode: 'url' },
    { key: 'youtube_url', label: 'YouTube', placeholder: 'youtube.com/@…', mode: 'url' },
    { key: 'pinterest_url', label: 'Pinterest', placeholder: 'pinterest.fr/…', mode: 'url' },
    { key: 'contact_url', label: 'Page contact', placeholder: 'marque.fr/contact', mode: 'url' },
    { key: 'ville', label: 'Ville' },
    { key: 'categorie', label: 'Catégorie' },
    { key: 'adresse', label: 'Adresse', wide: true },
    { key: 'raison_sociale', label: 'Raison sociale', section: 'Entreprise' },
    { key: 'siren', label: 'SIREN', placeholder: '9 chiffres', mode: 'numeric' },
    { key: 'siret', label: 'SIRET', placeholder: '14 chiffres', mode: 'numeric' },
    { key: 'dirigeant', label: 'Dirigeant' },
    { key: 'adresse_siege', label: 'Siège', wide: true },
    { key: 'montant_estime', label: 'Montant estimé (€ HT)', type: 'number', placeholder: '5000', section: 'Affaire' },
    { key: 'commission_pct', label: 'Commission Fitted (%)', type: 'number', placeholder: '20', max: 100 },
    { key: 'probabilite', label: 'Probabilité de signer (%)', type: 'number', placeholder: 'Selon l’étape', max: 100 },
    { key: 'signature_prevue', label: 'Signature visée', type: 'date' },
    { key: 'motif_perte', label: 'Motif de perte', placeholder: 'Ex. : budget déjà engagé, pas le bon moment…', wide: true },
  ],
  creator: [
    { key: 'nom', label: 'Nom' },
    { key: 'niche', label: 'Domaine', type: 'domain' },
    { key: 'email', label: 'Email', type: 'email' },
    { key: 'telephone', label: 'Téléphone', type: 'tel' },
    { key: 'whatsapp', label: 'WhatsApp publié', type: 'tel', placeholder: '+33 6…' },
    { key: 'website', label: 'Site ou lien', placeholder: 'linktr.ee/…', mode: 'url' },
    { key: 'tiktok_handle', label: 'TikTok', placeholder: '@compte' },
    { key: 'youtube_url', label: 'YouTube', placeholder: 'youtube.com/@…', mode: 'url' },
    { key: 'ville', label: 'Ville' },
    { key: 'followers', label: 'Abonnés', type: 'number' },
    { key: 'motif_perte', label: 'Motif de perte', placeholder: 'Ex. : ne fait pas de collaborations rémunérées', wide: true },
  ],
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
// « https://instagram.com/marque/ » ou « @Marque » → « marque »
const cleanHandle = (v) => v.trim().replace(/^https?:\/\/(www\.)?instagram\.com\//i, '').replace(/^@/, '').split(/[/?]/)[0].toLowerCase()

export function EditForm({ kind, p, onClose }) {
  const fields = FIELDS[kind]
  const [form, setForm]   = useState(() => Object.fromEntries(fields.map(f => [f.key, p[f.key] ?? ''])))
  const [note, setNote]   = useState('')
  const [busy, setBusy]   = useState(false)
  const [error, setError] = useState('')
  const set = (key, value) => setForm(f => ({ ...f, [key]: value }))

  function changes() {
    const out = {}
    for (const f of fields) {
      let v = String(form[f.key] ?? '').trim()
      if (f.key === 'instagram_handle') v = cleanHandle(v)
      if (f.key === 'tiktok_handle') v = v.replace(/^https?:\/\/(www\.)?tiktok\.com\//i, '').replace(/^@/, '').split(/[/?]/)[0].toLowerCase()
      if (f.type === 'email' && v && !EMAIL.test(v)) throw new Error(`${f.label} : l’adresse n’a pas l’air valide.`)
      if (f.type === 'number') {
        if (v && !/^\d+$/.test(v)) throw new Error(`${f.label} : écris un nombre entier, sans espace.`)
        v = v ? Number(v) : null
        if (f.max != null && v > f.max) throw new Error(`${f.label} : ${f.max} au maximum.`)
      }
      if (f.type === 'date') v = v || null
      if (f.key === 'siren' || f.key === 'siret') {
        v = v.replace(/\s/g, '')
        if (v && !new RegExp(`^\\d{${f.key === 'siren' ? 9 : 14}}$`).test(v)) throw new Error(`${f.label} : ${f.key === 'siren' ? 9 : 14} chiffres attendus.`)
      }
      if (f.key === 'whatsapp' && v && !toE164(v)) throw new Error('WhatsApp : numéro illisible, écris-le avec l’indicatif (+33 6…).')
      const before = p[f.key] ?? (f.type === 'number' ? null : '')
      if (v !== before) out[f.key] = v
    }
    if (kind === 'brand' && 'nom' in out && !out.nom) throw new Error('Le nom de la marque ne peut pas être vide.')
    return out
  }

  async function submit(e) {
    e.preventDefault()
    setError('')
    let data
    try { data = changes() } catch (err) { return setError(err.message) }
    setBusy(true)
    try {
      if (Object.keys(data).length) await api.updateProspect(kind, p.id, data)
      if (note.trim()) await api.addNote(kind, p.id, note.trim())
      if (Object.keys(data).length || note.trim()) notifyChanged()
      onClose()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  // Un domaine hors liste (ancienne fiche) reste sélectionnable
  const current = p[kind === 'brand' ? 'secteur' : 'niche']

  return (
    <Section title="Modifier la fiche">
      <form onSubmit={submit} className="space-y-4" noValidate>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {fields.map(f => (<Fragment key={f.key}>
            {f.section && <p className="sm:col-span-2 pt-2 text-[13px] font-bold text-tx2">{f.section}</p>}
            <Field label={f.label} className={f.wide ? 'sm:col-span-2' : ''}>
              {f.type === 'domain' ? (
                <select className="select" value={form[f.key]} onChange={e => set(f.key, e.target.value)}>
                  <option value="">Non renseigné</option>
                  <DomainOptions extra={current} />
                </select>
              ) : (
                <input
                  className="input" value={form[f.key]} onChange={e => set(f.key, e.target.value)} placeholder={f.placeholder}
                  type={f.type === 'email' ? 'email' : f.type === 'tel' ? 'tel' : f.type === 'date' ? 'date' : 'text'}
                  inputMode={f.type === 'number' ? 'numeric' : f.mode}
                  autoCapitalize={f.type === 'email' || f.mode === 'url' || f.key === 'instagram_handle' ? 'none' : undefined}
                />
              )}
            </Field>
          </Fragment>))}
          <Field label="Ajouter une note" hint="Facultatif. Elle s’ajoute à l’historique de la fiche." className="sm:col-span-2">
            <textarea className="input h-20 resize-y" maxLength={4000} value={note} onChange={e => setNote(e.target.value)} placeholder="Ex. : rencontrée au salon, rappeler en janvier…" />
          </Field>
        </div>
        {kind === 'creator' && (
          <p className="text-xs text-tx3">Le compte Instagram et les chiffres (engagement, vues…) viennent d’Instagram et de TikTok : ils ne se modifient pas ici.</p>
        )}
        {error && <Alert tone="error">{error}</Alert>}
        <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2">
          <button type="button" className="btn-ghost" onClick={onClose} disabled={busy}>Annuler</button>
          <button type="submit" className="btn-blue" disabled={busy}>{busy ? 'Enregistrement…' : 'Enregistrer'}</button>
        </div>
      </form>
    </Section>
  )
}
