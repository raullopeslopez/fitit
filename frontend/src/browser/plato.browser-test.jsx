// Comida → un plato, una fila que abre su hoja (#503), medido en un navegador.
//
// Lo que jsdom no puede decir: que en 430×932 la hoja del plato deja cada
// control tocable (nada encima, ni la barra de pestañas ni el aviso), que el
// − / + no pisa la cifra, que al entrar en un ingrediente la hoja es una sola
// (no una sobre otra) y que «‹ Lentejas con chorizo» se lee en claro y en
// oscuro sobre lo que de verdad hay pintado detrás.
import { afterEach } from 'vitest'

import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { FOOD_DAY, abreComidas, mountComida } from './screen.jsx'
import { clearForcedTheme, forceTheme, overlap, paintedRect, settle, textContrastReport } from './geometry.js'

afterEach(() => clearForcedTheme())

const hoy = FOOD_DAY.date
const ingrediente = (id, name, grams, kcal, extra = {}) => ({
  id,
  logged_at: `${hoy}T12:20:00Z`,
  log_date: hoy,
  meal_slot: 'comida',
  food_id: 900 + id,
  food_name: name,
  grams,
  kcal,
  protein: 1,
  fat: 1,
  carbs: 1,
  fiber: 1,
  entry_source: 'estimated',
  quantity_estimated: true,
  dish_id: 3,
  group_id: 'g-lentejas',
  group_name: 'lentejas con chorizo',
  group_servings: 1,
  ...extra,
})

const DIA = {
  ...FOOD_DAY,
  entries: [
    ingrediente(41, 'Lentejas pardinas', 80, 269),
    ingrediente(42, 'Chorizo', 30, 137),
    ingrediente(43, 'Patata', 100, 77),
    ingrediente(44, 'Zanahoria', 50, 21),
    ingrediente(45, 'Aceite de oliva', 13.65, 105, { measure: 'cda', measure_count: 1, quantity_estimated: false, entry_source: 'dish' }),
    ...FOOD_DAY.entries.filter((e) => e.meal_slot !== 'comida'),
  ],
}

// Lo que el navegador tocaría en el centro de `el`: tiene que ser `el` o algo
// suyo. Si es otra cosa, hay algo encima.
function tocable(el) {
  const r = paintedRect(el)
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)
  return el === hit || el.contains(hit)
}

async function abrirPlato() {
  await mountComida({ routes: [[/\/food-log$/, DIA]] })
  await abreComidas()
  const user = userEvent.setup()
  const fila = await screen.findByRole('button', { name: /Lentejas con chorizo/ })
  expect(fila).toHaveTextContent('1 ración')
  await user.click(fila)
  const hoja = await screen.findByRole('dialog', { name: 'Editar Lentejas con chorizo' })
  await settle()
  return { user, hoja }
}

describe('Plato en el diario', () => {
  it('la comida enseña una fila por plato, no sus cinco ingredientes', async () => {
    await mountComida({ routes: [[/\/food-log$/, DIA]] })
    await abreComidas()
    const comida = document.querySelector('.toma-grupo[data-slot="comida"]')
    expect(comida.querySelectorAll('.toma-lista > li')).toHaveLength(1)
  })

  it('cada control de la hoja del plato se puede tocar, y el − / + no pisa la cifra', async () => {
    const { hoja } = await abrirPlato()
    const menos = within(hoja).getByRole('button', { name: 'Media ración menos' })
    const mas = within(hoja).getByRole('button', { name: 'Media ración más' })
    const cifra = within(hoja).getByTestId('plato-cifra')
    expect(overlap(paintedRect(menos), paintedRect(cifra))).toBeNull()
    expect(overlap(paintedRect(mas), paintedRect(cifra))).toBeNull()
    const controles = [
      within(hoja).getByRole('button', { name: 'Cerrar' }),
      menos,
      mas,
      ...within(hoja).getAllByRole('button', { name: /, / }),
    ]
    expect(controles.length).toBe(8)
    for (const control of controles) {
      control.scrollIntoView({ block: 'center' })
      await settle()
      const r = paintedRect(control)
      expect(r.height, control.getAttribute('aria-label')).toBeGreaterThanOrEqual(44)
      expect(r.bottom, control.getAttribute('aria-label')).toBeLessThanOrEqual(window.innerHeight)
      expect(tocable(control), `algo tapa ${control.getAttribute('aria-label')}`).toBe(true)
    }
  })

  it('entrar en un ingrediente cambia la hoja en vez de abrir otra encima', async () => {
    const { user, hoja } = await abrirPlato()
    await user.click(within(hoja).getByRole('button', { name: /^Chorizo/ }))
    await settle()
    expect(document.querySelectorAll('[role="dialog"]')).toHaveLength(1)
    const toma = screen.getByRole('dialog', { name: 'Editar Chorizo' })
    const volver = within(toma).getByRole('button', { name: '‹ Lentejas con chorizo' })
    expect(paintedRect(volver).height).toBeGreaterThanOrEqual(44)
    expect(tocable(volver)).toBe(true)
    expect(overlap(paintedRect(volver), paintedRect(toma.querySelector('.hoja-toma-cabecera')))).toBeNull()
  })

  // Renombrar (#504): el nombre es un control de la cabecera, al lado de la ✕.
  it('el nombre se toca para cambiarlo, y ni el nombre ni su campo pisan la ✕', async () => {
    const { user, hoja } = await abrirPlato()
    const cerrar = within(hoja).getByRole('button', { name: 'Cerrar' })
    const nombre = within(hoja).getByRole('button', { name: 'Cambiar nombre de Lentejas con chorizo' })
    expect(paintedRect(nombre).height).toBeGreaterThanOrEqual(44)
    expect(tocable(nombre)).toBe(true)
    expect(overlap(paintedRect(nombre), paintedRect(cerrar))).toBeNull()
    await user.click(nombre)
    await settle()
    const campo = within(hoja).getByRole('textbox', { name: 'Nombre del plato' })
    expect(paintedRect(campo).height).toBeGreaterThanOrEqual(44)
    expect(tocable(campo)).toBe(true)
    expect(overlap(paintedRect(campo), paintedRect(cerrar))).toBeNull()
    expect(tocable(cerrar)).toBe(true)
  })

  for (const tema of ['light', 'dark']) {
    it(`el nombre y su campo pasan AA en ${tema === 'light' ? 'claro' : 'oscuro'}`, async () => {
      forceTheme(tema)
      const { user, hoja } = await abrirPlato()
      const cabecera = () => hoja.querySelector('.hoja-toma-cabecera')
      const malos = () =>
        textContrastReport(cabecera())
          .filter((r) => r.ratio < r.floor)
          .map((r) => `${r.text}: ${r.ratio.toFixed(2)}`)
      expect(malos()).toEqual([])
      await user.click(within(hoja).getByRole('button', { name: 'Cambiar nombre de Lentejas con chorizo' }))
      await settle()
      const campo = within(hoja).getByRole('textbox', { name: 'Nombre del plato' })
      // El campo escribe en la tinta del título, no en --muted: lo que escribes
      // es el nombre, no una pista.
      const tinta = document.createElement('span')
      tinta.style.color = 'var(--text)'
      hoja.append(tinta)
      expect(getComputedStyle(campo).color).toBe(getComputedStyle(tinta).color)
      tinta.remove()
    })
  }

  for (const tema of ['light', 'dark']) {
    it(`el texto de las dos hojas pasa AA en ${tema === 'light' ? 'claro' : 'oscuro'}`, async () => {
      forceTheme(tema)
      const { user, hoja } = await abrirPlato()
      const malos = (root) =>
        textContrastReport(root)
          .filter((r) => r.ratio < r.floor)
          .map((r) => `${r.text}: ${r.ratio.toFixed(2)}`)
      expect(malos(hoja)).toEqual([])
      await user.click(within(hoja).getByRole('button', { name: /^Chorizo/ }))
      await settle()
      expect(malos(screen.getByRole('dialog', { name: 'Editar Chorizo' }))).toEqual([])
    })
  }
})
