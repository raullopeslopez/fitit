// La marca de DESIGN.md (2027-01-02), vigilada donde se escribe: la F, Host
// Grotesk y la paleta «Tinta y naranja». Lo que se pinta de verdad —contraste sobre el fondo que
// hay debajo— lo mide `browser/marca.browser-test.jsx`.
import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

import { LETRAS, SIMBOLO, SIMBOLO_PEQUENO } from './marca.js'

const leer = (ruta) => readFileSync(resolve(process.cwd(), ruta), 'utf8')
const sinComentarios = (css) => css.replace(/\/\*[\s\S]*?\*\//g, '')
const css = sinComentarios(leer('src/styles.css'))
const token = (nombre, tema) => {
  const bloque = tema === 'dark' ? css.split(":root[data-theme='dark'] {")[1] : css.split(':root {')[1]
  return bloque.slice(0, bloque.indexOf('}')).match(new RegExp(`${nombre}:\\s*([^;]+);`))?.[1]
}
const luz = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
  const l = (v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
  return 0.2126 * l(r) + 0.7152 * l(g) + 0.0722 * l(b)
}
const contraste = (a, b) => (Math.max(luz(a), luz(b)) + 0.05) / (Math.min(luz(a), luz(b)) + 0.05)

describe('la marca', () => {
  it('neutros cálidos y un solo color, que es el de la acción principal', () => {
    expect(token('--naranja')).toBe('#ff8d28')
    expect(token('--accion')).toBe('var(--naranja)')
    expect(token('--on-accion')).toBe('var(--tinta)')
    for (const tema of ['light', 'dark']) expect(token('--accent', tema), tema).toBe(token('--text', tema))
  })

  // Sobre claro da 2,1: de letra no se lee. Y si adorna, deja de decir «esto es
  // lo siguiente». Los dos puntos del logo son la excepción.
  it('el naranja sólo rellena: nunca es letra, borde ni adorno', () => {
    const malos = [...css.matchAll(/([^{};]+)\{([^{}]*)\}/g)].flatMap(([, selector, cuerpo]) =>
      cuerpo
        .split(';')
        .map((d) => d.trim())
        .filter((d) => /var\(--(naranja|accion)\)/.test(d) && !/^(background|background-color|--[a-z-]+):/.test(d))
        .map((d) => `${selector.trim()} { ${d} }`),
    )
    expect(malos).toEqual(['.entrar-punto { fill: var(--naranja) }'])
  })

  it('no queda nada del cobalto, del mandarina ni de las letras de antes', () => {
    const viejos = /#(1d3a9e|f3da4e|ff7f61|f4f6fb|101a3f|0e1430|172048|e4571b|ff6a2c|b83f0c|f06a2e|f2f2f7|f5f3ee|f4f2ee|101113|16181b|0b0c0e|ffd45c;)|Bricolage|Geist|Space Grotesk/i
    // El pastel de Hombro es de la paleta de músculos, no de la marca.
    const sinMusculos = css.replace(/--mf?-[a-z]+:[^;]+;/g, '')
    expect(sinMusculos.match(viejos)).toBeNull()
    for (const ruta of ['index.html', 'public/manifest.webmanifest', 'public/privacidad/index.html', 'src/theme.js', 'capacitor.config.json']) {
      expect(leer(ruta).match(viejos), ruta).toBeNull()
    }
  })

  it('una sola letra, servida por la app y no por Google', () => {
    const familias = new Set([...css.matchAll(/font-family:\s*([^;]+);/g)].map((m) => m[1].trim()))
    expect([...familias].sort()).toEqual(["'Host Grotesk'", 'inherit', 'var(--font)'])
    expect(leer('index.html')).not.toMatch(/fonts\.googleapis/)
    expect(existsSync(resolve(process.cwd(), 'src/fonts/host-grotesk.woff2'))).toBe(true)
    expect(leer('src/fonts/OFL.txt')).toMatch(/SIL OPEN FONT LICENSE/i)
  })

  it.each(['light', 'dark'])('%s · la tinta, lo apagado, el rojo y el récord se leen', (tema) => {
    for (const fondo of ['--bg', '--surface', '--surface-raised']) {
      for (const tinta of ['--text', '--muted', '--danger', '--accent-ink', '--pr']) {
        expect(contraste(token(tinta, tema), token(fondo, tema)), `${tinta} sobre ${fondo}`).toBeGreaterThanOrEqual(4.5)
      }
    }
    expect(contraste(token('--on-accent', tema), token('--accent', tema))).toBeGreaterThanOrEqual(4.5)
    expect(contraste(token('--on-danger', tema), token('--danger', tema))).toBeGreaterThanOrEqual(4.5)
  })

  it.each(['light', 'dark'])('%s · sobre el naranja se escribe en tinta, y sobre el gris se lee', (tema) => {
    expect(contraste(token('--tinta'), token('--naranja', tema))).toBeGreaterThanOrEqual(4.5)
    for (const tinta of ['--text', '--muted']) expect(contraste(token(tinta, tema), token('--gris', tema)), tinta).toBeGreaterThanOrEqual(4.5)
  })

  it('un solo dibujo: el del kit, el de la app, el favicon y el de Android son el mismo', () => {
    const sitios = {
      [SIMBOLO]: [
        '../brand/fitit-simbolo.svg',
        '../brand/fitit-simbolo-mono.svg',
        '../brand/fitit-icono-app.svg',
        'android/app/src/main/res/drawable/ic_launcher_foreground.xml',
        'android/app/src/main/res/drawable/ic_launcher_monochrome.xml',
        'android/app/src/main/res/drawable/splash_fitit.xml',
      ],
      // A 32 px o menos, la de corte y pie más anchos.
      [SIMBOLO_PEQUENO]: ['public/favicon.svg', 'android/app/src/main/res/drawable/ic_stat_fitit.xml'],
    }
    for (const [dibujo, rutas] of Object.entries(sitios)) for (const ruta of rutas) expect(leer(ruta), ruta).toContain(dibujo)
    for (const ruta of ['../brand/fitit-logo.svg', '../brand/fitit-logo-claro.svg', '../brand/fitit-logo-oscuro.svg']) {
      for (const { d } of LETRAS) expect(leer(ruta), ruta).toContain(d)
    }
  })

  it('el arranque es naranja desde el primer instante, también en Android', () => {
    expect(JSON.parse(leer('capacitor.config.json')).android.backgroundColor.toLowerCase()).toBe('#ff8d28')
    expect(leer('android/app/src/main/res/values/ic_launcher_background.xml')).toMatch(/fitit_background">#FF8D28/)
    expect(JSON.parse(leer('public/manifest.webmanifest')).background_color).toBe('#ff8d28')
  })
})
