import { NavLink } from 'react-router-dom'

const links = [
  { to: '/',         label: 'Dashboard',  icon: '📊' },
  { to: '/brands',   label: 'Marques',    icon: '🏷️' },
  { to: '/creators', label: 'Créateurs',  icon: '✨' },
  { to: '/inbox',    label: 'Inbox',      icon: '📬' },
]

export default function Sidebar() {
  return (
    <aside className="w-56 bg-white border-r border-gray-200 flex flex-col">
      <div className="p-5 border-b border-gray-200">
        <span className="text-xl font-bold text-fitted-600">fitted</span>
        <span className="ml-1 text-xs text-gray-400">prospection</span>
      </div>
      <nav className="flex-1 p-3 space-y-1">
        {links.map(l => (
          <NavLink
            key={l.to}
            to={l.to}
            end={l.to === '/'}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-fitted-50 text-fitted-700'
                  : 'text-gray-600 hover:bg-gray-100'
              }`
            }
          >
            <span>{l.icon}</span>
            {l.label}
          </NavLink>
        ))}
      </nav>
    </aside>
  )
}
