import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from 'react'

/** Cadre de signature : au doigt ou à la souris. ref.current.toDataURL() renvoie un PNG léger (fond transparent). */
const SignaturePad = forwardRef(function SignaturePad({ onChange, height = 180 }, ref) {
  const canvas = useRef(null)
  const drawing = useRef(false)
  const last = useRef(null)
  const ink = useRef(0)                       // longueur tracée, pour refuser un simple point
  const [empty, setEmpty] = useState(true)

  const setup = useCallback(() => {
    const c = canvas.current
    if (!c) return
    const ratio = Math.max(1, window.devicePixelRatio || 1)
    const { width } = c.getBoundingClientRect()
    const snapshot = ink.current > 0 ? c.toDataURL() : null
    c.width = Math.round(width * ratio)
    c.height = Math.round(height * ratio)
    const ctx = c.getContext('2d')
    ctx.scale(ratio, ratio)
    ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.lineWidth = 2.4; ctx.strokeStyle = '#14183C'
    if (snapshot) {
      const img = new Image()
      img.onload = () => ctx.drawImage(img, 0, 0, width, height)
      img.src = snapshot
    }
  }, [height])

  useEffect(() => {
    setup()
    const ro = new ResizeObserver(() => setup())
    ro.observe(canvas.current)
    return () => ro.disconnect()
  }, [setup])

  const point = (e) => {
    const r = canvas.current.getBoundingClientRect()
    return { x: e.clientX - r.left, y: e.clientY - r.top }
  }
  const down = (e) => {
    e.preventDefault()
    canvas.current.setPointerCapture?.(e.pointerId)
    drawing.current = true
    last.current = point(e)
    const ctx = canvas.current.getContext('2d')
    ctx.beginPath(); ctx.arc(last.current.x, last.current.y, 1.1, 0, Math.PI * 2); ctx.fillStyle = '#14183C'; ctx.fill()
  }
  const move = (e) => {
    if (!drawing.current) return
    e.preventDefault()
    const p = point(e)
    const ctx = canvas.current.getContext('2d')
    ctx.beginPath(); ctx.moveTo(last.current.x, last.current.y); ctx.lineTo(p.x, p.y); ctx.stroke()
    ink.current += Math.hypot(p.x - last.current.x, p.y - last.current.y)
    last.current = p
  }
  const up = () => {
    if (!drawing.current) return
    drawing.current = false
    const ok = ink.current > 40
    setEmpty(!ok)
    onChange?.(ok)
  }

  const clear = () => {
    const c = canvas.current
    c.getContext('2d').clearRect(0, 0, c.width, c.height)
    ink.current = 0
    setEmpty(true)
    onChange?.(false)
  }

  useImperativeHandle(ref, () => ({
    clear,
    isEmpty: () => ink.current <= 40,
    /** PNG redimensionné (600 px de large au plus) pour rester sous 200 Ko. */
    toDataURL: () => {
      const c = canvas.current
      for (const w of [600, 420, 300]) {
        const out = document.createElement('canvas')
        out.width = Math.min(w, c.width)
        out.height = Math.round(out.width * c.height / c.width)
        out.getContext('2d').drawImage(c, 0, 0, out.width, out.height)
        const url = out.toDataURL('image/png')
        if (url.length < 190_000) return url
      }
      return ''
    },
  }))

  return (
    <div className="space-y-2">
      <div className="relative rounded-[14px] bg-white overflow-hidden border border-white/10">
        <canvas
          ref={canvas} style={{ height, touchAction: 'none' }} className="block w-full cursor-crosshair"
          onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onPointerLeave={up}
          aria-label="Zone de signature : dessinez votre signature au doigt ou à la souris" role="img"
        />
        <div className="pointer-events-none absolute left-5 right-5 bottom-9 border-b border-dashed border-[#14183C]/25" />
        {empty && (
          <p className="pointer-events-none absolute inset-x-0 bottom-3 text-center text-xs text-[#5B5F6B]">Signez ici, au doigt ou à la souris</p>
        )}
      </div>
      <div className="flex justify-end">
        <button type="button" className="btn-ghost btn-sm min-h-[40px]" onClick={clear} disabled={empty}>Effacer</button>
      </div>
    </div>
  )
})

export default SignaturePad
