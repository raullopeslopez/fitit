// Las fases (#477), dichas igual en toda la app: Comida, Resumen y Tú.
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']
const MESES_LARGOS = [
  'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
  'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
]

export const FASES = { cut: 'Bajar', maintain: 'Mantener', gain: 'Volumen' }
export const ORDEN_FASES = ['cut', 'maintain', 'gain']

const partes = (iso) => iso.split('-').map(Number)

export function diaLargo(iso) {
  const [, m, d] = partes(iso)
  return `${d} de ${MESES_LARGOS[m - 1]}`
}

// «desde el 1 de diciembre» (Resumen) y «desde 1 dic» (Tú).
export const desdeLargo = (iso) => `desde el ${diaLargo(iso)}`

export function desdeCorto(iso) {
  const [, m, d] = partes(iso)
  return `desde ${d} ${MESES[m - 1]}`
}

// «jul – nov»; dentro de un mismo mes, «1–20 dic».
export function tramo(desde, hasta) {
  const [, m1, d1] = partes(desde)
  const [, m2, d2] = partes(hasta)
  if (m1 === m2) return `${d1}–${d2} ${MESES[m1 - 1]}`
  return `${MESES[m1 - 1]} – ${MESES[m2 - 1]}`
}

// «82,4 kg»; con `signo`, «−0,6 kg» / «+1,0 kg». `null` es «—».
export function formatKg(kg, { signo = false } = {}) {
  if (kg == null) return '—'
  const abs = Math.abs(kg).toLocaleString('es-ES', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  if (!signo) return `${abs} kg`
  if (Math.abs(kg) < 0.05) return `${abs} kg`
  return `${kg < 0 ? '−' : '+'}${abs} kg`
}

export function sumarDias(iso, n) {
  const [y, m, d] = partes(iso)
  const f = new Date(y, m - 1, d + n)
  return `${f.getFullYear()}-${String(f.getMonth() + 1).padStart(2, '0')}-${String(f.getDate()).padStart(2, '0')}`
}

export function hoyIso(now = new Date()) {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}
