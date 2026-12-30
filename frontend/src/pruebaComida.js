// Cómo se entra en Comida desde un test (#524): la casilla abre Añadir, y los
// alimentos de una comida se ven al tocarla.
import { fireEvent, screen } from '@testing-library/react'

export const CASILLA = /^Escribe (o dicta|qué has comido)/

// Abre todas las comidas del día, cuando ha llegado.
export async function abreComidas() {
  await screen.findByRole('button', { name: 'Ver las cifras del día' })
  for (const boton of document.querySelectorAll('.comida-nombre-linea .comida-abre[aria-expanded="false"]')) {
    fireEvent.click(boton)
  }
}
