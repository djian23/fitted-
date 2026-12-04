import { Link } from 'react-router-dom'
import { effectiveSubjects, footerFor, renderParts } from '../../lib/templates'

// Texte rendu : ce qui vient d'une variable est surligné
function Rendered({ template, vars }) {
  const parts = renderParts(template, vars)
  if (!parts.length) return <span className="text-tx3 italic">Message vide</span>
  return parts.map((p, i) => (p.filled
    ? <mark key={i} className="bg-blue/20 text-blue-t rounded-[3px]">{p.text}</mark>
    : <span key={i}>{p.text}</span>))
}

/**
 * Aperçu d'une étape telle que le prospect la recevra : variables remplacées comme le fait le worker,
 * objet réel (« Re: … » pour une relance sans objet), signature, origine des coordonnées et mention STOP
 * (vouvoiement pour une marque, tutoiement pour un créateur, comme le worker).
 */
export default function MessagePreview({ canal, steps, index, sample, mail }) {
  const step = steps[index]
  if (!step) return null
  const { vars, name, email } = sample

  if (canal === 'linkedin') {
    return (
      <div className="space-y-2">
        <p className="text-xs text-tx3">LinkedIn à <span className="text-tx2">{name}</span>, par le compte connecté</p>
        <div className="ml-auto max-w-[92%] w-fit rounded-2xl rounded-br-md bg-blue/90 text-white text-sm leading-relaxed px-3.5 py-2.5 whitespace-pre-wrap break-words">
          <DmText template={step.body} vars={vars} />
        </div>
        <p className="text-xs text-tx3">
          Déjà en relation : message direct (avec « Si ce n’est pas le bon moment, {sample.kind === 'brand' ? 'dites-le-moi' : 'dis-le-moi'} simplement. »
          au premier message s’il n’y a pas déjà une sortie polie). Sinon : invitation avec ce texte en note, et l’étape LinkedIn
          suivante attend l’acceptation.
        </p>
      </div>
    )
  }

  if (canal === 'whatsapp') {
    return (
      <div className="space-y-2">
        <p className="text-xs text-tx3">WhatsApp à <span className="text-tx2">{name}</span>, {step.auto ? 'envoyé par le compte connecté' : 'envoyé à la main'}</p>
        <div className="ml-auto max-w-[92%] w-fit rounded-2xl rounded-br-md bg-green/20 text-white text-sm leading-relaxed px-3.5 py-2.5 whitespace-pre-wrap break-words">
          <DmText template={step.body} vars={vars} />
        </div>
        <p className="text-xs text-tx3">{step.auto
          ? 'Envoyé par le compte WhatsApp connecté si la marque a publié un numéro WhatsApp ; sinon, une tâche « À faire » comme d’habitude.'
          : 'Une tâche « À faire » ouvre WhatsApp avec ce texte : tu le relis et l’envoies depuis ton téléphone.'}</p>
      </div>
    )
  }

  if (canal === 'instagram_dm') {
    return (
      <div className="space-y-2">
        <p className="text-xs text-tx3">Message privé Instagram à <span className="text-tx2">{vars.handle}</span></p>
        <div className="ml-auto max-w-[92%] w-fit rounded-2xl rounded-br-md bg-blue/90 text-white text-sm leading-relaxed px-3.5 py-2.5 whitespace-pre-wrap break-words">
          <DmText template={step.body} vars={vars} />
        </div>
        <p className="text-xs text-tx3">Un DM part tel quel : pas de signature, pas de mention ajoutée.</p>
      </div>
    )
  }

  const subject = effectiveSubjects(steps, vars)[index]
  const autoSubject = index > 0 && !step.subject?.trim()
  const signature = (mail?.signature || '').trim()
  return (
    <div className="space-y-2">
      <div className="rounded-r border border-white/10 bg-s2 overflow-hidden">
        <dl className="px-3.5 py-3 border-b border-white/8 text-xs space-y-1.5">
          <div className="flex gap-2">
            <dt className="text-tx3 w-10 shrink-0">De</dt>
            <dd className="text-tx2 min-w-0 break-words">{mail?.from_name || 'Fitted'}{mail?.email ? ` <${mail.email}>` : ''}</dd>
          </div>
          <div className="flex gap-2">
            <dt className="text-tx3 w-10 shrink-0">À</dt>
            <dd className="text-tx2 min-w-0 break-words">{name} &lt;{email}&gt;</dd>
          </div>
          <div className="flex gap-2">
            <dt className="text-tx3 w-10 shrink-0">Objet</dt>
            <dd className="text-white font-semibold min-w-0 break-words">
              {autoSubject ? subject : <Rendered template={step.subject} vars={vars} />}
            </dd>
          </div>
        </dl>
        <div className="px-3.5 py-3.5 text-sm text-tx leading-relaxed whitespace-pre-wrap break-words">
          <Rendered template={step.body} vars={vars} />
          {signature && <div className="mt-[1.6em]">{signature}</div>}
          <div className="mt-[1.6em] text-tx3 whitespace-pre-line">{footerFor(sample.kind)}</div>
        </div>
      </div>
      <p className="text-xs text-tx3 leading-relaxed">
        {autoSubject && 'Relance envoyée en réponse au message précédent, dans la même conversation. '}
        {signature
          ? 'Ta signature, l’origine des coordonnées et la mention STOP sont ajoutées automatiquement.'
          : <>L’origine des coordonnées et la mention STOP sont ajoutées automatiquement. Tu n’as pas encore de signature : <Link to="/settings" className="link">ajoute-la dans Réglages</Link>, elle sera placée à la fin de chaque email.</>}
      </p>
    </div>
  )
}

function DmText({ template, vars }) {
  const parts = renderParts(template, vars)
  if (!parts.length) return <span className="italic opacity-70">Message vide</span>
  return parts.map((p, i) => (p.filled
    ? <mark key={i} className="bg-white/25 text-white rounded-[3px]">{p.text}</mark>
    : <span key={i}>{p.text}</span>))
}
