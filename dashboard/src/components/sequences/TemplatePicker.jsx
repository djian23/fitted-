import { useState } from 'react'
import { domainLabel } from '../../lib/domains'
import { TEMPLATES } from '../../lib/templates'
import { Page, PageHeader, Seg } from '../ui'
import { Icon, Tags, Timeline, plural } from './parts'

/** Première étape de la création : choisir un modèle prêt à l'emploi ou partir d'une page blanche. */
export default function TemplatePicker({ onPick, onCancel }) {
  const [target, setTarget] = useState('brand')
  const list = TEMPLATES.filter(t => t.cible === target)

  return (
    <Page width="max-w-6xl">
      <button type="button" onClick={onCancel} className="inline-flex items-center gap-2 text-sm text-tx2 hover:text-white min-h-[40px] -my-2">
        <Icon name="back" /> Séquences
      </button>
      <PageHeader eyebrow="Nouvelle séquence" title="Choisis un point de départ">
        <p className="text-sm text-tx2 mt-1.5 max-w-2xl">
          Des séquences complètes, écrites pour chaque domaine : premier message et relances. Tu pourras tout modifier avant d’enregistrer.
        </p>
      </PageHeader>

      <Seg value={target} onChange={setTarget} label="Cible" options={[['brand', 'Pour les marques'], ['creator', 'Pour les créateurs']]} />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {list.map(t => (
          <button
            key={t.id} type="button" onClick={() => onPick(t.id)}
            className="card min-w-0 p-4 sm:p-5 text-left flex flex-col gap-3 transition-colors hover:border-blue/60 focus:outline-none focus-visible:border-blue"
          >
            <div className="flex flex-wrap items-center gap-2">
              <span className="chip !text-tx !border-white/20">{t.domaine ? domainLabel(t.domaine) : 'Tous les domaines'}</span>
              <Tags target={t.cible} canal={t.canal} />
            </div>
            <div>
              <h3 className="text-base font-bold text-white leading-snug">{t.titre}</h3>
              <p className="text-sm text-tx2 mt-1 leading-relaxed">{t.resume}</p>
            </div>
            <p className="text-xs text-tx3 leading-relaxed line-clamp-3 border-l-2 border-white/10 pl-3">
              {t.steps[0].subject && <span className="block text-tx2 font-semibold truncate">{t.steps[0].subject}</span>}
              {t.steps[0].body.replace(/\s*\n+\s*/g, ' ')}
            </p>
            <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-1">
              <span className="inline-flex flex-wrap items-center gap-2 text-xs text-tx2">
                {plural(t.steps.length, 'étape')} <Timeline steps={t.steps} />
              </span>
              <span className="text-sm font-bold text-blue-l">Utiliser →</span>
            </div>
          </button>
        ))}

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
      </div>
    </Page>
  )
}
