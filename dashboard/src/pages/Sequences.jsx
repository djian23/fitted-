import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Alert, Kpi, Notice, Page, PageHeader, Spinner, fmtInt, fmtPct, useOnChanged } from '../components/ui'
import SequenceCard from '../components/sequences/SequenceCard'
import SequenceEditor, { blankForm, formFromSequence, formFromTemplate } from '../components/sequences/SequenceEditor'
import TemplatePicker from '../components/sequences/TemplatePicker'
import { Icon } from '../components/sequences/parts'
import { SEND_RULES, templateById } from '../lib/templates'

/**
 * Séquences : envois automatiques et relances.
 * L'écran affiché dépend de l'adresse : ?new (choix d'un modèle), ?new&modele=… (création),
 * ?copie=<id> (duplication), ?edit=<id> (modification), sinon la liste.
 */
export default function Sequences() {
  const [params, setParams] = useSearchParams()
  const [list, setList]         = useState(null)
  const [settings, setSettings] = useState(null)
  const [error, setError]       = useState('')
  const [flash, setFlash]       = useState('')

  const load = useCallback(async () => {
    try {
      const d = await api.sequences()
      setList(d.data)
      setError('')
    } catch (e) {
      setError(e.message)
    }
    // Les réglages servent aux rappels (boîte mail, limite) : la page reste utilisable sans eux
    api.settings().then(setSettings).catch(() => {})
  }, [])
  useEffect(() => { load() }, [load])
  useOnChanged(load)

  const view = params.get('edit') ? 'edit' : params.get('copie') ? 'copy' : params.has('new') ? (params.get('modele') ? 'create' : 'pick') : 'list'
  const viewKey = `${view}:${params.get('edit') || params.get('copie') || params.get('modele') || ''}`
  useEffect(() => { window.scrollTo(0, 0) }, [viewKey])

  const goList = () => setParams({})
  const saved = async (message) => { setFlash(message); setParams({}); await load() }
  const changed = async (message) => { setFlash(message || ''); await load() }

  if (view === 'pick') {
    return <TemplatePicker onPick={id => setParams({ new: '1', modele: id })} onCancel={goList} />
  }

  if (view === 'create') {
    const id = params.get('modele')
    const tpl = templateById(id)
    const initial = tpl ? formFromTemplate(tpl) : blankForm(id === 'vide-creator' ? 'creator' : 'brand')
    return (
      <SequenceEditor
        key={viewKey} mode="create" initial={initial} settings={settings}
        origin={tpl ? `Modèle « ${tpl.titre} »` : 'Page blanche'}
        onClose={goList} onSaved={saved} onBackToTemplates={() => setParams({ new: '1' })}
      />
    )
  }

  if (view === 'edit' || view === 'copy') {
    const id = params.get('edit') || params.get('copie')
    const seq = list?.find(s => s.id === id)
    if (!seq) {
      return (
        <Page width="max-w-6xl">
          {error ? <Alert tone="error">{error}</Alert>
            : list === null ? <Notice><span className="inline-flex items-center gap-2"><Spinner /> Chargement…</span></Notice>
            : <Notice>Cette séquence n’existe plus. <button className="link" onClick={goList}>Retour aux séquences</button></Notice>}
        </Page>
      )
    }
    return view === 'edit'
      ? <SequenceEditor key={viewKey} mode="edit" sequence={seq} initial={formFromSequence(seq)} settings={settings} onClose={goList} onSaved={saved} />
      : <SequenceEditor key={viewKey} mode="create" initial={formFromSequence(seq, true)} settings={settings}
          origin={`Copie de « ${seq.nom} »`} onClose={goList} onSaved={saved} />
  }

  /* ───────── Liste ───────── */
  const mail = settings?.mail
  const limit = mail?.daily_limit || SEND_RULES.emailsParJour
  const totals = (list || []).reduce((t, s) => ({
    active: t.active + (s.active ? 1 : 0), running: t.running + (s.active_count || 0), sent: t.sent + (s.sent_count || 0),
    replied: t.replied + (s.replied_count || 0), contacted: t.contacted + (s.contacted_count ?? Math.min(s.enrolled_count || 0, s.sent_count || 0)),
  }), { active: 0, running: 0, sent: 0, replied: 0, contacted: 0 })

  return (
    <Page width="max-w-6xl">
      <PageHeader
        eyebrow="Échanges" title="Séquences"
        right={<button className="btn-blue w-full sm:w-auto" onClick={() => setParams({ new: '1' })}><Icon name="plus" /> Nouvelle séquence</button>}
      >
        <p className="text-sm text-tx2 mt-1.5 max-w-2xl">Un premier message, puis des relances qui partent toutes seules tant que le prospect n’a pas répondu.</p>
      </PageHeader>

      {mail?.connected === false && (
        <Alert tone="warn">
          <span className="font-semibold">Ta boîte mail n’est pas connectée : aucun email ne partira.</span>{' '}
          Les séquences restent en attente. <Link to="/settings" className="font-semibold underline underline-offset-2">Connecter ma boîte mail</Link>
        </Alert>
      )}
      {mail?.connected && settings?.worker?.online === false && (
        <Alert tone="warn">
          Le service d’envoi ne répond pas pour le moment : les messages partiront à son retour.{' '}
          <Link to="/settings" className="font-semibold underline underline-offset-2">Voir les réglages</Link>
        </Alert>
      )}
      {flash && <Alert tone="success">{flash}</Alert>}
      {error && <Alert tone="error">{error}</Alert>}

      {list === null ? (
        !error && <Notice><span className="inline-flex items-center gap-2"><Spinner /> Chargement des séquences…</span></Notice>
      ) : list.length === 0 ? (
        <div className="card py-12 px-5 text-center space-y-3">
          <p className="text-base font-bold text-white">Aucune séquence pour l’instant</p>
          <p className="text-sm text-tx2 max-w-md mx-auto">
            Choisis un modèle prêt à l’emploi pour ton domaine, relis les messages, et laisse les relances partir toutes seules.
          </p>
          <button className="btn-blue" onClick={() => setParams({ new: '1' })}>Créer ma première séquence</button>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <Kpi label="Séquences actives" value={fmtInt(totals.active)} sub={`sur ${list.length}`} />
            <Kpi label="Prospects en cours" value={fmtInt(totals.running)} tone="blue" sub="attendent un message" />
            <Kpi label="Messages envoyés" value={fmtInt(totals.sent)} />
            <Kpi label="Taux de réponse" value={totals.contacted ? fmtPct(Math.min(100, (100 * totals.replied) / totals.contacted)) : '—'}
              sub={`${fmtInt(totals.replied)} réponse${totals.replied > 1 ? 's' : ''}`} />
          </div>
          <div className="space-y-3">
            {list.map(s => (
              <SequenceCard
                key={s.id} seq={s} settings={settings} onChanged={changed}
                onEdit={() => setParams({ edit: s.id })} onDuplicate={() => setParams({ copie: s.id })}
              />
            ))}
          </div>
        </>
      )}

      <p className="flex items-start gap-2 text-xs text-tx3 leading-relaxed max-w-4xl">
        <Icon name="clock" size={14} className="mt-0.5" />
        <span>
          Les envois partent {SEND_RULES.jours}, entre {SEND_RULES.debut} h et {SEND_RULES.fin} h (heure de Paris), par petits lots toutes les {SEND_RULES.toutesLes} minutes.
          Maximum <span className="text-tx2 tabular-nums">{fmtInt(limit)} emails par jour</span>, toutes séquences confondues
          {' '}(<Link to="/settings" className="link">modifiable dans Réglages</Link>) et <span className="text-tx2 tabular-nums">{SEND_RULES.dmParJour} DM Instagram par jour</span>.
          Ce qui dépasse part le jour ouvré suivant. Les relances s’arrêtent dès qu’un prospect répond.
        </span>
      </p>
    </Page>
  )
}
