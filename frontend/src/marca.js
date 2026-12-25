// El dibujo de la marca (DESIGN.md → Marca). Un solo sitio: de aquí beben el
// logo de las pantallas y la animación de arranque, y `marca.test.js` comprueba
// que los iconos del kit, la web y Android llevan exactamente este disco.

// Medio disco de pesas, con sus dos asas, y medio plato. Radio 100, centro en
// 0,0 y la y hacia abajo; se pinta con `fill-rule: evenodd`.
export const DISCO =
  'M0 -100A100 100 0 0 0 0 100V13A13 13 0 0 1 0 -13ZM-33.97 -69.66A77.5 77.5 0 0 0 -64.25 -43.34A12.5 12.5 0 0 0 -43.52 -29.36A52.5 52.5 0 0 1 -23.01 -47.19A12.5 12.5 0 0 0 -33.97 -69.66ZM-64.25 43.34A77.5 77.5 0 0 0 -33.97 69.66A12.5 12.5 0 0 0 -23.01 47.19A52.5 52.5 0 0 1 -43.52 29.36A12.5 12.5 0 0 0 -64.25 43.34ZM0 -100A100 100 0 0 1 0 100V89.19A89.19 89.19 0 0 0 0 -89.19ZM0 -63.85A63.85 63.85 0 0 1 0 63.85V56.08A56.08 56.08 0 0 0 0 -56.08Z'

// Sus dos mitades por separado, para cuando cada una lleva su color (la pantalla
// de entrar): la pesa con sus asas, y el plato entero en vez de sus dos bordes.
export const PESA = DISCO.slice(0, DISCO.indexOf('M0 -100', 1))
export const PLATO = 'M0 -100A100 100 0 0 1 0 100Z'
export const BORDE_PLATO = 'M0 -83A83 83 0 0 1 0 83'

// Host Grotesk en curvas: así el logo no espera a la letra. La y va hacia
// arriba desde la línea de base. La i va sin punto, que es un círculo aparte.
const F = 'M94.4 0V582.6Q94.4 637.7 108.4 667.5Q122.4 697.3 153.9 708.6Q185.3 720 237.3 720H291V643.1H253.1Q211 643.1 197.7 630.7Q184.4 618.3 184.4 576V0ZM21 419.7V496H291V419.7Z'
const I = 'M61.7 0V496H151.7V0Z'
const T = 'M226.3 0Q184.3 0 155.2 10.6Q126.1 21.1 111.4 49.9Q96.6 78.7 96.6 132.3V419.7H10.9V496H96.6V617H186.6V496H327.1V419.7H186.6V146.4Q186.6 114.1 191.9 99.3Q197.3 84.4 212.9 80.6Q228.6 76.9 259.4 76.9H319.9V0Z'

// `x`: dónde empieza la letra. `izq`, `der` y `alto`: la parte de arriba en la
// que se apoya el disco al rodar por encima, dentro de la letra.
export const LETRAS = [
  { d: F, x: 0, izq: 171.00018, der: 286.00018, alto: 716 },
  { d: I, x: 348, izq: 106.71429, der: 106.71429, alto: 711, punto: 106.7 },
  { d: T, x: 574, izq: 97.85724, der: 187.85724, alto: 615 },
  { d: I, x: 943, izq: 106.71429, der: 106.71429, alto: 711, punto: 106.7 },
  { d: T, x: 1169, izq: 97.85724, der: 187.85724, alto: 615 },
]
export const ANCHO = 1524
// El disco del logo mide lo que la i sin su punto.
export const RADIO = 248
export const PUNTO = { y: 648, r: 63 }
