// La animación de arranque (DESIGN.md → Marca → Arranque): el disco espera
// quieto, rueda a su sitio delante de «fitit» y, mientras el servidor despierta,
// salta a la primera letra, rueda por encima de todas y cae por la última; luego
// vuelve. Al llegar la app se recoge en el centro y se abre desde su agujero.
//
// Aquí sólo hay cuentas: `escena(t)` dice dónde va cada cosa en cada instante y
// `ColdStart.jsx` lo pinta. Las medidas van en las unidades de la letra
// (`marca.js`): la y hacia arriba desde la línea de base.
import { ANCHO, LETRAS, PUNTO, RADIO } from './marca.js'

const limita = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v))
const mezcla = (a, b, t) => a + (b - a) * t
const suave = (t) => (1 - Math.cos(Math.PI * t)) / 2
const muySuave = (t) => t * t * t * (t * (6 * t - 15) + 10)
// De 0 a 1 entre `desde` y `desde + dura` segundos.
const tramo = (t, desde, dura) => suave(limita((t - desde) / dura))

// Segundos. El disco no se mueve hasta que la espera merece contarse: es el
// mismo plazo que `COLD_AFTER_MS`.
export const QUIETO = 0.8
const EMPIEZA_VIAJE = 1.75
const PAUSA = 0.65
const RECOGE = 0.34
const ABRE = 0.6
export const FUNDIDO = 0.2

const RADIO_QUIETO = 46 // px, el del disco solo en el centro
const ESCALA = 0.118 // px por unidad de letra
export const CENTRO_Y = 358 // la mitad del alto de las letras
const HUECO = 215 // del disco a la primera letra, y de la última al disco
const ORILLA = -HUECO - RADIO
const AGUJERO = 0.13 // el del disco, sobre su radio

const R = RADIO
const CON_PUNTO = PUNTO.y + PUNTO.r
// Donde se apoya el disco en cada letra, en la palabra entera.
const APOYOS = LETRAS.map((l) => ({ izq: l.x + l.izq, der: l.x + l.der, alto: l.alto }))
const centro = (a) => (a.izq + a.der) / 2
const PRIMERA = centro(APOYOS[0])
const ULTIMA = centro(APOYOS[APOYOS.length - 1])
// El punto de la i es redondo: el disco lo rodea, no lo pisa como a un palo.
const contacto = (a) => (a.alto === CON_PUNTO ? { radio: R + PUNTO.r, alto: PUNTO.y } : { radio: R, alto: a.alto })
const lejos = (x, a) => Math.max(0, a.izq - x, x - a.der)

const perfil = (x) =>
  Math.max(
    ...APOYOS.map((a) => {
      const { radio, alto } = contacto(a)
      const d = lejos(x, a)
      return d < radio ? alto + Math.sqrt(radio * radio - d * d) : 0
    }),
  )

// La línea que sigue el centro del disco sobre las letras: su perfil suavizado
// y un poco hundido, para que se vea que pesa.
const HUNDE = 80
const VENTANA = 140
function linea(x) {
  let suma = 0
  let peso = 0
  for (let k = -VENTANA; k <= VENTANA; k += 14) {
    const p = 1 + Math.cos((Math.PI * k) / VENTANA)
    suma += p * perfil(limita(x + k, PRIMERA, ULTIMA))
    peso += p
  }
  return suma / peso - HUNDE
}

// Un viaje, simulado con gravedad: se recoge, salta, rueda por las letras, se
// vence por el borde de la última, cae, bota una vez y rueda hasta pararse.
// Siempre hacia la derecha; el de vuelta es la palabra en espejo.
const GRAVEDAD = 10500
const DT = 1 / 1200
const GRABA_CADA = 5
const BARRA = 495 // el travesaño de la f y de la t, por donde resbala al caer
const [RECOGIDA, SALTO, RODANDO, CAIDA, SUELO, FIN] = [0, 1, 2, 3, 4, 7]

function viaje(espejo) {
  const alReves = (x) => (espejo ? ANCHO - x : x)
  const apoyos = APOYOS.map((a) => (espejo ? { izq: ANCHO - a.der, der: ANCHO - a.izq, alto: a.alto } : a))
  if (espejo) apoyos.reverse()
  const primera = apoyos[0]
  const ultima = apoyos[apoyos.length - 1]
  const xPrimera = centro(primera)
  const xUltima = centro(ultima)
  const cede = (linea(alReves(xUltima)) - R) / ultima.alto
  const arco = (d) => (d < R ? Math.sqrt(R * R - d * d) : -1e4)
  const suelo = (x) => {
    if (x <= xUltima) return linea(alReves(Math.max(xPrimera, x)))
    const s = mezcla(cede, 1, suave(limita((x - ultima.der - 90) / 230)))
    return Math.max(
      ultima.alto * s + arco(Math.max(0, x - ultima.der)),
      BARRA * s + arco(Math.max(0, x - ANCHO)),
      R,
    )
  }
  const pendiente = (x) => (suelo(x + 1) - suelo(x - 1)) / 2

  const meta = ANCHO + HUECO + R
  const pasos = []
  let [x, y, vx, vy, giro, w, t, n, fase] = [ORILLA, R, 0, 0, 0, 0, 0, 0, RECOGIDA]
  const graba = () => {
    if (n++ % GRABA_CADA === 0) pasos.push([x, y, giro, fase])
  }

  // Se recoge: un poco hacia atrás y otra vez adelante.
  const dura = 0.42
  for (; t < dura; t += DT) {
    const nx = ORILLA - 46 * Math.sin(Math.PI * Math.min(1, t / dura)) ** 2
    w = (nx - x) / DT / R
    giro += (nx - x) / R
    x = nx
    graba()
  }

  const cima = primera.alto + R + 38
  vy = Math.sqrt(2 * GRAVEDAD * (cima - R))
  const alSalto = (xPrimera - x) / (vy / GRAVEDAD + Math.sqrt((2 * 38) / GRAVEDAD))
  vx = alSalto
  w = 0
  fase = SALTO
  let caeEn = 0
  let caeA = 0
  let queda = 0
  let frena = 0
  for (let k = 0; k < 20000 && fase < FIN; k++, t += DT) {
    graba()
    if (fase === SALTO) {
      vy -= GRAVEDAD * DT
      x += vx * DT
      y += vy * DT
      w += (alSalto / R - w) * DT * 14
      if (vy < 0 && y <= primera.alto + R) fase = RODANDO
    } else if (fase === RODANDO) {
      // Un muelle lo asienta en la línea; va perdiendo prisa.
      const v = mezcla(1, espejo ? 0.3 : 0.4, suave(limita((x - xPrimera) / (xUltima - xPrimera)))) * alSalto * 0.98
      vy += (-(26 * 26) * (y - suelo(x)) - 2 * 0.62 * 26 * (vy - pendiente(x) * v)) * DT
      x += v * DT
      y += vy * DT
      w = v / R
      if (x >= xUltima) {
        fase = CAIDA
        vx = v
      }
    } else if (fase === CAIDA) {
      // Apoyado en el borde o en el aire, manda la gravedad.
      vy -= GRAVEDAD * DT
      x += vx * DT
      y += vy * DT
      const e = suelo(x)
      if (y <= e && e > R) {
        const m = pendiente(x)
        const q = 1 / Math.hypot(1, m)
        const s = (vx + vy * m) * q
        vx = s * q
        vy = s * m * q
        y = e
        w += (s / R - w) * Math.min(1, DT * 60)
      }
      if (y <= R) {
        y = R
        fase = SUELO
        vy = -vy * 0.26
        vx *= 0.62
        caeEn = x
      }
    } else if (fase === SUELO) {
      vy -= GRAVEDAD * DT
      y += vy * DT
      if (y <= R) {
        y = R
        vy = vy < -160 ? -vy * 0.26 : 0
      }
      if (!queda) {
        queda = meta - x
        caeA = t
        frena = queda / vx
      }
      const nx = caeEn + queda * (1 - Math.exp(-(t - caeA) / frena))
      w += ((nx - x) / DT / R - w) * Math.min(1, DT * 40)
      x = nx
      if (meta - x < 0.6 && y <= R) fase = FIN
    }
    giro += w * DT
  }

  // Se liman los quiebros de rodar y caer, sin tocar el salto ni el bote.
  const crudos = pasos.map((p) => [p[0], p[1]])
  pasos.forEach((p, i) => {
    let ancho = 0
    while (
      ancho < 11 &&
      pasos[i - ancho - 1]?.[3] > SALTO &&
      pasos[i + ancho + 1]?.[3] < SUELO
    )
      ancho++
    if (p[3] < RODANDO || p[3] > CAIDA || !ancho) return
    let [a, b, z] = [0, 0, 0]
    for (let k = -ancho; k <= ancho; k++) {
      const q = 1 + Math.cos((Math.PI * k) / (ancho + 1))
      a += q * crudos[i + k][0]
      b += q * crudos[i + k][1]
      z += q
    }
    p[0] = a / z
    p[1] = b / z
  })
  pasos.push([meta, R, giro, FIN])

  // Acaba siempre con el disco derecho: vuelta y media justa.
  const ultimo = pasos.length - 1
  const falta = 3 * Math.PI - giro
  const signo = espejo ? -1 : 1
  return {
    dura: ultimo * DT * GRABA_CADA,
    pasos: pasos.map((p, i) => [
      alReves(p[0]),
      p[1],
      (signo * (p[2] + falta * muySuave(i / ultimo)) * 180) / Math.PI,
    ]),
  }
}

function lee({ dura, pasos }, t) {
  const i = limita(t / dura) * (pasos.length - 1)
  const a = Math.min(pasos.length - 2, Math.floor(i))
  const [p, q] = [pasos[a], pasos[a + 1]]
  return { x: mezcla(p[0], q[0], i - a), y: mezcla(p[1], q[1], i - a), giro: mezcla(p[2], q[2], i - a) }
}

// Simular los dos viajes cuesta unos milisegundos: sólo la primera vez que
// hacen falta, que en un arranque rápido es nunca.
let viajes = null
export function preparaViajes() {
  viajes ??= [viaje(false), viaje(true)]
  return viajes
}

function rueda(t) {
  const [ida, vuelta] = preparaViajes()
  let u = t % (2 * PAUSA + ida.dura + vuelta.dura)
  if (u < PAUSA + ida.dura) return lee(ida, Math.max(0, u - PAUSA))
  u -= PAUSA + ida.dura
  const p = lee(vuelta, Math.max(0, u - PAUSA))
  return { ...p, giro: p.giro + 540 }
}

// Cuánto se aplasta una letra: lo que el disco la empuja, con la entrada y la
// salida blandas.
function aplasta(n, x, y) {
  const a = APOYOS[n]
  const { radio, alto } = contacto(a)
  const d = lejos(x, a)
  let m = d < radio ? 1 - (y - Math.sqrt(radio * radio - d * d)) / alto : 0
  // Al caer resbala también por el travesaño de la f o de la t.
  const b = n === 0 ? Math.max(0, -x, x - a.izq) : n === LETRAS.length - 1 ? Math.max(0, x - ANCHO, a.der - x) : Infinity
  if (b < R) m = Math.max(m, 1 - (y - Math.sqrt(R * R - b * b)) / BARRA)
  const cerca = limita((y - R * 2.2) / 180) * limita((a.alto + R + 70 - y) / 70)
  return Math.max(limita(m, 0, 0.4), 0.115 * cerca * Math.exp(-(((x - centro(a)) / 200) ** 2)))
}

// Lo mismo para la pantalla de entrar, que mueve el logo a su manera: dónde está
// el disco parado delante de «fitit», dónde va tras `t` segundos rodando, y
// cuánto queda de alta cada letra con él encima. En unidades de la letra.
export const PARADO = { x: ORILLA, y: R, giro: 0 }
export const rodando = (t) => rueda(Math.max(0, t) + PAUSA - 0.1)
export const altoLetra = (n, disco) => 1 - aplasta(n, disco.x, disco.y)

// La palabra y el disco quietos en su sitio: «reducir movimiento», y el error.
export function escenaQuieta(escala = 1) {
  const k = ESCALA * escala
  return {
    k,
    disco: { x: (ORILLA - ANCHO / 2) * k, y: (CENTRO_Y - R) * k, giro: 0, r: R * k },
    letras: LETRAS.map(() => ({ y: 0, alto: 1, opacidad: 1 })),
    luz: -3000,
    agujero: 0,
    recogido: 0,
    fin: false,
  }
}

// Qué se ve en el segundo `t`, si la app estuvo lista en `listo` (Infinity si
// aún no). `alto` son los píxeles de la pantalla y `escala` encoge la palabra
// en un móvil estrecho. x e y, en px desde el centro.
export function escena(t, listo, { alto, escala = 1 }) {
  const k = ESCALA * escala
  const px = (x) => (x - ANCHO / 2) * k
  const py = (y) => (CENTRO_Y - y) * k
  const s = Math.min(t, listo)
  const fuera = Math.max(0, t - listo)

  const llega = tramo(s, QUIETO, 0.95)
  const p = s >= EMPIEZA_VIAJE ? rueda(s - EMPIEZA_VIAJE) : null
  const disco = p
    ? { x: px(p.x), y: py(p.y), giro: p.giro, r: R * k }
    : {
        x: mezcla(0, px(ORILLA), llega),
        y: mezcla(0, py(R), llega),
        giro: 360 - 360 * llega,
        r: mezcla(RADIO_QUIETO, R * k, llega),
      }

  const abre = fuera - RECOGE
  let recogido = 0
  let agujero = 0
  if (fuera > 0) {
    recogido = tramo(fuera, 0, RECOGE + 0.02)
    const g = ((disco.giro % 360) + 360) % 360
    disco.giro = mezcla(g, g < 180 ? 0 : 360, recogido)
    disco.x *= 1 - recogido
    disco.y *= 1 - recogido
    disco.r = mezcla(disco.r, RADIO_QUIETO, recogido)
    if (abre > 0) {
      const crece = Math.exp(Math.log((alto * 1.2) / (AGUJERO * RADIO_QUIETO)) * limita(abre / ABRE) ** 1.25)
      agujero = AGUJERO * disco.r * crece * 0.99
      disco.r *= 1 + 0.12 * tramo(abre, 0, ABRE)
    }
  }

  // Las letras aparecen al apartarse el disco, de dentro afuera.
  const retraso = [0.5, 0.36, 0.2, 0.28, 0.36]
  const letras = LETRAS.map((_, n) => {
    const v = tramo(s, QUIETO + retraso[n], 0.5)
    const suelta = fuera > 0 ? 1 - tramo(fuera, 0, 0.25) : 1
    return {
      y: -(1 - v) * 46,
      alto: p ? 1 - aplasta(n, p.x, p.y) * suelta : 1,
      opacidad: v * (fuera > 0 ? 1 - tramo(fuera, 0, 0.2) : 1),
    }
  })
  return { k, disco, letras, luz: p ? p.x : -3000, agujero, recogido, fin: abre > ABRE }
}
