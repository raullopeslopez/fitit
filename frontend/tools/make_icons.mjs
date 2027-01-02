// Dibuja el kit de marca y todos los iconos desde un solo sitio: `src/marca.js`,
// el mismo dibujo que pinta la app. Si cambia el símbolo, se vuelve a correr:
//
//     cd frontend && npm run icons
//
// Escribe `brand/`, `public/` (web y PWA) y los recursos de Android. Los PNG los
// pinta el Chromium de Playwright, que ya es dependencia de los tests.
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { chromium } from 'playwright'

import { ANCHO, BASE, LETRAS, PUNTO, PUNTOS, SIMBOLO, SIMBOLO_PEQUENO } from '../src/marca.js'
import { ESCALA } from '../src/arranque.js'

const RAIZ = resolve(dirname(fileURLToPath(import.meta.url)), '../..')
const PUBLIC = 'frontend/public'
const RES = 'frontend/android/app/src/main/res'
const [NARANJA, TINTA, CLARO] = ['#FF8D28', '#211D19', '#F8F0E8']

const guarda = (ruta, datos) => {
  mkdirSync(dirname(resolve(RAIZ, ruta)), { recursive: true })
  writeFileSync(resolve(RAIZ, ruta), datos)
}

// --- SVG ---------------------------------------------------------------------
// `medio` es la mitad del lado. La F mide 200 de alto: en 185, el 54 %.
const icono = (medio, fondo = '', color = TINTA, d = SIMBOLO) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${-medio} ${-medio} ${2 * medio} ${2 * medio}">${fondo}<path fill="${color}" d="${d}"/></svg>\n`
const cuadro = (m, rx = 0) => `<rect x="${-m}" y="${-m}" width="${2 * m}" height="${2 * m}" rx="${rx}" fill="${NARANJA}"/>`
const redondeado = (m, d) => icono(m, cuadro(m, (m * 0.54).toFixed(1)), TINTA, d)
const circulo = (m) => icono(m, `<circle r="${m}" fill="${NARANJA}"/>`)
const aSangre = (m) => icono(m, cuadro(m))

function logo(colorLetras, colorPuntos, fondo) {
  const aire = 60
  const techo = PUNTO.y - PUNTO.r
  const caja = [-aire, techo - aire, ANCHO + 2 * aire, BASE - techo + 2 * aire]
  const letras = LETRAS.map((l) => `<path transform="translate(${l.x} 0)" d="${l.d}"/>`).join('')
  const puntos = PUNTOS.map((x) => `<circle cx="${x}" cy="${PUNTO.y}" r="${PUNTO.r}"/>`).join('')
  const rect = fondo ? `<rect x="${caja[0]}" y="${caja[1]}" width="${caja[2]}" height="${caja[3]}" fill="${fondo}"/>` : ''
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${caja.join(' ')}">${rect}<g fill="${colorLetras}">${letras}</g><g fill="${colorPuntos}">${puntos}</g></svg>\n`
}

const LOGO = logo(TINTA, TINTA, NARANJA)
const LOGO_CLARO = logo(TINTA, NARANJA)
guarda('brand/fitit-simbolo.svg', icono(137))
guarda('brand/fitit-simbolo-mono.svg', icono(137, '', 'currentColor'))
guarda('brand/fitit-icono-app.svg', redondeado(185))
guarda('brand/fitit-logo.svg', LOGO)
guarda('brand/fitit-logo-claro.svg', LOGO_CLARO)
guarda('brand/fitit-logo-oscuro.svg', logo(CLARO, NARANJA))
guarda(`${PUBLIC}/favicon.svg`, redondeado(168, SIMBOLO_PEQUENO))

// --- Vectores de Android -----------------------------------------------------
const vector = (dp, escala, color, nota, d = SIMBOLO) => `<?xml version="1.0" encoding="utf-8"?>
<!-- Generado por frontend/tools/make_icons.mjs. ${nota} -->
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="${dp}dp"
    android:height="${dp}dp"
    android:viewportWidth="${dp}"
    android:viewportHeight="${dp}">
    <group
        android:translateX="${dp / 2}"
        android:translateY="${dp / 2}"
        android:scaleX="${escala}"
        android:scaleY="${escala}">
        <path
            android:fillColor="${color}"
            android:pathData="${d}"/>
    </group>
</vector>
`
guarda(`${RES}/drawable/ic_launcher_foreground.xml`, vector(108, 0.195, TINTA, '39 dp de alto: cabe en la zona segura de 66.'))
guarda(`${RES}/drawable/ic_launcher_monochrome.xml`, vector(108, 0.195, '#FFFFFFFF', 'En una tinta: Android la pinta.'))
guarda(`${RES}/drawable/ic_stat_fitit.xml`, vector(24, 0.092, '#FFFFFFFF', 'Icono de notificación, en una tinta.', SIMBOLO_PEQUENO))
guarda(
  `${RES}/drawable/splash_fitit.xml`,
  vector(288, ESCALA, TINTA, 'Pantalla de inicio: la F mide lo mismo que la de la app al arrancar (ESCALA en src/arranque.js).'),
)

// --- PNG ---------------------------------------------------------------------
const png = [
  ['brand/fitit-logo.png', 600, LOGO],
  ['brand/fitit-logo-claro.png', 600, LOGO_CLARO],
  [`${PUBLIC}/icon-512.png`, 512, redondeado(185)],
  [`${PUBLIC}/icon-192.png`, 192, redondeado(185)],
  // `maskable`: Android recorta con su propia forma, así que el fondo va a sangre
  // y la F, dentro de la zona segura del 80 %.
  [`${PUBLIC}/icon-512-maskable.png`, 512, aSangre(185)],
  [`${PUBLIC}/icon-192-maskable.png`, 192, aSangre(185)],
  [`${PUBLIC}/favicon.png`, 64, redondeado(168, SIMBOLO_PEQUENO)],
  // Del badge Android sólo mira el alfa.
  [`${PUBLIC}/badge-96.png`, 96, icono(122, '', '#fff', SIMBOLO_PEQUENO)],
]
for (const [densidad, lado] of Object.entries({ mdpi: 48, hdpi: 72, xhdpi: 96, xxhdpi: 144, xxxhdpi: 192 })) {
  png.push([`${RES}/mipmap-${densidad}/ic_launcher.png`, lado, redondeado(185)])
  png.push([`${RES}/mipmap-${densidad}/ic_launcher_round.png`, lado, circulo(200)])
}

const navegador = await chromium.launch()
const pagina = await navegador.newPage()
for (const [ruta, alto, svg] of png) {
  const [, , w, h] = svg.match(/viewBox="([^"]+)"/)[1].split(' ').map(Number)
  const ancho = Math.round((alto * w) / h)
  await pagina.setViewportSize({ width: ancho, height: alto })
  await pagina.setContent(`<style>*{margin:0}svg{display:block;width:${ancho}px;height:${alto}px}</style>${svg}`)
  guarda(ruta, await pagina.screenshot({ omitBackground: true }))
}
await navegador.close()
console.log(`${png.length} PNG y los SVG y vectores, desde src/marca.js`)
