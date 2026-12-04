import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api'
import { DOMAINS, domainLabel } from '../../lib/domains'
import DomainOptions from '../DomainOptions'
import {
  DEFAULT_DELAY, MAX_STEPS, SAMPLE_PROFILES, countWords, dayLabel, render, sampleProspect, stepDays,
  LINKEDIN_NOTE_FREE, LINKEDIN_NOTE_MAX, LINKEDIN_TEMPLATES, WHATSAPP_TEMPLATES, variableIssues, variablesFor,
} from '../../lib/templates'
import { Alert, Field, Page, PageHeader, Section, Seg } from '../ui'
import MessagePreview from './MessagePreview'
import { Choice, Icon, Toggle, plural } from './parts'

/* ───────── Formulaire ───────── */
let uid = 0
const withKey = (s) => ({ subject: s.subject || '', body: s.body || '', delay_days: s.delay_days,
  ...(s.canal === 'whatsapp' ? { canal: 'whatsapp', ...(s.auto ? { auto: true } : {}) } : {}),
  ...(s.canal === 'linkedin' ? { canal: 'linkedin' } : {}), ...(s.accept_days ? { accept_days: s.accept_days } : {}), _k: ++uid })
// Étape WhatsApp : par défaut rien ne part tout seul, le robot crée une tâche « À faire » avec le lien wa.me prérempli
// (option « envoyer automatiquement » : marques avec un numéro WhatsApp publié, compte WhatsApp connecté par Unipile)
const isWa = (s) => s?.canal === 'whatsapp'
// Étape LinkedIn (Unipile) : canal de l'étape, ou de la séquence entière
const isLi = (s, form) => s?.canal === 'linkedin' || (form?.canal === 'linkedin' && !s?.canal)
const ACCEPT_DAYS = 14
// Le premier message part dès l'inscription ; une relance attend au moins un jour (0 = 3 jours pour le worker)
const fixDelays = (steps) => steps.map((s, i) => ({ ...s, delay_days: i === 0 ? 0 : Math.min(60, Math.max(1, parseInt(s.delay_days, 10) || DEFAULT_DELAY)) }))

export function blankForm(target = 'brand') {
  return { nom: '', target_type: target, canal: 'email', active: true, steps: [withKey({ delay_days: 0 })],
           auto_enroll: false, auto_domaine: '', auto_score_min: 50, mail_account_id: '' }
}
export function formFromTemplate(t) {
  return { ...blankForm(t.cible), nom: t.nom, canal: t.canal, steps: fixDelays(t.steps.map(withKey)), auto_domaine: t.domaine || '' }
}
export function formFromSequence(s, copy = false) {
  return {
    nom: copy ? `${s.nom} (copie)`.slice(0, 120) : s.nom, target_type: s.target_type, canal: s.canal,
    active: copy ? true : Boolean(s.active), steps: fixDelays((s.steps || []).map(withKey)),
    auto_enroll: copy ? false : Boolean(s.auto_enroll), auto_domaine: s.auto_domaine || '', auto_score_min: s.auto_score_min ?? 50,
    mail_account_id: s.mail_account_id || '',
  }
}
const snapshot = (f) => JSON.stringify({ ...f, steps: f.steps.map(({ _k, ...s }) => s) })

const SCORES = [[0, 'Tous'], [40, '40+'], [50, '50+'], [60, '60+'], [70, '70+'], [80, '80+']]

/* ───────── Zone de texte qui grandit avec son contenu ───────── */
function AutoTextarea({ innerRef, value, visible, ...props }) {
  useEffect(() => {
    const el = innerRef.current
    if (!el || !el.offsetParent) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight + 2}px`
  }, [innerRef, value, visible])
  return <textarea ref={innerRef} value={value} {...props} />
}

/* ───────── Une étape ───────── */
function StepCard({ step, index, count, day, form, sample, mail, variables, onChange, onMove, onRemove, onFocus }) {
  const [tab, setTab] = useState('edit')          // mobile : écrire ou voir l'aperçu sur place
  const subjectRef = useRef(null), bodyRef = useRef(null), lastField = useRef('body')
  const wa = isWa(step)
  const li = isLi(step, form)
  const isEmail = form.canal === 'email' && !step.canal
  const first = index === 0
  const firstEmail = isEmail && form.steps.findIndex(s => !s.canal) === index
  const firstLi = li && form.steps.findIndex(s => isLi(s, form)) === index
  const chars = render(step.body, sample.vars).trim().length
  const words = countWords(render(step.body, sample.vars))
  const issues = [...variableIssues(step.body, form.target_type), ...(isEmail ? variableIssues(step.subject, form.target_type) : [])]
  if (/\{accroche\}(?![.!?…:;,])/.test(step.body)) issues.push('{accroche} n’a pas de ponctuation finale : ajoute un point juste après')
  const previousSubject = form.steps.slice(0, index).map(s => s.subject.trim()).filter(Boolean).pop()

  // Insère la variable à la position du curseur, dans le dernier champ utilisé (objet ou message)
  function insert(key) {
    const field = lastField.current === 'subject' && isEmail && subjectRef.current ? 'subject' : 'body'
    const el = field === 'subject' ? subjectRef.current : bodyRef.current
    const start = el.selectionStart ?? el.value.length, end = el.selectionEnd ?? start
    const value = el.value.slice(0, start) + key + el.value.slice(end)
    if (value.length > (field === 'subject' ? 200 : 10000)) return
    onChange({ [field]: value })
    setTab('edit')
    requestAnimationFrame(() => { el.focus(); el.setSelectionRange(start + key.length, start + key.length) })
  }

  const iconBtn = 'w-10 h-10 sm:w-9 sm:h-9 inline-flex items-center justify-center rounded-[10px] text-tx2 hover:text-white hover:bg-white/5 disabled:opacity-30 disabled:hover:bg-transparent disabled:cursor-not-allowed'

  return (
    <div className="card2 p-3.5 sm:p-4 space-y-3.5" onFocusCapture={onFocus}>
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0 flex flex-wrap items-center gap-x-2.5 gap-y-1">
          <span className="font-mono text-xs tabular-nums px-2 py-1 rounded-md bg-blue/15 text-blue-t shrink-0">{dayLabel(day)}</span>
          <h3 className="text-sm font-bold text-white truncate shrink-0 max-w-full">{first ? 'Premier message' : `Relance ${index}`}</h3>
          {wa && <span className="badge bg-green/15 text-green shrink-0">{step.auto ? 'WhatsApp · auto' : 'WhatsApp · manuel'}</span>}
          {li && <span className="badge bg-blue/15 text-blue-t shrink-0">LinkedIn</span>}
        </div>
        <div className="flex items-center shrink-0 -mr-1.5">
          <button type="button" className={iconBtn} onClick={() => onMove(-1)} disabled={first}
            aria-label={`Monter l’étape ${index + 1}`} title={first ? 'C’est déjà la première étape' : 'Monter'}><Icon name="up" /></button>
          <button type="button" className={iconBtn} onClick={() => onMove(1)} disabled={index === count - 1}
            aria-label={`Descendre l’étape ${index + 1}`} title={index === count - 1 ? 'C’est déjà la dernière étape' : 'Descendre'}><Icon name="down" /></button>
          <button type="button" className={`${iconBtn} hover:!text-red`} onClick={onRemove} disabled={count === 1}
            aria-label={`Supprimer l’étape ${index + 1}`} title={count === 1 ? 'Une séquence garde au moins une étape' : 'Supprimer'}><Icon name="trash" /></button>
        </div>
      </div>

      {wa && (
        <p className="text-xs text-tx3 -mt-1 leading-relaxed">
          {step.auto
            ? 'Envoyé par le compte WhatsApp connecté (Unipile) si la marque a publié un numéro WhatsApp, en jours ouvrés. Sinon, une tâche « À faire » avec le lien prérempli.'
            : 'Rien n’est envoyé automatiquement : à l’échéance, une tâche « À faire » est créée avec le lien WhatsApp prérempli.'}
          {' '}Sans WhatsApp publié ni mobile connu, l’étape est passée.
        </p>
      )}
      {wa && form.target_type === 'brand' && (
        <label className="flex items-start gap-2.5 text-sm text-tx2 -mt-1 cursor-pointer">
          <input type="checkbox" className="mt-0.5 h-[18px] w-[18px] shrink-0 accent-blue cursor-pointer" checked={Boolean(step.auto)}
            onChange={e => onChange({ auto: e.target.checked })} />
          <span className="min-w-0 leading-snug">Envoyer automatiquement si un compte WhatsApp est connecté (marques avec un numéro WhatsApp publié)</span>
        </label>
      )}
      {li && (
        <p className="text-xs text-tx3 -mt-1 leading-relaxed">
          Envoyé par le compte LinkedIn connecté (Unipile). Déjà en relation : message direct. Sinon : invitation avec ce texte
          en note, et l’étape LinkedIn suivante attend l’acceptation. Sans profil LinkedIn connu (fiche ou contact), l’étape est passée.
        </p>
      )}
      {li && !first && (
        <label className="flex items-center gap-2.5 text-sm text-tx2 -mt-1">
          <input type="number" inputMode="numeric" min="1" max="30" className="input !w-[68px] shrink-0 text-center font-mono tabular-nums !py-2"
            aria-label="Jours d’attente de l’acceptation de l’invitation" value={step.accept_days ?? ACCEPT_DAYS}
            onChange={e => onChange({ accept_days: e.target.value })}
            onBlur={e => onChange({ accept_days: Math.min(30, Math.max(1, parseInt(e.target.value, 10) || ACCEPT_DAYS)) })} />
          <span className="min-w-0 leading-snug">jours au plus pour attendre l’acceptation de l’invitation, sinon l’étape est passée.</span>
        </label>
      )}
      {first ? (
        <p className="text-xs text-tx3 -mt-1">{wa ? 'Tâche créée dès l’inscription du prospect.' : 'Part au premier créneau d’envoi après l’inscription du prospect.'}</p>
      ) : (
        <label className="flex items-center gap-2.5 text-sm text-tx2 -mt-1">
          <input
            type="number" inputMode="numeric" min="1" max="60" className="input !w-[68px] shrink-0 text-center font-mono tabular-nums !py-2"
            aria-label={`Délai en jours avant la relance ${index}`}
            value={step.delay_days} onChange={e => onChange({ delay_days: e.target.value })}
            onBlur={e => onChange({ delay_days: Math.min(60, Math.max(1, parseInt(e.target.value, 10) || DEFAULT_DELAY)) })}
          />
          <span className="min-w-0 leading-snug">
            {Number(step.delay_days) > 1 ? 'jours' : 'jour'} après le message précédent, seulement si le prospect n’a pas répondu.
          </span>
        </label>
      )}

      <Seg className="lg:hidden w-full [&>button]:flex-1" value={tab} onChange={setTab} label="Écrire ou voir l’aperçu"
        options={[['edit', 'Écrire'], ['preview', 'Aperçu']]} />

      <div className={`space-y-3.5 ${tab === 'preview' ? 'hidden lg:block' : ''}`}>
        {isEmail && (
          <Field
            label={firstEmail ? 'Objet' : 'Objet (facultatif)'}
            hint={firstEmail ? null : 'Laisse vide : la relance part en réponse au message précédent, dans la même conversation. Si tu écris un objet, il remplace le « Re: ».'}
          >
            <input
              ref={subjectRef} className="input" maxLength={200} value={step.subject}
              placeholder={firstEmail ? 'Ex. Des créateurs vérifiés pour {marque}' : `Re: ${previousSubject || 'objet du premier email'}`}
              onChange={e => onChange({ subject: e.target.value })} onFocus={() => { lastField.current = 'subject' }}
            />
          </Field>
        )}

        <div className="flex flex-col gap-1.5">
          <label className="label" htmlFor={`body-${step._k}`}>Message</label>
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Insérer une variable">
            {variables.map(v => (
              <button
                key={v.key} type="button" title={v.hint}
                onMouseDown={e => e.preventDefault()} onClick={() => insert(v.key)}
                className={`font-mono text-xs px-2.5 min-h-[36px] sm:min-h-[30px] rounded-lg border transition-colors ${v.key === '{accroche}'
                  ? 'border-blue/60 bg-blue/15 text-blue-t hover:bg-blue/25'
                  : 'border-white/10 text-tx2 hover:text-white hover:border-white/30'}`}
              >{v.key}</button>
            ))}
          </div>
          <AutoTextarea
            innerRef={bodyRef} id={`body-${step._k}`} className="input resize-none min-h-[168px] leading-relaxed" maxLength={10000}
            value={step.body} visible={tab} onChange={e => onChange({ body: e.target.value })} onFocus={() => { lastField.current = 'body' }}
            placeholder={isEmail
              ? 'Bonjour {prenom},\n\n{accroche}. …'
              : 'Bonjour {prenom} ! {accroche}. …'}
          />
          {firstLi && (
            <p className={`text-xs ${chars > LINKEDIN_NOTE_FREE ? 'text-amber' : 'text-tx3'}`}>
              Note d’invitation : <span className="font-mono tabular-nums">{chars}</span> caractère{chars > 1 ? 's' : ''} pour l’exemple ·
              {' '}{LINKEDIN_NOTE_MAX} au plus, {LINKEDIN_NOTE_FREE} sans abonnement LinkedIn payant. Au-delà, le texte est coupé proprement.
            </p>
          )}
          <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1 text-xs">
            <span className="text-tx3">Clique sur une variable pour l’insérer à l’endroit du curseur.</span>
            <span className={`font-mono tabular-nums ${(firstEmail && words > 110) || (wa && words > 60) ? 'text-amber' : 'text-tx3'}`}>
              {plural(words, 'mot')}{firstEmail && words > 110 ? ' · vise 110 mots au plus pour un premier email' : ''}
              {wa && words > 60 ? ' · moins de 60 mots sur WhatsApp' : ''}
              {li && words > 80 ? ' · reste court sur LinkedIn (80 mots au plus)' : ''}
            </span>
          </div>
          {issues.map(text => <p key={text} className="text-xs text-amber font-mono break-words">{text}</p>)}
        </div>
      </div>

      {tab === 'preview' && (
        <div className="lg:hidden">
          <MessagePreview canal={step.canal || form.canal} steps={form.steps} index={index} sample={sample} mail={mail} />
        </div>
      )}
    </div>
  )
}

/* ───────── Éditeur complet ───────── */
export default function SequenceEditor({ mode, initial, sequence, origin, settings, onClose, onSaved, onBackToTemplates }) {
  const [form, setForm]       = useState(initial)
  const [start]               = useState(() => snapshot(initial))
  const [profile, setProfile] = useState(SAMPLE_PROFILES[initial.target_type][0].id)
  const [domain, setDomain]   = useState(initial.auto_domaine || 'mode')
  const [focused, setFocused] = useState(0)
  const [busy, setBusy]       = useState(false)
  const [error, setError]     = useState('')
  const [leaving, setLeaving] = useState(null)    // fonction à lancer si l'on confirme l'abandon des modifications

  const editing = mode === 'edit'
  const isBrand = form.target_type === 'brand'
  const isEmail = form.canal === 'email'
  const dirty = snapshot(form) !== start
  const previewIndex = Math.min(focused, form.steps.length - 1)
  const days = stepDays(form.steps)
  const variables = useMemo(() => variablesFor(form.target_type), [form.target_type])
  const sample = useMemo(() => sampleProspect(form.target_type, domain, profile), [form.target_type, domain, profile])
  // Boîte d'envoi de la séquence (vide : la boîte par défaut) : son nom d'expéditeur et sa signature dans l'aperçu
  const boxes = (settings?.mail_accounts || []).filter(a => a.connected || a.id === form.mail_account_id)
  const box = boxes.find(a => a.id === form.mail_account_id) || boxes.find(a => a.is_default)
  const mail = box ? { email: box.email, from_name: box.from_name, signature: box.signature } : settings?.mail

  const set = (patch) => setForm(f => ({ ...f, ...patch }))
  const setStep = (i, patch) => setForm(f => ({ ...f, steps: f.steps.map((s, j) => (j === i ? { ...s, ...patch } : s)) }))

  function setTarget(target_type) {
    setForm(f => ({ ...f, target_type, canal: target_type === 'brand' && f.canal === 'instagram_dm' ? 'email' : f.canal }))
    setProfile(SAMPLE_PROFILES[target_type][0].id)
  }
  function addStep() {
    setForm(f => ({ ...f, steps: [...f.steps, withKey({ delay_days: 4 })] }))
    setFocused(form.steps.length)
  }
  function addWhatsAppStep() {
    setForm(f => ({ ...f, steps: [...f.steps, withKey({ delay_days: 4, canal: 'whatsapp', body: WHATSAPP_TEMPLATES[f.target_type] })] }))
    setFocused(form.steps.length)
  }
  function addLinkedInStep() {
    setForm(f => ({ ...f, steps: [...f.steps, withKey({ delay_days: f.steps.length ? 3 : 0, canal: 'linkedin', body: LINKEDIN_TEMPLATES[f.target_type] })] }))
    setFocused(form.steps.length)
  }
  function removeStep(i) {
    setForm(f => ({ ...f, steps: fixDelays(f.steps.filter((_, j) => j !== i)) }))
  }
  function moveStep(i, dir) {
    setForm(f => {
      const steps = [...f.steps]
      const j = i + dir
      if (j < 0 || j >= steps.length) return f
      // Les délais restent attachés à la position (J0, J+4, J+8) : seuls les messages changent de place
      const delays = steps.map(s => s.delay_days)
      ;[steps[i], steps[j]] = [steps[j], steps[i]]
      return { ...f, steps: fixDelays(steps.map((s, k) => ({ ...s, delay_days: delays[k] }))) }
    })
    setFocused(i + dir)
  }

  const problems = []
  if (!form.nom.trim()) problems.push('Donne un nom à la séquence')
  const firstEmailStep = form.steps.find(s => !s.canal)
  if (isEmail && firstEmailStep && !firstEmailStep.subject.trim()) problems.push('Écris l’objet du premier email')
  form.steps.forEach((s, i) => { if (!s.body.trim()) problems.push(`Écris le message ${i === 0 ? 'de la première étape' : `de la relance ${i}`}`) })

  async function save() {
    setBusy(true); setError('')
    const steps = fixDelays(form.steps).map(s => ({ subject: isEmail && !s.canal ? s.subject.trim() : '', body: s.body.trim(), delay_days: s.delay_days,
                                                    ...(isWa(s) ? { canal: 'whatsapp', ...(s.auto && isBrand ? { auto: true } : {}) } : {}),
                                                    ...(s.canal === 'linkedin' ? { canal: 'linkedin' } : {}),
                                                    ...(isLi(s, form) && s.accept_days ? { accept_days: Math.min(30, Math.max(1, parseInt(s.accept_days, 10) || ACCEPT_DAYS)) } : {}) }))
    const common = { nom: form.nom.trim(), steps, auto_domaine: form.auto_domaine || null, auto_score_min: form.auto_score_min,
                     mail_account_id: isEmail ? form.mail_account_id || null : null }
    try {
      if (editing) {
        await api.updateSequence(sequence.id, { ...common, auto_enroll: form.auto_enroll, active: form.active })
        onSaved(`Séquence « ${common.nom} » enregistrée.`)
        return
      }
      const body = { ...common, canal: form.canal, target_type: form.target_type }
      let note = form.auto_enroll
        ? 'Elle est active : les prospects qualifiés seront ajoutés au prochain créneau d’envoi.'
        : 'Elle est active : ajoute-lui des prospects depuis la page Prospects.'
      if (form.active) {
        await api.createSequence({ ...body, auto_enroll: form.auto_enroll })
      } else {
        // L'API crée toujours une séquence active : on la crée sans inscription automatique, puis on la met en pause
        const created = await api.createSequence({ ...body, auto_enroll: false })
        note = 'Elle est en pause : active-la quand tu es prêt.'
        try {
          await api.updateSequence(created.id, { active: false, auto_enroll: form.auto_enroll })
        } catch (e) {
          note = `Attention : elle n’a pas pu être mise en pause (${e.message}).`
        }
      }
      onSaved(`Séquence « ${common.nom} » créée. ${note}`)
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  const leave = (action) => (dirty ? setLeaving(() => action) : action())
  const contact = isEmail ? 'un email connu' : form.canal === 'linkedin' ? 'un profil LinkedIn connu' : 'un compte Instagram identifié'

  return (
    <Page width="max-w-6xl">
      <button type="button" onClick={() => leave(onClose)} className="inline-flex items-center gap-2 text-sm text-tx2 hover:text-white min-h-[40px] -my-2">
        <Icon name="back" /> Séquences
      </button>
      <PageHeader eyebrow={editing ? 'Modifier' : 'Nouvelle séquence'} title={editing ? sequence.nom : (form.nom.trim() || 'Nouvelle séquence')}>
        {origin && (
          <p className="text-sm text-tx2 mt-1.5">
            {origin}
            {onBackToTemplates && <> · <button type="button" className="link" onClick={() => leave(onBackToTemplates)}>choisir un autre modèle</button></>}
          </p>
        )}
      </PageHeader>

      {editing && sequence.active_count > 0 && (
        <Alert tone="warn">
          {plural(sequence.active_count, 'prospect est en cours', 'prospects sont en cours')} dans cette séquence : tes changements s’appliquent à leurs prochains messages.
          Évite de supprimer ou de déplacer une étape pour l’instant, chacun reprend au même numéro d’étape.
        </Alert>
      )}

      <div className="grid gap-5 lg:gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,400px)] xl:grid-cols-[minmax(0,1fr)_minmax(0,440px)] items-start">
        <div className="space-y-5 min-w-0">
          {/* Réglages */}
          <Section title="Réglages">
            <div className="space-y-4">
              <Field label="Nom de la séquence">
                <input className="input" maxLength={120} value={form.nom} onChange={e => set({ nom: e.target.value })}
                  placeholder="Ex. Marques mode · premier contact" />
              </Field>
              <div className="flex flex-wrap gap-x-6 gap-y-4">
                <div className="flex flex-col gap-1.5">
                  <span className="label">Cible</span>
                  <Choice label="Cible" value={form.target_type} onChange={setTarget} options={[
                    ['brand', 'Marques', editing && !isBrand ? 'La cible ne se change plus après la création' : ''],
                    ['creator', 'Créateurs', editing && isBrand ? 'La cible ne se change plus après la création' : ''],
                  ]} />
                </div>
                <div className="flex flex-col gap-1.5">
                  <span className="label">Canal</span>
                  <Choice label="Canal" value={form.canal} onChange={canal => set({ canal })} options={[
                    ['email', 'Email', editing && !isEmail ? 'Le canal ne se change plus après la création' : ''],
                    ['instagram_dm', 'DM Instagram', isBrand ? 'Les DM Instagram ne sont possibles que vers les créateurs'
                      : editing && form.canal !== 'instagram_dm' ? 'Le canal ne se change plus après la création' : ''],
                    ['linkedin', 'LinkedIn', editing && form.canal !== 'linkedin' ? 'Le canal ne se change plus après la création' : ''],
                  ]} />
                </div>
              </div>
              <p className="text-xs text-tx3 -mt-1">
                {editing
                  ? 'La cible et le canal ne se changent plus après la création. Pour en changer, duplique la séquence.'
                  : form.canal === 'linkedin'
                    ? 'Toutes les étapes partent par le compte LinkedIn connecté (Réglages → Messageries). Tu peux aussi garder l’email et ajouter des étapes LinkedIn.'
                  : isBrand
                    ? 'Les DM Instagram ne sont possibles que vers les créateurs : les marques sont contactées par email, LinkedIn ou WhatsApp.'
                    : isEmail ? 'Les créateurs peuvent être contactés par email ou par message privé Instagram.'
                      : 'Les DM partent depuis le compte Instagram connecté dans Réglages (Unipile ou compte d’envoi), sans objet ni signature.'}
              </p>
              {isEmail && boxes.length > 1 && (
                <Field label="Boîte d’envoi" hint="Les emails partent de cette boîte, avec sa signature et sa limite par jour. Les réponses arrivent dans la même inbox.">
                  <select className="select" value={form.mail_account_id} onChange={e => set({ mail_account_id: e.target.value })}>
                    <option value="">Boîte par défaut ({boxes.find(a => a.is_default)?.email || 'aucune'})</option>
                    {boxes.map(a => <option key={a.id} value={a.id}>{a.label ? `${a.label} · ` : ''}{a.email}{a.connected ? '' : ' (déconnectée)'}</option>)}
                  </select>
                </Field>
              )}
              <div className="flex items-center justify-between gap-4 rounded-xl border border-white/8 bg-s2 px-3.5 py-2">
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-white">{form.active ? (editing ? 'Active' : 'Active dès l’enregistrement') : 'En pause'}</p>
                  <p className="text-xs text-tx3">
                    {form.active ? 'Les messages partent aux créneaux d’envoi.' : 'Rien ne part tant qu’elle est en pause.'}
                  </p>
                </div>
                <Toggle checked={form.active} onChange={active => set({ active })} label="Séquence active" />
              </div>
            </div>
          </Section>

          {/* Messages */}
          <Section title="Messages" right={<span className="font-mono text-xs text-tx3 tabular-nums">{plural(form.steps.length, 'étape')} · {days.map(dayLabel).join(' · ')}</span>}>
            <div className="space-y-4">
              <div className="rounded-xl border border-blue/30 bg-blue/[0.07] px-3.5 py-3 text-sm text-tx2 leading-relaxed">
                <p>
                  <span className="font-mono text-blue-t font-semibold">{'{accroche}'}</span>{' '}
                  est la phrase d’ouverture écrite automatiquement pour chaque prospect, à partir de sa fiche.
                  Pour le prospect d’exemple : <span className="text-tx">« {sample.vars.accroche} »</span>.
                </p>
                <p className="text-xs text-tx3 mt-1.5">Elle n’a pas de point final : écris « {'{accroche}'}. » Une variable sans valeur disparaît sans laisser de trou.</p>
                <details className="mt-2 group">
                  <summary className="cursor-pointer text-xs font-semibold text-blue-l hover:text-blue-t min-h-[32px] inline-flex items-center gap-1.5 list-none [&::-webkit-details-marker]:hidden">
                    <Icon name="down" size={14} className="transition-transform group-open:rotate-180" />
                    Toutes les variables et leur valeur pour ce prospect
                  </summary>
                  <dl className="mt-2 divide-y divide-white/8 border-t border-white/8">
                    {variables.map(v => (
                      <div key={v.key} className="py-2 grid gap-x-3 gap-y-0.5 sm:grid-cols-[92px_minmax(0,1fr)]">
                        <dt className="font-mono text-xs text-blue-t pt-0.5">{v.key}</dt>
                        <dd className="text-xs text-tx2 min-w-0">
                          {v.hint}
                          <span className="block text-tx3 break-words">
                            Exemple : {sample.vars[v.name] ? <span className="text-tx">{sample.vars[v.name]}</span> : 'vide pour ce prospect'}
                          </span>
                        </dd>
                      </div>
                    ))}
                  </dl>
                </details>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Prospect d’exemple (fictif)">
                  <select className="select" value={profile} onChange={e => setProfile(e.target.value)}>
                    {SAMPLE_PROFILES[form.target_type].map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
                  </select>
                </Field>
                <Field label="Domaine de l’exemple">
                  <select className="select" value={domain} onChange={e => setDomain(e.target.value)}>
                    <DomainOptions />
                  </select>
                </Field>
              </div>

              {form.steps.map((step, i) => (
                <StepCard
                  key={step._k} step={step} index={i} count={form.steps.length} day={days[i]} form={form} sample={sample} mail={mail}
                  variables={variables} onChange={patch => setStep(i, patch)} onMove={dir => moveStep(i, dir)}
                  onRemove={() => removeStep(i)} onFocus={() => setFocused(i)}
                />
              ))}

              <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
                <button type="button" className="btn-ghost" onClick={addStep} disabled={form.steps.length >= MAX_STEPS}>
                  <Icon name="plus" /> Ajouter une relance
                </button>
                {form.canal !== 'linkedin' && (
                  <button type="button" className="btn-ghost" onClick={addLinkedInStep} disabled={form.steps.length >= MAX_STEPS}>
                    <Icon name="plus" /> Étape LinkedIn
                  </button>
                )}
                <button type="button" className="btn-ghost" onClick={addWhatsAppStep} disabled={form.steps.length >= MAX_STEPS}>
                  <Icon name="plus" /> Étape WhatsApp
                </button>
                <span className="text-xs text-tx3">
                  {form.steps.length >= MAX_STEPS
                    ? `Une séquence compte ${MAX_STEPS} étapes au maximum.`
                    : 'Les relances s’arrêtent toutes seules dès que le prospect répond.'}
                </span>
              </div>
            </div>
          </Section>

          {/* Inscription automatique */}
          <Section title="Inscription automatique" right={<Toggle checked={form.auto_enroll} onChange={auto_enroll => set({ auto_enroll })} label="Inscription automatique" />}>
            <div className="space-y-4">
              <p className="text-sm text-tx2 leading-relaxed">
                {form.auto_enroll
                  ? <>{isBrand ? 'Les nouvelles marques' : 'Les nouveaux créateurs'} au statut « Qualifié »{' '}
                      {form.auto_domaine ? <>du domaine <span className="text-tx">{domainLabel(form.auto_domaine)}</span></> : 'de tous les domaines'},{' '}
                      {form.auto_score_min > 0 ? <>avec un score de <span className="text-tx">{form.auto_score_min}/100 ou plus</span> et </> : 'avec '}
                      {contact}, sont {isBrand ? 'ajoutées toutes seules' : 'ajoutés tout seuls'} à chaque créneau d’envoi, si {isBrand ? 'elles' : 'ils'} ne sont dans aucune séquence.</>
                  : <>Active-la pour que les nouveaux prospects qualifiés du domaine soient ajoutés tout seuls. Sinon, tu ajoutes les prospects à la main depuis la page <Link to={`/prospects?type=${form.target_type}`} className="link">Prospects</Link>.</>}
              </p>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Domaine" hint={form.auto_enroll ? null : 'Utilisé seulement si l’inscription automatique est activée.'}>
                  <select className="select disabled:opacity-50 disabled:cursor-not-allowed" value={form.auto_domaine} disabled={!form.auto_enroll}
                    onChange={e => { set({ auto_domaine: e.target.value }); if (e.target.value) setDomain(e.target.value) }}>
                    <option value="">Tous les domaines</option>
                    <DomainOptions />
                  </select>
                </Field>
                <div className="flex flex-col gap-1.5 min-w-0">
                  <span className="label">Score minimum</span>
                  <Choice label="Score minimum" className="w-full sm:w-fit [&>button]:flex-1 [&>button]:!px-2.5 sm:[&>button]:!px-3" value={form.auto_score_min}
                    onChange={auto_score_min => set({ auto_score_min })}
                    options={SCORES.map(([v, l]) => [v, l, form.auto_enroll ? '' : 'Active d’abord l’inscription automatique'])} />
                </div>
              </div>
              {form.auto_enroll && !form.active && (
                <p className="text-xs text-amber">La séquence est en pause : l’inscription automatique reprendra quand tu l’activeras.</p>
              )}
              {form.auto_enroll && form.active && !editing && (
                <p className="text-xs text-amber">Dès l’enregistrement, les prospects qui correspondent seront ajoutés et recevront le premier message. Relis bien tes messages avant.</p>
              )}
            </div>
          </Section>
        </div>

        {/* Aperçu (grand écran) : sur mobile, l'aperçu est dans chaque étape */}
        <aside className="hidden lg:block sticky top-6 max-h-[calc(100vh-8rem)] overflow-y-auto card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-white">Aperçu</h2>
            <div className="seg !p-0.5" role="group" aria-label="Étape affichée dans l’aperçu">
              {days.map((d, i) => (
                <button key={i} type="button" aria-pressed={i === previewIndex} onClick={() => setFocused(i)}
                  className="!px-2.5 !py-1 font-mono !text-xs tabular-nums">{dayLabel(d)}</button>
              ))}
            </div>
          </div>
          <MessagePreview canal={form.steps[previewIndex]?.canal || form.canal} steps={form.steps} index={previewIndex} sample={sample} mail={mail} />
          <p className="text-xs text-tx3 leading-relaxed border-t border-white/8 pt-3">
            Prospect fictif. Les passages <mark className="bg-blue/20 text-blue-t rounded-[4px] px-1">surlignés</mark> changent pour chaque prospect.
          </p>
        </aside>
      </div>

      {/* Barre d'enregistrement */}
      <div className="sticky bottom-0 z-20 -mx-4 sm:-mx-6 lg:-mx-8 px-4 sm:px-6 lg:px-8 py-3 bg-bg/95 backdrop-blur border-t border-white/8 space-y-2.5">
        {error && <Alert tone="error">{error}</Alert>}
        {leaving ? (
          <div className="flex flex-wrap items-center justify-between gap-2.5">
            <p className="text-sm text-amber">Tes modifications ne sont pas enregistrées.</p>
            <div className="flex gap-2 w-full sm:w-auto">
              <button type="button" className="btn-ghost flex-1 sm:flex-none" onClick={() => setLeaving(null)}>Continuer à écrire</button>
              <button type="button" className="btn-danger flex-1 sm:flex-none" onClick={leaving}>Quitter sans enregistrer</button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2.5">
            <p className={`text-xs sm:text-sm min-w-0 ${problems.length ? 'text-amber' : 'text-tx3 hidden sm:block'}`} role="status">
              {problems.length
                ? `${problems[0]}${problems.length > 1 ? ` (et ${problems.length - 1} autre${problems.length > 2 ? 's' : ''} point${problems.length > 2 ? 's' : ''})` : ''}.`
                : editing && !dirty ? 'Aucune modification.' : 'Tout est prêt.'}
            </p>
            <div className="flex gap-2 w-full sm:w-auto">
              <button type="button" className="btn-ghost flex-1 sm:flex-none" onClick={() => leave(onClose)} disabled={busy}>Annuler</button>
              <button type="button" className="btn-blue flex-1 sm:flex-none" onClick={save}
                disabled={busy || problems.length > 0 || (editing && !dirty)}
                title={problems[0] || (editing && !dirty ? 'Aucune modification à enregistrer' : undefined)}>
                {busy ? 'Enregistrement…' : editing ? 'Enregistrer' : 'Créer la séquence'}
              </button>
            </div>
          </div>
        )}
      </div>
    </Page>
  )
}
