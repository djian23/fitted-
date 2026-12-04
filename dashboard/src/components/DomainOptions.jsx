import { DOMAINS, DOMAIN_GROUPS, domainLabel } from '../lib/domains'

const KNOWN = new Set(DOMAINS.map(d => d.slug))

/**
 * Options d'un <select> de domaine, rangées par groupe.
 *   <select className="select" value={v} onChange={…}>
 *     <option value="">Tous les domaines</option>
 *     <DomainOptions extra={v} />
 *   </select>
 * `extra` : identifiant déjà enregistré mais absent de la liste (domaine libre) ; il reste proposé, en dernier.
 */
export default function DomainOptions({ extra }) {
  return (
    <>
      {DOMAIN_GROUPS.map(g => (
        <optgroup key={g.name} label={g.name}>
          {g.domains.map(d => <option key={d.slug} value={d.slug}>{d.label}</option>)}
        </optgroup>
      ))}
      {extra && !KNOWN.has(extra) && <option value={extra}>{domainLabel(extra)}</option>}
    </>
  )
}
