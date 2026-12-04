import { useEffect, useState } from 'react'
import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { api, auth } from './api'
import Sidebar from './components/Sidebar'
import Dashboard from './pages/Dashboard'
import Brands from './pages/Brands'
import Creators from './pages/Creators'
import Inbox from './pages/Inbox'
import Sequences from './pages/Sequences'
import Jobs from './pages/Jobs'

export default function App() {
  const [authed, setAuthed] = useState(Boolean(auth.get()))

  useEffect(() => {
    const onLogout = () => setAuthed(false)
    window.addEventListener('fitted:logout', onLogout)
    return () => window.removeEventListener('fitted:logout', onLogout)
  }, [])

  if (!authed) return <Login onSuccess={() => setAuthed(true)} />

  return (
    <BrowserRouter>
      <div className="flex min-h-screen bg-bg">
        <Sidebar />
        <main className="flex-1 overflow-y-auto">
          <Routes>
            <Route path="/"          element={<Dashboard />} />
            <Route path="/brands"    element={<Brands />} />
            <Route path="/creators"  element={<Creators />} />
            <Route path="/inbox"     element={<Inbox />} />
            <Route path="/sequences" element={<Sequences />} />
            <Route path="/jobs"      element={<Jobs />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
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
      <form onSubmit={submit} className="card p-8 w-full max-w-sm space-y-5">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-blue flex items-center justify-center">
            <span className="text-white font-black">f</span>
          </div>
          <div>
            <p className="text-base font-extrabold text-white leading-none">fitted</p>
            <p className="label mt-1">admin</p>
          </div>
        </div>
        <div>
          <label className="label block mb-1.5" htmlFor="key">Clé admin</label>
          <input
            id="key" type="password" className="input" autoFocus required
            value={key} onChange={e => setKey(e.target.value)}
          />
        </div>
        {error && <p className="text-sm text-red">{error}</p>}
        <button type="submit" className="btn-blue w-full" disabled={loading || !key.trim()}>
          {loading ? 'Connexion…' : 'Se connecter'}
        </button>
      </form>
    </div>
  )
}
