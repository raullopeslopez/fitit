// Cómo se entra en Comida desde un test (#524): la casilla abre Añadir, y los
// alimentos de una comida se ven al tocarla.
import { fireEvent, screen, within } from '@testing-library/react'

export const CASILLA = /^Añadir algo más/

// La semana está detrás de la fecha.
export async function abreSemana() {
  const fecha = (await screen.findByRole('heading', { level: 1 })).querySelector('button')
  if (fecha.getAttribute('aria-expanded') === 'false') fireEvent.click(fecha)
}

// El panel de «Añadir algo más» (#560).
export async function abreAnadir() {
  fireEvent.click(await screen.findByRole('button', { name: CASILLA }))
  return screen.findByRole('dialog', { name: 'Añadir algo más' })
}

// Y buscando `texto` en todos los alimentos, no sólo en los tuyos.
export async function buscaEnTodos(texto) {
  const panel = await abreAnadir()
  fireEvent.change(within(panel).getByRole('searchbox'), { target: { value: texto } })
  fireEvent.click(within(panel).getByRole('button', { name: /en todos los alimentos$/ }))
  return panel
}

// Las recetas salen en Comida al quedarse sin red, junto a la casilla apagada (con
// red están en Tú). El test pone `navigator.onLine` a falso antes.
export async function abreRecetas() {
  fireEvent(window, new Event('offline'))
  fireEvent.click(await screen.findByRole('button', { name: 'Recetas' }))
}

// Abre todas las comidas del día, cuando ha llegado.
export async function abreComidas() {
  await screen.findByRole('button', { name: 'Ver las cifras del día' })
  for (const boton of document.querySelectorAll('.comida-nombre-linea .comida-abre[aria-expanded="false"]')) {
    fireEvent.click(boton)
  }
}

// La cantidad de la ficha de un alimento (#560): lo que dice la rueda («150 g»), y
// teclear otra en ella.
export const rueda = () => screen.getByRole('spinbutton', { name: 'Cantidad' })
export const cantidad = () => rueda().getAttribute('aria-valuetext')
export function ponCantidad(texto) {
  fireEvent.keyDown(rueda(), { key: 'Enter' })
  const campo = screen.getByLabelText(/^Cantidad, en /)
  fireEvent.change(campo, { target: { value: texto } })
  fireEvent.blur(campo)
}
