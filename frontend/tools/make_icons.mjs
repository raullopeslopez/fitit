// Dibuja el kit de marca y todos los iconos desde un solo sitio: `src/marca.js`,
// el mismo dibujo que pinta la app. Si cambia el disco, se vuelve a correr:
//
//     cd frontend && npm run icons
//
// Escribe `brand/`, `public/` (web y PWA) y los recursos de Android. Los PNG los
// pinta el Chromium de Playwright, que ya es dependencia de los tests.
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { chromium } from 'playwright'

import { ANCHO, DISCO, LETRAS, PUNTO, RADIO } from '../src/marca.js'

const RAIZ = resolve(dirname(fileURLToPath(import.meta.url)), '../..')
const PUBLIC = 'frontend/public'
const RES = 'frontend/android/app/src/main/res'
const [COBALTO, LIMON, LOZA] = ['#1D3A9E', '#F3DA4E', '#F4F6FB']

const guarda = (ruta, datos) => {
  mkdirSync(dirname(resolve(RAIZ, ruta)), { recursive: true })
  writeFileSync(resolve(RAIZ, ruta), datos)
}

// --- SVG ---------------------------------------------------------------------
const disco = (color) => `<path fill="${color}" fill-rule="evenodd" d="${DISCO}"/>`
// `medio` es la mitad del lado: el disco tiene radio 100, lo que sobra es aire.
const icono = (medio, fondo = '', color = LIMON) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${-medio} ${-medio} ${2 * medio} ${2 * medio}">${fondo}${disco(color)}</svg>\n`
const cuadro = (m, rx = 0) => `<rect x="${-m}" y="${-m}" width="${2 * m}" height="${2 * m}" rx="${rx}" fill="${COBALTO}"/>`
const redondeado = (m) => icono(m, cuadro(m, (m * 0.44).toFixed(1)))
const circulo = (m) => icono(m, `<circle r="${m}" fill="${COBALTO}"/>`)
const aSangre = (m) => icono(m, cuadro(m))

function logo(colorDisco, colorLetras, fondo) {
  const aire = 150
  const alto = 716
  const x0 = 2 * RADIO + aire
  const caja = [-aire, -alto - aire, x0 + ANCHO + 2 * aire, alto + 2 * aire]
  const letras = LETRAS.map(
    (l) =>
      `<g transform="translate(${x0 + l.x} 0) scale(1 -1)"><path d="${l.d}"/>` +
      `${l.punto != null ? `<circle cx="${l.punto}" cy="${PUNTO.y}" r="${PUNTO.r}"/>` : ''}</g>`,
  ).join('')
  const rect = fondo ? `<rect x="${caja[0]}" y="${caja[1]}" width="${caja[2]}" height="${caja[3]}" fill="${fondo}"/>` : ''
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${caja.join(' ')}">${rect}` +
    `<g transform="translate(${RADIO} ${-RADIO}) scale(${RADIO / 100})">${disco(colorDisco)}</g>` +
    `<g fill="${colorLetras}">${letras}</g></svg>\n`
  )
}

const LOGO = logo(LIMON, LOZA, COBALTO)
const LOGO_CLARO = logo(COBALTO, COBALTO)
guarda('brand/fitit-isotipo.svg', icono(100))
guarda('brand/fitit-isotipo-mono.svg', icono(100, '', 'currentColor'))
guarda('brand/fitit-icono-app.svg', redondeado(146))
guarda('brand/fitit-logo.svg', LOGO)
guarda('brand/fitit-logo-sin-fondo.svg', logo(LIMON, LOZA))
guarda('brand/fitit-logo-claro.svg', LOGO_CLARO)
guarda(`${PUBLIC}/favicon.svg`, redondeado(116))

// --- Vectores de Android -----------------------------------------------------
const vector = (dp, radio, color, nota) => `<?xml version="1.0" encoding="utf-8"?>
<!-- Generado por frontend/tools/make_icons.mjs. ${nota} -->
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="${dp}dp"
    android:height="${dp}dp"
    android:viewportWidth="${dp}"
    android:viewportHeight="${dp}">
    <group
        android:translateX="${dp / 2}"
        android:translateY="${dp / 2}"
        android:scaleX="${radio / 100}"
        android:scaleY="${radio / 100}">
        <path
            android:fillColor="${color}"
            android:fillType="evenOdd"
            android:pathData="${DISCO}"/>
    </group>
</vector>
`
guarda(`${RES}/drawable/ic_launcher_foreground.xml`, vector(108, 25, LIMON, '50 dp de diámetro: cabe en la zona segura de 66.'))
guarda(`${RES}/drawable/ic_launcher_monochrome.xml`, vector(108, 25, '#FFFFFFFF', 'En una tinta: Android la pinta.'))
guarda(`${RES}/drawable/ic_stat_fitit.xml`, vector(24, 11, '#FFFFFFFF', 'Icono de notificación, en una tinta.'))
guarda(
  `${RES}/drawable/splash_disco.xml`,
  vector(288, 46, LIMON, 'Pantalla de inicio: el disco mide lo mismo que el de la app al arrancar (RADIO_QUIETO en src/arranque.js).'),
)

// --- PNG ---------------------------------------------------------------------
const png = [
  ['brand/fitit-logo.png', 600, LOGO],
  ['brand/fitit-logo-claro.png', 600, LOGO_CLARO],
  [`${PUBLIC}/icon-512.png`, 512, redondeado(146)],
  [`${PUBLIC}/icon-192.png`, 192, redondeado(146)],
  // `maskable`: Android recorta con su propia forma, así que el fondo va a sangre
  // y el disco, dentro de la zona segura del 80 %.
  [`${PUBLIC}/icon-512-maskable.png`, 512, aSangre(168)],
  [`${PUBLIC}/icon-192-maskable.png`, 192, aSangre(168)],
  [`${PUBLIC}/favicon.png`, 64, redondeado(116)],
  // Del badge Android sólo mira el alfa.
  [`${PUBLIC}/badge-96.png`, 96, icono(108, '', '#fff')],
]
for (const [densidad, lado] of Object.entries({ mdpi: 48, hdpi: 72, xhdpi: 96, xxhdpi: 144, xxxhdpi: 192 })) {
  png.push([`${RES}/mipmap-${densidad}/ic_launcher.png`, lado, redondeado(146)])
  png.push([`${RES}/mipmap-${densidad}/ic_launcher_round.png`, lado, circulo(150)])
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
