import { useState } from 'react'
import { api } from '../api'

const JOBS = [
  {
    id: 'scrape_brands',
    label: 'Scraper Marques',
    desc: 'data.gouv + Meta Ad Library + Google Maps',
    schedule: 'Chaque nuit à 2h00',
    icon: '🏢',
  },
  {
    id: 'scrape_creators',
    label: 'Scraper Créateurs',
    desc: 'HikerAPI hashtags + followers de marques',
    schedule: 'Chaque nuit à 3h00',
    icon: '✨',
  },
  {
    id: 'enrich_websites',
    label: 'Enrichissement sites',
    desc: 'crawl4ai — email, Instagram, e-commerce',
    schedule: 'Chaque nuit à 4h00',
    icon: '🔍',
  },
  {
    id: 'score_all',
    label: 'Scoring LLM',
    desc: 'OpenRouter Llama 3.3 70B — score 0-5',
    schedule: 'Chaque nuit à 5h00',
    icon: '🤖',
  },
  {
    id: 'send_sequences',
    label: 'Envoyer séquences',
    desc: 'Emails SMTP + DMs Instagram du jour',
    schedule: 'Chaque jour à 9h00',
    icon: '📤',
  },
  {
    id: 'poll_replies',
    label: 'Détecter réponses',
    desc: 'Gmail API — nouveaux messages',
    schedule: 'Toutes les 15 min',
    icon: '📥',
  },
]

export default function Jobs() {
  const [running, setRunning] = useState({})
  const [done,    setDone]    = useState({})
  const [error,   setError]   = useState({})

  async function trigger(jobId) {
    setRunning(r => ({ ...r, [jobId]: true }))
    setDone(d => ({ ...d, [jobId]: false }))
    setError(e => ({ ...e, [jobId]: null }))
    try {
      await api.triggerJob(jobId)
      setDone(d => ({ ...d, [jobId]: true }))
      setTimeout(() => setDone(d => ({ ...d, [jobId]: false })), 4000)
    } catch (e) {
      setError(er => ({ ...er, [jobId]: e.message }))
    } finally {
      setRunning(r => ({ ...r, [jobId]: false }))
    }
  }

  return (
    <div className="p-8 max-w-4xl mx-auto space-y-6">
      <div>
        <p className="label mb-1">Automation</p>
        <h1 className="text-2xl font-extrabold text-white tracking-tight">Jobs</h1>
        <p className="text-sm text-tx3 mt-1">Lancer manuellement n'importe quel job du scheduler.</p>
      </div>

      <div className="space-y-3">
        {JOBS.map(job => (
          <div key={job.id} className="card p-5 flex items-center justify-between gap-4">
            <div className="flex items-center gap-4">
              <div className="w-10 h-10 rounded-xl bg-s2 border border-white/8 flex items-center justify-center text-xl shrink-0">
                {job.icon}
              </div>
              <div>
                <p className="text-sm font-bold text-white">{job.label}</p>
                <p className="text-xs text-tx3 mt-0.5">{job.desc}</p>
              </div>
            </div>
            <div className="flex items-center gap-4 shrink-0">
              <div className="text-right hidden sm:block">
                <p className="font-mono text-[10px] text-tx3 uppercase tracking-wider">Planifié</p>
                <p className="font-mono text-xs text-tx2">{job.schedule}</p>
              </div>
              {error[job.id] && (
                <span className="text-xs text-red font-mono">{error[job.id]}</span>
              )}
              {done[job.id] && (
                <span className="text-xs text-green font-mono">✓ Lancé</span>
              )}
              <button
                className="btn-ghost text-sm"
                onClick={() => trigger(job.id)}
                disabled={running[job.id]}
              >
                {running[job.id] ? (
                  <span className="flex items-center gap-2">
                    <Spinner /> En cours…
                  </span>
                ) : '▶ Lancer'}
              </button>
            </div>
          </div>
        ))}
      </div>

      <div className="card p-5 bg-s2">
        <p className="label mb-2">Infos</p>
        <ul className="text-sm text-tx3 space-y-1.5">
          <li>· Le scheduler APScheduler tourne dans le service <span className="font-mono text-tx2">worker</span> sur Railway.</li>
          <li>· Lancer manuellement un job ne perturbe pas le scheduler automatique.</li>
          <li>· Les logs sont visibles dans Railway → worker → Logs.</li>
        </ul>
      </div>
    </div>
  )
}

function Spinner() {
  return (
    <svg className="animate-spin" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
      <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
    </svg>
  )
}
