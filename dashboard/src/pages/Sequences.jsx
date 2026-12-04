import { useEffect, useState } from 'react'
import { api } from '../api'
import { Page, PageHeader, Notice } from '../components/ui'

const EMPTY = { nom: '', canal: 'email', target_type: 'brand', steps: [{ body: '', delay_days: 0 }] }

export default function Sequences() {
  const [sequences, setSequences] = useState([])
  const [loading,   setLoading]   = useState(true)
  const [creating,  setCreating]  = useState(false)
  const [error,     setError]     = useState('')
  const [form,      setForm]      = useState(EMPTY)

  useEffect(() => {
    api.sequences()
      .then(d => setSequences(d.data))
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  function addStep() {
    setForm(f => ({ ...f, steps: [...f.steps, { body: '', delay_days: 3 }] }))
  }

  function removeStep(i) {
    setForm(f => ({ ...f, steps: f.steps.filter((_, j) => j !== i) }))
  }

  function updateStep(i, field, val) {
    setForm(f => {
      const steps = [...f.steps]
      steps[i] = { ...steps[i], [field]: field === 'delay_days' ? Number(val) : val }
      return { ...f, steps }
    })
  }

  async function handleCreate(e) {
    e.preventDefault()
    setError('')
    try {
      await api.createSequence(form)
      const d = await api.sequences()
      setSequences(d.data)
      setForm(EMPTY)
      setCreating(false)
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <Page width="max-w-5xl">
      <PageHeader
        eyebrow="Automation"
        title="Séquences"
        right={
          <button className="btn-blue w-full sm:w-auto" onClick={() => setCreating(c => !c)}>
            {creating ? 'Annuler' : '+ Nouvelle séquence'}
          </button>
        }
      />

      {/* Create form */}
      {creating && (
        <form onSubmit={handleCreate} className="card p-4 sm:p-6 space-y-5">
          <h3 className="text-sm font-bold text-white">Nouvelle séquence</h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="label block mb-1.5">Nom</label>
              <input className="input" value={form.nom} onChange={e => setForm(f => ({...f, nom: e.target.value}))} placeholder="Ex: Outreach marques mode" required />
            </div>
            <div>
              <label className="label block mb-1.5">Canal</label>
              <select className="select" value={form.canal} onChange={e => setForm(f => ({...f, canal: e.target.value}))}>
                <option value="email">Email</option>
                <option value="instagram_dm">Instagram DM</option>
              </select>
            </div>
            <div>
              <label className="label block mb-1.5">Cible</label>
              <select className="select" value={form.target_type} onChange={e => setForm(f => ({...f, target_type: e.target.value}))}>
                <option value="brand">Marques</option>
                <option value="creator">Créateurs</option>
              </select>
            </div>
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <label className="label">Étapes</label>
              <button type="button" className="btn-ghost text-xs py-1" onClick={addStep}>+ Ajouter étape</button>
            </div>
            {form.steps.map((step, i) => (
              <div key={i} className="bg-s2 border border-white/8 rounded-xl p-3 sm:p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs text-tx2">Étape {i + 1}{i === 0 && ' · envoi immédiat'}</span>
                  {i > 0 && (
                    <div className="flex items-center gap-2">
                      <input
                        type="number" min="1" max="30" aria-label="Délai en jours"
                        className="input w-16 text-center py-1.5"
                        value={step.delay_days}
                        onChange={e => updateStep(i, 'delay_days', e.target.value)}
                      />
                      <span className="text-xs text-tx3">jours après</span>
                      <button type="button" onClick={() => removeStep(i)} className="ml-1 p-1.5 text-tx3 hover:text-red" aria-label={`Supprimer l'étape ${i + 1}`}>
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>
                      </button>
                    </div>
                  )}
                </div>
                <textarea
                  className="input resize-none h-28"
                  placeholder="Corps du message / template…"
                  value={step.body}
                  onChange={e => updateStep(i, 'body', e.target.value)}
                />
              </div>
            ))}
          </div>

          <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-3">
            <button type="button" className="btn-ghost" onClick={() => setCreating(false)}>Annuler</button>
            <button type="submit" className="btn-blue" disabled={!form.nom || form.steps.some(st => !st.body.trim())}>
              Créer la séquence
            </button>
          </div>
        </form>
      )}

      {error && <Notice tone="error">{error}</Notice>}

      {/* List */}
      <div className="space-y-3">
        {loading ? (
          <Notice>Chargement…</Notice>
        ) : sequences.length === 0 ? (
          <div className="card py-16 text-center">
            <p className="text-tx3 mb-2">Aucune séquence</p>
            <button className="btn-ghost text-xs" onClick={() => setCreating(true)}>Créer votre première séquence →</button>
          </div>
        ) : sequences.map(s => (
          <div key={s.id} className="card p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 sm:gap-4">
            <div className="flex-1 min-w-0">
              <div className="flex flex-wrap items-center gap-2 mb-1.5">
                <span className="text-sm font-bold text-white">{s.nom}</span>
                <span className="badge text-[10px] bg-white/5 text-tx2">{s.target_type === 'brand' ? 'Marques' : 'Créateurs'}</span>
                <span className={`badge text-[10px] ${s.canal === 'email' ? 'bg-blue/15 text-blue-t' : 'bg-white/8 text-tx2'}`}>
                  {s.canal === 'email' ? '✉ Email' : '📱 DM'}
                </span>
              </div>
              <p className="text-xs text-tx2 font-mono">
                {(s.steps || []).length} étape{(s.steps || []).length > 1 ? 's' : ''} ·{' '}
                {s.active_count || 0} actifs · {s.completed_count || 0} terminés · {s.replied_count || 0} réponses
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <div className="flex gap-1">
                {(s.steps || []).map((_, i) => (
                  <div key={i} className="w-6 h-1.5 rounded-full bg-blue/30" />
                ))}
              </div>
            </div>
          </div>
        ))}
      </div>
    </Page>
  )
}
