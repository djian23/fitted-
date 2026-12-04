import { useState } from 'react'
import { api } from '../../api'
import { Alert, Field } from '../ui'
import { ConfirmButton, Ext, SaveBar, SecretInput, SectionHead, StatePill, useSave } from './common'

const NO_VAULT = 'Impossible tant que SECRETS_KEY n’est pas définie (voir en haut de page).'
const STILL_SEEN = 'Effacée du CRM. Elle apparaît encore « Configurée » parce que le robot la voit toujours : soit son état n’est pas encore à jour (il se rafraîchit chaque minute), soit elle est aussi définie dans les variables Railway.'

const TOOLS = [
  {
    key: 'hiker_api_key', name: 'HikerAPI', field: 'Clé HikerAPI',
    use: 'Recherche Instagram : trouve les créateurs et les comptes de marques, avec leurs abonnés et leur engagement.',
    without: 'Sans elle, aucune recherche Instagram ne peut tourner.',
    link: ['https://hikerapi.com', 'hikerapi.com'],
  },
  {
    key: 'outscraper_api_key', name: 'Outscraper', field: 'Clé Outscraper',
    use: 'Recherche Google Maps : trouve les boutiques et les marques d’une ville, avec leur site et leur note.',
    without: 'Sans elle, la source « Google Maps » échoue.',
    link: ['https://outscraper.com', 'outscraper.com'],
  },
  {
    key: 'meta_access_token', name: 'Meta', field: 'Jeton d’accès Meta',
    use: 'Bibliothèque publicitaire Meta : repère les marques qui font de la publicité sur Facebook et Instagram en ce moment.',
    without: 'Sans lui, la source « Publicités Meta » échoue.',
    link: ['https://www.facebook.com/ads/library/api', 'Bibliothèque publicitaire Meta'],
    masculine: true,
  },
]

export default function ToolsSection({ settings, reload }) {
  const { integrations, secrets_ready: ready } = settings
  const missing = TOOLS.filter(t => !integrations[t.key]).length
  return (
    <div className="space-y-4">
      <SectionHead title="Outils de recherche" right={<StatePill tone={missing ? 'amber' : 'green'}>{missing ? `${missing} à configurer` : 'Tout est configuré'}</StatePill>}>
        Les services qui alimentent tes recherches de prospects. Chacun demande une clé, à créer sur son site.
        Une clé enregistrée n’est plus jamais affichée : tu peux seulement la remplacer ou l’effacer.
      </SectionHead>
      <div className="grid gap-4 lg:grid-cols-2">
        {TOOLS.map(t => <KeyCard key={t.key} tool={t} configured={integrations[t.key]} ready={ready} reload={reload} />)}
        <InstagramCard integrations={integrations} ready={ready} reload={reload} />
      </div>
    </div>
  )
}

function CardHead({ name, pill, children }) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-base font-bold text-white">{name}</h3>
        {pill}
      </div>
      <p className="text-sm text-tx2">{children}</p>
    </div>
  )
}

function KeyCard({ tool, configured, ready, reload }) {
  const [value, setValue] = useState('')
  const save = useSave()
  const [erasing, setErasing] = useState(false)
  const e_ = tool.masculine ? '' : 'e'

  async function submit(e) {
    e.preventDefault()
    if (!value.trim()) return save.fail(`Colle d’abord ${tool.masculine ? 'le jeton' : 'la clé'} dans le champ.`)
    const ok = await save.run(() => api.saveIntegrations({ [tool.key]: value.trim() }), `${tool.field} enregistré${e_}.`)
    if (ok) { setValue(''); reload() }
  }

  async function erase() {
    setErasing(true)
    await save.run(async () => {
      await api.saveIntegrations({ [tool.key]: '' })
      return reload()
    }, (fresh) => (fresh?.integrations?.[tool.key] ? { warn: STILL_SEEN } : `${tool.field} effacé${e_}.`))
    setErasing(false)
  }

  return (
    <form onSubmit={submit} noValidate className="card p-4 sm:p-5 space-y-4 flex flex-col">
      <CardHead name={tool.name} pill={<StatePill tone={configured ? 'green' : 'amber'}>{configured ? `Configuré${e_}` : `Manquant${e_}`}</StatePill>}>
        {tool.use} {!configured && <span className="text-tx3">{tool.without}</span>}
      </CardHead>
      <Field label={configured ? `Remplacer ${tool.masculine ? 'le jeton' : 'la clé'}` : tool.field} className="flex-1">
        <SecretInput value={value} onChange={setValue} disabled={!ready}
          placeholder={configured ? (tool.masculine ? 'Coller le nouveau jeton' : 'Coller la nouvelle clé') : `Coller ${tool.masculine ? 'le jeton' : 'la clé'} ici`} />
      </Field>
      <SaveBar state={save} label={configured ? 'Remplacer' : 'Enregistrer'} disabled={!ready} why={NO_VAULT} holding={erasing}>
        {configured && ready && (
          <ConfirmButton label="Effacer" confirmLabel="Oui, effacer" question={`Effacer ${tool.masculine ? 'ce jeton' : 'cette clé'} ?`}
            onConfirm={erase} busy={erasing} busyLabel="Effacement…" />
        )}
        <span className="text-xs sm:ml-auto"><Ext href={tool.link[0]}>{tool.link[1]}</Ext></span>
      </SaveBar>
    </form>
  )
}

function InstagramCard({ integrations, ready, reload }) {
  const hasUser = integrations.instagram_username, hasPass = integrations.instagram_password
  const state = hasUser && hasPass ? 'ok' : hasUser || hasPass ? 'partial' : 'none'
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const save = useSave()
  const [erasing, setErasing] = useState(false)

  async function submit(e) {
    e.preventDefault()
    const body = {}
    if (username.trim()) body.instagram_username = username.trim().replace(/^@/, '')
    if (password) body.instagram_password = password
    if (!Object.keys(body).length) return save.fail('Remplis au moins un des deux champs.')
    if (state === 'none' && Object.keys(body).length < 2) return save.fail('Il faut l’identifiant et le mot de passe du compte.')
    const ok = await save.run(() => api.saveIntegrations(body), 'Compte Instagram enregistré.')
    if (ok) { setUsername(''); setPassword(''); reload() }
  }

  async function erase() {
    setErasing(true)
    await save.run(async () => {
      await api.saveIntegrations({ instagram_username: '', instagram_password: '' })
      return reload()
    }, (fresh) => (fresh?.integrations?.instagram_username ? { warn: STILL_SEEN.replace('Effacée', 'Effacé').replace('Elle apparaît encore « Configurée »', 'L’identifiant apparaît encore') } : 'Compte Instagram effacé.'))
    setErasing(false)
  }

  return (
    <form onSubmit={submit} noValidate className="card p-4 sm:p-5 space-y-4 flex flex-col">
      <CardHead name="Compte Instagram d’envoi" pill={
        <StatePill tone={state === 'ok' ? 'green' : 'amber'}>{state === 'ok' ? 'Configuré' : state === 'partial' ? 'Incomplet' : 'Manquant'}</StatePill>
      }>
        Le compte depuis lequel partent les messages privés (DM) de tes séquences Instagram, vers les créateurs. 20 messages par jour au maximum.
      </CardHead>
      <Alert tone="warn">
        Instagram peut bloquer un compte qui envoie des messages automatiques. N’utilise pas ton compte personnel ni celui de Fitted :
        crée un compte dédié à la prospection.
      </Alert>
      <div className="grid gap-4 sm:grid-cols-2 flex-1">
        <Field label="Identifiant" hint={hasUser ? 'Un identifiant est déjà enregistré.' : 'Sans le @.'}>
          <input className="input" autoComplete="off" autoCapitalize="none" spellCheck={false} value={username} onChange={e => setUsername(e.target.value)}
            placeholder={hasUser ? 'Laisse vide pour le garder' : 'nom_du_compte'} disabled={!ready} />
        </Field>
        <Field label="Mot de passe" hint={hasPass ? 'Un mot de passe est déjà enregistré.' : undefined}>
          <SecretInput value={password} onChange={setPassword} saved={hasPass} placeholder="Mot de passe du compte" disabled={!ready} />
        </Field>
      </div>
      <SaveBar state={save} label={state === 'none' ? 'Enregistrer' : 'Mettre à jour'} disabled={!ready} why={NO_VAULT} holding={erasing}>
        {state !== 'none' && ready && (
          <ConfirmButton label="Effacer" confirmLabel="Oui, effacer" question="Effacer ce compte ?" onConfirm={erase} busy={erasing} busyLabel="Effacement…" />
        )}
        <span className="text-xs sm:ml-auto"><Ext href="https://www.instagram.com/accounts/emailsignup/">Créer un compte Instagram</Ext></span>
      </SaveBar>
    </form>
  )
}
