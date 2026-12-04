import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { Page, PageHeader } from '../components/ui'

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

const STATUS = {
  pending: { label: 'En attente',  cls: 'text-amber' },
  running: { label: 'En cours',    cls: 'text-blue-t' },
  done:    { label: 'Terminé',     cls: 'text-green' },
  failed:  { label: 'Échec',       cls: 'text-red' },
}

export default function Jobs() {
  const [last,  setLast]  = useState({})
  const [error, setError] = useState({})
  const [busy,  setBusy]  = useState({})

  const refresh = useCallback(() => {
    api.jobs()
      .then(d => setLast(Object.fromEntries(d.data.map(j => [j.job, j]))))
      .catch(() => {})
  }, [])

  useEffect(() => {
    refresh()
    const t = setInterval(refresh, 10_000)
    return () => clearInterval(t)
  }, [refresh])

  async function trigger(jobId) {
    setBusy(b => ({ ...b, [jobId]: true }))
    setError(e => ({ ...e, [jobId]: null }))
    try {
      await api.triggerJob(jobId)
      refresh()
    } catch (e) {
      setError(er => ({ ...er, [jobId]: e.message }))
    } finally {
      setBusy(b => ({ ...b, [jobId]: false }))
    }
  }

  return (
    <Page width="max-w-4xl">
      <PageHeader eyebrow="Automation" title="Jobs">
        <p className="text-sm text-tx2 mt-1">Lancer un job à la main. Le worker le prend en charge dans la minute.</p>
      </PageHeader>

      <div className="space-y-3">
        {JOBS.map(job => {
          const l = last[job.id]
          const st = l && STATUS[l.status]
          const active = l && (l.status === 'pending' || l.status === 'running')
          return (
            <div key={job.id} className="card p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 sm:gap-4">
              <div className="flex items-start sm:items-center gap-3 sm:gap-4 min-w-0">
                <div className="w-10 h-10 rounded-xl bg-s2 border border-white/8 flex items-center justify-center text-xl shrink-0">
                  {job.icon}
                </div>
                <div className="min-w-0">
                  <p className="text-sm font-bold text-white">{job.label}</p>
                  <p className="text-xs text-tx2 mt-0.5">{job.desc}</p>
                  <p className="sm:hidden font-mono text-[11px] text-tx3 mt-1">{job.schedule}</p>
                  {st && (
                    <p className="font-mono text-[11px] mt-1">
                      <span className={st.cls}>{st.label}</span>
                      <span className="text-tx3"> · {fmtTime(l.finished_at || l.started_at || l.requested_at)}</span>
                      {l.status === 'failed' && l.error && <span className="text-red block break-words">{l.error}</span>}
                    </p>
                  )}
                  {error[job.id] && <p className="font-mono text-[11px] text-red mt-1">{error[job.id]}</p>}
                </div>
              </div>
              <div className="flex items-center gap-4 sm:shrink-0">
                <div className="text-right hidden sm:block">
                  <p className="font-mono text-[10px] text-tx3 uppercase tracking-wider">Planifié</p>
                  <p className="font-mono text-xs text-tx2">{job.schedule}</p>
                </div>
                <button className="btn-ghost text-sm w-full sm:w-auto" onClick={() => trigger(job.id)} disabled={busy[job.id] || active}>
                  {active ? <span className="flex items-center gap-2"><Spinner /> {st.label}</span> : '▶ Lancer'}
                </button>
              </div>
            </div>
          )
        })}
      </div>

      <div className="card p-4 sm:p-5 bg-s2">
        <p className="label mb-2">Infos</p>
        <ul className="text-sm text-tx2 space-y-1.5">
          <li>· Le scheduler tourne dans le service <span className="font-mono text-tx2">worker</span> sur Railway.</li>
          <li>· Un lancement manuel ne change pas la planification automatique.</li>
          <li>· Les logs détaillés sont dans Railway → worker → Logs.</li>
        </ul>
      </div>
    </Page>
  )
}

function fmtTime(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleString('fr-FR', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
}

function Spinner() {
  return (
    <svg className="animate-spin" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
      <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
    </svg>
  )
}
