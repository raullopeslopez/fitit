// La animación de arranque (DESIGN.md → Marca → Arranque): la F del icono espera
// quieta, se aparta y sale el nombre. Mientras el servidor despierta, el punto de
// una i salta, toca al de la otra y le pasa el turno; ese vuelve por el aire,
// rueda por la F y cae en la primera. Al llegar la app, uno sube y se abre.
//
// Aquí sólo hay cuentas: `escena(t)` dice dónde va cada cosa en cada instante y
// `ColdStart.jsx` lo pinta. Las medidas van en las unidades de la letra
// (`marca.js`): la y hacia abajo, con la base en 100.
import { ANCHO, BASE, DESCENTRE, LETRAS, PUNTO, PUNTOS } from './marca.js'

const limita = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v))
const mezcla = (a, b, t) => a + (b - a) * t
const suave = (t) => ((v) => v * v * (3 - 2 * v))(limita(t))
// Llega, se pasa un poco y vuelve.
const muelle = (t) => (t <= 0 ? 0 : t >= 1 ? 1 : 1 - Math.exp(-7 * t) * Math.cos(9 * t) * (1 - t))

// Segundos. La F no se mueve hasta que la espera merece contarse: es el mismo
// plazo que `COLD_AFTER_MS`.
export const QUIETO = 0.8
const APARTA = 0.38
const EMPIEZA = 2.4
const CAEN = [QUIETO + 0.72, QUIETO + 0.86]
const RECOGE = 0.42
const ABRE = 0.7
export const FUNDIDO = 0.2

export const ESCALA = 0.6 // px por unidad: la F mide 120, como la de Android
// Dónde se abre la app: por encima del nombre, en el centro.
const SALIDA = { x: ANCHO / 2, y: -330 }

const R = PUNTO.r
const GRAVEDAD = 3200
const TOCA = 0.1 // lo que un punto aprieta una letra antes de soltarse
const [F, I1, T1, I2, T2] = [0, 1, 2, 3, 4]

// --- El turno ----------------------------------------------------------------
// Una vuelta entera. Al acabar hay un punto en cada i, como al empezar: la
// siguiente es la misma con los papeles cambiados, y no se nota.
const golpes = []
const arriba = (n) => ({ x: LETRAS[n].pisa, y: BASE - LETRAS[n].alto - R })

// Cuánto cede una letra: se hunde mientras la pisan y luego se pasa un poco.
function hunde({ t: t0, fuerza, rueda }, t) {
  const u = t - t0
  if (u < 0) return 0
  if (rueda) return 0.07 * suave(u / 0.1) * (1 - suave((u - rueda) / 0.14))
  if (u < TOCA) return fuerza * Math.sin((Math.PI * u) / TOCA)
  return u < TOCA + 0.16 ? -0.3 * fuerza * Math.sin((Math.PI * (u - TOCA)) / 0.16) : 0
}
const cedeEn = (lista, n, t) => lista.reduce((suma, g) => (g.n === n ? suma + hunde(g, t) : suma), 0)
const encima = (n, t) => BASE - LETRAS[n].alto * (1 - cedeEn(golpes, n, t)) - R

const tramo = (desde, dura, donde) => ({ desde, hasta: desde + dura, donde })
// Un salto de `a` a `b` en `dura` segundos, con gravedad.
function salto(desde, dura, a, b) {
  const v = (b.y - a.y - (GRAVEDAD * dura * dura) / 2) / dura
  return tramo(desde, dura, (t) => {
    const u = t - desde
    return { x: mezcla(a.x, b.x, u / dura), y: a.y + v * u + (GRAVEDAD * u * u) / 2 }
  })
}
function pisa(n, desde) {
  golpes.push({ n, t: desde, fuerza: 0.13 })
  return tramo(desde, TOCA, (t) => ({ x: LETRAS[n].pisa, y: encima(n, t) }))
}
// Se queda en su sitio, un poco por encima del palo.
const posa = (n, desde) =>
  tramo(desde, 0.3, (t) => ({ x: LETRAS[n].pisa, y: mezcla(arriba(n).y, PUNTO.y, muelle((t - desde) / 0.3)) }))

function vuelta() {
  const casa = { x: PUNTOS[1], y: PUNTO.y }
  const baja = tramo(0, 0.1, (t) => ({ x: PUNTOS[0], y: mezcla(PUNTO.y, arriba(I1).y, suave(t / 0.1)) }))
  const llega = salto(0.64, 0.38, arriba(T1), arriba(I2))
  const sale = [
    baja,
    pisa(I1, 0.1),
    salto(0.2, 0.34, arriba(I1), arriba(T1)),
    pisa(T1, 0.54),
    llega,
    pisa(I2, llega.hasta),
    posa(I2, llega.hasta + TOCA),
  ]
  // El otro se va lo más tarde que puede sin que se pisen: se tocan y ya.
  const roce = (h) => {
    const huye = salto(h, 0.34, casa, arriba(T2))
    let junto = Infinity
    for (let t = llega.desde; t < llega.hasta + 0.3; t += 0.004) {
      const a = t < llega.hasta ? llega.donde(t) : arriba(I2)
      const b = t < h ? casa : huye.donde(Math.min(t, huye.hasta))
      junto = Math.min(junto, Math.hypot(a.x - b.x, a.y - b.y))
    }
    return junto
  }
  let h = llega.hasta
  while (h > llega.desde && roce(h) < 2 * R) h -= 0.004

  const huye = salto(h, 0.34, casa, arriba(T2))
  const techo = BASE - LETRAS[F].alto - R
  const vuela = salto(huye.hasta + TOCA, 0.66, arriba(T2), { x: 26, y: techo })
  golpes.push({ n: F, t: vuela.hasta, rueda: 0.5 })
  const rueda = tramo(vuela.hasta, 0.5, (t) => ({ x: mezcla(26, 162, (t - vuela.hasta) / 0.5), y: encima(F, t) }))
  const cae = salto(rueda.hasta, 0.2, { x: 162, y: techo }, arriba(I1))
  const vuelve = [huye, pisa(T2, huye.hasta), vuela, rueda, cae, pisa(I1, cae.hasta), posa(I1, cae.hasta + TOCA)]
  return { sale, vuelve, casa, dura: cae.hasta + TOCA + 0.3 }
}
const VUELTA = vuelta()

const enTramo = (tramos, t, antes) => {
  const ya = tramos.filter((a) => t >= a.desde).at(-1)
  return ya ? ya.donde(Math.min(t, ya.hasta)) : antes
}

// Quietos, cada uno en su i.
export const REPOSO = {
  puntos: PUNTOS.map((x) => ({ x, y: PUNTO.y, r: R })),
  cede: LETRAS.map(() => 0),
}
// Dónde van los dos puntos, y cuánto cede cada letra, tras `t` segundos botando.
export function espera(t) {
  const u = Math.max(0, t) % VUELTA.dura
  return {
    puntos: [enTramo(VUELTA.sale, u), enTramo(VUELTA.vuelve, u, VUELTA.casa)].map((p) => ({ ...p, r: R })),
    cede: LETRAS.map((_, n) => cedeEn(golpes, n, u)),
  }
}

// --- La escena ---------------------------------------------------------------
// Al principio los puntos caen cada uno sobre su i.
const ENTRAN = CAEN.map((t, j) => ({ n: [I1, I2][j], t, fuerza: 0.13 }))
function entrada(t) {
  const puntos = ENTRAN.map(({ n, t: toca }) => {
    const x = LETRAS[n].pisa
    const y = arriba(n).y
    const cede = cedeEn(ENTRAN, n, t)
    if (t < toca - 0.3) return { x, y: -420, r: 0 }
    if (t < toca) return { x, y: mezcla(-420, y, ((t - toca + 0.3) / 0.3) ** 2), r: R }
    if (t < toca + TOCA) return { x, y: y + LETRAS[n].alto * cede, r: R }
    return { x, y: mezcla(y, PUNTO.y, muelle((t - toca - TOCA) / 0.3)), r: R }
  })
  return { puntos, cede: LETRAS.map((_, n) => cedeEn(ENTRAN, n, t)) }
}

// Una letra, al ceder, baja desde la base y se ensancha un poco.
export const forma = (cede) => ({ ancho: 1 + 0.25 * cede, alto: 1 - cede })

// El nombre quieto en su sitio: «reducir movimiento», y el error.
export const escenaQuieta = () => ({
  letras: LETRAS.map(() => ({ dx: 0, ancho: 1, alto: 1 })),
  puntos: REPOSO.puntos,
  agujero: null,
  recogido: 0,
  fin: false,
})

// Qué se ve en el segundo `t`, si la app estuvo lista en `listo` (Infinity si
// aún no). `radio` es lo que tiene que llegar a medir el agujero para que no
// quede nada de la capa. Todo, en unidades de la letra.
export function escena(t, listo, radio) {
  const s = Math.min(t, listo)
  const fuera = Math.max(0, t - listo)
  const { puntos, cede } = s >= EMPIEZA ? espera(s - EMPIEZA) : entrada(s)

  // La F empieza en el centro, donde la deja Android, y se aparta. Las demás
  // crecen desde la base, de dentro afuera.
  const lejos = ANCHO / 2 + DESCENTRE - LETRAS[F].ancho / 2
  const suelta = 1 - suave(fuera / 0.2)
  const letras = LETRAS.map((_, n) => {
    const f = forma(cede[n] * suelta)
    if (n === F) return { ...f, dx: lejos * (1 - suave((t - QUIETO) / APARTA)) }
    const sale = muelle((t - QUIETO - 0.3 - n * 0.05) / 0.45)
    return { dx: 0, ancho: f.ancho * Math.min(1, sale), alto: f.alto * sale }
  })
  if (!fuera) return { letras, puntos, agujero: null, recogido: 0, fin: false }

  // El que va más alto sube a la salida; el otro vuelve a la i que tiene cerca.
  const alto = puntos[1].y < puntos[0].y ? 1 : 0
  const q = limita(fuera / RECOGE)
  const abre = fuera - RECOGE
  const u = limita(abre / ABRE)
  const sitios = puntos.map((p, j) => {
    if (j === alto) {
      // Si aún no había salido, nace allí mismo.
      const de = p.r ? p : SALIDA
      return { x: mezcla(de.x, SALIDA.x, suave(q)), y: mezcla(de.y, SALIDA.y, 1 - (1 - q) ** 2), r: R * (p.r ? 1 : q) * (1 + 5 * suave(abre / 0.4)) }
    }
    const casa = p.x < (PUNTOS[0] + PUNTOS[1]) / 2 ? PUNTOS[0] : PUNTOS[1]
    const v = suave(fuera / 0.3)
    return { x: mezcla(p.x, casa, v), y: mezcla(p.y, PUNTO.y, v), r: mezcla(p.r, R, v) }
  })
  const NACE = 7
  return {
    letras,
    puntos: sitios,
    agujero: abre > 0 ? { ...SALIDA, r: NACE * (radio / NACE) ** (u ** 1.1) } : null,
    recogido: suave(q),
    fin: abre >= ABRE,
  }
}
