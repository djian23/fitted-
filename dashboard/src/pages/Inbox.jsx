import { useEffect, useState } from 'react'
import { api } from '../api'
import { Page, PageHeader, Pagination, Notice } from '../components/ui'

const PER_PAGE = 30

const TYPE = {
  email:        { label: 'Email',  cls: 'bg-blue/15 text-blue-t' },
  instagram_dm: { label: 'DM Insta', cls: 'bg-white/8 text-tx2' },
}

export default function Inbox() {
  const [messages, setMessages] = useState([])
  const [loading, setLoading]   = useState(true)
  const [error, setError]       = useState('')
  const [dir, setDir]           = useState('')
  const [type, setType]         = useState('')
  const [page, setPage]         = useState(1)
  const [total, setTotal]       = useState(0)

  useEffect(() => {
    setLoading(true)
    setError('')
    api.messages({ direction: dir, type, limit: PER_PAGE, offset: (page - 1) * PER_PAGE })
      .then(d => { setMessages(d.data); setTotal(d.total) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [dir, type, page])

  const pages = Math.ceil(total / PER_PAGE)

  return (
    <Page width="max-w-5xl">
      <PageHeader
        eyebrow="Messages"
        title="Inbox"
        right={<span className="font-mono text-sm text-tx3 tabular-nums">{total.toLocaleString('fr')} messages</span>}
      />

      <div className="flex flex-col sm:flex-row gap-3">
        <div className="grid grid-cols-3 sm:inline-flex gap-1 p-1 bg-s1 border border-white/8 rounded-xl">
          {[['', 'Tous'], ['inbound', 'Reçus'], ['outbound', 'Envoyés']].map(([v, l]) => (
            <button
              key={v}
              onClick={() => { setDir(v); setPage(1) }}
              aria-pressed={dir === v}
              className={`px-3 py-2 sm:py-1.5 rounded-lg text-sm font-semibold transition-colors ${dir === v ? 'bg-white text-bg' : 'text-tx2 hover:text-white'}`}
            >{l}</button>
          ))}
        </div>
        <select className="select sm:w-48" value={type} onChange={e => { setType(e.target.value); setPage(1) }}>
          <option value="">Tous les canaux</option>
          <option value="email">Email</option>
          <option value="instagram_dm">Instagram DM</option>
        </select>
      </div>

      {error ? (
        <Notice tone="error">{error}</Notice>
      ) : loading ? (
        <Notice>Chargement…</Notice>
      ) : messages.length === 0 ? (
        <Notice>Aucun message{dir || type ? ' pour ces filtres' : ' pour l’instant'}</Notice>
      ) : (
        <ul className="card divide-y divide-white/5 overflow-hidden">
          {messages.map(m => {
            const t = TYPE[m.type] || { label: m.type, cls: 'bg-white/5 text-tx2' }
            const inbound = m.direction === 'inbound'
            const who = m.brand_nom || (m.creator_handle && `@${m.creator_handle}`)
            return (
              <li key={m.id} className={`px-4 sm:px-5 py-4 hover:bg-white/[0.03] transition-colors ${inbound ? 'border-l-2 border-green' : 'border-l-2 border-transparent'}`}>
                <div className="flex items-center gap-2 mb-1.5 min-w-0">
                  <span className={`badge ${t.cls} text-[10px] shrink-0`}>{t.label}</span>
                  <span className={`text-xs font-mono shrink-0 ${inbound ? 'text-green' : 'text-tx3'}`}>
                    {inbound ? '← reçu' : '→ envoyé'}
                  </span>
                  {who && <span className="text-xs text-tx2 truncate">{who}</span>}
                  <span className="ml-auto font-mono text-xs text-tx3 shrink-0 tabular-nums">{fmtDate(m.sent_at || m.created_at)}</span>
                </div>
                {m.subject && <p className="text-sm font-semibold text-white truncate">{m.subject}</p>}
                <p className="text-sm text-tx2 mt-0.5 line-clamp-2 break-words">{m.body}</p>
                {m.step && <p className="font-mono text-[10px] text-tx3 mt-1.5">Étape {m.step}</p>}
              </li>
            )
          })}
        </ul>
      )}

      <Pagination page={page} pages={pages} onChange={setPage} />
    </Page>
  )
}

function fmtDate(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const diff = Date.now() - d
  if (diff < 60_000)     return 'À l’instant'
  if (diff < 3_600_000)  return `${Math.floor(diff / 60_000)} min`
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} h`
  return d.toLocaleDateString('fr-FR', { day: '2-digit', month: 'short' })
}
