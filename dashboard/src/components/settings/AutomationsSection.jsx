import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../../api'
import { Alert, Spinner, fmtDate, timeAgo } from '../ui'
import { SM, SectionHead, StatePill, errText } from './common'

// D'après worker/scheduler.py (heure de Paris).
const TASKS = [
  {
    id: 'send_sequences', name: 'Envois et relances', needsMail: true,
    when: 'Du lundi au vendredi, de 9 h à 18 h, toutes les 15 min',
    what: 'Inscrit les prospects qualifiés dans tes séquences en inscription automatique, puis envoie les emails et les relances arrivés à échéance : 6 emails au plus par passage, espacés de 20 à 45 secondes, sans dépasser ta limite par jour. Envoie aussi les messages Instagram des séquences (2 au plus par passage).',
  },
  {
    id: 'poll_replies', name: 'Lecture des réponses', needsMail: true,
    when: 'Toutes les 10 min, tous les jours',
    what: 'Lit ta boîte de réception et rattache chaque réponse au bon prospect. Les relances s’arrêtent dès qu’il répond ; une tâche « Répondre à… » est créée, et un refus le passe en « Perdu ».',
  },
  {
    id: 'enrich_websites', name: 'Analyse des sites',
    when: 'Toutes les 30 min, tous les jours',
    what: 'Visite le site des nouvelles marques (40 à la fois) pour y trouver un email de contact, le compte Instagram, la page LinkedIn, et voir s’il y a une boutique en ligne.',
  },
  {
    id: 'score_all', name: 'Calcul des scores',
    when: 'Toutes les 5 min, tous les jours',
    what: 'Recalcule le score sur 100 de chaque prospect (joignabilité, boutique en ligne, publicité, audience, engagement, activité…) et passe en « Qualifié » ceux qui atteignent 40 et sont joignables. Quand l’IA a donné son avis, il compte pour 40 % du score. Ne fait jamais reculer un statut.',
  },
  {
    id: 'analyse_ia', name: 'Analyse IA des prospects', needsLlm: true,
    when: 'Toutes les 20 min, tous les jours',
    what: 'Fait lire 30 fiches à une IA gratuite (Groq, Gemini, Cloudflare, OpenRouter… selon les services branchés) : avis sur 100, raison en une phrase, première phrase de message personnalisée et domaine deviné s’il manque. Quand un modèle ou un service atteint sa limite, le robot passe tout seul au suivant. Seules les infos publiques de la fiche sont envoyées (jamais d’email ni de téléphone).',
  },
  {
    id: 'recurring_searches', name: 'Recherches récurrentes',
    when: 'Chaque nuit à 2 h 30',
    what: 'Relance toutes les recherches que tu as marquées comme récurrentes, pour trouver de nouveaux prospects sans y penser.',
  },
]

const RUN = {
  pending: ['En attente', 'amber'], running: ['En cours', 'blue'], done: ['Terminé', 'green'], failed: ['Échec', 'red'],
}
const busy = (run) => run && (run.status === 'pending' || run.status === 'running')

// L'API parle de « job » et de « worker » : on traduit pour le fondateur.
const plain = (msg = '') => msg
  .replace(/Ce job est déjà en attente ou en cours/i, 'Cette tâche est déjà en attente ou en cours')
  .replace(/Job inconnu.*/i, 'Tâche inconnue')
  .replace(/\bdu worker\b/gi, 'du robot')

export default function AutomationsSection({ settings }) {
  const { worker, mail } = settings
  const mailReady = mail.connected || worker.mail
  // L'analyse IA tourne dès qu'un service d'IA gratuite est branché (clé, ou accès sans clé activé).
  const llmReady = settings.llm?.providers ? settings.llm.active > 0 : Boolean(settings.integrations?.openrouter_api_key)
  const [runs, setRuns] = useState(null)
  const [error, setError] = useState('')
  const [starting, setStarting] = useState('')
  const [rowError, setRowError] = useState({})
  const polls = useRef(0)
  const timer = useRef(null)

  const load = useCallback(async () => {
    try {
      const { data } = await api.jobs()
      const map = Object.fromEntries(data.map(r => [r.job, r]))
      setRuns(map); setError('')
      return map
    } catch (e) {
      setError(errText(e))
      return null
    }
  }, [])

  // Tant qu'une tâche est en attente ou en cours, on relit son état (pendant 2 minutes au plus).
  const watch = useCallback((map) => {
    clearTimeout(timer.current)
    if (!map || !Object.values(map).some(busy) || polls.current >= 30) return
    polls.current += 1
    timer.current = setTimeout(async () => watch(await load()), 4000)
  }, [load])

  useEffect(() => {
    load().then(watch)
    return () => clearTimeout(timer.current)
  }, [load, watch])

  async function start(id) {
    setStarting(id); setRowError(r => ({ ...r, [id]: '' }))
    try {
      await api.triggerJob(id)
    } catch (e) {
      setRowError(r => ({ ...r, [id]: plain(errText(e)) }))
    }
    polls.current = 0
    watch(await load())
    setStarting('')
  }

  async function refresh() {
    polls.current = 0
    watch(await load())
  }

  const waiting = runs && Object.values(runs).some(r => r.status === 'pending')

  return (
    <div className="space-y-4">
      <SectionHead title="Automatisations" right={<button type="button" className={`btn-ghost ${SM}`} onClick={refresh}>Actualiser</button>}>
        Ce que le robot fait tout seul, sans que tu aies rien à lancer. Le bouton « Lancer maintenant » sert seulement
        si tu ne veux pas attendre le prochain passage.
      </SectionHead>

      {!worker.online && (
        <Alert tone="warn">
          Le robot est hors ligne{worker.seen_at ? ` (vu pour la dernière fois ${timeAgo(worker.seen_at)})` : ''} : rien ne tourne en ce moment.
          {waiting ? ' Ce que tu as lancé reste en attente et partira dès son retour.' : ' Ce que tu lances ici attendra son retour.'}
        </Alert>
      )}
      {error && <Alert tone="error">Impossible de lire l’état des automatisations : {error}</Alert>}

      <ul className="card divide-y divide-white/8">
        {TASKS.map(t => {
          const run = runs?.[t.id]
          const [label, tone] = RUN[run?.status] || []
          return (
            <li key={t.id} className="p-4 sm:p-5 flex flex-col md:flex-row md:items-start gap-3 md:gap-6">
              <div className="min-w-0 flex-1 space-y-2">
                <h3 className="text-base font-bold text-white">{t.name}</h3>
                <p className="text-sm text-tx2">{t.what}</p>
                <p className="font-mono text-xs text-tx3 flex items-start gap-1.5">
                  <svg className="shrink-0 mt-[3px]" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg>
                  <span>{t.when}</span>
                </p>
                {t.needsMail && !mailReady && <p className="text-xs text-amber">Ne fait rien tant qu’aucune boîte mail n’est connectée.</p>}
                {t.needsLlm && !llmReady && <p className="text-xs text-amber">Ne fait rien tant qu’aucune IA gratuite n’est branchée (Outils de recherche, rubrique « IA gratuites »).</p>}
              </div>
              <div className="md:w-60 shrink-0 space-y-2.5 md:text-right">
                <div className="text-xs text-tx3 space-y-1.5">
                  {runs === null && !error ? <p>Chargement…</p>
                    : !run ? <p>Jamais lancée à la main</p>
                    : <>
                        <p>Dernier lancement manuel</p>
                        <p className="flex items-center gap-2 md:justify-end">
                          <StatePill tone={tone || 'muted'}>{label || run.status}</StatePill>
                          <span className="font-mono tabular-nums" title={fmtDate(run.requested_at, true)}>{timeAgo(run.finished_at || run.started_at || run.requested_at)}</span>
                        </p>
                      </>}
                </div>
                {run?.status === 'failed' && run.error && <p className="text-xs text-red break-words">{plain(run.error)}</p>}
                <button type="button" className="btn-ghost w-full md:w-auto" onClick={() => start(t.id)} disabled={busy(run) || starting === t.id}>
                  {(starting === t.id || run?.status === 'running') && <Spinner />}
                  {starting === t.id ? 'Lancement…' : run?.status === 'pending' ? 'En attente du robot…' : run?.status === 'running' ? 'En cours…' : 'Lancer maintenant'}
                </button>
                {rowError[t.id] && <p className="text-xs text-red" role="alert">{rowError[t.id]}</p>}
              </div>
            </li>
          )
        })}
      </ul>

      <p className="text-sm text-tx3 max-w-2xl">
        Deux choses partent sans attendre, tant que le robot est en ligne : les emails que tu écris depuis une fiche (envoyés en moins d’une minute)
        et les recherches que tu lances (démarrées en quelques secondes).
      </p>
    </div>
  )
}
