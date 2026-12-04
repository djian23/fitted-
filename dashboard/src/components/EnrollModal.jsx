import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, notifyChanged } from '../api'
import { Alert, Modal } from './ui'

/** Ajouter des prospects (ids) à une séquence d'envoi. kind = 'brand' | 'creator'. */
export default function EnrollModal({ kind, ids, onClose, onDone }) {
  const [sequences, setSequences] = useState(null)
  const [chosen, setChosen]       = useState('')
  const [result, setResult]       = useState(null)
  const [error, setError]         = useState('')
  const [busy, setBusy]           = useState(false)

  useEffect(() => {
    api.sequences()
      .then(d => {
        const list = d.data.filter(s => s.target_type === kind)
        setSequences(list)
        if (list.length) setChosen(list[0].id)
      })
      .catch(e => setError(e.message))
  }, [kind])

  async function submit() {
    setBusy(true); setError('')
    try {
      setResult(await api.enroll(chosen, ids))
      notifyChanged()
      onDone?.()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const n = ids.length
  return (
    <Modal
      title={`Ajouter ${n} prospect${n > 1 ? 's' : ''} à une séquence`} onClose={onClose}
      footer={result
        ? <button className="btn-blue" onClick={onClose}>Fermer</button>
        : <>
            <button className="btn-ghost" onClick={onClose}>Annuler</button>
            <button className="btn-blue" onClick={submit} disabled={busy || !chosen}>{busy ? 'Ajout…' : 'Ajouter'}</button>
          </>}
    >
      {error && <Alert tone="error">{error}</Alert>}
      {result ? (
        <div className="space-y-2 text-sm">
          <Alert tone={result.added ? 'success' : 'warn'}>{result.added} ajouté{result.added > 1 ? 's' : ''} : le premier message part au prochain créneau d’envoi.</Alert>
          {result.deja_inscrits > 0 && <p className="text-tx2">· {result.deja_inscrits} déjà dans cette séquence</p>}
          {result.sans_contact > 0  && <p className="text-tx2">· {result.sans_contact} sans moyen de contact pour ce canal</p>}
          {result.fermes > 0        && <p className="text-tx2">· {result.fermes} déjà traité{result.fermes > 1 ? 's' : ''} (répondu, signé, perdu…)</p>}
        </div>
      ) : sequences === null ? (
        <p className="text-sm text-tx3">Chargement…</p>
      ) : sequences.length === 0 ? (
        <p className="text-sm text-tx2">
          Aucune séquence pour {kind === 'brand' ? 'les marques' : 'les créateurs'}.{' '}
          <Link to="/sequences" className="link" onClick={onClose}>Créer une séquence</Link>
        </p>
      ) : (
        <div className="space-y-2">
          {sequences.map(s => (
            <label key={s.id} className={`flex items-center gap-3 p-3 rounded-xl border cursor-pointer ${chosen === s.id ? 'border-blue/60 bg-blue/10' : 'border-white/10 hover:border-white/20'}`}>
              <input type="radio" name="seq" className="accent-[#2E44FF]" checked={chosen === s.id} onChange={() => setChosen(s.id)} />
              <span className="min-w-0">
                <span className="block text-sm font-bold text-white truncate">{s.nom}</span>
                <span className="block text-xs text-tx3 font-mono">
                  {s.canal === 'email' ? 'Email' : 'DM Instagram'} · {s.steps.length} étape{s.steps.length > 1 ? 's' : ''}{!s.active && ' · en pause'}
                </span>
              </span>
            </label>
          ))}
        </div>
      )}
    </Modal>
  )
}
