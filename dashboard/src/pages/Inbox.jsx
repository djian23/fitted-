import { useEffect, useState, useCallback } from 'react'
import { api } from '../api'

const TYPE_COLORS = {
  email:         'bg-blue/15 text-blue-t',
  instagram_dm:  'bg-white/8 text-tx2',
}
const DIR_COLORS = {
  outbound: 'text-tx3',
  inbound:  'text-green',
}

export default function Inbox() {
  const [messages, setMessages] = useState([])
  const [loading,  setLoading]  = useState(true)
  const [error, setError] = useState('')
  const [dir,      setDir]      = useState('')
  const [type,     setType]     = useState('')
  const [page,     setPage]     = useState(1)
  const [total,    setTotal]    = useState(0)
  const PER_PAGE = 30

  const load = useCallback(() => {
    setLoading(true)
    setError('')
    api.messages({ direction: dir, type, limit: PER_PAGE, offset: (page - 1) * PER_PAGE })
      .then(d => { setMessages(d.data); setTotal(d.total) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [dir, type, page])

  useEffect(() => { load() }, [load])

  const pages = Math.ceil(total / PER_PAGE)
  const inbound = messages.filter(m => m.direction === 'inbound').length

  return (
    <div className="p-8 max-w-6xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <p className="label mb-1">Messages</p>
          <h1 className="text-2xl font-extrabold text-white tracking-tight">Inbox</h1>
        </div>
        <div className="flex gap-3 items-center">
          {inbound > 0 && (
            <span className="badge bg-green/15 text-green">
              <span className="w-1.5 h-1.5 rounded-full bg-green animate-pulse" />
              {inbound} réponse{inbound > 1 ? 's' : ''} non lue{inbound > 1 ? 's' : ''}
            </span>
          )}
          <span className="font-mono text-sm text-tx3">{total.toLocaleString('fr')} messages</span>
        </div>
      </div>

      {/* Filters */}
      <div className="flex gap-3">
        <div className="flex gap-1 p-1 bg-s1 border border-white/8 rounded-xl">
          {[['', 'Tous'], ['outbound', 'Envoyés'], ['inbound', 'Reçus']].map(([v, l]) => (
            <button
              key={v}
              onClick={() => { setDir(v); setPage(1) }}
              className={`px-3 py-1.5 rounded-lg text-sm font-semibold transition-colors ${dir === v ? 'bg-white text-bg' : 'text-tx2 hover:text-white'}`}
            >{l}</button>
          ))}
        </div>
        <select className="select w-44" value={type} onChange={e => { setType(e.target.value); setPage(1) }}>
          <option value="">Tous les canaux</option>
          <option value="email">Email</option>
          <option value="instagram_dm">Instagram DM</option>
        </select>
      </div>

      {/* Message list */}
      {error && <p className="text-sm text-red">{error}</p>}

      <div className="card divide-y divide-white/5">
        {loading ? (
          <div className="py-16 text-center text-tx3">Chargement…</div>
        ) : messages.length === 0 ? (
          <div className="py-16 text-center text-tx3">Aucun message</div>
        ) : messages.map(m => (
          <div key={m.id} className={`px-5 py-4 hover:bg-white/[0.02] transition-colors ${m.direction === 'inbound' ? 'border-l-2 border-green' : ''}`}>
            <div className="flex items-start justify-between gap-4">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-1">
                  <span className={`badge ${TYPE_COLORS[m.type] || 'bg-white/5 text-tx2'} text-[10px]`}>{m.type}</span>
                  <span className={`text-xs font-mono ${DIR_COLORS[m.direction]}`}>
                    {m.direction === 'inbound' ? '← reçu' : '→ envoyé'}
                  </span>
                  {m.brand_nom && <span className="text-xs text-tx2 truncate">{m.brand_nom}</span>}
                  {m.creator_handle && <span className="text-xs text-tx2">@{m.creator_handle}</span>}
                </div>
                {m.subject && <p className="text-sm font-semibold text-white truncate">{m.subject}</p>}
                <p className="text-sm text-tx3 truncate mt-0.5">{m.body?.slice(0, 120)}…</p>
              </div>
              <div className="shrink-0 text-right">
                <p className="font-mono text-xs text-tx3">{fmtDate(m.sent_at)}</p>
                {m.step && <p className="font-mono text-[10px] text-tx3 mt-1">étape {m.step}</p>}
              </div>
            </div>
          </div>
        ))}
      </div>

      {pages > 1 && (
        <div className="flex items-center gap-2 justify-center">
          <button className="btn-ghost py-1.5 px-3 text-xs" onClick={() => setPage(p => Math.max(1, p-1))} disabled={page === 1}>← Préc.</button>
          <span className="font-mono text-xs text-tx3">{page} / {pages}</span>
          <button className="btn-ghost py-1.5 px-3 text-xs" onClick={() => setPage(p => Math.min(pages, p+1))} disabled={page === pages}>Suiv. →</button>
        </div>
      )}
    </div>
  )
}

function fmtDate(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const now = new Date()
  const diff = now - d
  if (diff < 60_000)      return 'À l\'instant'
  if (diff < 3_600_000)   return `${Math.floor(diff / 60_000)}min`
  if (diff < 86_400_000)  return `${Math.floor(diff / 3_600_000)}h`
  return d.toLocaleDateString('fr-FR', { day: '2-digit', month: 'short' })
}
