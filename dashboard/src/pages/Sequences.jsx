import { useEffect, useState } from 'react'
import { api } from '../api'

export default function Sequences() {
  const [sequences, setSequences] = useState([])
  const [loading,   setLoading]   = useState(true)
  const [creating,  setCreating]  = useState(false)
  const [form,      setForm]      = useState({ name: '', canal: 'email', steps: [] })

  useEffect(() => {
    api.sequences()
      .then(d => setSequences(d.items || d))
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  function addStep() {
    setForm(f => ({ ...f, steps: [...f.steps, { body: '', delay_days: 3 }] }))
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
    if (!form.name || form.steps.length === 0) return
    await api.createSequence(form)
    const d = await api.sequences()
    setSequences(d.items || d)
    setForm({ name: '', canal: 'email', steps: [] })
    setCreating(false)
  }

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <p className="label mb-1">Automation</p>
          <h1 className="text-2xl font-extrabold text-white tracking-tight">Séquences</h1>
        </div>
        <button className="btn-blue" onClick={() => setCreating(c => !c)}>
          {creating ? 'Annuler' : '+ Nouvelle séquence'}
        </button>
      </div>

      {/* Create form */}
      {creating && (
        <form onSubmit={handleCreate} className="card p-6 space-y-5">
          <h3 className="text-sm font-bold text-white">Nouvelle séquence</h3>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label block mb-1.5">Nom</label>
              <input className="input" value={form.name} onChange={e => setForm(f => ({...f, name: e.target.value}))} placeholder="Ex: Outreach marques mode" required />
            </div>
            <div>
              <label className="label block mb-1.5">Canal</label>
              <select className="select" value={form.canal} onChange={e => setForm(f => ({...f, canal: e.target.value}))}>
                <option value="email">Email</option>
                <option value="instagram_dm">Instagram DM</option>
              </select>
            </div>
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <label className="label">Étapes</label>
              <button type="button" className="btn-ghost text-xs py-1" onClick={addStep}>+ Ajouter étape</button>
            </div>
            {form.steps.map((step, i) => (
              <div key={i} className="bg-s2 border border-white/8 rounded-xl p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs text-tx3">Étape {i + 1}</span>
                  {i > 0 && (
                    <div className="flex items-center gap-2">
                      <label className="label">Délai</label>
                      <input
                        type="number" min="1" max="30"
                        className="input w-16 text-center"
                        value={step.delay_days}
                        onChange={e => updateStep(i, 'delay_days', e.target.value)}
                      />
                      <span className="text-xs text-tx3">jours après</span>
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

          <div className="flex justify-end gap-3">
            <button type="button" className="btn-ghost" onClick={() => setCreating(false)}>Annuler</button>
            <button type="submit" className="btn-blue" disabled={!form.name || form.steps.length === 0}>
              Créer la séquence
            </button>
          </div>
        </form>
      )}

      {/* List */}
      <div className="space-y-3">
        {loading ? (
          <div className="card py-16 text-center text-tx3">Chargement…</div>
        ) : sequences.length === 0 ? (
          <div className="card py-16 text-center">
            <p className="text-tx3 mb-2">Aucune séquence</p>
            <button className="btn-ghost text-xs" onClick={() => setCreating(true)}>Créer votre première séquence →</button>
          </div>
        ) : sequences.map(s => (
          <div key={s.id} className="card p-5 flex items-center justify-between gap-4">
            <div className="flex-1">
              <div className="flex items-center gap-3 mb-1">
                <span className="text-sm font-bold text-white">{s.name}</span>
                <span className={`badge text-[10px] ${s.canal === 'email' ? 'bg-blue/15 text-blue-t' : 'bg-white/8 text-tx2'}`}>
                  {s.canal === 'email' ? '✉ Email' : '📱 DM'}
                </span>
              </div>
              <p className="text-xs text-tx3 font-mono">
                {(s.steps || []).length} étape{(s.steps || []).length > 1 ? 's' : ''} ·{' '}
                {s.active_count || 0} actifs · {s.completed_count || 0} terminés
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
    </div>
  )
}
