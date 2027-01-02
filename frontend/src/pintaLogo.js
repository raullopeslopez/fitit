import { BASE, LETRAS } from './marca.js'

// Coloca las cinco letras: cada una cede y crece desde su base, por su centro.
export function pintaLetras(grupos, letras) {
  grupos.forEach((g, n) => {
    const { x, ancho: w } = LETRAS[n]
    const { dx = 0, ancho, alto } = letras[n]
    g.setAttribute('transform', `translate(${x + w / 2 + dx} ${BASE}) scale(${ancho} ${alto}) translate(${-w / 2} ${-BASE})`)
  })
}

export function pintaPuntos(circulos, puntos) {
  circulos.forEach((c, j) => {
    const { x, y, r } = puntos[j]
    c.setAttribute('cx', x)
    c.setAttribute('cy', y)
    c.setAttribute('r', r)
  })
}
