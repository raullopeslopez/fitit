# Fitit — logo

Una F de dos piezas macizas, entreno y comida, con un corte limpio entre ellas. Es la
primera letra del nombre, que está dibujado con sus mismas piezas: no es una fuente.
Sale de `frontend/src/marca.js`; estos archivos se generan con `npm run icons` (en
`frontend/`) y no se editan a mano.

## Archivos
| Archivo | Uso |
|---|---|
| fitit-logo.svg / .png | el nombre sobre naranja, todo en tinta |
| fitit-logo-claro.svg / .png | sobre fondos claros: letras en tinta, los dos puntos en naranja |
| fitit-logo-oscuro.svg | sobre fondos oscuros: letras claras, los dos puntos en naranja |
| fitit-simbolo.svg | la F sola |
| fitit-simbolo-mono.svg | la F en una tinta (`currentColor`) |
| fitit-icono-app.svg | icono de la app |

La F no va nunca delante del nombre: ya es su primera letra. A 32 px o menos se usa la
versión de corte y pie más anchos (`SIMBOLO_PEQUENO`).

## Color
Naranja `#ff8d28` · tinta `#211d19` · claro `#f8f0e8`. Sin degradados ni sombras. Qué
trabajo hace cada uno: `DESIGN.md` → Marca.
