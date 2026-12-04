import { useState } from 'react'
import { api, notifyChanged } from '../api'
import { Alert, Field, Modal } from './ui'

/** Écrire un email à un prospect. L'envoi part de la boîte connectée, en moins d'une minute. */
export default function EmailComposer({ kind, id, to, name, defaultSubject = '', defaultBody = '', onClose, onSent }) {
  const [subject, setSubject] = useState(defaultSubject)
  const [body, setBody]       = useState(defaultBody)
  const [busy, setBusy]       = useState(false)
  const [error, setError]     = useState('')

  async function submit() {
    setBusy(true); setError('')
    try {
      await api.sendEmail(kind, id, subject, body)
      notifyChanged()
      onSent?.()
      onClose()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      title={`Email à ${name}`} onClose={onClose} width="max-w-xl"
      footer={<>
        <button className="btn-ghost" onClick={onClose}>Annuler</button>
        <button className="btn-blue" onClick={submit} disabled={busy || !subject.trim() || !body.trim()}>
          {busy ? 'Envoi…' : 'Envoyer'}
        </button>
      </>}
    >
      <p className="text-sm text-tx2">À : <span className="font-mono text-tx">{to || 'aucune adresse'}</span></p>
      <Field label="Objet"><input className="input" value={subject} onChange={e => setSubject(e.target.value)} /></Field>
      <Field label="Message" hint="Ta signature est ajoutée automatiquement.">
        <textarea className="input h-56 resize-y" value={body} onChange={e => setBody(e.target.value)} />
      </Field>
      {error && <Alert tone="error">{error}</Alert>}
    </Modal>
  )
}
