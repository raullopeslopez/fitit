// Arranque de la suite de navegador. Dos líneas y las dos son necesarias:
//
// - los emparejadores de siempre, para que una prueba de aquí se lea igual que
//   una de jsdom;
// - **la hoja de estilos de verdad**, que es la mitad de lo que estas pruebas
//   miden. Sin ella el navegador dibujaría el mismo mundo sin maquetar que
//   jsdom finge, sólo que más despacio: nada sería `fixed`, nada mediría 44 px
//   y ningún color saldría de un token.
import '@testing-library/jest-dom'
import '../styles.css'

// La letra, antes de medir nada: llega un momento después que la hoja, y una
// medida tomada con la de repuesto no es la de la app.
await document.fonts.load("400 16px 'Host Grotesk'")

// Lo último guardado de Comida es de una prueba, no de la siguiente.
afterEach(() => window.localStorage.removeItem('fitit_comida'))
