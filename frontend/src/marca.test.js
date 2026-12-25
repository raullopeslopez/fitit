// La marca de DESIGN.md (2026-12-25), vigilada donde se escribe: Host Grotesk
// y la paleta «loza». Lo que se pinta de verdad —contraste sobre el fondo que
// hay debajo— lo mide `browser/marca.browser-test.jsx`.
import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

import { DISCO } from './marca.js'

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
  it('los cuatro colores, y cada uno con su nombre', () => {
    expect(token('--cobalto')).toBe('#1d3a9e')
    expect(token('--limon')).toBe('#f3da4e')
    expect(token('--tomate')).toBe('#ff7f61')
    expect(token('--loza')).toBe('#f4f6fb')
    expect(token('--bg')).toBe('#f4f6fb')
    expect(token('--accent')).toBe('#1d3a9e')
  })

  it('no queda nada del mandarina, del papel ni de las letras de antes', () => {
    const viejos = /#(e4571b|ff6a2c|b83f0c|f06a2e|f2f2f7|f5f3ee|f4f2ee|101113|16181b|0b0c0e|ffd45c;)|Bricolage|Geist|Space Grotesk/i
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

  it('sobre cada color de la marca hay una tinta que se lee', () => {
    const tinta = token('--tinta')
    expect(contraste(tinta, token('--limon'))).toBeGreaterThanOrEqual(4.5)
    expect(contraste(tinta, token('--tomate'))).toBeGreaterThanOrEqual(4.5)
    expect(contraste(token('--loza'), token('--cobalto'))).toBeGreaterThanOrEqual(4.5)
    expect(contraste(token('--limon'), token('--cobalto'))).toBeGreaterThanOrEqual(4.5)
  })

  it('un solo dibujo: el del kit, el de la app, el favicon y el de Android son el mismo', () => {
    const sitios = [
      '../brand/fitit-isotipo.svg',
      '../brand/fitit-isotipo-mono.svg',
      '../brand/fitit-icono-app.svg',
      '../brand/fitit-logo.svg',
      'public/favicon.svg',
      'android/app/src/main/res/drawable/ic_launcher_foreground.xml',
      'android/app/src/main/res/drawable/ic_launcher_monochrome.xml',
      'android/app/src/main/res/drawable/ic_stat_fitit.xml',
      'android/app/src/main/res/drawable/splash_disco.xml',
    ]
    for (const ruta of sitios) expect(leer(ruta), ruta).toContain(DISCO)
  })

  it('el arranque es cobalto desde el primer instante, también en Android', () => {
    expect(JSON.parse(leer('capacitor.config.json')).android.backgroundColor.toLowerCase()).toBe('#1d3a9e')
    expect(leer('android/app/src/main/res/values/ic_launcher_background.xml')).toMatch(/fitit_background">#1D3A9E/)
    expect(JSON.parse(leer('public/manifest.webmanifest')).background_color).toBe('#1d3a9e')
  })
})
