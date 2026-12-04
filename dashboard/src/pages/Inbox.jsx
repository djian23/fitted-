import { useEffect, useState } from 'react'
import { api } from '../api'

function MessageCard({ msg }) {
  const name = msg.brands?.nom || msg.creators?.instagram_handle || '—'
  const type = msg.type === 'email' ? '📧' : '📱'
  const date = msg.sent_at ? new Date(msg.sent_at).toLocaleDateString('fr-FR', {
    day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit',
  }) : '—'

  return (
    <div className="bg-white rounded-xl border border-gray-200 p-4 hover:border-fitted-200 transition-colors">
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-1">
            <span className="text-base">{type}</span>
            <span className="font-semibold text-gray-900 truncate">{name}</span>
            <span className="text-xs text-gray-400 ml-auto shrink-0">{date}</span>
          </div>
          {msg.subject && (
            <p className="text-sm font-medium text-gray-700 mb-1">{msg.subject}</p>
          )}
          <p className="text-sm text-gray-500 line-clamp-3 whitespace-pre-wrap">{msg.body}</p>
        </div>
      </div>
    </div>
  )
}

export default function Inbox() {
  const [messages, setMessages] = useState([])
  const [loading, setLoading]   = useState(true)

  useEffect(() => {
    api.inbox().then(r => setMessages(r.data || [])).finally(() => setLoading(false))
  }, [])

  return (
    <div className="max-w-3xl mx-auto space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-gray-900">Inbox</h1>
        <span className="text-sm text-gray-500">{messages.length} réponses</span>
      </div>

      {loading ? (
        <p className="text-center text-gray-400 py-12">Chargement...</p>
      ) : messages.length === 0 ? (
        <div className="bg-white rounded-xl border border-gray-200 p-12 text-center">
          <p className="text-4xl mb-3">📬</p>
          <p className="text-gray-500">Pas encore de réponses</p>
          <p className="text-sm text-gray-400 mt-1">Elles apparaîtront ici dès réception</p>
        </div>
      ) : (
        <div className="space-y-3">
          {messages.map(msg => <MessageCard key={msg.id} msg={msg} />)}
        </div>
      )}
    </div>
  )
}
