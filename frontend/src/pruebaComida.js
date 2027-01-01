// Cómo se entra en Comida desde un test (#524): la casilla abre Añadir, y los
// alimentos de una comida se ven al tocarla.
import { fireEvent, screen } from '@testing-library/react'

export const CASILLA = /^Añadir algo más/

// La semana está detrás de la fecha.
export async function abreSemana() {
  const fecha = (await screen.findByRole('heading', { level: 1 })).querySelector('button')
  if (fecha.getAttribute('aria-expanded') === 'false') fireEvent.click(fecha)
}

// Las recetas, dentro de «Añadir algo más»; sin red, al lado.
export async function abreRecetas() {
  const casilla = await screen.findByRole('button', { name: /^(Añadir algo más|Apuntar necesita)/ })
  if (!casilla.disabled) fireEvent.click(casilla)
  fireEvent.click(await screen.findByRole('button', { name: 'Recetas' }))
}

// Abre todas las comidas del día, cuando ha llegado.
export async function abreComidas() {
  await screen.findByRole('button', { name: 'Ver las cifras del día' })
  for (const boton of document.querySelectorAll('.comida-nombre-linea .comida-abre[aria-expanded="false"]')) {
    fireEvent.click(boton)
  }
}
