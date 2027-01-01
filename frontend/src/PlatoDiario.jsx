// Un plato en el diario, y cómo se dice lo que llevaba una comida.
//
// Las tomas de un plato apuntado comparten `group_id`, y cada una trae el
// nombre y las raciones con que se apuntó (congelados, como las macros). Lo
// apuntado desde Tus platos antes de esto no tiene grupo: se junta por
// `dish_id` y hora, con el nombre de hoy del plato (lo pone el servidor en
// `group_name`) y sin raciones.

const capital = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s)

function claveDe(entry) {
  if (entry.group_id) return `g-${entry.group_id}`
  if (entry.dish_id != null && entry.group_name) return `d-${entry.dish_id}-${entry.logged_at}`
  return null
}

// Las filas de una comida: tomas sueltas y platos, cada plato en el sitio de
// su primera toma. Las entradas ya vienen de una sola comida.
export function agrupar(entries) {
  const filas = []
  const platos = new Map()
  for (const entry of entries) {
    const key = claveDe(entry)
    if (!key) {
      filas.push({ tipo: 'toma', key: `t-${entry.id}`, entry })
      continue
    }
    let plato = platos.get(key)
    if (!plato) {
      plato = {
        tipo: 'plato',
        key,
        groupId: entry.group_id ?? null,
        nombre: capital(entry.group_name),
        raciones: entry.group_id ? (entry.group_servings ?? null) : null,
        entries: [],
      }
      platos.set(key, plato)
      filas.push(plato)
    }
    plato.entries.push(entry)
  }
  return filas
}

// «1 ración» · «½ ración» · «1½ raciones» · «2 raciones»; sin raciones, «—».
export function racionesTexto(n) {
  if (n == null) return { cifra: '—', unidad: '', texto: '—' }
  const entero = Math.floor(n)
  const medio = Math.abs(n - entero - 0.5) < 1e-9
  const cifra = Number.isInteger(n)
    ? String(n)
    : medio
      ? `${entero || ''}½`
      : n.toLocaleString('es-ES', { maximumFractionDigits: 2 })
  const unidad = n <= 1 ? 'ración' : 'raciones'
  return { cifra, unidad, texto: `${cifra} ${unidad}` }
}

// De más a menos kcal, para leer: lo que no tiene medida, al final.
const kcalDe = (entries) => (entries.some((e) => e.kcal == null) ? -1 : entries.reduce((s, e) => s + e.kcal, 0))
const nombreDeToma = (e) => e.short_name ?? e.food_name
const sinRepetir = (nombres) => [...new Set(nombres)]

// Qué llevaba una comida (#528): sus alimentos por su nombre, y un plato por el
// suyo. `sinMedir` son los que dejan la comida en «— kcal»: van aparte, delante.
export function queLleva(filas) {
  const sinMedir = sinRepetir(
    filas.flatMap((f) => f.entries ?? [f.entry]).filter((e) => e.kcal == null).map(nombreDeToma),
  )
  const nombres = sinRepetir(
    filas
      .map((f) => ({ nombre: f.tipo === 'plato' ? f.nombre : nombreDeToma(f.entry), kcal: kcalDe(f.entries ?? [f.entry]) }))
      .sort((a, b) => b.kcal - a.kcal)
      .map((f) => f.nombre),
  ).filter((n) => !sinMedir.includes(n))
  return { sinMedir, nombres }
}
