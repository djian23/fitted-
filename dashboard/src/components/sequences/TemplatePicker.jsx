import { useState } from 'react'
import { domainLabel, domainWarning } from '../../lib/domains'
import { groupOf, render, sampleProspect, templatesFor } from '../../lib/templates'
import DomainOptions from '../DomainOptions'
import { Alert, Field, Page, PageHeader, Seg } from '../ui'
import { Icon, Tags, Timeline, plural } from './parts'

// Le dernier domaine choisi est gardé pendant la session : on crée souvent plusieurs séquences pour le même domaine
const KEY = 'fitted_modele_domaine'
const readDomain = () => { try { return sessionStorage.getItem(KEY) || '' } catch { return '' } }
const saveDomain = (v) => { try { sessionStorage.setItem(KEY, v) } catch { /* navigation privée */ } }

/** Première étape de la création : choisir un modèle prêt à l'emploi ou partir d'une page blanche. */
export default function TemplatePicker({ onPick, onCancel }) {
  const [target, setTarget] = useState('brand')
  const [domain, setDomain] = useState(readDomain)
  const [showOthers, setShowOthers] = useState(false)

  const list = templatesFor(target, domain)
  const top = domain ? list.filter(t => t.recommended) : []
  const others = domain ? list.filter(t => !t.recommended) : list
  const warning = domainWarning(domain)

  function chooseDomain(v) {
    setDomain(v); saveDomain(v); setShowOthers(false)
  }
  // Modèle du domaine choisi (ou « tous domaines ») : il est préparé pour ce domaine précis
  const pick = (t) => onPick(domain && (t.recommended || !t.groupe) ? `${t.id}~${domain}` : t.id)

  const blank = (
    <button
      type="button" onClick={() => onPick(`vide-${target}`)}
      className="rounded-r2 border border-dashed border-white/20 p-4 sm:p-5 text-left flex flex-col gap-2 min-h-[140px] transition-colors hover:border-white/40"
    >
      <Icon name="file" size={20} className="text-tx2" />
      <h3 className="text-base font-bold text-white">Page blanche</h3>
      <p className="text-sm text-tx2 leading-relaxed">
        Écris tes propres messages pour {target === 'brand' ? 'les marques' : 'les créateurs'}, étape par étape.
      </p>
      <span className="mt-auto text-sm font-bold text-blue-l">Commencer →</span>
    </button>
  )

  return (
    <Page width="max-w-6xl">
      <button type="button" onClick={onCancel} className="inline-flex items-center gap-2 text-sm text-tx2 hover:text-white min-h-[40px] -my-2">
        <Icon name="back" /> Séquences
      </button>
      <PageHeader eyebrow="Nouvelle séquence" title="Choisis un point de départ">
        <p className="text-sm text-tx2 mt-1.5 max-w-2xl">
          Des séquences complètes, écrites pour chaque groupe de domaines : premier message court, relances utiles, dernier message poli.
          Tu pourras tout modifier avant d’enregistrer.
        </p>
      </PageHeader>

      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-end">
        <div className="flex flex-col gap-1.5 min-w-0">
          <span className="label">Cible</span>
          <Seg value={target} onChange={v => { setTarget(v); setShowOthers(false) }} label="Cible"
            options={[['brand', 'Pour les marques'], ['creator', 'Pour les créateurs']]} />
        </div>
        <Field label="Domaine que tu prospectes" className="sm:w-72">
          <select className="select" value={domain} onChange={e => chooseDomain(e.target.value)}>
            <option value="">Tous les domaines</option>
            <DomainOptions extra={domain} />
          </select>
        </Field>
      </div>

      {domain ? (
        <>
          <section className="space-y-3">
            <div>
              <h2 className="text-sm font-bold text-white">Écrit pour {domainLabel(domain)}</h2>
              <p className="text-xs text-tx3 mt-0.5">
                Angle, exemples et moments de l’année du groupe « {groupOf(domain)} ». Le nom de la séquence et l’aperçu seront préparés pour {domainLabel(domain)}.
              </p>
            </div>
            {warning && <Alert tone="warn">{warning}</Alert>}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {top.map(t => <TemplateCard key={t.id} t={t} domain={domain} highlight onPick={() => pick(t)} />)}
              {blank}
            </div>
          </section>

          <section className="space-y-3">
            <button
              type="button" onClick={() => setShowOthers(o => !o)} aria-expanded={showOthers}
              className="btn-ghost w-full sm:w-auto"
            >
              <Icon name="down" className={`transition-transform ${showOthers ? 'rotate-180' : ''}`} />
              {showOthers ? 'Masquer les autres modèles' : `Voir les autres modèles (${others.length})`}
            </button>
            {showOthers && (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {others.map(t => <TemplateCard key={t.id} t={t} domain={domain} onPick={() => pick(t)} />)}
              </div>
            )}
          </section>
        </>
      ) : (
        <section className="space-y-3">
          <p className="text-sm text-tx2">
            Choisis le domaine que tu prospectes : le modèle écrit pour lui passera en premier.
          </p>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {others.map(t => <TemplateCard key={t.id} t={t} domain={domain} onPick={() => pick(t)} />)}
            {blank}
          </div>
        </section>
      )}
    </Page>
  )
}

function TemplateCard({ t, domain, highlight = false, onPick }) {
  const first = t.steps[0]
  // Extrait tel qu'un prospect fictif le recevrait (domaine choisi, ou celui du modèle)
  const { vars } = sampleProspect(t.cible, (highlight || !t.groupe) && domain ? domain : t.domaine || 'mode')
  const subject = render(first.subject, vars), body = render(first.body, vars)
  return (
    <button
      type="button" onClick={onPick}
      className={`card min-w-0 p-4 sm:p-5 text-left flex flex-col gap-3 transition-colors hover:border-blue/60 focus:outline-none focus-visible:border-blue ${highlight ? '!border-blue/50' : ''}`}
    >
      <div className="flex flex-wrap items-center gap-2">
        {highlight && <span className="chip !bg-blue !border-blue !text-white">Recommandé</span>}
        <span className="chip !text-tx !border-white/20">{t.groupe || 'Tous les domaines'}</span>
        <Tags target={t.cible} canal={t.canal} />
        {t.encadre && <span className="chip !text-amber !border-amber/40">Secteur encadré</span>}
      </div>
      <div>
        <h3 className="text-base font-bold text-white leading-snug">{t.titre}</h3>
        <p className="text-sm text-tx2 mt-1 leading-relaxed">{t.resume}</p>
      </div>
      <p className="text-xs text-tx3 leading-relaxed line-clamp-3 border-l-2 border-white/10 pl-3">
        {subject && <span className="block text-tx2 font-semibold truncate">{subject}</span>}
        {body.replace(/\s*\n+\s*/g, ' ')}
      </p>
      <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-1">
        <span className="inline-flex flex-wrap items-center gap-2 text-xs text-tx2">
          {plural(t.steps.length, 'étape')} <Timeline steps={t.steps} />
        </span>
        <span className="text-sm font-bold text-blue-l">Utiliser →</span>
      </div>
    </button>
  )
}
