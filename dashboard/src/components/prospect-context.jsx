import { createContext, useCallback, useContext, useState } from 'react'
import ProspectDrawer from './ProspectDrawer'

const Ctx = createContext({ open: () => {}, close: () => {} })

/** useProspect().open('brand' | 'creator', id) ouvre la fiche depuis n'importe quel écran. */
export const useProspect = () => useContext(Ctx)

// Lien direct vers une fiche : ?fiche=brand:<id> ou ?fiche=creator:<id>
function ficheFromUrl() {
  const m = /^(brand|creator):([0-9a-f-]{36})$/i.exec(new URLSearchParams(window.location.search).get('fiche') || '')
  return m ? { kind: m[1].toLowerCase(), id: m[2] } : null
}

export function ProspectProvider({ children }) {
  const [current, setCurrent] = useState(ficheFromUrl)
  const open  = useCallback((kind, id) => setCurrent({ kind, id }), [])
  const close = useCallback(() => {
    setCurrent(null)
    const url = new URL(window.location.href)
    if (url.searchParams.has('fiche')) {
      url.searchParams.delete('fiche')
      window.history.replaceState(window.history.state, '', url)
    }
  }, [])
  return (
    <Ctx.Provider value={{ open, close }}>
      {children}
      {current && <ProspectDrawer key={current.id} kind={current.kind} id={current.id} onClose={close} />}
    </Ctx.Provider>
  )
}
