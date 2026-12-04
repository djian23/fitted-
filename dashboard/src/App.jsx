import { useEffect, useState } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { api, auth, demo, notifyChanged } from './api'
import Logo from './components/Logo'
import Sidebar from './components/Sidebar'
import { ProspectProvider } from './components/prospect-context'
import Dashboard from './pages/Dashboard'
import Search from './pages/Search'
import Prospects from './pages/Prospects'
import Clients from './pages/Clients'
import Matching from './pages/Matching'
import Inbox from './pages/Inbox'
import Tasks from './pages/Tasks'
import Sequences from './pages/Sequences'
import Settings from './pages/Settings'
import Contracts from './pages/Contracts'
import Sign from './pages/Sign'
import Forms from './pages/Forms'
import FormPublic from './pages/FormPublic'
import Logs from './pages/Logs'
import LogDetail from './pages/LogDetail'

export default function App() {
  const [authed, setAuthed] = useState(Boolean(auth.get()))
  const [menuOpen, setMenuOpen] = useState(false)

  useEffect(() => {
    const onLogout = () => setAuthed(false)
    window.addEventListener('fitted:logout', onLogout)
    return () => window.removeEventListener('fitted:logout', onLogout)
  }, [])
  const { pathname } = useLocation()

  // Page publique de signature : s'affiche sans être connecté au CRM
  if (pathname.startsWith('/signer/')) return <Routes><Route path="/signer/:token" element={<Sign />} /></Routes>
  // Pages publiques des formulaires (lien personnel ou lien public) : sans connexion au CRM
  if (pathname.startsWith('/f/')) {
    return <Routes><Route path="/f/public/:slug" element={<FormPublic />} /><Route path="/f/:token" element={<FormPublic />} /></Routes>
  }
  if (!authed) return <Login onSuccess={() => setAuthed(true)} />

  return (
    <ProspectProvider>
      <div className="md:flex min-h-screen bg-bg">
        <header className="md:hidden sticky top-0 z-30 flex items-center justify-between gap-3 px-4 h-14 bg-bg/85 backdrop-blur border-b border-white/8">
          <Logo size={24} />
          <span className="flex-1" />
          {!demo.on() && <DemoButton />}
          <button onClick={() => setMenuOpen(true)} className="p-2 -mr-2 text-tx2 hover:text-white" aria-label="Ouvrir le menu">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg>
          </button>
        </header>
        {menuOpen && <div className="md:hidden fixed inset-0 z-30 bg-black/60" onClick={() => setMenuOpen(false)} />}
        <Sidebar open={menuOpen} onClose={() => setMenuOpen(false)} />
        <main className="flex-1 min-w-0">
          {demo.on() ? <DemoBanner /> : (
            <div className="hidden md:flex justify-end px-6 lg:px-8 pt-4 -mb-2">
              <DemoButton />
            </div>
          )}
          <Routes>
            <Route path="/"          element={<Dashboard />} />
            <Route path="/search"    element={<Search />} />
            <Route path="/prospects" element={<Prospects />} />
            <Route path="/clients"   element={<Clients />} />
            <Route path="/matching"  element={<Matching />} />
            <Route path="/inbox"     element={<Inbox />} />
            <Route path="/tasks"     element={<Tasks />} />
            <Route path="/sequences" element={<Sequences />} />
            <Route path="/settings"  element={<Settings />} />
            <Route path="/logs"      element={<Logs />} />
            <Route path="/logs/:id"  element={<LogDetail />} />
            <Route path="/contracts" element={<Contracts />} />
            <Route path="/forms"     element={<Forms />} />
            <Route path="/brands"    element={<Navigate to="/prospects?type=brand" replace />} />
            <Route path="/creators"  element={<Navigate to="/prospects?type=creator" replace />} />
            <Route path="/jobs"      element={<Navigate to="/settings" replace />} />
            <Route path="*"          element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </ProspectProvider>
  )
}

/** Ouvre le CRM en mode démo (données fictives) dans un nouvel onglet. */
function DemoButton() {
  return (
    <button type="button" onClick={demo.open} className="btn-ghost btn-sm" title="Ouvre le CRM rempli de données fictives, dans un nouvel onglet">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M6 4l14 8-14 8z" /></svg>
      Démo
    </button>
  )
}

/** Rappel permanent en mode démo, avec réinitialisation et sortie. */
function DemoBanner() {
  const [busy, setBusy] = useState(false)
  async function reset() {
    setBusy(true)
    try { await api.resetDemo(); notifyChanged(); window.location.reload() } catch { setBusy(false) }
  }
  function leave() {
    demo.leave()
    window.close()                       // onglet ouvert par le bouton Démo
    window.location.replace('/')         // sinon, retour aux vraies données
  }
  return (
    <div className="sticky top-14 md:top-0 z-20 bg-amber/10 border-b border-amber/30 backdrop-blur">
      <div className="px-4 sm:px-6 lg:px-8 py-2.5 flex flex-wrap items-center gap-x-4 gap-y-2">
        <p className="text-sm text-tx flex-1 min-w-[220px]">
          <span className="font-bold text-amber">Mode démo</span>
          <span className="text-tx2"> · données fictives, rien n’est envoyé ni enregistré dans le vrai CRM.</span>
        </p>
        <div className="flex items-center gap-2">
          <button type="button" className="btn-ghost btn-sm" onClick={reset} disabled={busy}>{busy ? 'Réinitialisation…' : 'Réinitialiser'}</button>
          <button type="button" className="btn-white btn-sm" onClick={leave}>Quitter la démo</button>
        </div>
      </div>
    </div>
  )
}

function Login({ onSuccess }) {
  const [key, setKey]         = useState('')
  const [error, setError]     = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setLoading(true)
    setError('')
    auth.set(key.trim())
    try {
      await api.stats()
      onSuccess()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-bg px-4">
      <form onSubmit={submit} className="card p-7 sm:p-8 w-full max-w-sm space-y-5">
        <Logo size={32} />
        <p className="text-sm text-tx2">Le CRM de l’équipe : prospection, relances, suivi et matching.</p>
        <div>
          <label className="label block mb-1.5" htmlFor="key">Clé d’accès</label>
          <input id="key" type="password" className="input" autoFocus required value={key} onChange={e => setKey(e.target.value)} />
        </div>
        {error && <p className="text-sm text-red">{error}</p>}
        <button type="submit" className="btn-blue w-full" disabled={loading || !key.trim()}>
          {loading ? 'Connexion…' : 'Se connecter'}
        </button>
      </form>
    </div>
  )
}
