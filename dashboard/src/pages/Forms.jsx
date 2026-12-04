import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { notifyChanged } from '../api'
import { useProspect } from '../components/prospect-context'
import FormEditor from '../components/forms/FormEditor'
import { formsApi, screensOf } from '../lib/forms-api'
import { Alert, CopyButton, Field, Modal, Notice, Page, PageHeader, ScoreDots, Section, Seg, Spinner, timeAgo, useOnChanged } from '../components/ui'

/**
 * Formulaires : questionnaires à la Typeform reliés aux fiches.
 * Liste avec les taux (envoyés → ouverts → commencés → complétés, score moyen), éditeur avec aperçu,
 * réponses récentes (un clic ouvre la fiche) et liens publics pour les leads entrants.
 */
export default function Forms() {
  const [params, setParams] = useSearchParams()
  const editing = params.get('id')
  const edit = (id) => setParams(id ? { id } : {}, { replace: false })

  if (editing) {
    return (
      <Page width="max-w-6xl">
        <PageHeader eyebrow="Formulaires" title="Modifier le formulaire" />
        <FormEditor key={editing} id={editing} onBack={() => edit(null)} />
      </Page>
    )
  }
  return <FormsHome onEdit={edit} />
}

function FormsHome({ onEdit }) {
  const [forms, setForms]       = useState(null)
  const [archived, setArchived] = useState(false)
  const [error, setError]       = useState('')
  const [creating, setCreating] = useState(false)

  const load = useCallback(() => {
    formsApi.list(archived).then(r => { setForms(r.data); setError('') }).catch(e => setError(e.message))
  }, [archived])
  useEffect(load, [load])
  useOnChanged(load)

  async function archive(f) {
    if (!window.confirm(`Archiver « ${f.titre} » ? Les liens déjà envoyés afficheront « lien expiré » ; les réponses restent.`)) return
    try { await formsApi.archive(f.id); notifyChanged() } catch (e) { setError(e.message) }
  }
  async function restore(f) {
    try { await formsApi.restore(f.id); notifyChanged() } catch (e) { setError(e.message) }
  }

  return (
    <Page>
      <PageHeader eyebrow="Échanges" title="Formulaires"
        right={<button type="button" className="btn-blue min-h-[44px] sm:min-h-0" onClick={() => setCreating(true)}>+ Nouveau formulaire</button>}>
        <p className="text-sm text-tx2 mt-1 max-w-2xl">
          Des questionnaires courts, une question par écran. Chaque réponse complète la fiche, calcule un score et crée une tâche quand le lead est chaud.
        </p>
      </PageHeader>

      {error && <Alert tone="error">{error}</Alert>}

      <section className="space-y-3" aria-label="Liste des formulaires">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-white">{archived ? 'Formulaires archivés' : 'Formulaires actifs'}</h2>
          <Seg value={archived} onChange={setArchived} label="Formulaires affichés" options={[[false, 'Actifs'], [true, 'Archivés']]} />
        </div>
        {!forms ? (
          <p className="flex items-center justify-center gap-2 text-sm text-tx3 py-10"><Spinner /> Chargement…</p>
        ) : !forms.length ? (
          <Notice>{archived ? 'Aucun formulaire archivé.' : 'Aucun formulaire pour l’instant.'}</Notice>
        ) : (
          <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3 sm:gap-4">
            {forms.map(f => <FormCard key={f.id} f={f} archived={archived} onEdit={() => onEdit(f.id)} onArchive={() => archive(f)} onRestore={() => restore(f)} />)}
          </div>
        )}
      </section>

      <Responses forms={forms || []} />

      {creating && <CreateModal forms={forms || []} onClose={() => setCreating(false)} onCreated={(f) => { setCreating(false); onEdit(f.id) }} />}
    </Page>
  )
}

function FormCard({ f, archived, onEdit, onArchive, onRestore }) {
  const s = f.stats || {}
  const r = f.rates || {}
  const steps = [
    ['Envoyés', s.sent, null],
    ['Ouverts', s.opened, r.opened],
    ['Commencés', s.started, r.started],
    ['Complétés', s.completed, r.completed],
  ]
  return (
    <article className="card p-4 sm:p-5 flex flex-col gap-4 min-w-0">
      <div className="min-w-0">
        <div className="flex flex-wrap gap-1.5 mb-2">
          <span className="chip">{f.target === 'brand' ? 'Marques' : 'Créateurs'}</span>
          {f.is_default && <span className="chip !border-blue/40 !text-blue-t">Par défaut</span>}
          {f.public_url && <span className="chip">Lien public</span>}
        </div>
        <h3 className="text-base font-extrabold text-white tracking-tight break-words">{f.titre}</h3>
        <p className="text-xs text-tx3 mt-0.5">{plural(screensOf(f.questions).length, 'écran')} · {plural(f.count, 'question')}{s.last_at ? ` · dernière réponse ${timeAgo(s.last_at)}` : ''}</p>
      </div>

      <ol className="grid grid-cols-4 gap-1.5" aria-label="Suivi des liens personnels">
        {steps.map(([label, n, pct], k) => (
          <li key={label} className="rounded-xl bg-white/[0.03] border border-white/8 px-1.5 sm:px-2 py-2 min-w-0">
            <p className="text-[11px] tracking-tight text-tx3 truncate" title={label}>{label}</p>
            <p className="font-mono text-base text-white tabular-nums leading-tight">{n ?? 0}</p>
            <p className="font-mono text-[11px] text-tx3 tabular-nums">{k === 0 ? 'liens' : pct == null ? '—' : `${pct} %`}</p>
          </li>
        ))}
      </ol>

      <dl className="grid grid-cols-3 gap-2 text-center">
        <Stat label="Réponses" value={s.responses ?? 0} />
        <Stat label="Entrants" value={s.inbound ?? 0} hint="Par le lien public" />
        <Stat label="Score moyen" value={s.avg_score == null ? '—' : `${s.avg_score}`} hint={s.hot ? plural(s.hot, 'alerte') : null} />
      </dl>

      {f.public_url && (
        <div className="rounded-xl border border-white/8 px-3 py-2 flex items-center gap-2 min-w-0">
          <span className="font-mono text-xs text-tx2 truncate flex-1 min-w-0" title={f.public_url}>{f.public_url.replace(/^https?:\/\//, '')}</span>
          <CopyButton text={f.public_url} label="Copier" className="btn-ghost btn-sm shrink-0" />
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 mt-auto">
        {archived ? (
          <button type="button" className="btn-ghost btn-sm min-h-[40px]" onClick={onRestore}>Restaurer</button>
        ) : (
          <>
            <button type="button" className="btn-white btn-sm min-h-[40px]" onClick={onEdit}>Modifier</button>
            {f.public_url && <a className="btn-ghost btn-sm min-h-[40px]" href={new URL(f.public_url).pathname} target="_blank" rel="noreferrer">Voir la page</a>}
            <button type="button" className="ml-auto text-xs text-tx3 hover:text-red underline underline-offset-2 min-h-[40px]" onClick={onArchive}>Archiver</button>
          </>
        )}
      </div>
    </article>
  )
}

const plural = (n, word) => `${n} ${word}${n > 1 ? 's' : ''}`

function Stat({ label, value, hint }) {
  return (
    <div className="min-w-0">
      <dt className="text-[11px] text-tx3 truncate">{label}</dt>
      <dd className="font-mono text-lg text-white tabular-nums leading-tight">{value}</dd>
      {hint && <dd className="text-[11px] text-blue-t truncate">{hint}</dd>}
    </div>
  )
}

function Responses({ forms }) {
  const { open } = useProspect()
  const [filter, setFilter] = useState('all')
  const [formId, setFormId] = useState('')
  const [rows, setRows]     = useState(null)
  const [error, setError]   = useState('')
  const [shown, setShown]   = useState(null)

  const load = useCallback(() => {
    formsApi.submissions({ hot: filter === 'hot', form_id: formId, limit: 30 })
      .then(r => { setRows(r.data); setError('') }).catch(e => setError(e.message))
  }, [filter, formId])
  useEffect(load, [load])
  useOnChanged(load)

  async function select(s) {
    if (s.hot && !s.seen_at) formsApi.seen(s.id).then(notifyChanged).catch(() => {})
    if (s.prospect_id) open(s.kind, s.prospect_id)
    else setShown(shown === s.id ? null : s.id)
  }
  const unseen = (rows || []).filter(s => s.hot && !s.seen_at).length

  return (
    <Section title="Réponses récentes"
      right={
        <div className="flex flex-wrap items-center gap-2">
          {unseen > 0 && <button type="button" className="btn-ghost btn-sm" onClick={() => formsApi.seenAll().then(notifyChanged)}>Tout marquer comme vu</button>}
          <select className="select !w-auto !py-1.5 text-sm max-w-[200px]" value={formId} onChange={e => setFormId(e.target.value)} aria-label="Filtrer par formulaire">
            <option value="">Tous les formulaires</option>
            {forms.map(f => <option key={f.id} value={f.id}>{f.titre}</option>)}
          </select>
          <Seg value={filter} onChange={setFilter} label="Réponses affichées" options={[['all', 'Toutes'], ['hot', 'Leads chauds']]} />
        </div>
      }>
      {error && <Alert tone="error">{error}</Alert>}
      {!rows ? (
        <p className="flex items-center justify-center gap-2 text-sm text-tx3 py-8"><Spinner /> Chargement…</p>
      ) : !rows.length ? (
        <p className="text-sm text-tx3 py-6 text-center">{filter === 'hot' ? 'Aucun lead chaud pour l’instant.' : 'Aucune réponse pour l’instant. Envoie un formulaire depuis une fiche, ou partage un lien public.'}</p>
      ) : (
        <ul className="divide-y divide-white/8 -mx-4 sm:-mx-5">
          {rows.map(s => (
            <li key={s.id}>
              <button type="button" onClick={() => select(s)} className="w-full text-left px-4 sm:px-5 py-3 hover:bg-white/[0.03] flex items-start gap-3 min-w-0">
                <span className={`mt-1.5 w-2 h-2 rounded-full shrink-0 ${s.hot && !s.seen_at ? 'bg-blue' : 'bg-transparent'}`} aria-hidden="true" />
                <span className="flex-1 min-w-0">
                  <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <span className="text-sm font-bold text-white break-words">{s.name}</span>
                    {s.hot && <span className="badge bg-blue/15 text-blue-t">{s.score == null ? 'À lire' : 'Lead chaud'}</span>}
                    {s.created_new && <span className="badge bg-green/15 text-green">Nouvelle fiche</span>}
                    {s.source === 'public' && !s.created_new && <span className="badge bg-white/8 text-tx2">Lien public</span>}
                    {s.excluded && <span className="badge bg-red/15 text-red">Liste d’exclusion</span>}
                  </span>
                  <span className="block text-xs text-tx3 mt-0.5 truncate">{s.form_titre} · {timeAgo(s.created_at)}</span>
                  {s.summary?.length > 0 && <span className="block text-xs text-tx2 mt-1 line-clamp-2">{s.summary.join(' · ')}</span>}
                  {shown === s.id && s.items && (
                    <span className="block mt-2 space-y-1">
                      {s.items.map(it => <span key={it.id} className="block text-xs"><span className="text-tx3">{it.label} : </span><span className="text-tx">{it.text}</span></span>)}
                    </span>
                  )}
                </span>
                <span className="shrink-0 pt-0.5">{s.score != null ? <ScoreDots score={s.score} /> : <span className="text-xs text-tx3">—</span>}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Section>
  )
}

function CreateModal({ forms, onClose, onCreated }) {
  const [titre, setTitre]   = useState('')
  const [target, setTarget] = useState('brand')
  const [copy, setCopy]     = useState('')
  const [busy, setBusy]     = useState(false)
  const [error, setError]   = useState('')

  async function submit(e) {
    e?.preventDefault()
    setBusy(true); setError('')
    try {
      const f = await formsApi.create({ titre: titre.trim(), target, copy_from: copy || null })
      notifyChanged(); onCreated(f)
    } catch (err) {
      setError(err.message); setBusy(false)
    }
  }
  return (
    <Modal title="Nouveau formulaire" onClose={onClose}
      footer={<>
        <button type="button" className="btn-ghost" onClick={onClose}>Annuler</button>
        <button type="button" className="btn-blue" onClick={submit} disabled={busy || titre.trim().length < 2}>{busy ? 'Création…' : 'Créer et modifier'}</button>
      </>}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Titre"><input className="input" autoFocus value={titre} maxLength={200} onChange={e => setTitre(e.target.value)} placeholder="Ex. Qualification salons" /></Field>
        <Field label="Partir de" hint="Une copie garde les questions, les points et les réglages ; le lien public est désactivé.">
          <select className="select" value={copy} onChange={e => setCopy(e.target.value)}>
            <option value="">Formulaire vide</option>
            {forms.map(f => <option key={f.id} value={f.id}>Copie de « {f.titre} »</option>)}
          </select>
        </Field>
        {!copy && (
          <Field label="Pour qui">
            <Seg value={target} onChange={setTarget} label="Cible" options={[['brand', 'Marques (vouvoiement)'], ['creator', 'Créateurs (tutoiement)']]} />
          </Field>
        )}
        {error && <Alert tone="error">{error}</Alert>}
      </form>
    </Modal>
  )
}
