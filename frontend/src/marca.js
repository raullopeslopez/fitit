// El dibujo de la marca (DESIGN.md → Marca). Un solo sitio: de aquí beben el
// logo de las pantallas y la animación de arranque, y `marca.test.js` comprueba
// que los iconos del kit, la web y Android llevan exactamente este símbolo.

// La F: dos piezas macizas, entreno y comida, y un corte limpio entre ellas.
// Mide 200 de alto y la y va hacia abajo. El 0,0 no es el centro de su caja sino
// el de su peso: la masa está a la izquierda, así que va 8 a la derecha.
export const SIMBOLO =
  'M-78 -100H94A86 86 0 0 1 8 -14H-78ZM-78 0H48A72 72 0 0 1 -24 72H-30V100H-78Z'
// Lo que va el centro de la caja a la derecha del 0,0.
export const DESCENTRE = 8
// La misma para 32 px o menos: el corte y el pie, más anchos, o se cierran.
export const SIMBOLO_PEQUENO =
  'M-82 -104H98A86 86 0 0 1 12 -18H-82ZM-82 4H54A72 72 0 0 1 -18 76H-24V104H-82Z'

// «Fitit», dibujado con las piezas de la F: palo de 48, corte de 14 y cuartos de
// círculo. No es una fuente. La base está en 100 y cada letra empieza en su 0.
const F = 'M0 -100H172A86 86 0 0 1 86 -14H0ZM0 0H126A72 72 0 0 1 54 72H48V100H0Z'
const I = 'M0 -44H48V100H0Z'
const T = 'M0 -86H48V-44H96A44 44 0 0 1 52 0H48V44A14 14 0 0 0 62 58H96V100H54A54 54 0 0 1 0 46Z'

export const BASE = 100
// `x`: dónde empieza. `pisa`: el centro de su palo, donde botan los puntos.
export const LETRAS = [
  { d: F, x: 0, ancho: 172, alto: 200 },
  { d: I, x: 190, ancho: 48, alto: 144, pisa: 214 },
  { d: T, x: 257, ancho: 96, alto: 186, pisa: 281 },
  { d: I, x: 372, ancho: 48, alto: 144, pisa: 396 },
  { d: T, x: 439, ancho: 96, alto: 186, pisa: 463 },
]
export const ANCHO = 535
// Los puntos de las dos íes van aparte: son los que se mueven al arrancar.
export const PUNTO = { y: -82, r: 24 }
export const PUNTOS = [LETRAS[1].pisa, LETRAS[3].pisa]
