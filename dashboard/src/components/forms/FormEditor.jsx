import { useEffect, useMemo, useState } from 'react'
import { notifyChanged } from '../../api'
import { TYPE_LABEL, formsApi } from '../../lib/forms-api'
import { Alert, CopyButton, Field, Seg, Spinner } from '../ui'
import FormRunner from './FormRunner'

const CHOICE = ['single', 'multiple', 'range']
const blankQuestion = (type = 'single') => ({
  id: '', type, label: '', required: false,
  ...(CHOICE.includes(type) ? { options: [{ value: '', label: 'Réponse A', points: 0 }, { value: '', label: 'Réponse B', points: 0 }] } : {}),
})

/** Éditeur : questions (types, obligatoire, champ de la fiche, points), réglages et aperçu en direct. */
export default function FormEditor({ id, onBack }) {
  const [form, setForm]       = useState(null)
  const [draft, setDraft]     = useState(null)
  const [catalog, setCatalog] = useState(null)
  const [error, setError]     = useState('')
  const [saved, setSaved]     = useState('')
  const [busy, setBusy]       = useState(false)
  const [view, setView]       = useState('edit')        // mobile : édition ou aperçu

  useEffect(() => {
    formsApi.get(id).then(f => { setForm(f); setDraft(toDraft(f)) }).catch(e => setError(e.message))
    formsApi.catalog().then(setCatalog).catch(() => {})
  }, [id])

  const dirty = useMemo(() => form && draft && JSON.stringify(toDraft(form)) !== JSON.stringify(draft), [form, draft])
  const preview = useMemo(() => draft && ({
    titre: draft.titre, intro: draft.intro, tutoiement: form?.target === 'creator', fin: draft.settings.fin || 'Merci, c’est bien reçu.',
    rendez_vous: draft.settings.rendez_vous || null,
    questions: draft.questions.map((q, i) => ({
      ...q, id: q.id || `q${i}`, label: q.label.trim() || 'Nouvelle question',
      options: q.options?.map((o, k) => ({ ...o, value: o.value || `o${k}` })),
    })),
  }), [draft, form])

  if (error && !form) return <Alert tone="error">Impossible d’ouvrir ce formulaire : {error}</Alert>
  if (!form || !draft) return <p className="flex items-center gap-2 text-sm text-tx3 py-10 justify-center"><Spinner /> Chargement du formulaire…</p>

  const maps = catalog?.maps?.[form.target] || []
  const set = (patch) => { setDraft(d => ({ ...d, ...patch })); setSaved('') }
  const setSetting = (k, v) => set({ settings: { ...draft.settings, [k]: v } })
  const setQ = (i, patch) => set({ questions: draft.questions.map((q, j) => (j === i ? { ...q, ...patch } : q)) })
  const move = (i, d) => {
    const qs = [...draft.questions]
    const j = i + d
    if (j < 0 || j >= qs.length) return
    ;[qs[i], qs[j]] = [qs[j], qs[i]]
    set({ questions: qs })
  }

  async function save() {
    setBusy(true); setError(''); setSaved('')
    try {
      const f = await formsApi.update(id, {
        titre: draft.titre, intro: draft.intro, questions: draft.questions, settings: draft.settings,
        is_default: draft.is_default, public_slug: draft.public_slug,
      })
      setForm(f); setDraft(toDraft(f)); setSaved('Enregistré'); notifyChanged()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button type="button" className="btn-ghost btn-sm min-h-[40px]" onClick={onBack}>← Formulaires</button>
        <div className="flex items-center gap-2 lg:hidden">
          <Seg value={view} onChange={setView} label="Vue" options={[['edit', 'Modifier'], ['preview', 'Aperçu']]} />
        </div>
      </div>

      <div className="grid lg:grid-cols-[minmax(0,1fr)_420px] gap-5 items-start">
        <div className={`space-y-5 min-w-0 ${view === 'preview' ? 'hidden lg:block' : ''}`}>
          <section className="card p-4 sm:p-5 space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="chip">{form.target === 'brand' ? 'Marques · vouvoiement' : 'Créateurs · tutoiement'}</span>
              {form.slug && <span className="chip">Modèle fourni</span>}
            </div>
            <Field label="Titre"><input className="input" value={draft.titre} maxLength={200} onChange={e => set({ titre: e.target.value })} /></Field>
            <Field label="Introduction" hint="Une phrase sous le titre : pourquoi répondre, combien de temps ça prend.">
              <textarea className="input h-20 resize-y" value={draft.intro} maxLength={600} onChange={e => set({ intro: e.target.value })} />
            </Field>
          </section>

          <section className="space-y-3" aria-label="Questions">
            <div className="flex flex-wrap items-end justify-between gap-2">
              <div>
                <h2 className="text-sm font-bold text-white">Questions <span className="font-mono text-xs text-tx3">{draft.questions.length}</span></h2>
                <p className="text-xs text-tx3">Une question par écran ; « avec la précédente » regroupe deux questions sur le même écran.</p>
              </div>
            </div>
            <ol className="space-y-3">
              {draft.questions.map((q, i) => (
                <QuestionEditor key={i} q={q} i={i} total={draft.questions.length} maps={maps} prevGroupe={draft.questions[i - 1]?.groupe}
                  onChange={(patch) => setQ(i, patch)} onMove={(d) => move(i, d)}
                  onRemove={() => set({ questions: draft.questions.filter((_, j) => j !== i) })} />
              ))}
            </ol>
            <AddQuestion onAdd={(type) => set({ questions: [...draft.questions, blankQuestion(type)] })} />
          </section>

          <section className="card p-4 sm:p-5 space-y-4" aria-label="Réglages">
            <h2 className="text-sm font-bold text-white">Réglages</h2>
            <div className="grid sm:grid-cols-2 gap-4">
              <Field label="Alerte et tâche" hint="Score élevé : statut au moins « Répondu », tâche du jour et alerte.">
                <select className="select" value={draft.settings.alerte || 'score'} onChange={e => setSetting('alerte', e.target.value)}>
                  <option value="score">Quand le score dépasse le seuil</option>
                  <option value="toujours">À chaque réponse</option>
                  <option value="jamais">Jamais</option>
                </select>
              </Field>
              <Field label="Seuil « lead chaud »" hint="Sur 100. 60 par défaut.">
                <input className="input" type="number" min={0} max={100} value={draft.settings.seuil ?? ''} disabled={draft.settings.alerte !== 'score' && draft.settings.alerte}
                  onChange={e => setSetting('seuil', e.target.value === '' ? null : Number(e.target.value))} />
              </Field>
              <Field label="Titre de la tâche"><input className="input" value={draft.settings.tache || ''} maxLength={120} placeholder="Rappeler sous 24 h" onChange={e => setSetting('tache', e.target.value)} /></Field>
              <Field label="Lien de prise de rendez-vous" hint="Proposé sur l’écran de fin (Calendly, Google Agenda…).">
                <input className="input" type="url" value={draft.settings.rendez_vous || ''} placeholder="https://…" onChange={e => setSetting('rendez_vous', e.target.value)} />
              </Field>
            </div>
            <Field label="Message de fin"><textarea className="input h-20 resize-y" value={draft.settings.fin || ''} maxLength={600} onChange={e => setSetting('fin', e.target.value)} /></Field>
            <div className="grid sm:grid-cols-2 gap-4">
              <Toggle checked={Boolean(draft.settings.public)} onChange={(v) => setSetting('public', v)} title="Lien public (leads entrants)"
                text="À mettre sur fitted.fr ou dans la bio Instagram : chaque réponse crée ou complète une fiche." />
              <Toggle checked={draft.is_default} onChange={(v) => set({ is_default: v })} title={`Formulaire par défaut des ${form.target === 'brand' ? 'marques' : 'créateurs'}`}
                text="Celui de la variable {lien_formulaire} dans les séquences." />
            </div>
            {draft.settings.public && (
              <Field label="Adresse du lien public" hint="Lettres minuscules, chiffres et tirets.">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="font-mono text-xs text-tx3 shrink-0">/f/public/</span>
                  <input className="input font-mono" value={draft.public_slug || ''} maxLength={60} onChange={e => set({ public_slug: e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, '') })} />
                </div>
              </Field>
            )}
            <details className="rounded-xl border border-white/8 px-3.5 py-2.5">
              <summary className="text-sm font-semibold text-tx cursor-pointer">Email d’envoi pré-rédigé</summary>
              <div className="pt-3 space-y-3">
                <p className="text-xs text-tx3">{'{prenom}'} et {'{marque}'} sont remplacés par la fiche ; {'{lien_formulaire}'} par le lien personnel. Vide : texte proposé par défaut.</p>
                <Field label="Objet"><input className="input" value={draft.settings.email_sujet || ''} maxLength={200} onChange={e => setSetting('email_sujet', e.target.value)} /></Field>
                <Field label="Message"><textarea className="input h-40 resize-y" value={draft.settings.email_corps || ''} maxLength={4000} onChange={e => setSetting('email_corps', e.target.value)} /></Field>
              </div>
            </details>
          </section>
        </div>

        <aside className={`lg:sticky lg:top-6 space-y-3 min-w-0 ${view === 'edit' ? 'hidden lg:block' : ''}`} aria-label="Aperçu">
          <div className="flex items-center justify-between gap-2">
            <p className="label">Aperçu</p>
            {form.public_url && <CopyButton text={form.public_url} label="Copier le lien public" />}
          </div>
          <div className="card p-5 sm:p-6 lg:max-h-[calc(100vh-250px)] overflow-y-auto">
            <p className="text-xl font-extrabold text-white tracking-tight mb-1">{draft.titre}</p>
            {draft.intro && <p className="text-sm text-tx2 mb-5">{draft.intro}</p>}
            {preview.questions.length
              ? <FormRunner key={JSON.stringify(preview.questions.map(q => [q.id, q.type, q.groupe, q.options?.length]))} form={preview} preview compact />
              : <p className="text-sm text-tx3">Ajoute une question pour voir l’aperçu.</p>}
          </div>
        </aside>
      </div>

      <div className="sticky bottom-0 z-20 -mx-4 sm:mx-0 px-4 sm:px-0 py-3 bg-bg/90 backdrop-blur border-t border-white/8 flex flex-wrap items-center gap-3">
        <button type="button" className="btn-blue min-h-[44px] sm:min-h-0" onClick={save} disabled={busy || !dirty}>{busy ? 'Enregistrement…' : 'Enregistrer'}</button>
        {dirty && <button type="button" className="btn-ghost min-h-[44px] sm:min-h-0" onClick={() => setDraft(toDraft(form))} disabled={busy}>Annuler les modifications</button>}
        {saved && !dirty && <span className="text-sm text-green" role="status">{saved}</span>}
        {error && <p className="text-sm text-red basis-full" role="alert">{error}</p>}
      </div>
    </div>
  )
}

function toDraft(f) {
  return {
    titre: f.titre, intro: f.intro || '', is_default: Boolean(f.is_default), public_slug: f.public_slug || '',
    settings: { seuil: 60, alerte: 'score', tache: '', rendez_vous: '', fin: '', public: false, email_sujet: '', email_corps: '', ...(f.settings || {}) },
    questions: (f.questions || []).map(q => ({ ...q, options: q.options ? q.options.map(o => ({ ...o })) : undefined })),
  }
}

function Toggle({ checked, onChange, title, text }) {
  return (
    <label className={`flex items-start gap-3 rounded-xl border p-3 cursor-pointer transition-colors ${checked ? 'border-blue/50 bg-blue/10' : 'border-white/10 hover:border-white/25'}`}>
      <input type="checkbox" className="mt-1 w-4 h-4 accent-[#2E44FF] shrink-0" checked={checked} onChange={e => onChange(e.target.checked)} />
      <span className="min-w-0">
        <span className="block text-sm font-bold text-white">{title}</span>
        <span className="block text-xs text-tx3 leading-snug">{text}</span>
      </span>
    </label>
  )
}

function AddQuestion({ onAdd }) {
  const [type, setType] = useState('single')
  return (
    <div className="flex flex-wrap items-center gap-2">
      <select className="select !w-auto" value={type} onChange={e => setType(e.target.value)} aria-label="Type de la nouvelle question">
        {Object.entries(TYPE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      <button type="button" className="btn-ghost min-h-[44px] sm:min-h-0" onClick={() => onAdd(type)}>+ Ajouter une question</button>
    </div>
  )
}

function QuestionEditor({ q, i, total, maps, prevGroupe, onChange, onMove, onRemove }) {
  const [open, setOpen] = useState(!q.label)
  const choice = CHOICE.includes(q.type)
  const compatible = maps.filter(m => m.types.includes(q.type))
  const linked = i > 0 && q.groupe && q.groupe === prevGroupe
  const points = choice ? Math.max(0, ...(q.options || []).map(o => Number(o.points) || 0)) : Number(q.points) || 0
  const mapLabel = maps.find(m => m.key === q.map)?.label

  function setType(type) {
    const patch = { type }
    if (CHOICE.includes(type) && !q.options?.length) patch.options = blankQuestion(type).options
    if (!maps.find(m => m.key === q.map)?.types.includes(type)) patch.map = undefined
    onChange(patch)
  }
  function setLinked(on) {
    if (!on) return onChange({ groupe: undefined })
    onChange({ groupe: prevGroupe || `ecran_${i}` })
  }
  const setOpt = (k, patch) => onChange({ options: q.options.map((o, j) => (j === k ? { ...o, ...patch } : o)) })

  return (
    <li className={`card overflow-hidden ${linked ? 'border-l-2 !border-l-blue/50' : ''}`}>
      <div className="flex items-start gap-2 p-3 sm:p-4">
        <span className="font-mono text-xs text-tx3 tabular-nums w-5 pt-1 shrink-0">{i + 1}</span>
        <button type="button" className="flex-1 min-w-0 text-left" onClick={() => setOpen(o => !o)} aria-expanded={open}>
          <p className="text-sm font-bold text-white break-words">{q.label || <span className="text-tx3">Nouvelle question</span>}{q.required && <span className="text-blue-l"> *</span>}</p>
          <p className="mt-1 flex flex-wrap gap-1.5">
            <span className="chip !py-0.5">{TYPE_LABEL[q.type]}</span>
            {linked && <span className="chip !py-0.5">avec la précédente</span>}
            {mapLabel && <span className="chip !py-0.5 !border-blue/30 !text-blue-t">→ {mapLabel}</span>}
            {points > 0 && <span className="chip !py-0.5 font-mono">{points} pt{points > 1 ? 's' : ''} max</span>}
          </p>
        </button>
        <div className="flex items-center shrink-0">
          <IconBtn label="Monter" disabled={i === 0} onClick={() => onMove(-1)} d="m18 15-6-6-6 6" />
          <IconBtn label="Descendre" disabled={i === total - 1} onClick={() => onMove(1)} d="m6 9 6 6 6-6" />
        </div>
      </div>
      {open && (
        <div className="px-3 sm:px-4 pb-4 pt-1 space-y-3 border-t border-white/8">
          <div className="grid sm:grid-cols-[1fr_180px] gap-3 pt-3">
            <Field label="Question"><input className="input" value={q.label} maxLength={300} onChange={e => onChange({ label: e.target.value })} autoFocus={!q.label} /></Field>
            <Field label="Type">
              <select className="select" value={q.type} onChange={e => setType(e.target.value)}>
                {Object.entries(TYPE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <Field label="Aide (facultatif)"><input className="input" value={q.help || ''} maxLength={300} onChange={e => onChange({ help: e.target.value })} /></Field>
            {!choice && q.type !== 'consent'
              ? <Field label="Exemple dans le champ"><input className="input" value={q.placeholder || ''} maxLength={120} onChange={e => onChange({ placeholder: e.target.value })} /></Field>
              : <span className="hidden sm:block" />}
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <Field label="Remplit le champ de la fiche" hint={compatible.length ? 'Seulement si le champ est vide : une saisie existante est gardée.' : 'Aucun champ pour ce type de question.'}>
              <select className="select" value={q.map || ''} onChange={e => onChange({ map: e.target.value || undefined })} disabled={!compatible.length}>
                <option value="">Aucun</option>
                {compatible.map(m => <option key={m.key} value={m.key}>{m.label}</option>)}
              </select>
            </Field>
            {!choice && q.type !== 'consent' && (
              <Field label="Points si répondu" hint="Compte dans le score de qualification.">
                <input className="input" type="number" min={-10} max={20} value={q.points ?? 0} onChange={e => onChange({ points: Number(e.target.value) })} />
              </Field>
            )}
            {q.type === 'multiple' && (
              <Field label="Points au plus" hint="Plafond pour cette question (vide : pas de plafond).">
                <input className="input" type="number" min={0} max={100} value={q.cap ?? ''} onChange={e => onChange({ cap: e.target.value === '' ? undefined : Number(e.target.value) })} />
              </Field>
            )}
          </div>
          {choice && (
            <div className="space-y-2">
              <p className="label">Réponses et points</p>
              <ul className="space-y-2">
                {q.options.map((o, k) => (
                  <li key={k} className="grid grid-cols-[1fr_64px_auto] sm:grid-cols-[1fr_72px_auto] gap-2 items-center">
                    <div className="min-w-0 space-y-1.5">
                      <input className="input" value={o.label} maxLength={120} onChange={e => setOpt(k, { label: e.target.value })} aria-label={`Réponse ${k + 1}`} />
                      {q.type === 'range' && (
                        <div className="flex items-center gap-1.5 text-xs text-tx3">
                          <input className="input !py-1.5 !text-xs" type="number" placeholder="min" value={o.min ?? ''} onChange={e => setOpt(k, { min: e.target.value === '' ? null : Number(e.target.value) })} aria-label="Minimum" />
                          <span>à</span>
                          <input className="input !py-1.5 !text-xs" type="number" placeholder="max" value={o.max ?? ''} onChange={e => setOpt(k, { max: e.target.value === '' ? null : Number(e.target.value) })} aria-label="Maximum" />
                        </div>
                      )}
                      {q.type === 'single' && q.map === 'signature_prevue' && (
                        <div className="flex items-center gap-1.5 text-xs text-tx3">
                          <span className="shrink-0">Signature dans</span>
                          <input className="input !py-1.5 !text-xs !w-20" type="number" min={0} value={o.days ?? ''} onChange={e => setOpt(k, { days: e.target.value === '' ? undefined : Number(e.target.value) })} aria-label="Jours" />
                          <span>jours</span>
                        </div>
                      )}
                    </div>
                    <input className="input font-mono text-center !px-1" type="number" min={-10} max={20} value={o.points ?? 0} onChange={e => setOpt(k, { points: Number(e.target.value) })} aria-label="Points" title="Points" />
                    <IconBtn label="Retirer cette réponse" disabled={q.options.length <= 1} onClick={() => onChange({ options: q.options.filter((_, j) => j !== k) })} d="M18 6 6 18M6 6l12 12" />
                  </li>
                ))}
              </ul>
              <button type="button" className="btn-ghost btn-sm" onClick={() => onChange({ options: [...q.options, { value: '', label: `Réponse ${String.fromCharCode(65 + q.options.length)}`, points: 0 }] })}>+ Réponse</button>
            </div>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <div className="flex flex-wrap gap-x-5 gap-y-2">
              <label className="flex items-center gap-2 text-sm text-tx cursor-pointer min-h-[36px]">
                <input type="checkbox" className="w-4 h-4 accent-[#2E44FF]" checked={q.required} onChange={e => onChange({ required: e.target.checked })} /> Obligatoire
              </label>
              {i > 0 && (
                <label className="flex items-center gap-2 text-sm text-tx cursor-pointer min-h-[36px]">
                  <input type="checkbox" className="w-4 h-4 accent-[#2E44FF]" checked={Boolean(linked)} onChange={e => setLinked(e.target.checked)} /> Sur le même écran que la précédente
                </label>
              )}
            </div>
            <button type="button" className="text-xs text-tx3 hover:text-red underline underline-offset-2 min-h-[36px]" onClick={onRemove}>Supprimer la question</button>
          </div>
        </div>
      )}
    </li>
  )
}

function IconBtn({ label, d, ...props }) {
  return (
    <button type="button" aria-label={label} title={label} {...props}
      className="p-2 rounded-lg text-tx3 hover:text-white hover:bg-white/5 disabled:opacity-30 disabled:hover:bg-transparent min-w-[36px] min-h-[36px] flex items-center justify-center">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
    </button>
  )
}
