/** Logo officiel de fitted.fr (symbole + mot). */
export function LogoMark({ size = 30 }) {
  return (
    <svg viewBox="0 0 100 100" width={size} height={size} aria-hidden="true" className="shrink-0">
      <path d="M14 14 H60 V34 H34 V86 H14 Z" fill="#FFFFFF" />
      <path d="M66 40 H86 V86 H40 V66 H66 Z" fill="#2E44FF" />
    </svg>
  )
}

export default function Logo({ size = 28, tag = 'CRM' }) {
  return (
    <div className="flex items-center gap-2.5 font-extrabold text-white text-[22px] leading-none tracking-[-0.02em]">
      <LogoMark size={size} />
      <span>fitted</span>
      {tag && <span className="font-mono text-[10px] font-medium text-tx3 uppercase tracking-widest mt-1">{tag}</span>}
    </div>
  )
}
