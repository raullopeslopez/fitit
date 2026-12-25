// Los trazos de Entrenando: 2 px, redondos, a 22 o 28.
function Trazo({ lado = 22, grueso = 2, children }) {
  return (
    <svg
      width={lado}
      height={lado}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={grueso}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  )
}

export const Mas = (p) => (
  <Trazo {...p}>
    <path d="M12 5v14M5 12h14" />
  </Trazo>
)
export const Menos = (p) => (
  <Trazo {...p}>
    <path d="M5 12h14" />
  </Trazo>
)
export const Atras = () => (
  <Trazo lado={24}>
    <path d="M15 5l-7 7 7 7" />
  </Trazo>
)
export const Abajo = (p) => (
  <Trazo grueso={2.2} {...p}>
    <path d="M6 9l6 6 6-6" />
  </Trazo>
)
export const Enviar = () => (
  <Trazo lado={24} grueso={2.2}>
    <path d="M12 19V5M6 11l6-6 6 6" />
  </Trazo>
)
export const Micro = () => (
  <Trazo lado={24} grueso={1.8}>
    <rect x="9" y="3" width="6" height="11" rx="3" />
    <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" />
  </Trazo>
)
export const Parar = () => (
  <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
    <rect x="6" y="6" width="12" height="12" rx="2.5" fill="currentColor" />
  </svg>
)
