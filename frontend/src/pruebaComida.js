// Cómo se entra en Comida desde un test (#524): la casilla abre Añadir, y los
// alimentos de una comida se ven al tocarla.
import { fireEvent, screen } from '@testing-library/react'

export const CASILLA = /^Escribe (o dicta|qué has comido)/

// Abre todas las comidas del día. La casilla llega con él.
export async function abreComidas() {
  await screen.findByRole('button', { name: CASILLA })
  for (const boton of document.querySelectorAll('.comida-nombre-linea .comida-abre[aria-expanded="false"]')) {
    fireEvent.click(boton)
  }
}
