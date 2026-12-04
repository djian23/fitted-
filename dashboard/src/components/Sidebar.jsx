import { useCallback, useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { api, auth } from '../api'
import { contractsApi } from '../lib/contracts-api'
import { formsApi } from '../lib/forms-api'
import { logsApi } from '../lib/logs-api'
import { mailboxApi } from '../lib/mailbox-api'
import Logo from './Logo'
import { useOnChanged } from './ui'

const GROUPS = [
  ['Pilotage', [
    { to: '/',          label: 'Vue d’ensemble', icon: 'home' },
    { to: '/tasks',     label: 'À faire',        icon: 'check', badge: 'tasks_due' },
  ]],
  ['Prospection', [
    { to: '/search',    label: 'Recherche',      icon: 'search' },
    { to: '/prospects', label: 'Prospects',      icon: 'users' },
    { to: '/clients',   label: 'Clients',        icon: 'star' },
    { to: '/matching',  label: 'Matching',       icon: 'link' },
  ]],
  ['Échanges', [
    { to: '/inbox',     label: 'Inbox',          icon: 'inbox', badge: ['to_handle', 'mail_new'] },   // conversations à traiter + emails « nouveau » non lus
    { to: '/sequences', label: 'Séquences',      icon: 'list' },
    { to: '/contracts', label: 'Contrats',       icon: 'doc', badge: 'contracts_pending' },
    { to: '/forms',     label: 'Formulaires',    icon: 'form', badge: 'forms_hot' },
  ]],
  ['Configuration', [
    { to: '/settings',  label: 'Réglages',       icon: 'cog' },
    { to: '/logs',      label: 'Journal d’erreurs', icon: 'alert', badge: 'logs_errors', tone: 'red' },   // erreurs non résolues des dernières 24 h
  ]],
]

export default function Sidebar({ open, onClose }) {
  const [counts, setCounts] = useState({})
  const load = useCallback(() => {
    api.stats(30).then(s => setCounts(c => ({ ...s, contracts_pending: c.contracts_pending, forms_hot: c.forms_hot, mail_new: c.mail_new, logs_errors: c.logs_errors }))).catch(() => {})
    logsApi.summary().then(s => setCounts(c => ({ ...c, logs_errors: s.unresolved_24h }))).catch(() => {})
    contractsApi.summary().then(s => setCounts(c => ({ ...c, contracts_pending: s.pending }))).catch(() => {})
    formsApi.alerts().then(s => setCounts(c => ({ ...c, forms_hot: s.count }))).catch(() => {})
    mailboxApi.summary().then(s => setCounts(c => ({ ...c, mail_new: s.unread_nouveau }))).catch(() => {})
  }, [])
  useEffect(() => {
    load()
    const t = setInterval(load, 60_000)
    return () => clearInterval(t)
  }, [load])
  useOnChanged(load)
  useEffect(() => {                       // le journal d'erreurs prévient quand une erreur est marquée résolue
    window.addEventListener('fitted:logs', load)
    return () => window.removeEventListener('fitted:logs', load)
  }, [load])

  return (
    <aside
      className={`fixed inset-y-0 left-0 z-40 w-72 max-w-[85vw] bg-s1 border-r border-white/8 flex flex-col
        transition-transform duration-200 ease-out ${open ? 'translate-x-0' : '-translate-x-full'}
        md:sticky md:top-0 md:z-auto md:w-60 md:max-w-none md:h-screen md:translate-x-0 md:shrink-0`}
      aria-label="Navigation"
    >
      <div className="px-5 h-16 border-b border-white/8 flex items-center justify-between shrink-0">
        <Logo />
        <button onClick={onClose} className="md:hidden p-2 -mr-2 text-tx2 hover:text-white" aria-label="Fermer le menu">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>
        </button>
      </div>

      <nav className="flex-1 px-3 py-4 overflow-y-auto">
        {GROUPS.map(([title, links]) => (
          <div key={title} className="mb-5 space-y-0.5">
            <p className="px-3 pb-1.5 label !text-[10px]">{title}</p>
            {links.map(l => <SideLink key={l.to} {...l} count={[].concat(l.badge || []).reduce((n, k) => n + (counts[k] || 0), 0)} onClick={onClose} />)}
          </div>
        ))}
      </nav>

      <div className="px-4 py-3 border-t border-white/8 flex items-center justify-between shrink-0">
        <a href="https://fitted.fr" target="_blank" rel="noreferrer" className="font-mono text-[10px] text-tx3 hover:text-tx2">fitted.fr</a>
        <button onClick={auth.clear} className="text-xs font-semibold text-tx2 hover:text-white transition-colors py-1">Déconnexion</button>
      </div>
    </aside>
  )
}

function SideLink({ to, label, icon, count, tone, onClick }) {
  return (
    <NavLink
      to={to} end={to === '/'} onClick={onClick}
      className={({ isActive }) =>
        `flex items-center gap-3 px-3 py-2.5 md:py-2 rounded-xl text-[15px] md:text-sm font-semibold transition-colors ${
          isActive ? 'bg-white/8 text-white' : 'text-tx2 hover:bg-white/5 hover:text-white'}`}
    >
      {({ isActive }) => (
        <>
          <Icon name={icon} className={isActive ? 'text-blue-l' : 'text-tx3'} />
          <span className="flex-1">{label}</span>
          {count > 0 && <span className={`font-mono text-[11px] px-1.5 min-w-[20px] text-center rounded-full text-white tabular-nums ${tone === 'red' ? 'bg-red' : 'bg-blue'}`}
            aria-label={tone === 'red' ? `${count} erreur${count > 1 ? 's' : ''} non résolue${count > 1 ? 's' : ''} sur 24 h` : undefined}>{count}</span>}
        </>
      )}
    </NavLink>
  )
}

const PATHS = {
  home:   <><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 22V12h6v10"/></>,
  check:  <><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></>,
  search: <><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></>,
  users:  <><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/></>,
  star:   <path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>,
  link:   <><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></>,
  inbox:  <><path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/></>,
  list:   <path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>,
  doc:    <><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/></>,
  form:   <><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h4"/></>,
  alert:  <><path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><path d="M12 9v4M12 17h.01"/></>,
  cog:    <><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></>,
}
function Icon({ name, className }) {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={`shrink-0 ${className}`} aria-hidden="true">
      {PATHS[name]}
    </svg>
  )
}
