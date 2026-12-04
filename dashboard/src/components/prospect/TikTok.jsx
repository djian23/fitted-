import { useEffect, useState } from 'react'
import { api, notifyChanged } from '../../api'
import { countWords } from '../../lib/templates'
import { ENGAGEMENT_FORMULA, isTiktokOnly, tiktokText, tiktokUrl } from '../../lib/tiktok.js'
import { Alert, fmtDate, fmtNum } from '../ui'
import { Icon } from './outils'

const pct = (v) => (v == null ? '—' : `${Number(v).toFixed(1).replace('.', ',')} %`)

/** Chiffres TikTok d'un créateur : compte, abonnés, engagement (formule expliquée), vues moyennes, dernière vidéo. */
export function TikTokBlock({ p }) {
  const [why, setWhy] = useState(false)
  if (!p.tiktok_handle) return null
  const measured = p.tiktok_followers != null || p.tiktok_engagement != null
  const idle = p.tiktok_last_post_at && Date.now() - new Date(p.tiktok_last_post_at) > 60 * 86_400_000
  const stats = [
    ['Abonnés', fmtNum(p.tiktok_followers)],
    ['Engagement', pct(p.tiktok_engagement)],
    ['Vues / vidéo', fmtNum(p.tiktok_avg_views)],
    ['Vidéos', fmtNum(p.tiktok_videos)],
  ]
  return (
    <section className="card2 p-3.5 space-y-3 min-w-0" aria-label="TikTok">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-1.5 text-sm font-bold text-white"><Icon name="tiktok" size={14} />TikTok</h3>
        <a href={tiktokUrl(p)} target="_blank" rel="noopener noreferrer" className="link text-sm break-all">@{p.tiktok_handle}</a>
      </div>
      {measured ? (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {stats.map(([label, value]) => (
              <div key={label} className="min-w-0 rounded-xl bg-white/[0.04] px-2.5 py-2">
                <div className="font-mono text-sm font-bold text-white tabular-nums">{value}</div>
                <div className="text-[11px] leading-tight text-tx3">{label}</div>
              </div>
            ))}
          </div>
          <p className="text-xs text-tx3">
            {p.tiktok_last_post_at && (
              <span className={idle ? 'text-amber' : ''}>{idle ? 'Inactif : dernière vidéo le ' : 'Dernière vidéo le '}{fmtDate(p.tiktok_last_post_at)}</span>
            )}
            {p.tiktok_last_post_at && p.tiktok_posts_semaine != null && ' · '}
            {p.tiktok_posts_semaine != null && <span className="tabular-nums">{String(p.tiktok_posts_semaine).replace('.', ',')} vidéo(s) / sem.</span>}
            {' '}<button type="button" className="link font-bold" aria-expanded={why} onClick={() => setWhy(w => !w)}>Comment est calculé l’engagement ?</button>
          </p>
          {why && <p className="text-xs text-tx2 leading-relaxed">{ENGAGEMENT_FORMULA}</p>}
        </>
      ) : (
        <p className="text-xs text-tx3">Compte repéré dans sa bio ou ses liens : ses chiffres TikTok n’ont pas encore été mesurés.</p>
      )}
    </section>
  )
}

/**
 * Contact TikTok : pas d'API de messages privés. On ouvre le profil, on copie un message court prérempli,
 * l'humain l'envoie depuis l'appli puis note l'envoi (« Message TikTok envoyé ») : la fiche passe en Contacté.
 */
export function TikTokPanel({ p, exclusion }) {
  const [open, setOpen]     = useState(false)
  const [text, setText]     = useState(() => tiktokText(p))
  const [copied, setCopied] = useState('')
  const [busy, setBusy]     = useState(false)
  const [done, setDone]     = useState(false)
  const [error, setError]   = useState('')
  useEffect(() => { if (!open) { setText(tiktokText(p)); setCopied(''); setDone(false) } }, [p, open])
  if (!p.tiktok_handle) return null

  const words = countWords(text)
  const blocked = Boolean(exclusion)
  // ordre de contact : email trouvé, puis DM Instagram si le compte est lié, sinon TikTok à la main
  const better = p.email ? 'Ce créateur a un email : écris-lui plutôt par email.'
    : p.instagram_handle ? 'Ce créateur a aussi un compte Instagram : le DM Instagram (séquence) reste à privilégier.' : ''

  async function journal(action) {
    setError('')
    try {
      await api.tiktok(p.id, { action, text: action === 'sent' ? text.trim() : undefined })
      return true
    } catch (e) {
      setError(e.message)
      return false
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(text.trim())
      setCopied('ok')
      if (await journal('copied')) notifyChanged()
    } catch {
      setCopied('ko')
    }
  }

  async function markSent() {
    setBusy(true)
    if (await journal('sent')) { setDone(true); notifyChanged() }
    setBusy(false)
  }

  return (
    <div className="space-y-2">
      <button type="button" className="btn-ghost btn-sm min-h-[40px] w-full sm:w-auto" disabled={blocked}
        aria-expanded={open} onClick={() => setOpen(o => !o)} title={blocked ? 'Dans la liste d’exclusion : ne pas contacter' : undefined}>
        <Icon name="tiktok" size={14} />Écrire sur TikTok
      </button>
      {open && !blocked && (
        <div className="card2 p-3.5 space-y-3">
          {better && <p className="text-xs text-tx2">{better}</p>}
          <label className="flex flex-col gap-1.5">
            <span className="label">Message à copier</span>
            <textarea className="input h-32 resize-y" maxLength={1000} value={text} onChange={e => setText(e.target.value)} />
            <span className={`text-xs ${words > 60 ? 'text-amber' : 'text-tx3'}`}>
              {words} mot{words > 1 ? 's' : ''}{words > 60 ? ' : au-delà de 60 mots, un premier message paraît insistant.' : ' · relis-le avant de l’envoyer.'}
            </span>
          </label>
          {error && <Alert tone="error">{error}</Alert>}
          {copied === 'ko' && <Alert tone="error">Copie impossible : sélectionne le texte et copie-le à la main.</Alert>}
          {done ? (
            <Alert tone="success">Message TikTok noté dans l’historique{['discovered', 'qualified'].includes(p.status) ? ', fiche passée en Contacté' : ''}.</Alert>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <a href={tiktokUrl(p)} target="_blank" rel="noopener noreferrer" className="btn-ghost btn-sm min-h-[40px]"
                onClick={() => journal('opened')}>
                <Icon name="out" size={14} />Ouvrir sur TikTok
              </a>
              <button type="button" className="btn-blue btn-sm min-h-[40px]" onClick={copy} disabled={!text.trim()}>
                <Icon name={copied === 'ok' ? 'check' : 'copy'} size={14} />{copied === 'ok' ? 'Message copié' : 'Copier le message'}
              </button>
              <button type="button" className={`${copied === 'ok' ? 'btn-white' : 'btn-ghost'} btn-sm min-h-[40px]`} onClick={markSent} disabled={busy}>
                {busy ? 'Enregistrement…' : 'Message TikTok envoyé'}
              </button>
            </div>
          )}
          <p className="text-xs text-tx3 leading-relaxed">
            TikTok ne permet pas d’envoyer un message privé depuis un outil : ouvre le profil, colle le message dans
            l’appli, puis note l’envoi ici. {isTiktokOnly(p) ? 'Pas de compte Instagram connu pour ce créateur.' : ''}
          </p>
        </div>
      )}
    </div>
  )
}
