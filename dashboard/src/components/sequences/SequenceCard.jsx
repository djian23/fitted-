import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api'
import { domainLabel } from '../../lib/domains'
import { Alert, fmtInt, fmtPct, timeAgo } from '../ui'
import { Icon, Tags, Timeline, Toggle, plural } from './parts'

/**
 * Taux de réponse = prospects ayant répondu / prospects contactés.
 * L'API ne donne pas le nombre de prospects contactés : on prend le plus petit entre les inscrits
 * et les messages envoyés (un prospect contacté a reçu au moins un message).
 */
export function replyRate(s) {
  const contacted = (s.contacted_count ?? Math.min(s.enrolled_count || 0, s.sent_count || 0))
  return contacted > 0 ? Math.min(100, (100 * (s.replied_count || 0)) / contacted) : null
}

function Stat({ label, value, tone, title }) {
  const color = !value ? 'text-tx3' : { green: 'text-green', red: 'text-red', blue: 'text-blue-t' }[tone] || 'text-white'
  return (
    <div className="bg-s2 border border-white/8 rounded-xl px-2.5 py-2 min-w-0" title={title}>
      <b className={`block font-mono text-lg leading-tight font-bold tabular-nums ${color}`}>{fmtInt(value || 0)}</b>
      <span className="block text-[11px] leading-tight text-tx3 mt-0.5 truncate">{label}</span>
    </div>
  )
}

export default function SequenceCard({ seq, settings, onChanged, onEdit, onDuplicate }) {
  const [busy, setBusy]       = useState(false)
  const [error, setError]     = useState('')
  const [refused, setRefused] = useState('')   // message de l'API quand la suppression est refusée

  const steps = seq.steps || []
  const rate = replyRate(seq)
  const isEmail = seq.canal === 'email'
  const mailOff = isEmail && settings?.mail?.connected === false
  const instaOff = seq.canal === 'instagram_dm' && settings?.integrations && !settings.integrations.instagram_username
    && !settings.integrations.unipile
  // Étapes LinkedIn (canal de la séquence ou d'une étape) : envoyées par Unipile
  const usesLinkedin = seq.canal === 'linkedin' || steps.some(s => s.canal === 'linkedin')
  const linkedinOff = usesLinkedin && settings?.integrations && !settings.integrations.unipile_linkedin

  async function setActive(active) {
    setBusy(true); setError('')
    try {
      await api.updateSequence(seq.id, { active })
      if (active) setRefused('')
      await onChanged()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    const n = seq.enrolled_count || 0
    if (!window.confirm(`Supprimer la séquence « ${seq.nom} » ?${n ? ` ${plural(n, 'prospect inscrit', 'prospects inscrits')} en ${n > 1 ? 'seront retirés' : 'sera retiré'}.` : ''}`)) return
    setBusy(true); setError(''); setRefused('')
    try {
      await api.deleteSequence(seq.id)
      await onChanged(`Séquence « ${seq.nom} » supprimée.`)
    } catch (e) {
      setRefused(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <article className="card p-4 sm:p-5 space-y-3.5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-base font-bold text-white leading-snug break-words">{seq.nom}</h3>
          <p className="text-xs text-tx3 mt-0.5">Créée {timeAgo(seq.created_at)}</p>
        </div>
        <div className="flex items-center gap-2.5 shrink-0">
          <span className={`inline-flex items-center gap-1.5 text-xs font-bold whitespace-nowrap ${seq.active ? 'text-green' : 'text-amber'}`}>
            <span className={`w-1.5 h-1.5 rounded-full ${seq.active ? 'bg-green' : 'bg-amber'}`} />
            {seq.active ? 'Active' : 'En pause'}
          </span>
          <Toggle checked={Boolean(seq.active)} onChange={setActive} busy={busy}
            label={seq.active ? `Mettre en pause « ${seq.nom} »` : `Réactiver « ${seq.nom} »`} />
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-x-2 gap-y-2">
        <Tags target={seq.target_type} canal={seq.canal} />
        <span className="text-xs text-tx2 ml-1">{plural(steps.length, 'étape')}</span>
        <Timeline steps={steps} />
      </div>

      <p className="text-sm text-tx2 flex items-start gap-2">
        <Icon name="users" size={15} className="mt-[3px] text-tx3" />
        {seq.auto_enroll ? (
          <span>
            Inscription automatique : <span className="text-tx">{seq.auto_domaine ? domainLabel(seq.auto_domaine) : 'tous les domaines'}</span>
            {' · '}<span className="text-tx">{seq.auto_score_min > 0 ? `score ${seq.auto_score_min}/100 et plus` : 'tous les scores'}</span>
            {!seq.active && <span className="text-tx3"> (suspendue pendant la pause)</span>}
          </span>
        ) : (
          <span>
            Inscription à la main : sélectionne des prospects dans{' '}
            <Link to={`/prospects?type=${seq.target_type}`} className="link">Prospects</Link>, puis « Ajouter à une séquence ».
          </span>
        )}
      </p>

      <div className="grid grid-cols-4 lg:grid-cols-[repeat(8,minmax(0,1fr))_minmax(0,1.5fr)] gap-1.5">
        <Stat label="Inscrits"  value={seq.enrolled_count}  title="Prospects ajoutés à cette séquence" />
        <Stat label="En cours"  value={seq.active_count}    tone="blue" title="Prospects qui attendent encore un message" />
        <Stat label="Terminés"  value={seq.completed_count} title="Prospects qui ont reçu toutes les étapes sans répondre" />
        <Stat label="Échecs"    value={seq.failed_count}    tone="red" title="Envois impossibles : adresse absente ou rejetée" />
        <Stat label="Envoyés"   value={seq.sent_count}      title="Messages partis, toutes étapes confondues" />
        <Stat label="Réponses"  value={seq.replied_count}   title="Prospects qui ont répondu (hors réponses automatiques)" />
        <Stat label="Positives" value={seq.positive_count}  tone="green" title="Prospects dont la réponse est positive" />
        <Stat label="Négatives" value={seq.negative_count}  tone="red" title="Prospects dont la réponse est négative" />
        <div className="col-span-4 lg:col-span-1 bg-s2 border border-white/8 rounded-xl px-3 py-2 flex lg:block items-baseline justify-between gap-3"
          title="Prospects ayant répondu ÷ prospects contactés. Les réponses automatiques et les adresses rejetées ne comptent pas.">
          <b className={`font-mono text-lg leading-tight font-bold tabular-nums whitespace-nowrap lg:block ${rate == null ? 'text-tx3' : 'text-white'}`}>{rate == null ? '—' : fmtPct(rate)}</b>
          <span className="text-[11px] leading-tight text-tx3 lg:block lg:mt-0.5 order-first lg:order-none">
            Taux de réponse<span className="lg:hidden"> · réponses / prospects contactés</span>
          </span>
        </div>
      </div>

      {seq.active && mailOff && (
        <p className="text-xs text-amber">Boîte mail non connectée : les emails de cette séquence restent en attente.</p>
      )}
      {seq.active && instaOff && (
        <p className="text-xs text-amber">
          Compte Instagram non connecté : les DM ne partent pas. <Link to="/settings" className="underline underline-offset-2">Le connecter dans Réglages</Link>
        </p>
      )}

      {seq.active && linkedinOff && (
        <p className="text-xs text-amber">
          Aucun compte LinkedIn connecté : les étapes LinkedIn attendent. <Link to="/settings#messageries" className="underline underline-offset-2">Connecter LinkedIn</Link>
        </p>
      )}

      {error && <Alert tone="error">{error}</Alert>}
      {refused && (
        <div className="rounded-xl border border-amber/30 bg-amber/10 px-3.5 py-3 text-sm text-amber space-y-2.5" role="alert">
          <p>{refused}</p>
          {seq.active
            ? <button className="btn-white btn-sm min-h-[40px] sm:min-h-0" onClick={() => setActive(false)} disabled={busy}>Mettre en pause</button>
            : <p className="text-tx2">Elle est en pause : plus rien ne part, et son historique est conservé.</p>}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 pt-0.5">
        <button className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={onEdit}>Modifier</button>
        <button className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={onDuplicate}>Dupliquer</button>
        <button className="btn-ghost btn-sm !border-red/40 !text-red hover:!bg-red/10 min-h-[40px] sm:min-h-0 ml-auto" onClick={remove} disabled={busy}>Supprimer</button>
      </div>
    </article>
  )
}
