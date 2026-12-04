import { NavLink } from 'react-router-dom'
import { auth } from '../api'

const links = [
  { to: '/',          label: 'Vue d\'ensemble', icon: HomeIcon },
  { to: '/brands',    label: 'Marques',         icon: BuildingIcon },
  { to: '/creators',  label: 'Créateurs',       icon: SparkleIcon },
  { to: '/inbox',     label: 'Inbox',           icon: InboxIcon },
  { to: '/sequences', label: 'Séquences',       icon: ListIcon },
  { to: '/jobs',      label: 'Jobs',            icon: CogIcon },
]

export function Logo() {
  return (
    <div className="flex items-center gap-2.5">
      <div className="w-8 h-8 rounded-xl bg-blue flex items-center justify-center shrink-0">
        <span className="text-white text-sm font-black tracking-tighter">f</span>
      </div>
      <div className="leading-none">
        <span className="text-sm font-extrabold text-white tracking-tight">fitted</span>
        <span className="ml-1.5 font-mono text-[10px] text-tx3 uppercase tracking-wider">admin</span>
      </div>
    </div>
  )
}

export default function Sidebar({ open, onClose }) {
  return (
    <aside
      className={`fixed inset-y-0 left-0 z-40 w-72 max-w-[85vw] bg-s1 border-r border-white/8 flex flex-col
        transition-transform duration-200 ease-out ${open ? 'translate-x-0' : '-translate-x-full'}
        md:sticky md:top-0 md:z-auto md:w-56 md:max-w-none md:h-screen md:translate-x-0 md:shrink-0`}
      aria-label="Navigation"
    >
      <div className="px-5 py-5 border-b border-white/8 flex items-center justify-between">
        <Logo />
        <button onClick={onClose} className="md:hidden p-2 -mr-2 text-tx2 hover:text-white" aria-label="Fermer le menu">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>
        </button>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto">
        <p className="px-3 pb-2 label">Prospection</p>
        {links.slice(0, 4).map(l => <SideLink key={l.to} {...l} onClick={onClose} />)}
        <p className="px-3 pt-5 pb-2 label">Automation</p>
        {links.slice(4).map(l => <SideLink key={l.to} {...l} onClick={onClose} />)}
      </nav>

      <div className="px-4 py-3 border-t border-white/8 flex items-center justify-between">
        <p className="font-mono text-[10px] text-tx3">fitted.fr · v1.0</p>
        <button onClick={auth.clear} className="text-xs font-semibold text-tx2 hover:text-white transition-colors py-1">
          Déconnexion
        </button>
      </div>
    </aside>
  )
}

function SideLink({ to, label, icon: Icon, onClick }) {
  return (
    <NavLink
      to={to}
      end={to === '/'}
      onClick={onClick}
      className={({ isActive }) =>
        `flex items-center gap-3 px-3 py-2.5 md:py-2 rounded-xl text-[15px] md:text-sm font-semibold transition-colors ${
          isActive
            ? 'bg-white/8 text-white'
            : 'text-tx2 hover:bg-white/5 hover:text-white'
        }`
      }
    >
      {({ isActive }) => (
        <>
          <Icon size={16} className={isActive ? 'text-blue-l' : 'text-tx3'} />
          {label}
        </>
      )}
    </NavLink>
  )
}

function HomeIcon({ size, className }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={className}><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>
}
function BuildingIcon({ size, className }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={className}><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 21V9"/></svg>
}
function SparkleIcon({ size, className }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={className}><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
}
function InboxIcon({ size, className }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={className}><polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/></svg>
}
function ListIcon({ size, className }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={className}><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/></svg>
}
function CogIcon({ size, className }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={className}><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
}
