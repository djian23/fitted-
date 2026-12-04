// Rendu du texte des contrats : markdown simple (# titres, paragraphes, listes « - », **gras**), HTML échappé d'abord.
// Copie exacte de api/contract_lib.py (render) : toute modification se fait dans les deux fichiers.

export const VAR_RE = /\{\{\s*([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*)\s*\}\}/g

const escape = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;').replace(/'/g, '&#x27;')

export function variablesIn(text) {
  const out = []
  for (const m of String(text || '').matchAll(VAR_RE)) if (!out.includes(m[1])) out.push(m[1])
  return out
}

export const missingIn = (text, values) => variablesIn(text).filter(k => !String(values?.[k] ?? '').trim())

export function renderContract(text, values = null) {
  let esc = escape(text)
  if (values) {
    esc = esc.replace(VAR_RE, (_, key) => {
      const v = String(values[key] ?? '').trim()
      return v ? escape(v) : `<mark class="var">${key}</mark>`
    })
  }
  const inline = (s) => s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
  const out = [], para = [], items = []
  const flush = () => {
    if (para.length) { out.push('<p>' + para.map(inline).join('<br>') + '</p>'); para.length = 0 }
    if (items.length) { out.push('<ul>' + items.map(x => `<li>${inline(x)}</li>`).join('') + '</ul>'); items.length = 0 }
  }
  for (const line of esc.replace(/\r\n/g, '\n').split('\n')) {
    const s = line.trim()
    const h = /^(#{1,3})\s+(.*)$/.exec(s)
    if (!s) flush()
    else if (h) { flush(); out.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`) }
    else if (/^[-*]\s+/.test(s)) { if (para.length) flush(); items.push(s.replace(/^[-*]\s+/, '')) }
    else { if (items.length) flush(); para.push(s) }
  }
  flush()
  return out.join('\n')
}
