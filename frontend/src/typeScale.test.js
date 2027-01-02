// La escala tipográfica de DESIGN.md, vigilada contra la hoja de estilos.
//
// La auditoría de 2026-09-26 contó 26 tamaños distintos donde el documento
// define 8, y texto en minúscula a 10.4–12.48px donde el documento dice «nada
// que se lea como frase por debajo de Label, sin excepciones». Ninguno de esos
// tamaños rompió un test, porque ningún test miraba: este mira.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const SRC = resolve(process.cwd(), 'src')

const css = readFileSync(resolve(SRC, 'styles.css'), 'utf8')

// DESIGN.md → Typography → Scale. `2.6rem` es la cifra del día: una por
// pantalla, la que se lee de lejos (objetivo de hoy, kcal, la del arranque en frío).
// `3.375rem` (54 px) es el titular de pantalla de Marcador (2026-10-19).
const SCALE = new Set(['3.375rem', '2.6rem', '1.6rem', '1.4rem', '1.15rem', '1rem', '0.85rem', '0.8rem', '0.7rem'])

// DESIGN.md → Diseño nuevo: base común → Tipografía (2026-12-12): título de
// pantalla 34, nombre de fila 17, segunda línea 14, cabecera de grupo 13. Sólo
// vale en las piezas del diseño nuevo, que viven detrás del ajuste.
const SCALE_NUEVO = new Set(['34px', '17px', '14px', '13px'])
// La hoja de editar una toma (E4.3, DESIGN.md): la cifra en Mono 54, su medida
// a 22 y el título de la hoja a 20. Ahí, en la media del peso de Resumen (#532),
// en el objetivo de Tú y en la rueda (#537).
const SCALE_HOJA = new Set(['54px', '22px', '20px'])
const DE_LA_HOJA = /^(\.hoja-toma|\.aviso-deshacer|\.res-(cifra|num)|\.tu-(cifra|num|anio)|\.rueda-num|\.hoja-rueda )/
const DEL_DISENO_NUEVO =
  /^(\.rep-|\.puerta|\.barra-nueva|\.diseno-nuevo|\.comida-(palabra|proteina|vacio|nombre|kcal|que|plan|estado|acciones|dia-|casilla|recetas|sin-cargar|reintentar)|\.comida-dentro |\.sin-decir|\.toma-|\.siempre-|\.recetas-|\.receta-|\.aviso-deshacer|\.entreno[- ]|\.menu |\.entrar-|\.fase-|\.res[ -]|\.curva|\.tu-|button\.tu-|\.rueda|\.plan-(title|d|comida))/
// El día de Comida en línea (2027-01-01, DESIGN.md): lo que toca y la palabra de la
// cifra a 20; lo que se toca a 16; las kcal y la segunda línea a 15.
const SCALE_COMIDA = new Set(['20px', '17px', '16px', '15px'])
const DE_COMIDA =
  /^\.(ficha|es-grande|favorito|anadir-|ingrediente|ya-apuntada|apuntado|mover-a|por-apuntar|elegir|giro|comida-(titulo|plan|palabra|kcal|prevista|deshacer|casilla)|plan-(dia|del-dia|comida|dentro|otros-platos|mas|sin-platos|busca|compra)|seg-btn|semana-(vacia|generar|pauta))/
// Entrenando (#519, DESIGN.md): siete estilos y una cifra. 24 es lo hecho en
// cada línea; 76, el marcador y el descanso, que se leen con el móvil en el
// banco; 54, un peso de cinco cifras, que a 76 no cabe con la letra agrandada.
const SCALE_ENTRENANDO = new Set(['34px', '24px', '17px', '14px', '13px'])
const SCALE_MARCADOR = new Set(['76px', '54px'])
const DE_ENTRENANDO = /^(\.ent[ -]|\.marc-)/
const DEL_MARCADOR = /^(\.ent )?\.marc-/
// Entreno (#526): cuánto hace de cada cosa, en la cabecera.
const ES_CUANTO = (b) => b.size === '24px' && b.selector === '.entreno-cuanto b'
// La rueda (#537) con miles: a 54, «10.000» tocaría los números de los lados.
const ES_RUEDA_LARGA = (b) => b.size === '46px' && b.selector === '.rueda.es-larga .rueda-num'
// La cifra de la ficha de un alimento (#560): es lo que se viene a decir.
const ES_RUEDA_GRANDE = (b) => b.size === '40px' && b.selector === '.giro.es-grande'
const enEscala = (b) =>
  ES_RUEDA_GRANDE(b) ||
  ES_RUEDA_LARGA(b) ||
  ES_CUANTO(b) ||
  (SCALE_ENTRENANDO.has(b.size) && DE_ENTRENANDO.test(b.selector)) ||
  (SCALE_MARCADOR.has(b.size) && DEL_MARCADOR.test(b.selector)) ||
  SCALE.has(b.size) ||
  (SCALE_COMIDA.has(b.size) && DE_COMIDA.test(b.selector)) ||
  (SCALE_NUEVO.has(b.size) && DEL_DISENO_NUEVO.test(b.selector)) ||
  (SCALE_HOJA.has(b.size) && DE_LA_HOJA.test(b.selector))

// Glifos: se dimensionan como iconos, no como texto. Un chevron, una × o un
// ✓ no tienen «tamaño de lectura», tienen el del hueco que ocupan.
const GLYPHS = new Set([
  '.head-menu-btn.head-menu-btn',
  '.rep-icon',
  '.unit-fix.exercise-edit::after',
  '.editor-more::after',
  '.editor-row-picker::after',
  '.editor-back-arrow',
  '.editor-close',
  '.plan-plato-chev',
  '.puerta-chevron',
  '.rep-volver span',
  '.siempre-mas',
  '.sin-decir-chevron',
])

function blocks() {
  const out = []
  const stripped = css.replace(/\/\*[\s\S]*?\*\//g, '')
  for (const m of stripped.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const selector = m[1].trim().replace(/\s+/g, ' ')
    const size = m[2].match(/font-size:\s*([^;]+);/)
    if (size) out.push({ selector, size: size[1].trim(), body: m[2] })
  }
  return out
}

describe('escala tipográfica', () => {
  it('todo font-size es un paso de la escala, o un glifo con nombre', () => {
    const fuera = blocks()
      .filter((b) => !enEscala(b) && !GLYPHS.has(b.selector))
      .map((b) => `${b.size}  ${b.selector}`)
    expect(fuera).toEqual([])
  })

  it('por debajo de Label sólo hay Micro, y Micro no se usa para prosa en minúscula', () => {
    const rem = (v) => parseFloat(v)
    const bajo = blocks()
      .filter((b) => !GLYPHS.has(b.selector) && rem(b.size) < 0.8 && b.size !== '0.7rem')
      .map((b) => `${b.size}  ${b.selector}`)
    expect(bajo).toEqual([])
  })

  // Micro es de sellos, y un sello no tiene minúsculas. Lo normal es que la
  // regla lo diga ella misma (`text-transform: uppercase`); estos otros lo
  // cumplen por su texto, que el JSX ya escribe en mayúsculas o en cifras
  // (`ESTA SEMANA`, ` SER`, `S 1`, `35 × 15`, `MIN`). Añadir uno aquí es
  // afirmar eso de su texto: «3 de 5 cifras» o «Falta: …» no entran.
  const STAMPS_BY_CONTENT = new Set([
    '.week-label',
    '.week-totals',
    '.day-rest-label',
    '.day-count-unit',
    '.rhythm-months, .rhythm-weeks',
    '.set-ix',
  ])

  it('Micro sólo lo llevan sellos: en mayúsculas por la hoja, o por su texto', () => {
    const prosa = blocks()
      .filter((b) => b.size === '0.7rem' && !/uppercase/.test(b.body))
      .filter((b) => !STAMPS_BY_CONTENT.has(b.selector))
      .map((b) => b.selector)
    expect(prosa).toEqual([])
  })

  it('la gráfica de Progreso no fija tamaños en el SVG: los pone la hoja', () => {
    const jsx = readFileSync(resolve(SRC, 'Progress.jsx'), 'utf8')
    expect(jsx).not.toMatch(/fontSize=/)
  })
})
