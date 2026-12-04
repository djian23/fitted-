// Éléments partagés par les deux vues de l'inbox : « Conversations » et « Boîte mail ».
import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { mailboxApi } from '../../lib/mailbox-api'
import { Seg, useOnChanged } from '../ui'

/** Sélecteur « Conversations | Boîte mail » : la vue est gardée dans l'adresse (/inbox?vue=mail). */
export function ViewSwitch({ unread = 0 }) {
  const [params, setParams] = useSearchParams()
  const view = params.get('vue') === 'mail' ? 'mail' : ''
  const change = (v) => {
    if (v === view) return
    const next = new URLSearchParams()
    if (v) next.set('vue', v)
    if (params.get('boite')) next.set('boite', params.get('boite'))     // le filtre « Boîte » vaut pour les deux vues
    setParams(next)
  }
  return (
    <Seg
      value={view} onChange={change} label="Vue de l’inbox"
      className="mt-3 flex w-full sm:inline-flex sm:w-auto [&>button]:flex-1 sm:[&>button]:flex-none"
      options={[
        ['', 'Conversations'],
        ['mail', <span key="m" className="inline-flex items-center gap-1.5">Boîte mail
          {unread > 0 && <span className="font-mono text-[11px] px-1.5 min-w-[20px] text-center rounded-full bg-blue text-white tabular-nums">{unread}</span>}
        </span>],
      ]}
    />
  )
}

/** Boîtes connectées et nombre d'emails « nouveau » non lus (rechargé quand quelque chose change). */
export function useMailSummary() {
  const [summary, setSummary] = useState({ accounts: [], unread_nouveau: 0, unread: 0 })
  const load = useCallback(() => { mailboxApi.summary().then(setSummary).catch(() => {}) }, [])
  useEffect(() => { load() }, [load])
  useOnChanged(load)
  return summary
}

/** Filtre « Boîte : toutes / chaque adresse » (masqué s'il n'y a qu'une boîte). */
export function AccountSelect({ accounts, value, onChange, className = '' }) {
  if (!accounts || accounts.length < 2) return null
  return (
    <select className={`select w-full min-w-0 ${className}`} value={value || ''} onChange={e => onChange(e.target.value)} aria-label="Boîte mail">
      <option value="">Boîte : toutes</option>
      {accounts.map(a => (
        <option key={a.id} value={a.id}>{a.email}{a.connected ? '' : ' (déconnectée)'}</option>
      ))}
    </select>
  )
}
