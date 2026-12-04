import { useCallback, useEffect, useMemo, useState } from 'react'
import { contractsApi } from '../../lib/contracts-api'
import { Alert, Modal, Notice, Seg, Spinner } from '../ui'
import { renderContract, variablesIn } from './markdown'
import { DOC_CLS, KIND, ROLE } from './shared'

const IDENTITY = [
  ['raison_sociale', 'Raison sociale'], ['forme', 'Forme juridique et capital'], ['siren', 'SIREN'], ['adresse', 'Adresse du siège'],
  ['representant', 'Représentant qui signe'], ['qualite', 'Qualité (ex. Président)'], ['email', 'Email des contrats'],
]

/** Onglet Modèles : identité de Fitted reprise dans les contrats, et modèles modifiables. */
export default function Templates() {
  const [data, setData]       = useState(null)
  const [archived, setArchived] = useState(false)
  const [error, setError]     = useState('')
  const [editing, setEditing] = useState(null)     // modèle en cours de modification, ou {} pour un nouveau

  const load = useCallback(() => {
    contractsApi.templates(archived).then(r => { setData(r); setError('') }).catch(e => setError(e.message))
  }, [archived])
  useEffect(load, [load])

  async function toggle(t) {
    setError('')
    try {
      if (archived) await contractsApi.restoreTemplate(t.id)
      else if (window.confirm(`Archiver le modèle « ${t.titre} » ? Les contrats déjà créés ne changent pas.`)) await contractsApi.archiveTemplate(t.id)
      load()
    } catch (e) { setError(e.message) }
  }

  return (
    <div className="space-y-5">
      <Identity />
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Seg value={archived} onChange={setArchived} label="Modèles" options={[[false, 'Modèles actifs'], [true, 'Archivés']]} />
          <button type="button" className="btn-ghost min-h-[44px] sm:min-h-0" onClick={() => setEditing({})}>Nouveau modèle</button>
        </div>
        {error && <Alert tone="error">{error}</Alert>}
        {!data && !error && <Notice><span className="inline-flex items-center gap-2"><Spinner /> Chargement des modèles…</span></Notice>}
        {data && data.data.length === 0 && <Notice>{archived ? 'Aucun modèle archivé.' : 'Aucun modèle actif.'}</Notice>}
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3">
          {data?.data.map(t => (
            <article key={t.id} className="card p-4 sm:p-5 flex flex-col gap-3">
              <div className="space-y-1.5 flex-1">
                <span className="chip">{KIND[t.kind] || t.kind}</span>
                <h3 className="text-base font-bold text-white leading-snug">{t.titre}</h3>
                {t.description && <p className="text-sm text-tx2">{t.description}</p>}
                <p className="text-xs text-tx3">Signataires : {t.signers.map(r => ROLE[r]).join(', ')} · {t.variables.length} variables</p>
              </div>
              <div className="flex flex-wrap gap-2">
                {!archived && <button type="button" className="btn-ghost btn-sm min-h-[40px]" onClick={() => setEditing(t)}>Modifier</button>}
                <button type="button" className="btn-ghost btn-sm min-h-[40px]" onClick={() => toggle(t)}>{archived ? 'Restaurer' : 'Archiver'}</button>
              </div>
            </article>
          ))}
        </div>
        {data && <p className="text-xs text-amber/90">{data.warning}</p>}
      </section>
      {editing && data && <TemplateEditor t={editing} catalog={data.catalog} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load() }} />}
    </div>
  )
}

function Identity() {
  const [form, setForm]   = useState(null)
  const [saved, setSaved] = useState(null)
  const [busy, setBusy]   = useState(false)
  const [msg, setMsg]     = useState(null)
  useEffect(() => { contractsApi.identity().then(d => { setForm(d); setSaved(d) }).catch(e => setMsg(['error', e.message])) }, [])
  if (!form) return msg ? <Alert tone="error">{msg[1]}</Alert> : null
  const dirty = JSON.stringify(form) !== JSON.stringify(saved)
  const empty = IDENTITY.filter(([k]) => !String(form[k] || '').trim()).length

  async function save() {
    setBusy(true); setMsg(null)
    try { const d = await contractsApi.saveIdentity(form); setForm(d); setSaved(d); setMsg(['success', 'Identité enregistrée : elle sera reprise dans les prochains contrats.']) }
    catch (e) { setMsg(['error', e.message]) } finally { setBusy(false) }
  }
  return (
    <section className="card p-4 sm:p-5 space-y-4">
      <div>
        <h2 className="text-sm font-bold text-white">Identité de Fitted dans les contrats</h2>
        <p className="text-xs text-tx3 mt-0.5">Réglée une fois, reprise dans chaque nouveau contrat.{empty ? ` ${empty} champ${empty > 1 ? 's' : ''} à compléter.` : ''}</p>
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {IDENTITY.map(([k, label]) => (
          <label key={k} className={`block space-y-1.5 min-w-0 ${k === 'adresse' ? 'sm:col-span-2' : ''}`}>
            <span className="label">{label}</span>
            <input className="input" value={form[k] || ''} maxLength={300} onChange={e => setForm(f => ({ ...f, [k]: e.target.value }))} />
          </label>
        ))}
      </div>
      {msg && <Alert tone={msg[0]}>{msg[1]}</Alert>}
      <button type="button" className="btn-blue min-h-[44px] sm:min-h-0" onClick={save} disabled={!dirty || busy}>{busy ? 'Enregistrement…' : 'Enregistrer'}</button>
    </section>
  )
}

const BLANK = '# Titre du contrat\n\nModèle à faire valider par un avocat avant usage.\n\nFait le {{date}}, entre **{{fitted.raison_sociale}}** et **{{marque.nom}}**.\n\n## 1. Objet\n\n…\n'

function TemplateEditor({ t, catalog, onClose, onSaved }) {
  const isNew = !t.id
  const [titre, setTitre] = useState(t.titre || '')
  const [description, setDescription] = useState(t.description || '')
  const [kind, setKind]   = useState(t.kind || 'marque')
  const [body, setBody]   = useState(t.body || BLANK)
  const [view, setView]   = useState('edit')
  const [busy, setBusy]   = useState(false)
  const [error, setError] = useState('')
  const html = useMemo(() => renderContract(body, {}), [body])
  const used = useMemo(() => variablesIn(body), [body])

  async function save() {
    setBusy(true); setError('')
    try {
      if (isNew) await contractsApi.createTemplate({ titre: titre.trim(), description: description.trim() || null, kind, body })
      else await contractsApi.updateTemplate(t.id, { titre: titre.trim(), description: description.trim() || null, body })
      onSaved()
    } catch (e) { setError(e.message); setBusy(false) }
  }

  return (
    <Modal title={isNew ? 'Nouveau modèle' : 'Modifier le modèle'} onClose={onClose} width="max-w-4xl" footer={<>
      <button type="button" className="btn-ghost min-h-[44px] sm:min-h-0" onClick={onClose} disabled={busy}>Annuler</button>
      <button type="button" className="btn-blue min-h-[44px] sm:min-h-0" onClick={save} disabled={busy || titre.trim().length < 2 || body.trim().length < 10}>
        {busy ? 'Enregistrement…' : 'Enregistrer le modèle'}
      </button>
    </>}>
      <div className="grid sm:grid-cols-2 gap-3">
        <label className="block space-y-1.5"><span className="label">Titre</span>
          <input className="input" value={titre} maxLength={200} onChange={e => setTitre(e.target.value)} /></label>
        <label className="block space-y-1.5"><span className="label">Type</span>
          <select className="select" value={kind} onChange={e => setKind(e.target.value)} disabled={!isNew}>
            {Object.entries(KIND).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select></label>
      </div>
      <label className="block space-y-1.5"><span className="label">Description</span>
        <input className="input" value={description} maxLength={500} onChange={e => setDescription(e.target.value)} /></label>
      <Seg value={view} onChange={setView} label="Affichage" options={[['edit', 'Texte'], ['preview', 'Aperçu']]} />
      {view === 'edit' ? (
        <textarea className="input font-mono !text-[13px] h-[360px] resize-y leading-relaxed" value={body} onChange={e => setBody(e.target.value)} />
      ) : (
        <div className="card2 px-4 sm:px-6 py-5 max-h-[420px] overflow-y-auto"><div className={DOC_CLS} dangerouslySetInnerHTML={{ __html: html }} /></div>
      )}
      <details className="text-sm">
        <summary className="cursor-pointer text-tx2 hover:text-white">Variables disponibles ({used.length} utilisées)</summary>
        <p className="text-xs text-tx3 mt-2 mb-2"># titre, ## section, - liste, **gras**. Écris une variable entre doubles accolades ; toute nouvelle variable sera à remplir dans l’éditeur du contrat.</p>
        <ul className="grid sm:grid-cols-2 gap-x-4 gap-y-1">
          {catalog.map(v => (
            <li key={v.key} className="text-xs flex gap-2 min-w-0">
              <code className={`font-mono shrink-0 ${used.includes(v.key) ? 'text-blue-l' : 'text-tx2'}`}>{`{{${v.key}}}`}</code>
              <span className="text-tx3 truncate">{v.label}</span>
            </li>
          ))}
        </ul>
      </details>
      {error && <Alert tone="error">{error}</Alert>}
    </Modal>
  )
}
