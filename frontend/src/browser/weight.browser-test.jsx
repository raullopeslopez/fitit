// La cabecera del peso y su botón flotante, medidos donde jsdom no llega.
//
// Tres cosas de esta pantalla no se pueden comprobar sin motor de maquetación:
//
//   1. **Con qué tinta se pinta la cifra.** La regla de la casa dice que lo
//      desconocido se imprime con la misma tinta que un número y nunca en
//      `--muted`. En jsdom `getComputedStyle` devuelve el valor declarado, no
//      el resuelto: `var(--text)` y `var(--muted)` son dos cadenas distintas y
//      ninguna es un color, así que allí la comparación no dice nada.
//      El guion y la cifra comparten clase —`.weight-kg` no se bifurca—, de
//      modo que medir la tinta de la clase mide la del guion.
//   2. **Que quepa en un móvil de 430 px** y que el botón flotante llegue a los
//      44 px de área táctil que DESIGN.md exige a todo control.
//   3. **Que la barra flotante no tape `Salir`.** Desde E4.6 el peso vive en
//      Resumen → Cuerpo y `Salir` en Tú, sin botón flotante; lo que flota
//      sobre Tú es la barra de pestañas, y lo último de la columna tiene que
//      poder subir por encima de ella.
import { expect, test } from 'vitest'

import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { settle } from './geometry.js'
import { mountApp } from './screen.jsx'

const rgb = (el) => getComputedStyle(el).color

// Resumen → Cuerpo, con el peso ya pintado.
async function mountCuerpo() {
  const view = await mountApp()
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: /^Resumen$/ }, { timeout: 5000 }))
  await user.click(await screen.findByRole('button', { name: /98,9 kg/ }, { timeout: 5000 }))
  await vi.waitFor(() => expect(document.querySelector('.weight-kg')?.textContent).toBe('78,9'), {
    timeout: 5000,
  })
  await settle()
  return view
}

test('la cifra del peso lleva la tinta de la pantalla, no la de una nota', async () => {
  const { container, restore } = await mountCuerpo()
  try {
    const figura = container.querySelector('.weight-kg')
    // El título de la pantalla es su tinta, resuelta por el navegador en el
    // tema que esté puesto.
    const titulo = container.querySelector('h1')
    const sello = container.querySelector('.weight-stamp')

    expect(figura).toBeTruthy()
    expect(rgb(figura)).toBe(rgb(titulo))
    expect(rgb(figura)).not.toBe(rgb(sello))
  } finally {
    restore()
  }
})

test('la cabecera cabe en el móvil y el botón flotante se puede tocar', async () => {
  const { container, restore } = await mountCuerpo()
  try {
    const card = container.querySelector('.weight-card')
    const fab = document.querySelector('.ui-fab')

    expect(card.getBoundingClientRect().width).toBeLessThanOrEqual(430)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(430)
    expect(fab.getBoundingClientRect().height).toBeGreaterThanOrEqual(44)
    // La curva y la cifra comparten fila sin pisarse.
    const cifra = container.querySelector('.weight-figure').getBoundingClientRect()
    const curva = container.querySelector('.weight-spark').getBoundingClientRect()
    expect(cifra.right).toBeLessThanOrEqual(curva.left + 1)
  } finally {
    restore()
  }
})

test('al final de Tú, Salir queda por encima de la barra flotante', async () => {
  const { container, restore } = await mountApp()
  try {
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /^Tú$/ }, { timeout: 5000 }))
    const salir = await screen.findByRole('button', { name: 'Salir' }, { timeout: 5000 })
    await settle()
    window.scrollTo(0, document.documentElement.scrollHeight)
    await settle()
    const barra = document.querySelector('.bottom-nav').getBoundingClientRect()
    expect(container.contains(salir)).toBe(true)
    expect(salir.getBoundingClientRect().bottom).toBeLessThanOrEqual(barra.top)
  } finally {
    restore()
  }
})
