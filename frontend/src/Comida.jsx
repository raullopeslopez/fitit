import { useCallback, useEffect, useLayoutEffect, useMemo, useReducer, useRef, useState } from 'react'

import { Desglose } from './Desglose.jsx'
import {
  CabeceraNueva,
  Casilla,
  FilaComida,
  ComidaCerrada,
  FilaPrevista,
  SemanaNueva,
  fechaDia,
  SiempreItem,
  TomaContenido,
  tituloDia,
} from './ComidaNueva.jsx'
import { guardarDia, guardarRecetas, guardarSemana, leerDia, leerRecetas, leerSemana } from './comidaGuardada.js'
import Menu from './Menu.jsx'
import { acercar, useMovimientoComidas } from './movimientoComidas.js'
import { tap } from './platform/haptics.js'

import {
  confirmFood,
  correctFood,
  correctFoodEntry,
  boneReference,
  createFood,
  deleteFoodEntry,
  deleteFoodGroup,
  deleteMeal,
  getPlan,
  frequentFoods,
  getFood,
  listDishes,
  getFoodDay,
  getFoodWeek,
  habitualFoods,
  logDish,
  logFood,
  logPlanEntry,
  readLabel,
  recomputeFoodDay,
  repeatMeal,
  updateFoodGroup,
  restoreFood,
  scanBarcode,
  searchFoods,
  setPlanEntry,
  usualAmounts,
  weighLeftoverBone,
} from './api.js'
import { lunesDe, nombrePlato, planDelDia } from './Plan.jsx'
import PorApuntar from './PorApuntar.jsx'
import { ComidaSkeleton, ComidaSkeletonCabecera } from './Skeleton.jsx'
import Recetas from './Recetas.jsx'
import SinDecir from './SinDecir.jsx'
import { HojaPlato, PlatoContenido, agrupar, queLleva, racionesTexto } from './PlatoDiario.jsx'
import {
  comidaQueToca,
  primeraSinApuntar,
  MACROS,
  MEAL_SLOTS,
  enOrden,
  foodDayIso,
  formatAmount,
  formatMacro,
  momentForDay,
  previewNutrients,
  shiftDay,
  slotLabel,
  droppedNote,
  edibleGrams,
  gramsOfMeasure,
  measureLabel,
  MEASURE_KEYS,
  unknownNote,
} from './food.js'
import { takePhoto, usesNativeCamera } from './platform/camera.js'
import { canScan, detectBarcodes } from './platform/scanner.js'
import { publishFood } from './widgetSummary.js'
import Voz from './Voz.jsx'
import HojaToma, { AvisoDeshacer } from './HojaToma.jsx'
import { onResume } from './platform/lifecycle.js'
import { isKnownOffline } from './platform/network.js'

// Las comidas del día, cada una con su subtotal y lo que lleve dentro. Lo que no
// se asignó a ninguna sólo cuenta si hay algo.
//
// Los subtotales llegan del servidor (`by_slot`). Sumarlos aquí sería una
// segunda implementación de la regla de los nulos, y esa regla vive entera en
// `backend/app/nutrition.py`.
function rails(day) {
  const bySlot = day.by_slot?.length
    ? day.by_slot
    : [...MEAL_SLOTS.map((s) => ({ slot: s.key })), { slot: null }]
  return bySlot
    .map((group) => {
      const key = group.slot ?? null
      return {
        key,
        totals: group.totals ?? {},
        entries: day.entries.filter((e) => (e.meal_slot ?? null) === key),
      }
    })
    .filter((rail) => rail.key !== null || rail.entries.length > 0)
}

// Una entrada está completa cuando ninguno de sus nutrientes es `null`. Sirve
// para el filtro que abre el chip de «sin fibra»: no hay una bandera para
// esto en el servidor porque no hace falta una — se lee directamente de la
// entrada, igual que la pantalla ya lee `entry.fiber` para imprimirlo.
const NUTRIENT_KEYS = ['kcal', ...MACROS.map((m) => m.key)]
const isIncomplete = (entry) => NUTRIENT_KEYS.some((key) => entry[key] == null)

// Cuánto dura «Deshacer» un borrado, y cuánto tarda la fila en irse
// (styles.css, `mov-fila-sale`).
const ESPERA_BORRAR_MS = 7000
const NINGUNO = []
const SALE_MS = 400

// «Cena borrada», «Desayuno repetido hoy»: `slot` y el participio en masculino.
const conSlot = (slot, participio) => {
  if (slot == null) return `Sin asignar, ${participio}`
  return `${slotLabel(slot)} ${slot === 'comida' || slot === 'cena' ? participio.replace(/o\b/, 'a') : participio}`
}
const enCaja = (el) => {
  const { top, bottom, left, right } = el.getBoundingClientRect()
  return { top, bottom, left, right }
}

// El día de Comida (E4.2, #474; docs/rediseno.md §4). La toma se edita en la
// hoja de E4.3 (HojaToma.jsx).
export default function Comida({ onSemana = null }) {
  // El día que se está mirando. Arranca en el día alimentario en curso, que a
  // las 02:00 sigue siendo el de ayer — misma regla que el servidor usa para
  // fechar lo que escribes.
  const [dayIso, setDayIso] = useState(() => foodDayIso())
  const [day, setDay] = useState(() => leerDia(foodDayIso()))
  // `null` = cerrado. Si no, `{ slot }`: la comida por cuyo `+` has entrado.
  const [adding, setAdding] = useState(null)
  // Dictando: `{ slot }`, la comida desde la que se abrió (o `null`: por la hora).
  const [voz, setVoz] = useState(null)
  const [editing, setEditing] = useState(null)
  // El plato abierto (#503), por su clave de `agrupar`, y el ingrediente en el
  // que se ha entrado desde su hoja: la misma hoja, sin una encima de otra.
  const [platoAbierto, setPlatoAbierto] = useState(null)
  const [platoToma, setPlatoToma] = useState(null)
  const [error, setError] = useState(null)
  // Lo de siempre: lo que más repites, a un toque. No depende del día que se
  // esté mirando, así que se lee aparte y no se vuelve a pedir al pasar de día.
  const [siempre, setSiempre] = useState([])
  // Tus platos. Se cargan con los frecuentes y por lo mismo: los dos son
  // atajos para no volver a teclear lo que ya has tecleado una vez.
  const [recetas, setRecetas] = useState(leerRecetas)
  const [estadoRecetas, setEstadoRecetas] = useState('cargando')
  const [verRecetas, setVerRecetas] = useState(false)
  // La semana, para ir a otro día: detrás de la fecha.
  const [verSemana, setVerSemana] = useState(false)
  const platos = recetas ?? NINGUNO
  // El plan de la semana a la que pertenece el día que se está mirando, para
  // poner cada plato planificado dentro de su comida. `null` es «esa semana no
  // se ha generado»: planificarla es de la pestaña Plan, no de aquí.
  const [plan, setPlan] = useState(null)
  // La tira de la semana (siete días hasta hoy, cada uno con su
  // objetivo) y lo de siempre de cada comida.
  const [semana, setSemana] = useState(() => leerSemana(foodDayIso()) ?? [])
  // El último día de la semana que se ve; `null` es la que acaba hoy.
  const [finSemana, setFinSemana] = useState(null)
  const [habituales, setHabituales] = useState([])
  const [apuntando, setApuntando] = useState(false)
  // Las comidas abiertas. Varias a la vez: cerrar una al abrir otra movería de
  // sitio la que acabas de tocar.
  const [abiertas, setAbiertas] = useState(() => new Set())
  const lista = useRef(null)
  useMovimientoComidas(lista)
  // Por qué no se puede leer una etiqueta ahora mismo: `null`, o
  // `{ kind: 'minute' | 'day' | 'off', until? }`.
  //
  // Vive aquí y no dentro de la pantalla de añadir porque no es de la pantalla:
  // la cuota es de la cuenta y del día, y la clave es del servidor. Guardándolo
  // abajo, cerrar y volver a abrir devolvía una cámara que ya sabíamos que iba a
  // contestar lo mismo — y cada intento gasta de lo que ya no hay.
  const [labelBlock, setLabelBlock] = useState(null)
  // El desglose del día por comida: se abre tocando el marcador o su tira.
  const [desglose, setDesglose] = useState(false)
  // El filtro que abre el chip de nutrientes desconocidos: sólo las entradas
  // a las que les falta algo, para poder corregirlas sin buscarlas a ojo.
  const [onlyIncomplete, setOnlyIncomplete] = useState(false)
  // Lo que se va y lo que vuelve (#528): la clave de la fila o de la comida que
  // se acaba de borrar, y los ids que «Deshacer» ha devuelto.
  const [saliendo, setSaliendo] = useState(null)
  const [vuelve, setVuelve] = useState(() => new Set())
  const antesDeDeshacer = useRef(null)
  // El menú de una comida: `{ clave, ancla }`.
  const [menu, setMenu] = useState(null)

  // Cómo está lo que se ve: null (al día) · 'cargando' · 'sinred' · 'fallo'.
  const [estado, setEstado] = useState('cargando')
  // Lo último pedido manda: una respuesta vieja no pisa a la nueva.
  const pedido = useRef(0)
  // Cerrada la pantalla, ni pide ni guarda nada: puede ser que hayas salido de tu cuenta.
  const vivo = useRef(true)
  useLayoutEffect(() => {
    vivo.current = true
    return () => {
      vivo.current = false
    }
  }, [])
  // El día que se mira y la semana, para lo que sigue corriendo al cambiar.
  const mirando = useRef(null)
  mirando.current = { dayIso, finSemana }

  // Un día leído, guardado para la próxima vez. La pantalla Comida del widget
  // enseña hoy: mirar un día pasado no la toca.
  const traerDia = useCallback(async (iso) => {
    const fetched = await getFoodDay(iso)
    if (!vivo.current) return null
    guardarDia(fetched)
    if (iso === foodDayIso()) publishFood(fetched)
    return fetched
  }, [])
  const traerSemana = useCallback(async (fin) => {
    const siete = (await getFoodWeek(fin)) ?? []
    if (vivo.current && siete.length) guardarSemana(fin, siete)
    return siete
  }, [])

  const load = useCallback(
    async (iso) => {
      if (!vivo.current) return
      const n = (pedido.current += 1)
      const vale = () => vivo.current && n === pedido.current
      const elDia = traerDia(iso).then(
        (fetched) => {
          if (!vale()) return
          setDay(fetched)
          setError(null)
          setEstado(null)
        },
        () => {
          if (!vale()) return
          // Lo guardado de ese día, o nada: las cifras de otro bajo la fecha
          // tocada mentirían.
          setDay((d) => (d?.date === iso ? d : leerDia(iso)))
          setEstado(isKnownOffline() ? 'sinred' : 'fallo')
        },
      )
      // `getPlan` ya distingue «no hay plan» de «no se ha podido»: un plan que no
      // llega no puede dejarte sin diario.
      const elPlan = Promise.resolve(getPlan(lunesDe(iso))).then(
        (p) => vale() && setPlan(p ?? null),
        () => vale() && setPlan(null),
      )
      const laSemana = traerSemana(mirando.current.finSemana ?? foodDayIso()).then(
        (siete) => vale() && setSemana(siete),
        // Se queda la que hay: son los mismos días, un rato antes.
        () => {},
      )
      await Promise.all([elDia, elPlan, laSemana])
    },
    [traerDia, traerSemana],
  )

  // Sin red, las últimas que llegaron: se cocina con ellas igual (#530).
  const loadRecetas = useCallback(async () => {
    try {
      const llegadas = (await listDishes()) ?? []
      if (!vivo.current) return
      setRecetas(llegadas)
      guardarRecetas(llegadas)
      setEstadoRecetas(null)
    } catch {
      setEstadoRecetas('fallo')
    }
  }, [])

  // Un repertorio que no llega no es un error de la pantalla: la lista del día
  // y el buscador siguen sirviendo. Se queda vacío y la sección no se dibuja.
  const loadSiempre = useCallback(async () => {
    try {
      // `?? []` y no a pelo: una respuesta vacía no puede dejar la pantalla
      // sin lista del día por un `.length` sobre `undefined`.
      setSiempre((await frequentFoods()) ?? [])
    } catch {
      setSiempre([])
    }
    await loadRecetas()
    try {
      setHabituales((await habitualFoods()) ?? [])
    } catch {
      setHabituales([])
    }
  }, [loadRecetas])

  useEffect(() => {
    // Lo guardado de ese día, mientras llega.
    setDay((d) => (d?.date === dayIso ? d : (leerDia(dayIso) ?? d)))
    setAbiertas(new Set())
    load(dayIso)
  }, [dayIso, load])

  useEffect(() => {
    loadSiempre()
  }, [loadSiempre])

  // Hoy es el último día al que se puede llegar: no se registra por adelantado.
  const hoyIso = foodDayIso()
  const isToday = dayIso === hoyIso

  const irAHoy = useCallback(() => {
    const hoy = foodDayIso()
    setFinSemana(null)
    const suya = leerSemana(hoy)
    if (suya) setSemana(suya)
    // Ya en hoy, el día no cambia y nadie más pediría su semana.
    if (mirando.current.dayIso === hoy) traerSemana(hoy).then((s) => vivo.current && !mirando.current.finSemana && setSemana(s), () => {})
    setDayIso(hoy)
  }, [traerSemana])

  // Volver a la app la pone al día sin tocar nada: casi todo se apunta desde el
  // chat (#528). Lo abierto sigue abierto. Si mientras tanto ha empezado otro
  // día y mirabas hoy, pasa al nuevo.
  const hoyVisto = useRef(hoyIso)
  useEffect(() => {
    const alDia = () => {
      const hoy = foodDayIso()
      const era = hoyVisto.current
      hoyVisto.current = hoy
      loadSiempre()
      if (hoy !== era && mirando.current.dayIso === era) irAHoy()
      else load(mirando.current.dayIso)
    }
    const sinRed = () => setEstado('sinred')
    const dejar = onResume(alDia)
    window.addEventListener('online', alDia)
    window.addEventListener('offline', sinRed)
    return () => {
      dejar()
      window.removeEventListener('online', alDia)
      window.removeEventListener('offline', sinRed)
    }
  }, [load, loadSiempre, irAHoy])

  // Una semana atrás, o adelante sin pasar de la de hoy. La que hay se queda
  // hasta que llega la otra.
  async function pasarSemana(paso) {
    const fin = shiftDay(finSemana ?? hoyIso, 7 * paso)
    if (fin >= hoyIso) return irAEstaSemana()
    let siete = leerSemana(fin)
    try {
      siete = await traerSemana(fin)
    } catch {
      if (!siete) return setAviso({ key: Date.now(), texto: 'No se ha podido cargar la semana anterior' })
    }
    setFinSemana(fin)
    setSemana(siete)
    return undefined
  }
  function irAEstaSemana() {
    setFinSemana(null)
    const suya = leerSemana(hoyIso)
    if (suya) setSemana(suya)
    traerSemana(hoyIso).then((s) => vivo.current && !mirando.current.finSemana && setSemana(s), () => {})
  }
  // La voz usa la misma clave del modelo que la lectura de etiquetas.
  const voiceOn = Boolean(day?.label_reading)
  const note = unknownNote(day?.unknown)
  // Completado lo que faltaba ya no hay nada que filtrar.
  const filtrando = onlyIncomplete && Boolean(note)
  const editingEntry = editing != null ? (day?.entries.find((e) => e.id === editing) ?? null) : null
  // El plato abierto se vuelve a buscar en cada lectura del día: corregir un
  // ingrediente recarga el día y la hoja enseña lo de ahora.
  const plato =
    platoAbierto != null && day
      ? (rails(day)
          .flatMap((rail) => agrupar(rail.entries))
          .find((f) => f.tipo === 'plato' && f.key === platoAbierto) ?? null)
      : null
  const platoTomaEntry = plato && platoToma != null ? (plato.entries.find((e) => e.id === platoToma) ?? null) : null
  // Lo que dio de alta un chat y nadie ha revisado (docs/mcp-diseno.md §8). Es
  // del alimento y no de la entrada: confirmarlo lo quita de todos los días.
  const provisionales = new Set(day?.provisional_food_ids ?? [])

  async function afterWrite() {
    setAdding(null)
    setEditing(null)
    // Las dos cosas que acaban de cambiar: el día y el recuento del que sale el
    // repertorio. Registrar dos veces lo mismo lo sube en la rejilla.
    await Promise.all([load(mirando.current.dayIso), loadSiempre()])
  }

  function closeSheet() {
    setAdding(null)
    setEditing(null)
  }

  // Diseño nuevo (E4.3): cerrar la hoja guarda, y lo que cambió sale abajo
  // con «Deshacer» (8A). Deshacer es corregir otra vez con lo de antes; con un
  // hueso pesado no se ofrece, porque eso no se vuelve atrás con un PATCH.
  const [aviso, setAviso] = useState(null)
  const [corrigiendo, setCorrigiendo] = useState(null)

  async function guardarToma(entry, cambio, hueso) {
    setEditing(null)
    if (!cambio && hueso == null) return
    try {
      if (cambio) await correctFoodEntry(entry.id, cambio.cambio)
      if (hueso != null) await weighLeftoverBone(entry.id, hueso)
    } catch {
      setError('No se ha podido guardar la toma.')
      return
    }
    await afterWrite()
    setAviso({
      key: Date.now(),
      texto: cambio ? cambio.texto : `${entry.food_name}: hueso apuntado`,
      id: entry.id,
      deshacer: hueso == null ? cambio.deshacer : null,
    })
  }

  async function deshacerToma() {
    const { id, deshacer } = aviso
    setAviso(null)
    try {
      if (typeof deshacer === 'function') await deshacer()
      else await correctFoodEntry(id, deshacer)
    } catch {
      setError('No se ha podido deshacer.')
      return
    }
    await afterWrite()
  }

  // El − / + de raciones de un plato (#503) y su nombre (#504): cerrar su hoja
  // guarda, y lo que cambió sale abajo con «Deshacer», como una toma.
  async function cerrarPlato(plato, { raciones, nombre }) {
    setPlatoAbierto(null)
    setPlatoToma(null)
    const cambios = {}
    const antes = {}
    const partes = []
    if (nombre != null) {
      cambios.name = nombre
      antes.name = plato.entries[0].group_name
      partes.push(`${plato.nombre} → ${nombre}`)
    }
    if (raciones != null) {
      cambios.servings = raciones
      antes.servings = plato.raciones
      const paso = `${racionesTexto(plato.raciones).texto} → ${racionesTexto(raciones).texto}`
      partes.push(nombre != null ? paso : `${plato.nombre}: ${paso}`)
    }
    if (!partes.length) return
    try {
      await updateFoodGroup(plato.groupId, cambios)
    } catch {
      setError('No se ha podido guardar el plato.')
      return
    }
    await afterWrite()
    setAviso({
      key: Date.now(),
      texto: partes.join(' · '),
      deshacer: () => updateFoodGroup(plato.groupId, antes),
    })
  }

  // Un ingrediente se guarda igual que cualquier toma; «‹» vuelve a su plato y
  // la ✕ cierra los dos.
  async function salirDelIngrediente(entry, cambio, hueso, { volver }) {
    if (!volver) setPlatoAbierto(null)
    setPlatoToma(null)
    await guardarToma(entry, cambio, hueso)
  }

  // Borrar no pregunta (#528): se va, y «Deshacer» lo devuelve entero —una toma,
  // un plato o la comida—, siempre en el mismo sitio. `clave` es la fila que sale.
  async function borrar({ clave, entries, texto, pedir }) {
    if (sinRed) {
      setAviso({ key: Date.now(), texto: 'Sin conexión no se puede borrar' })
      return
    }
    try {
      await pedir()
    } catch {
      setAviso({ key: Date.now(), texto: 'No se ha podido borrar' })
      await load(mirando.current.dayIso)
      return
    }
    setSaliendo(clave)
    setAviso({ key: Date.now(), texto, ms: ESPERA_BORRAR_MS, deshacer: () => devolver(entries) })
    await new Promise((r) => setTimeout(r, SALE_MS))
    await Promise.all([load(mirando.current.dayIso), loadSiempre()])
    setSaliendo(null)
  }
  const borrarToma = (entry) =>
    borrar({
      clave: `t-${entry.id}`,
      entries: [entry],
      texto: `Borrado: ${entry.short_name ?? entry.food_name}`,
      pedir: () => deleteFoodEntry(entry.id),
    })
  const borrarPlato = (plato) =>
    borrar({
      clave: plato.key,
      entries: plato.entries,
      texto: `Borrado: ${plato.nombre}`,
      // Lo de Tus platos de antes no tiene grupo y se borra toma a toma.
      pedir: async () => {
        if (plato.groupId) await deleteFoodGroup(plato.groupId)
        else for (const e of plato.entries) await deleteFoodEntry(e.id)
      },
    })
  const borrarComida = ({ clave, key, entries }) =>
    borrar({
      clave,
      entries,
      texto: conSlot(key, 'borrado'),
      pedir: () => deleteMeal({ date: dayIso, mealSlot: key }),
    })

  // Deshacer es volver a escribir lo mismo, con la hora original: `log_entries`
  // congela, así que no hay nada que «recuperar». Si te has ido a otro día, vuelve
  // al suyo.
  async function devolver(entries) {
    antesDeDeshacer.current = { iso: entries[0].log_date, ids: new Set((day?.entries ?? []).map((e) => e.id)) }
    for (const e of entries) antesDeDeshacer.current.ids.add(e.id)
    await restoreFood(entries)
    if (entries[0].log_date && entries[0].log_date !== mirando.current.dayIso) setDayIso(entries[0].log_date)
  }

  // Lo que acaba de volver son los ids que no estaban: entra en su sitio, y la
  // pantalla va hasta él.
  useEffect(() => {
    const antes = antesDeDeshacer.current
    if (!antes || !day || (antes.iso && antes.iso !== day.date)) return
    const nuevas = day.entries.filter((e) => !antes.ids.has(e.id))
    if (!nuevas.length) return
    antesDeDeshacer.current = null
    setVuelve(new Set(nuevas.map((e) => e.id)))
    acercar(lista.current?.querySelector(`[data-comida="${nuevas[0].meal_slot ?? 'sin-asignar'}"]`), lista.current)
  }, [day])

  // Lo previsto en el plan para cada comida de este día: la pantalla de añadir
  // lo dice («en vez de …»).
  const planHoy = planDelDia(plan, dayIso)

  // Lo previsto, de un toque. `apuntar` devuelve las entradas que ha escrito, para
  // que «Deshacer» las quite todas. Un toque es una decisión, así que vibra.
  // Con `slot`, «Deshacer» sale en la fila de esa comida y no en el aviso de abajo.
  async function apuntarPrevisto(texto, apuntar, slot = null) {
    setApuntando(true)
    try {
      const ids = ((await apuntar()) ?? []).map((e) => e?.id).filter((id) => id != null)
      tap()
      await afterWrite()
      setAviso({
        key: Date.now(),
        texto,
        clave: slot,
        deshacer: ids.length
          ? async () => {
              for (const id of ids) await deleteFoodEntry(id)
            }
          : null,
      })
      // La comida siguiente llega con su «Apuntar»: un doble toque no puede
      // apuntar también la cena.
      await new Promise((listo) => setTimeout(listo, 600))
    } catch {
      // Lo que sí entró, a la vista.
      await load(mirando.current.dayIso)
      setError('No se ha podido apuntar.')
    } finally {
      setApuntando(false)
    }
  }

  // Una ración de una receta, en la comida que toca del día que se mira. Se
  // vuelve al día al momento: ahí se ve lo apuntado, con su «Deshacer».
  function apuntarReceta(receta, slot) {
    setVerRecetas(false)
    return apuntarPrevisto(`Apuntado: ${receta.name}`, () =>
      logDish(receta.id, { servings: 1, meal_slot: slot, logged_at: momentForDay(dayIso) }),
    )
  }

  // La comida de otro día, otra vez hoy. Te quedas donde estabas, y hoy se trae
  // aparte: es lo que enseñan la semana de arriba, el widget y lo guardado.
  function repetirHoy({ key }) {
    if (sinRed) {
      setAviso({ key: Date.now(), texto: 'Sin conexión no se puede repetir' })
      return undefined
    }
    return apuntarPrevisto(conSlot(key, 'repetido hoy'), async () => {
      const escritas = await repeatMeal({ fromDate: dayIso, mealSlot: key })
      traerDia(foodDayIso()).catch(() => {})
      return escritas
    })
  }

  // Lo de siempre: cada alimento con la cantidad que repites, en su comida.
  const apuntarSiempre = (slot, items) => () =>
    Promise.all(
      items.map((i) =>
        logFood({
          foodId: i.food_id,
          ...(i.measure ? { measure: i.measure, quantity: i.measure_count ?? 1 } : { grams: i.grams }),
          withBone: Boolean(i.with_bone),
          mealSlot: slot,
        }),
      ),
    )

  // El plato del plan, con los gramos que el plan congeló. El servidor sólo
  // contesta su fila: lo escrito son las tomas de esa comida que antes no estaban.
  // `cambios`, lo que se ha cambiado antes de apuntar, o `null` (platoAjustado.js).
  const apuntarPlan = (fila, cambios) => async () => {
    const estaban = new Set((day?.entries ?? []).map((e) => e.id))
    await (cambios ? logPlanEntry(fila.id, cambios) : setPlanEntry(fila.id, 'done'))
    const ahora = await getFoodDay(dayIso)
    return ahora.entries.filter((e) => e.meal_slot === fila.slot && !estaban.has(e.id))
  }

  // Sin red se mira, no se apunta. Lo dice el móvil; que falle el servidor es
  // otra cosa, y ahí se puede volver a intentar.
  const sinRed = estado === 'sinred' || isKnownOffline()

  // Lo ya apuntado hoy no sale como previsto, aunque esté en otra comida
  // (desde el chat, por ejemplo).
  const apuntadosHoy = new Set((day?.entries ?? []).map((e) => e.food_id))
  const porApuntar = habituales.filter((h) => !apuntadosHoy.has(h.food_id))
  const apuntadas = new Set((day?.entries ?? []).map((e) => e.meal_slot))
  // Lo que se puede apuntar tal cual: con plato, sin confirmar y no en un sitio,
  // que ahí hay que decir qué se ha comido.
  const delPlan = (slot) => {
    const fila = planHoy[slot]
    return fila && fila.dish_id != null && !fila.status && !fila.place ? fila : null
  }
  const conPropuesta = new Set([...porApuntar.map((h) => h.meal_slot), ...Object.keys(planHoy).filter(delPlan)])
  const toca = comidaQueToca(apuntadas, conPropuesta)
  const siempreAhora = apuntadas.has(toca.slot) ? [] : porApuntar.filter((h) => h.meal_slot === toca.slot)
  // Lo que has planeado manda sobre la costumbre.
  const platoAhora = apuntadas.has(toca.slot) ? null : delPlan(toca.slot)
  const previsto = day && isToday && !sinRed && !filtrando && (platoAhora != null || siempreAhora.length > 0)
  const titulo = tituloDia(dayIso, hoyIso)

  // En el orden en que se comen; lo que no se asignó, al final. Sólo lo comido y
  // la que toca.
  const comidas = day
    ? rails(day)
        .map((rail) => ({
          ...rail,
          clave: rail.key ?? 'sin-asignar',
          filas: agrupar(filtrando ? rail.entries.filter(isIncomplete) : rail.entries),
          prevista: previsto && rail.key === toca.slot,
        }))
        .filter((c) => c.filas.length || c.prevista)
        .sort((a, b) => enOrden(a.key) - enOrden(b.key))
    : []
  // Lo recién apuntado se deshace en su fila, si está a la vista.
  const avisoEnFila = aviso?.clave != null && aviso.deshacer && comidas.some((c) => c.clave === aviso.clave && c.filas.length)
  const comidaDelMenu = menu && comidas.find((c) => c.clave === menu.clave && c.filas.length)

  // Lo que se hace con una comida entera: en su menú y, abierta, al final.
  function accionesDe(comida, borrar) {
    return [
      ...(isToday || comida.key == null ? [] : [{ texto: 'Repetir hoy', hacer: () => repetirHoy(comida) }]),
      { texto: borrar, peligro: true, hacer: () => borrarComida(comida) },
    ]
  }

  function abrir(clave) {
    const abre = !abiertas.has(clave)
    setAbiertas((antes) => {
      const ahora = new Set(antes)
      if (!ahora.delete(clave)) ahora.add(clave)
      return ahora
    })
    if (abre) acercar(lista.current?.querySelector(`[data-comida="${clave}"]`), lista.current)
  }

  // Qué falta por medir. Vive en «Tu día en cifras»; tocarla deja en la pantalla
  // sólo lo incompleto, y mientras filtra sale también ahí, para quitarlo.
  const notaIncompletas = note && (
    <button
      type="button"
      className={`chip food-unknown-chip${filtrando ? ' is-active' : ''}`}
      aria-pressed={filtrando}
      onClick={() => {
        setOnlyIncomplete(!filtrando)
        setDesglose(false)
      }}
    >
      {note}
    </button>
  )

  // Las hojas (añadir, dictar, editar, borrar, desglose) son las mismas con un
  // diseño y con otro.
  const hojas = (
    <>
      {voz && (
        <Voz
          slot={voz.slot}
          dayIso={dayIso}
          texto={voz.texto ?? null}
          onDone={async () => {
            setVoz(null)
            await afterWrite()
          }}
          onClose={() => {
            // De una frase escrita se vuelve a añadir con la frase puesta, para
            // corregirla («Cambiar la frase») o buscarla a mano.
            if (voz.texto) setAdding({ slot: voz.slot, q: voz.texto })
            setVoz(null)
          }}
        />
      )}

      {adding && (
        <AddFood
          slot={adding.slot}
          dayIso={dayIso}
          isToday={isToday}
          entries={day?.entries ?? []}
          siempre={siempre}
          platos={platos}
          onDishesChanged={loadSiempre}
          labelReading={day?.label_reading ?? false}
          onVoice={
            voiceOn
              ? () => {
                  setVoz({ slot: adding.slot })
                  setAdding(null)
                }
              : null
          }
          block={labelBlock}
          onBlocked={setLabelBlock}
          previsto={isToday && adding.slot && planHoy[adding.slot] ? nombrePlato(planHoy[adding.slot]) : null}
          queryInicial={adding.q ?? ''}
          onFrase={
            voiceOn
              ? (texto) => {
                  setVoz({ slot: adding.slot, texto })
                  setAdding(null)
                }
              : null
          }
          onDone={afterWrite}
          // Rehacer el día desde la corrección reescribe entradas que ya están
          // pintadas, y no cierra la pantalla: estabas registrando algo cuando
          // te diste cuenta de la errata, y sigues estándolo.
          onDayChanged={() => load(dayIso)}
          onCancel={closeSheet}
          onRecetas={() => {
            setAdding(null)
            setVerRecetas(true)
          }}
        />
      )}

      {desglose && day && (
        <Desglose day={day} hoy={isToday} onClose={() => setDesglose(false)}>
          {notaIncompletas}
        </Desglose>
      )}

      {!adding && editingEntry && (
        <HojaToma
          key={editingEntry.id}
          entry={editingEntry}
          conHueso={editingEntry.edible_grams != null}
          revision={
            provisionales.has(editingEntry.food_id) ? (
              <RevisionToma
                entry={editingEntry}
                onDone={afterWrite}
                onCorregir={(food) => {
                  setEditing(null)
                  setCorrigiendo(food)
                }}
              />
            ) : null
          }
          onClose={(cambio, hueso) => guardarToma(editingEntry, cambio, hueso)}
          onDelete={() => {
            setEditing(null)
            borrarToma(editingEntry)
          }}
        />
      )}

      {!adding && plato && (platoTomaEntry ? (
        <HojaToma
          key={platoTomaEntry.id}
          entry={platoTomaEntry}
          conHueso={platoTomaEntry.edible_grams != null}
          volver={{
            texto: plato.nombre,
            onVolver: (cambio, hueso) => salirDelIngrediente(platoTomaEntry, cambio, hueso, { volver: true }),
          }}
          onClose={(cambio, hueso) => salirDelIngrediente(platoTomaEntry, cambio, hueso, { volver: false })}
          onDelete={() => {
            setPlatoAbierto(null)
            setPlatoToma(null)
            borrarToma(platoTomaEntry)
          }}
        />
      ) : (
        <HojaPlato
          key={plato.key}
          plato={plato}
          onClose={(cambios) => cerrarPlato(plato, cambios)}
          onIngrediente={setPlatoToma}
          onDelete={() => {
            setPlatoAbierto(null)
            borrarPlato(plato)
          }}
        />
      ))}

      {corrigiendo && (
        <div className="sheet-scrim" onClick={() => setCorrigiendo(null)}>
          <div className="sheet" role="dialog" aria-modal="true" aria-label="Corregir alimento" onClick={(e) => e.stopPropagation()}>
            <FoodEditor
              food={corrigiendo}
              dayIso={dayIso}
              affected={0}
              onSaved={() => {
                setCorrigiendo(null)
                afterWrite()
              }}
              onCancel={() => setCorrigiendo(null)}
            />
          </div>
        </div>
      )}

      {aviso && !avisoEnFila && (
        <AvisoDeshacer
          key={aviso.key}
          texto={aviso.texto}
          onDeshacer={aviso.deshacer ? deshacerToma : null}
          ms={aviso.ms}
          onFin={() => setAviso(null)}
        />
      )}

      {menu && comidaDelMenu && (
        <Menu
          label={slotLabel(comidaDelMenu.key)}
          ancla={menu.ancla}
          opciones={accionesDe(comidaDelMenu, 'Borrar').map((o) => ({
            ...o,
            hacer: () => {
              setMenu(null)
              o.hacer()
            },
          }))}
          onCerrar={() => setMenu(null)}
        >
          <div
            className="comida-alzada"
            aria-hidden="true"
            style={{ top: menu.ancla.top, left: menu.ancla.left, width: menu.ancla.right - menu.ancla.left }}
          >
            <ComidaCerrada slot={comidaDelMenu.key} nombre={slotLabel(comidaDelMenu.key)} kcal={comidaDelMenu.totals.kcal} {...queLleva(comidaDelMenu.filas)} />
          </div>
        </Menu>
      )}

    </>
  )

  // A la derecha del título: volver, si te has ido; si no, la semana que viene.
  const enlace =
    finSemana && !isToday
      ? { texto: 'Ir a hoy', ir: irAHoy }
      : finSemana
        ? { texto: 'Esta semana', ir: irAEstaSemana }
        : onSemana && { texto: 'Plan semanal', ir: onSemana }
  const destino = isToday ? toca.slot : primeraSinApuntar(apuntadas)
  const sinDia = !day && (estado === 'sinred' || estado === 'fallo')

  return (
    <div className="comida comida-nueva">
      <CabeceraNueva
        titulo={titulo}
        dia={fechaDia(dayIso)}
        day={day}
        isToday={isToday}
        onDesglose={() => setDesglose(true)}
        enlace={enlace}
        abierta={verSemana}
        onFecha={() => setVerSemana(!verSemana)}
      />
      {verSemana && (
        <SemanaNueva semana={semana} dayIso={dayIso} esActual={!finSemana} onPick={setDayIso} onPasar={pasarSemana} />
      )}
      {!day && !sinDia && <ComidaSkeletonCabecera />}
      {!day && !sinDia && <ComidaSkeleton />}
      {sinDia && (
        <div className="comida-sin-cargar" role="alert">
          <span>No se ha podido cargar el día.</span>
          <button type="button" className="comida-reintentar" onClick={() => load(dayIso)}>
            Reintentar
          </button>
        </div>
      )}
      {day && estado === 'sinred' && (
        <p className="comida-estado" role="status">
          Sin conexión
        </p>
      )}
      {day && estado === 'fallo' && (
        <p className="comida-estado" role="status">
          No se ha podido actualizar
          <button type="button" onClick={() => load(dayIso)}>
            Reintentar
          </button>
        </p>
      )}
      {error && <p className="alert">{error}</p>}
      {day && filtrando && notaIncompletas}
      {day && comidas.length === 0 && <p className="comida-vacio">Nada apuntado</p>}
      {comidas.length > 0 && (
        <div className="comidas" ref={lista} data-dia={day.date}>
          {comidas.map((comida) => {
            const { key, clave, totals, filas, prevista } = comida
            return (
              <section
                key={clave}
                className={`toma-grupo${clave === saliendo ? ' is-sale' : ''}`}
                data-comida={clave}
                data-slot={key ?? undefined}
              >
                {prevista && platoAhora && (
                  <PorApuntar
                    // Otro plato, u otros gramos, desde el Plan: se empieza de nuevo.
                    key={`${platoAhora.id}-${platoAhora.dish_id}-${platoAhora.grams}`}
                    fila={platoAhora}
                    nombre={slotLabel(key)}
                    platos={platos}
                    ocupado={apuntando}
                    onAbrir={() => acercar(lista.current?.querySelector(`[data-comida="${clave}"]`), lista.current)}
                    onApuntar={(cambios) => apuntarPrevisto(conSlot(key, 'apuntado'), apuntarPlan(platoAhora, cambios), key)}
                  />
                )}
                {prevista && !platoAhora && (
                  <FilaPrevista
                    slot={key}
                    nombre={slotLabel(key)}
                    alimentos={siempreAhora.map((i) => i.short_name ?? i.name)}
                    ocupado={apuntando}
                    onAbrir={() => acercar(lista.current?.querySelector(`[data-comida="${clave}"]`), lista.current)}
                    onApuntar={() => apuntarPrevisto(conSlot(key, 'apuntado'), apuntarSiempre(key, siempreAhora), key)}
                  >
                    {siempreAhora.map((i) => (
                      <SiempreItem
                        key={i.food_id}
                        item={i}
                        ocupado={apuntando}
                        onApuntar={() =>
                          apuntarPrevisto(`Apuntado: ${i.short_name ?? i.name}`, apuntarSiempre(key, [i]), key)
                        }
                      />
                    ))}
                  </FilaPrevista>
                )}
                {filas.length > 0 && (
                  <FilaComida
                    slot={key}
                    reciente={
                      avisoEnFila && aviso.clave === clave
                        ? { texto: aviso.texto, onDeshacer: deshacerToma, onFin: () => setAviso(null) }
                        : null
                    }
                    nombre={slotLabel(key)}
                    kcal={totals.kcal}
                    {...queLleva(filas)}
                    // Filtrando se viene a corregir lo incompleto: ya abierto.
                    abierta={filtrando || abiertas.has(clave)}
                    onAbrir={() => abrir(clave)}
                    onMenu={(el) => {
                      tap()
                      setMenu({ clave, ancla: enCaja(el) })
                    }}
                    acciones={accionesDe(comida, key == null ? 'Borrar lo sin asignar' : `Borrar ${slotLabel(key).toLowerCase()}`)}
                  >
                    {filas.map((fila) => {
                      const plato = fila.tipo === 'plato'
                      const movimiento =
                        fila.key === saliendo
                          ? 'is-sale'
                          : (fila.entries ?? [fila.entry]).every((e) => vuelve.has(e.id))
                            ? 'is-vuelve'
                            : ''
                      return (
                        <li key={fila.key}>
                          <EntryRow
                            entry={plato ? { food_name: fila.nombre } : fila.entry}
                            movimiento={movimiento}
                            onEdit={() => (plato ? setPlatoAbierto(fila.key) : setEditing(fila.entry.id))}
                            onDelete={() => (plato ? borrarPlato(fila) : borrarToma(fila.entry))}
                          >
                            {plato ? (
                              <PlatoContenido plato={fila} />
                            ) : (
                              <TomaContenido entry={fila.entry} provisional={provisionales.has(fila.entry.food_id)} />
                            )}
                          </EntryRow>
                        </li>
                      )
                    })}
                  </FilaComida>
                )}
              </section>
            )
          })}
        </div>
      )}
      {day && isToday && <SinDecir hoy={dayIso} platos={platos} />}
      <Casilla
        dia={titulo}
        onRecetas={() => setVerRecetas(true)}
        sinRed={sinRed}
        onEscribir={() => setAdding({ slot: destino })}
        // Antes de que llegue el día no se sabe si hay voz: se cuenta con ella.
        onDictar={voiceOn || !day ? () => setVoz({ slot: destino }) : null}
      />
      {verRecetas && (
        <Recetas
          recetas={recetas}
          estado={estadoRecetas}
          dia={titulo}
          comida={`${slotLabel(destino)}${isToday ? '' : `, ${titulo === 'Ayer' ? 'ayer' : titulo.toLowerCase()}`}`}
          sinRed={sinRed}
          ocupado={apuntando}
          onReintentar={() => {
            setEstadoRecetas('cargando')
            loadRecetas()
          }}
          onApuntar={(receta) => apuntarReceta(receta, destino)}
          onCerrar={() => setVerRecetas(false)}
        />
      )}
      {hojas}
    </div>
  )
}

// El asa de una hoja: 38×4 px, centrada, y nada más.
//
// Dice dos cosas sin una palabra: que esto es una hoja y no una pantalla, y que
// se puede echar hacia abajo. Vive aquí y no en `.sheet` a propósito — esa clase
// la comparten las hojas de Entreno, y cambiarla las tocaría todas sin que nadie
// lo haya pedido. Si convence, subirla es una línea.
function Asa() {
  return <span className="sheet-grip" aria-hidden="true" />
}

// Cuánto se puede arrastrar una fila hacia la izquierda para revelar «Borrar»,
// y a partir de dónde soltar la deja abierta en vez de volver a cerrarla.
const SWIPE_OPEN = -76
const SWIPE_ARM = -34

// La fila de una entrada. Deslizarla revela «Borrar» detrás; tocarla —sin
// arrastre— la abre para editar. Un segundo toque con la fila abierta la
// vuelve a cerrar, en vez de abrir el editor por sorpresa.
// `children` es lo que pinta la fila (TomaContenido).
function EntryRow({ entry, movimiento = '', onEdit, onDelete, children }) {
  const dragXRef = useRef(0)
  const startX = useRef(0)
  const originX = useRef(0)
  const dragging = useRef(false)
  const moved = useRef(false)
  const [, forceRender] = useReducer((n) => n + 1, 0)

  function setDrag(x) {
    dragXRef.current = x
    forceRender()
  }

  function onPointerDown(e) {
    dragging.current = true
    moved.current = false
    startX.current = e.clientX
    originX.current = dragXRef.current
  }

  function onPointerMove(e) {
    if (!dragging.current) return
    const delta = e.clientX - startX.current
    if (Math.abs(delta) > 4) moved.current = true
    setDrag(Math.max(SWIPE_OPEN, Math.min(0, originX.current + delta)))
  }

  function endDrag() {
    if (!dragging.current) return
    dragging.current = false
    setDrag(dragXRef.current <= SWIPE_ARM ? SWIPE_OPEN : 0)
  }

  function onRowClick() {
    if (moved.current) return
    if (dragXRef.current !== 0) {
      setDrag(0)
      return
    }
    onEdit()
  }

  const dragX = dragXRef.current
  const open = dragX !== 0

  return (
    <div className={`food-entry-swipe${movimiento ? ` ${movimiento}` : ''}`}>
      {/* «Borrar» sólo existe mientras la fila está abierta o en movimiento.
          No es una decisión de accesibilidad —lo era: vivía siempre con
          `aria-hidden` y `tabIndex={-1}`— sino de pintado. La fila lleva un
          `transform` en línea para seguir al dedo, y eso la sube a su propia
          capa de composición: con alturas fraccionarias (60,95 px) el canto de
          esa capa deja pasar una costura de sub-píxel, y por debajo de cada
          fila asomaba una raya de `--danger` de 76 px. Con la fila dentro de una
          tarjeta se ve; suelta sobre el fondo también estaba, y no se veía.

          El botón nace en el primer `pointermove`, que es cuando `dragX` deja
          de ser 0 — antes de que haya nada revelado que pulsar. */}
      {open && (
        <div className="food-entry-swipe-actions">
          <button
            type="button"
            className="food-entry-delete"
            aria-label={`Borrar ${entry.food_name}`}
            onClick={() => {
              setDrag(0)
              onDelete(entry)
            }}
          >
            Borrar
          </button>
        </div>
      )}
      <button
        type="button"
        className="toma"
        style={{ transform: `translateX(${dragX}px)` }}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        onClick={onRowClick}
      >
        {children}
      </button>
    </div>
  )
}

// El micrófono de dictar: trazo, sin relleno, en la tinta del botón.
function MicIcon() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" />
    </svg>
  )
}

function CameraIcon() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round">
      <path d="M4 8.5A2.5 2.5 0 0 1 6.5 6h1.8l1.4-2h4.6l1.4 2h1.8A2.5 2.5 0 0 1 20 8.5v8a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 16.5z" />
      <circle cx="12" cy="12.5" r="3.5" />
    </svg>
  )
}

// «Lo que sueles cenar»: el verbo de cada comida.
const VERBO = { desayuno: 'desayunar', comida: 'comer', cena: 'cenar', snack: 'tomar de snack' }

// Lo que trajo un chat, sin revisar: sus cifras por 100 g y de dónde salen,
// con las dos salidas. «Confirmar cifras» no es el botón principal de la hoja
// —ese sigue siendo guardar la cantidad—, así que va en `secondary`.
// Hasta un decimal, como en la etiqueta: «0,2 G» redondeado a «0 G» parecería
// medido y nulo, que es justo lo que se está comprobando.
const cifra = (value) => (value == null ? '—' : value.toLocaleString('es-ES', { maximumFractionDigits: 1 }))

function Provisional({ food, busy, onConfirm, onCorrect }) {
  return (
    <div className="food-provisional">
      <p className="food-provisional-titulo">Provisional: lo dio de alta un chat.</p>
      <p className="food-provisional-cifras">
        {cifra(food.kcal_100g)} kcal · {cifra(food.protein_100g)} P · {cifra(food.fat_100g)} G ·{' '}
        {cifra(food.carbs_100g)} H · {cifra(food.fiber_100g)} fibra por 100 g
      </p>
      {food.source_note && <p className="hint food-provisional-fuente">Fuente: {food.source_note}</p>}
      <div className="food-provisional-acciones">
        <button type="button" className="secondary" onClick={onConfirm} disabled={busy}>
          Confirmar cifras
        </button>
        <button type="button" className="link-btn" onClick={onCorrect} disabled={busy}>
          Corregir alimento
        </button>
      </div>
    </div>
  )
}

// Repesar lo ya registrado. Los gramos son lo único editable aquí: los
// nutrientes se reescalan en el servidor desde lo que se congeló, y no hay
// ninguna pantalla desde la que se puedan escribir a mano. Borrar ya no vive
// aquí — se desliza la fila que abrió este editor.
// «Cifras sin revisar» dentro de la hoja nueva (E4.3, IosEdit4): las cifras y
// su fuente, con «Confirmar cifras» o «Corregir». Corregir abre el formulario
// del alimento en su propia hoja.
function RevisionToma({ entry, onDone, onCorregir }) {
  const [food, setFood] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (entry.food_id == null) return undefined
    let vivo = true
    getFood(entry.food_id)
      .then((f) => vivo && setFood(f))
      .catch(() => {})
    return () => {
      vivo = false
    }
  }, [entry.food_id])
  if (!food) return null
  return (
    <Provisional
      food={food}
      busy={busy}
      onConfirm={async () => {
        setBusy(true)
        await confirmFood(food.id)
        await onDone()
      }}
      onCorrect={() => onCorregir(food)}
    />
  )
}

// Buscar → elegir cantidad → registrar. Y, cuando el catálogo no tiene lo que
// comiste, darlo de alta sin salir del flujo.
//
// El alta manual es la ÚNICA puerta por la que se escribe en `foods`: nada en
// este proyecto crea un alimento sin que alguien lo confirme en un formulario.
function AddFood({
  // La comida desde la que entraste; se cambia arriba, en «A qué comida».
  slot: slotInicial = null,
  dayIso,
  isToday = true,
  entries = [],
  siempre = [],
  platos = [],
  onDishesChanged = () => {},
  labelReading = false,
  onVoice = null,
  block = null,
  onBlocked = () => {},
  // Comida simple: el plato del plan al que esto sustituye («en vez de …»).
  previsto = null,
  // Fase 3: una frase escrita se apunta entera, pasando por «Revisa lo que
  // entendí». `null` sin modelo en el servidor. `queryInicial` es lo escrito,
  // de vuelta de esa revisión con «Cambiar la frase».
  onFrase = null,
  queryInicial = '',
  onRecetas = null,
  onDone,
  onDayChanged,
  onCancel,
}) {
  const [slot, setSlot] = useState(slotInicial)
  // Lo que sueles comer en esta comida, con la cantidad de esta comida. Sin
  // comida elegida, el repertorio de siempre.
  const [deEsta, setDeEsta] = useState(null)
  useEffect(() => {
    if (!slot || !isToday) {
      setDeEsta(null)
      return undefined
    }
    let vivo = true
    frequentFoods(6, slot)
      .then((items) => vivo && setDeEsta(items ?? []))
      .catch(() => vivo && setDeEsta(null))
    return () => {
      vivo = false
    }
  }, [slot, isToday])
  const [query, setQuery] = useState(queryInicial)
  const [results, setResults] = useState([])
  const gemelos = useMemo(() => gemelosDe(results), [results])
  // Si la búsqueda que corresponde a lo que hay escrito ya ha contestado. Sin
  // esto, los ~180 ms de rebote más lo que tarde la red se pintan iguales que
  // «no hay nada»: lista vacía y una oferta de crear el alimento debajo, que
  // es una respuesta —la equivocada— a una pregunta que aún no se ha hecho.
  const [searching, setSearching] = useState(false)
  const [chosen, setChosen] = useState(null)
  const [creating, setCreating] = useState(false)
  // Lo que devolvió la foto. Es una **propuesta** para el formulario, no un
  // alimento: sigue haciendo falta que alguien mire lo que hay escrito y le dé
  // a guardar, igual que si lo hubiera tecleado entero.
  const [label, setLabel] = useState(null)
  // Lo que devolvió el escáner: o el alimento que ya tenías, o una propuesta de
  // Open Food Facts, o el motivo por el que no hay ninguna de las dos.
  const [scan, setScan] = useState(null)
  // Por qué peldaño va la lectura: 'scan', 'label' o ninguno. Ya no distingue
  // dos disparadores —hay uno—, sino en qué punto de la escalada estás, que es
  // lo que la pantalla tendrá que contar cuando escale (paso siguiente).
  const [reading, setReading] = useState(null)
  // El frecuente que se está registrando, para apagar la fila mientras viaja.
  const [quick, setQuick] = useState(null)
  // El peldaño de en medio: el código se leyó, no lo conoce nadie, y hace falta
  // una segunda foto — de la tabla, que suele estar en otra cara del envase.
  // Lleva el motivo dentro porque «no está en ninguna base» y «no he podido
  // preguntar» piden frases distintas.
  const [escalating, setEscalating] = useState(null)
  // El código que la foto traía, decodificado y ya descartado como atajo.
  // Sobrevive a la escalada a propósito: acabes leyendo la tabla o tecleando el
  // alimento entero, guardarlo con su código es lo que hace que mañana el mismo
  // envase se resuelva en el peldaño gratis. Sin esto, escalar tiraba el único
  // dato que la foto sí había dado.
  const [barcode, setBarcode] = useState(null)
  // El alimento que la ficha pública acaba de meter en tu catálogo. Distinto de
  // `chosen` (lo elegiste en la lista) y de `scan.food` (ya era tuyo) porque la
  // pantalla lo cuenta distinto: éste no estaba y ahora sí.
  const [resolved, setResolved] = useState(null)
  // La foto no se pudo leer. Es el único rechazo que se arregla repitiéndola, y
  // por eso es el único que la ofrece.
  const [unreadable, setUnreadable] = useState(false)
  const latest = useRef(0)
  const field = useRef(null)

  // El cursor entra en la búsqueda al abrir: es lo siguiente que ibas a hacer
  // de todas formas, y es la primera capa de ahorro — la mayoría de las veces
  // el alimento ya está y no hace falta ni cámara ni formulario.
  useEffect(() => {
    field.current?.focus()
  }, [])

  useEffect(() => {
    if (chosen || creating) return
    const term = query.trim()
    const ticket = ++latest.current
    setSearching(true)
    const timer = setTimeout(async () => {
      const found = await searchFoods(term)
      // Una respuesta lenta de una búsqueda anterior no puede pisar la actual.
      if (ticket !== latest.current) return
      setResults(byOrigin(found))
      setSearching(false)
    }, 180)
    return () => clearTimeout(timer)
  }, [query, chosen, creating])

  // Un frecuente, registrado de un toque con la cantidad de siempre y en la
  // comida por la que has entrado —no en la que sueles usar para ese alimento:
  // aquí ya has dicho a dónde va, y contradecirte sería raro.
  async function quickAdd(item) {
    setQuick(item.food_id)
    try {
      await logFood({
        foodId: item.food_id,
        // Lo que repites en cucharadas vuelve en cucharadas: la entrada nueva
        // dice «2 cdas», igual que las que la hicieron frecuente.
        ...(item.measure
          ? { grams: null, measure: item.measure, quantity: item.measure_count }
          : { grams: item.grams }),
        mealSlot: slot,
        // Como la última vez: con hueso o sin él.
        withBone: Boolean(item.with_bone),
        // El día que la pantalla tiene en la cabecera, no el reloj del móvil.
        loggedAt: momentForDay(dayIso),
      })
      await onDone()
    } finally {
      setQuick(null)
    }
  }

  // El único disparador de cámara, y la escalada detrás de él.
  //
  // El usuario no elige tecnología. Antes había dos botones —«Código de barras»
  // y «Etiqueta»— que eran dos implementaciones de una sola intención, y la
  // elección la tenías que hacer tú sin saber cuál de las dos iba a funcionar
  // con el envase que tenías delante. Ahora se prueba el peldaño gratis y sólo
  // se sube al caro cuando el gratis ha fallado:
  //
  //   1. Código de barras, decodificado **en el móvil**. `BarcodeDetector` es
  //      nativo, así que no cuesta red, ni clave, ni cuota, ni un byte de
  //      bundle: la foto no sale de aquí, al servidor sólo viaja el número.
  //   2. La tabla nutricional leída con el modelo. Con cuota y con espera.
  //
  // Un fallo de red no puede dejarte mirando un botón que no hace nada: se
  // acaba abriendo el formulario, que es donde estabas antes de que el botón
  // existiera.
  //
  // En el APK la escalada es la misma, con la foto de la cámara de Android y el
  // código decodificado en ella con ML Kit. Hubo un escáner en vivo de Google
  // delante (2026-09-25 → 09-28) y se quitó: su pantalla no tiene obturador,
  // así que la tabla quedaba detrás de cerrarla, y en esos días no llegó al
  // servidor ni un código ni una lectura. Una foto sirve para los dos peldaños.
  //
  // `event` es el `change` del `input` en la web. En el APK no hay input: el
  // botón llama sin nada, y la foto la pide `takePhoto`.
  async function openCamera(event) {
    let file = null
    if (event) {
      file = take(event)
      if (!file) return
    }
    setEscalating(null)
    setBarcode(null)
    setResolved(null)

    if (!event) {
      file = await nativePhoto()
      if (!file) return
    }

    // Peldaño 1: el código. Sólo donde el navegador sabe decodificar — en un
    // Chrome de Android está, en un Safari no —, y si no sabe, la escalada
    // empieza un peldaño más arriba en vez de ofrecer un botón que no puede
    // funcionar.
    if (canScan()) {
      setReading('scan')
      setLabel(null)
      setCreating(false)
      try {
        const codes = await detectBarcodes(file)
        if (codes.length > 0) {
          await resolveCode(codes[0])
          return
        }
      } catch {
        // Ni red ni decodificador. La foto sigue siendo del envase, así que la
        // tabla puede estar en ella: se intenta, en vez de pedir otra igual.
      }
    }

    // Peldaño 2: la tabla. Se paga aquí, cuando lo gratis ya ha fallado —o
    // cuando no había peldaño gratis que probar.
    await readTable(file)
  }

  // Un código leído en la foto, hasta el final: `GET /foods/barcode/{ean}`, y si
  // la ficha pública sirve, `POST /foods` — la única puerta. Lanza si no hay
  // red, y quien llama intenta la tabla con la misma foto.
  async function resolveCode(code) {
    setBarcode(code)
    const found = await scanBarcode(code)
    // Con ficha utilizable se acabó: ni tabla, ni modelo, ni cuota.
    if (found?.food) {
      setReading(null)
      setScan(found)
      return
    }
    if (!found?.refusal) {
      // Y se guarda sin preguntar. Un formulario delante de esto sería
      // pedir una firma sin lectura: nadie corrige campo por campo una
      // ficha que no ha medido, y el código identifica el producto mejor
      // que cualquier nombre que uno teclee. Guardarlo es lo que convierte
      // «veinte fotos al día» en «veinte productos nuevos al día».
      //
      // Sin preguntar no significa inventando: un nutriente que la ficha
      // no trae viaja `null`, igual que si nadie lo hubiera tecleado.
      try {
        setResolved(await createFood(fromScan(found, code)))
      } catch {
        // Si el guardado no llega, no se pierde la lectura: el formulario
        // se abre con lo que la ficha traía y se guarda a mano.
        setScan(found)
        setCreating(true)
      } finally {
        setReading(null)
      }
      return
    }
    setReading(null)
    // El código se leyó y no sirve. Aquí **no** se lee la tabla de esta
    // misma foto: el código y la tabla están en caras distintas del
    // envase, así que esa foto casi nunca tiene tabla que leer y gastar
    // cuota en ella es pagar por un fallo seguro. Se pide otra, y se dice
    // por qué — un paso con motivo, no un menú por adelantado.
    // Tres motivos, tres frases: que nadie lo conozca, que no se haya
    // podido preguntar y que la ficha exista pero no sirva son cosas
    // distintas, y la de en medio no se arregla esperando.
    setEscalating(found.refusal)
  }

  // La foto de la cámara de Android. `null` si volviste sin hacerla, que no
  // es un error. Si la cámara falla de verdad, el formulario: un botón que no
  // hace nada no se distingue de uno roto.
  async function nativePhoto() {
    try {
      return await takePhoto()
    } catch {
      setReading(null)
      setEscalating(null)
      setUnreadable(false)
      setCreating(true)
      return null
    }
  }

  // La segunda foto: la de la tabla, ya con el código descartado.
  async function shootTable(event) {
    const file = event ? take(event) : await nativePhoto()
    if (file) readTable(file)
  }

  // La lectura cara. Un fallo aquí no puede dejarte mirando un botón que no
  // hace nada: se abre el formulario igual, en blanco, que es donde estabas
  // antes de que la cámara existiera.
  async function readTable(file) {
    setReading('label')
    setScan(null)
    setEscalating(null)
    setUnreadable(false)
    let read
    try {
      read = await readLabel(file)
    } catch (error) {
      // Un 503 es «el servidor no tiene esto configurado», que no es lo mismo
      // que «no he podido leer la etiqueta»: contarlo como lo segundo te deja
      // repitiendo la foto contra algo que no puede funcionar. Pasó de verdad,
      // el 2026-09-04, y costó una sesión de depuración.
      read = { refusal: error?.status === 503 ? 'off' : 'unreadable' }
    } finally {
      setReading(null)
    }

    // Cinco causas y cinco salidas. Tres de ellas **no** abren el formulario,
    // porque el formulario no es su salida: sin cuota o sin clave lo que hay
    // que hacer es dejar de ofrecer la cámara, y con una foto ilegible lo que
    // hay que ofrecer es repetirla.
    const parada = detiene(read)
    if (parada) {
      onBlocked(parada)
      return
    }
    if (read.refusal === 'unreadable') {
      setUnreadable(true)
      return
    }
    // Lo que queda —la columna equivocada, y la lectura que salió bien— sí
    // acaba en el formulario. Una en blanco, la otra rellena.
    setLabel(read)
    setCreating(true)
  }

  // Dar de alta un plato ocupa la pantalla entera, igual que dar de alta un
  // alimento: nombre, raciones, cómo se pesa y una lista de ingredientes no
  // caben en un hueco. Al guardar, el plato se registra en la comida por la
  // que entraste — que es a lo que habías venido.


  if (creating) {
    return (
      <NewFood
        name={label?.name || query.trim()}
        label={label}
        barcode={barcode}
        onCreated={(food) => {
          setCreating(false)
          setLabel(null)
          setChosen(food)
        }}
        onCancel={() => {
          setCreating(false)
          setLabel(null)
        }}
      />
    )
  }

  // El peldaño de en medio ocupa la pantalla: es una pregunta con dos salidas y
  // nada más que decidir mientras esté abierta.
  if (escalating || unreadable) {
    return (
      <Escalada
        reason={unreadable ? 'unreadable' : escalating}
        slot={slot}
        busy={Boolean(reading)}
        onShoot={shootTable}
        onType={() => {
          setEscalating(null)
          setUnreadable(false)
          setCreating(true)
        }}
        onCancel={onCancel}
      />
    )
  }

  // Los dos caminos que llegan al detalle sin pasar por un formulario: el que ya
  // era tuyo y el que la ficha pública acaba de guardar.
  const conocido = scan?.food ?? resolved
  const cerrarDetalle = () => {
    setChosen(null)
    setScan(null)
    setResolved(null)
  }

  const destino = slotLabel(slot)
  // Y el cursor vuelve al buscador: cambiar de comida cuesta un toque, no dos.
  function elegirComida(key) {
    setSlot(key)
    field.current?.focus()
  }
  const term = query.trim()
  // Lo que repites, con la cantidad de siempre. Sólo en el día en curso.
  //
  // El motivo original ya no existe: el toque fechaba con el reloj del móvil y
  // en un día pasado escribía en hoy, y eso lo arregla `momentForDay` — un
  // frecuente se fecharía ahora en el día que tienes en la cabecera, igual que
  // cualquier otra escritura. Lo que queda es una decisión de producto: si los
  // frecuentes deben aparecer también al rellenar un día pasado. Se mantiene
  // fuera hasta que se decida, no porque registraría mal.
  const frecuentes = isToday ? (deEsta ?? siempre) : []
  // Tus platos de esta comida: los que dicen que van en ella, o en cualquiera.
  const platosDeEsta = isToday
    ? platos.filter((d) => d.kind !== 'fuera' && (!slot || !d.slots?.length || d.slots.includes(slot)))
    : []

  // Un frecuente con otra cantidad: la hoja de cantidad necesita el alimento
  // entero (porciones, nutrientes), que el frecuente no trae.
  async function cambiarCantidad(item) {
    try {
      setChosen(await getFood(item.food_id))
    } catch {
      // Sin el alimento no hay hoja: el toque se queda en nada, sin romper.
    }
  }

  async function apuntarPlato(dish) {
    setQuick(`plato-${dish.id}`)
    try {
      await logDish(dish.id, { servings: 1, meal_slot: slot })
      await onDone()
    } finally {
      setQuick(null)
    }
  }

  return (
    <div
      className="food-screen"
      role="dialog"
      aria-modal="true"
      aria-label={`Añadir a ${destino.toLowerCase()}`}
    >
      {/* El destino ya viene resuelto por la comida desde la que has entrado,
          así que la cabecera lo afirma en vez de preguntarlo. */}
      <header className="food-screen-head">
        <p className="food-screen-title">
          <span className="food-screen-slot">{slot ? `${destino} · otra cosa` : 'Algo más'}</span>
          {previsto && slot === slotInicial && (
            <span className="food-screen-envez">en vez de {previsto}</span>
          )}
        </p>
        {onRecetas && (
          <button type="button" className="comida-plan" onClick={onRecetas}>
            Recetas
          </button>
        )}
        <button type="button" className="link-btn" onClick={onCancel}>
          Cancelar
        </button>
      </header>

      <div className="food-screen-body">
        {/* A qué comida va, cambiable sin salir (Marcador): la elegida en tinta. */}
        {/* Con la hoja de cantidad abierta se esconde: ella tiene su propio
            selector, y dos a la vez se pisarían. */}
        {!chosen && (
        <div className="add-comidas" role="group" aria-label="A qué comida">
          {MEAL_SLOTS.map((s) => (
            <button
              key={s.key}
              type="button"
              className="add-comida"
              aria-pressed={slot === s.key}
              aria-label={`Destino: ${s.label}`}
              onClick={() => elegirComida(s.key)}
            >
              {s.label}
            </button>
          ))}
          <button
            type="button"
            className="add-comida"
            aria-pressed={!slot}
            aria-label="Destino: Sin asignar"
            onClick={() => elegirComida(null)}
          >
            Sin asignar
          </button>
        </div>
        )}

        {/* Sin rótulo a la vista: el cursor ya está dentro y lo que se espera de
            un campo vacío al abrir esta pantalla no admite duda. El nombre sigue
            estando para quien navega a ciegas. */}
        <div className="field food-search-field">
          <input
            id="food-q"
            ref={field}
            aria-label="Buscar alimento"
            autoComplete="off"
            placeholder={onFrase ? 'Busca, o escribe qué comiste' : 'Buscar alimento'}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          {/* Dictar en vez de teclear, ya con esta comida elegida. */}
          {onVoice && (
            <button
              type="button"
              className="voz-boton"
              aria-label="Dictar"
              disabled={isKnownOffline()}
              onClick={onVoice}
            >
              <MicIcon />
            </button>
          )}
          {/* La cámara, dentro del buscador (comida simple): un disparador que
              escala solo del código a la etiqueta. Cuando no puede, el aviso va
              debajo, con la salida que queda. */}
          {labelReading && !block && (
            <Obturador
              id="food-photo"
              className={`food-search-camara${reading ? ' is-busy' : ''}`}
              name="Abrir la cámara"
              busy={Boolean(reading)}
              disabled={Boolean(reading)}
              onShoot={openCamera}
            >
              <CameraIcon />
            </Obturador>
          )}
        </div>
        {reading && (
          <p className="hint food-search-note">
            <Disparador leyendo>Leyendo…</Disparador>
          </p>
        )}

        {(results.length > 0 || term) && (
          <div className="card food-results-card">
            <ul className="food-results">
              {/* Una frase («lentejas y un filete») se apunta entera: la IA la
                  parte en alimentos y tú lo revisas antes de que entre. Una
                  palabra sola es una búsqueda, no una frase. */}
              {onFrase && term.split(/\s+/).length >= 2 && (
                <li>
                  <button type="button" className="food-frase" onClick={() => onFrase(term)}>
                    <span className="food-result-main">
                      <span className="food-result-name">Apuntar lo que has escrito</span>
                      <span className="food-result-meta">Lo separo en alimentos y calculo los gramos</span>
                    </span>
                    <span className="food-frase-chev" aria-hidden="true">
                      ›
                    </span>
                  </button>
                </li>
              )}
              {results.map((food) => (
                <li key={food.id}>
                  <button
                    type="button"
                    className="link-row food-result"
                    onClick={() => setChosen(food)}
                  >
                    <span className="food-result-main">
                      <span className="food-result-name">{food.name}</span>
                      {/* La procedencia va en **texto**, no en color. Se evaluó
                          un segundo tono para marcarla y se descartó: el color
                          de esta pantalla codifica progreso, y un dato importado
                          no es un progreso. Además el color solo nunca puede ser
                          el único canal. */}
                      <span className="food-result-meta">
                        {food.brand ? `${food.brand} · ` : ''}
                        {origen(food)}
                        {gemelos.has(food.id) && (
                          <>
                            {' · '}
                            <span className="food-result-kcal">
                              {formatMacro(food.kcal_100g)} kcal
                            </span>
                          </>
                        )}
                      </span>
                    </span>
                    <span className="food-result-protein">
                      {formatMacro(food.protein_100g)} P
                    </span>
                  </button>
                </li>
              ))}
              {/* Dar de alta lo que no está, dentro de la propia lista y como su
                  última fila: es el desenlace de esta búsqueda, no una
                  alternativa a la cámara. Como hermano del disparador se leería
                  como «o haz una foto, o tecléalo», que es justo la elección de
                  tecnología que este rediseño quita de en medio. */}
              {term && !searching && (
                <li>
                  <button
                    type="button"
                    className="link-row food-result food-create"
                    /* El nombre calculado arrastraría la submeta —«Crear «pan»
                       ninguno de éstos es el tuyo»—, que describe la fila y no
                       lo que el control hace. */
                    aria-label={`Crear «${term}»`}
                    onClick={() => setCreating(true)}
                  >
                    <span className="food-result-main">
                      <span className="food-result-name">Crear «{term}»</span>
                      <span className="food-result-meta">
                        {results.length === 0
                          ? 'ningún alimento se llama así'
                          : 'ninguno de éstos es el tuyo'}
                      </span>
                    </span>
                  </button>
                </li>
              )}
            </ul>
            {term && searching && <p className="hint food-search-note">Buscando…</p>}
          </div>
        )}

        {/* Lo que sueles comer en esta comida, una fila cada uno: el «+» lo
            apunta con tu cantidad, y la cantidad se toca para cambiarla. */}
        {frecuentes.length > 0 && (
          <section className="add-lista">
            <h3 className="add-lista-head" id="add-sueles">
              {slot ? `Lo que sueles ${VERBO[slot] ?? 'comer'}` : 'Lo de siempre'}
            </h3>
            <ul className="add-filas" aria-labelledby="add-sueles">
              {frecuentes.map((item) => (
                <li key={item.food_id} className="add-fila">
                  <span className="add-fila-nombre">{item.name}</span>
                  <button
                    type="button"
                    className="add-fila-cantidad"
                    aria-label={`Cambiar cantidad de ${item.name}`}
                    onClick={() => cambiarCantidad(item)}
                  >
                    {item.measure ? measureLabel(item.measure, item.measure_count) : formatAmount(item.grams)}
                  </button>
                  <button
                    type="button"
                    className="add-fila-mas"
                    aria-label={`Apuntar ${item.name}`}
                    disabled={quick !== null}
                    onClick={() => quickAdd(item)}
                  >
                    +
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        {platosDeEsta.length > 0 && (
          <section className="add-lista">
            <h3 className="add-lista-head" id="add-platos">
              {slot ? `Tus platos de ${destino.toLowerCase()}` : 'Tus platos'}
            </h3>
            <ul className="add-filas" aria-labelledby="add-platos">
              {platosDeEsta.map((dish) => (
                <li key={dish.id} className="add-fila">
                  <span className="add-fila-nombre">{dish.name}</span>
                  <span className="add-fila-cantidad is-fija">1 ración</span>
                  <button
                    type="button"
                    className="add-fila-mas"
                    aria-label={`Apuntar ${dish.name}`}
                    disabled={quick !== null}
                    onClick={() => apuntarPlato(dish)}
                  >
                    +
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        {/* La cámara cuando no puede: el aviso y la salida que queda. Lo
            normal —poder— ya está dentro del buscador. */}
        {block && (
          <Camara
            available={labelReading}
            block={block}
            busy={Boolean(reading)}
            onShoot={openCamera}
            onType={() => setCreating(true)}
            onExpired={() => onBlocked(null)}
          />
        )}
      </div>

      {/* El detalle es una **hoja** sobre esta pantalla, no otra pantalla.
          Es corto —una cantidad, un destino— y edita algo concreto, así que la
          regla de forma del rediseño lo manda a una hoja; y dejar el buscador
          detrás es lo que hace que cerrarla te devuelva a la lista en vez de al
          día, que es donde estabas.

          `conocido` cubre los dos caminos que llegan aquí sin pasar por un
          formulario: el que ya era tuyo y el que la ficha pública acaba de
          guardar. Los dos son la misma situación —producto identificado, sólo
          falta la cantidad—, así que se pintan igual. */}
      {(chosen || conocido) && (
        <div className="sheet-scrim" onClick={cerrarDetalle}>
          <div
            className="sheet"
            role="dialog"
            aria-modal="true"
            aria-label="Detalle del alimento"
            onClick={(e) => e.stopPropagation()}
          >
            <Amount
              food={chosen ?? conocido}
              initialSlot={slot}
              dayIso={dayIso}
              entries={entries}
              source={chosen ? null : scan?.food ? 'catalogo' : 'codigo'}
              onDone={onDone}
              onDayChanged={onDayChanged}
              onCancel={cerrarDetalle}
            />
          </div>
        </div>
      )}
    </div>
  )
}

// La tarjeta de la cámara, y las tres formas que toma cuando no puede leer.
//
// El principio: un control que no puede funcionar es peor que uno que no está,
// porque al pulsarlo no hay forma de saber por qué no ha pasado nada. De ahí que
// no haya una sola tarjeta apagada para todo, sino tres respuestas distintas a
// tres impedimentos distintos:
//
// - **Nada que impida** — la tarjeta de siempre.
// - **La cuota del minuto** — no vacía la pantalla: sólo apaga el botón y pone
//   la cuenta. Esperar es una salida real, y quitarla la escondería.
// - **La cuota del día, o la clave que falta** — la cámara se va. Ninguna de las
//   dos se arregla hoy, así que dejar el botón apagado sería dejar una promesa
//   que no se puede cumplir en la pantalla todo el día.
function Camara({ available, block, busy, onShoot, onType, onExpired }) {
  const left = useCountdown(block?.kind === 'minute' ? block.until : null, onExpired)

  if (!available || block?.kind === 'day' || block?.kind === 'off') {
    if (!block) return null
    return (
      <div className="card food-camera-card">
        <p className="food-label-warn food-camera-off" role="alert">
          {block.kind === 'day'
            ? 'Se han acabado las fotos de hoy. Tecléalo.'
            : 'La lectura de etiquetas no está configurada en el servidor.'}
        </p>
        {/* Sin botón de reintento: no hay nada que reintentar. La única salida
            que queda es la que siempre estuvo. */}
        <button type="button" className="secondary btn-full" onClick={onType}>
          Dar de alta a mano
        </button>
      </div>
    )
  }

  return (
    <div className="card food-camera-card">
      <div className="food-camera-head">
        <p className="food-camera-title">Foto del envase</p>
        <p className="hint food-camera-sub">Para productos envasados que no tengas todavía.</p>
      </div>
      {block?.kind === 'minute' && (
        <p className="food-label-warn food-camera-wait" role="alert">
          Demasiadas fotos seguidas. Espera un minuto, o tecléalo.
        </p>
      )}
      <Obturador
        id="food-photo"
        className={`btn-full food-camera-shoot${busy || left ? ' is-busy' : ''}`}
        name="Abrir la cámara"
        busy={busy}
        disabled={busy || Boolean(left)}
        onShoot={onShoot}
      >
        {left ? (
          <span className="food-camera-count">Espera {left} s</span>
        ) : (
          <Disparador leyendo={busy}>Abrir la cámara</Disparador>
        )}
      </Obturador>
    </div>
  )
}

// Los segundos que quedan de una espera, o `0` si no hay ninguna.
//
// Cuenta de verdad, un tick por segundo: un botón apagado sin decir hasta cuándo
// no se distingue de uno roto, y a los treinta segundos ya nadie sabe si sigue
// esperando o si la app se ha quedado colgada.
function useCountdown(until, onExpired) {
  const [left, setLeft] = useState(() => remaining(until))
  const done = useRef(onExpired)
  done.current = onExpired

  useEffect(() => {
    if (!until) {
      setLeft(0)
      return undefined
    }
    setLeft(remaining(until))
    const timer = setInterval(() => {
      const value = remaining(until)
      setLeft(value)
      // Al llegar a cero el bloqueo se levanta solo: la ventana corta se pasa
      // esperando, así que hacer volver a alguien a por el botón sería cobrarle
      // el minuto dos veces.
      if (value === 0) done.current?.()
    }, 1000)
    return () => clearInterval(timer)
  }, [until])

  return left
}

const remaining = (until) => (until ? Math.max(0, Math.ceil((until - Date.now()) / 1000)) : 0)

// ¿Este rechazo deja de ofrecer la cámara, y por cuánto?
//
// Los tres que la retiran tienen en común que repetir la foto no los arregla:
// la del minuto se pasa esperando, la del día no se pasa hasta mañana, y la
// clave que falta la pone quien administra el servidor. Decirle «inténtalo otra
// vez» a cualquiera de los tres es mandar a gastar una foto contra un fallo
// seguro — y en el caso de la cuota, además, gastar de lo que ya no hay.
function detiene(read) {
  if (read.refusal === 'off') return { kind: 'off' }
  if (read.refusal !== 'quota') return null
  if (read.quota_scope === 'day') return { kind: 'day' }
  return { kind: 'minute', until: Date.now() + MINUTE }
}

// Lo que dura la ventana corta de la cuota, del lado del modelo.
const MINUTE = 60_000

// Una ficha de la base pública, en lo que `POST /foods` espera.
//
// `??` y no `||`: un nutriente que vale 0 en la ficha es una medición —un agua
// con cero grasa—, y `||` lo convertiría en `null`, que dice lo contrario. Lo
// que sí sale `null` es lo que la ficha no trae, porque no se sabe.
function fromScan(found, code) {
  const n = found.nutrients ?? {}
  return {
    name: found.name,
    brand: found.brand || null,
    barcode: found.barcode ?? code ?? null,
    kcal_100g: n.kcal ?? null,
    protein_100g: n.protein ?? null,
    fat_100g: n.fat ?? null,
    carbs_100g: n.carbs ?? null,
    fiber_100g: n.fiber ?? null,
    // De dónde salen las cifras: las puso Open Food Facts, no tú.
    source_kind: 'off',
  }
}

// La foto de un `input[type=file]`, y el input limpio detrás.
//
// Sin limpiarlo, elegir la misma foto dos veces seguidas no dispara `change` y
// el botón parece roto la segunda vez.
function take(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  return file ?? null
}

// El peldaño de en medio de la escalada.
//
// Existe por una razón física: el código de barras y la tabla nutricional están
// en caras distintas del envase, así que la foto que resolvió —o no— el código
// casi nunca trae tabla que leer. Pedir otra no es un trámite: es lo único que
// puede contestar la pregunta, y se pide **después** de que lo gratis haya
// fallado, no en un menú por adelantado.
//
// Dos salidas y las dos válidas. «Teclearlo» no es rendirse: para un guiso de
// casa o una panadería es la vía normal, y aquí además es más rápida que otra
// foto.
function Escalada({ reason, slot, busy, onShoot, onType, onCancel }) {
  // Dos motivos para pedir otra foto, y no piden lo mismo. La escalada quiere
  // una foto **de otra cara del envase**; la lectura ilegible quiere la misma
  // foto mejor hecha. Un botón que dijera «Repetir» en los dos casos mandaría a
  // repetir la foto del código de barras, que ya sabemos que no sirve.
  const ilegible = reason === 'unreadable'
  const shoot = ilegible ? 'Repetir la foto' : 'Enfocar la tabla'
  return (
    <div
      className="food-screen"
      role="dialog"
      aria-modal="true"
      aria-label={`Añadir a ${slotLabel(slot).toLowerCase()}`}
    >
      <header className="food-screen-head">
        <p className="food-screen-title">
          <span className="card-eyebrow">Añadir a</span>
          <span className="food-screen-slot">{slotLabel(slot)}</span>
        </p>
        <button type="button" className="link-btn" onClick={onCancel}>
          Cancelar
        </button>
      </header>
      <div className="food-screen-body">
        <div className="card food-escalada">
          <p className="food-escalada-line" role="alert">
            {
              {
                offline: 'No he podido preguntar por ese código.',
                unusable: 'Los datos de ese código no me sirven.',
                unreadable: 'No he podido leer la etiqueta.',
              }[reason] ?? 'Ese código no está en ninguna base.'
            }
          </p>
          <p className="food-escalada-line">
            {ilegible
              ? 'Prueba otra vez, más cerca y con más luz.'
              : 'Acerca la foto a la tabla nutricional y la leo.'}
          </p>
          <div className="food-escalada-actions">
            <Obturador
              id="food-table"
              className={`set-action food-escalada-shoot${busy ? ' is-busy' : ''}`}
              name={shoot}
              disabled={busy}
              onShoot={onShoot}
            >
              <Disparador leyendo={busy}>{shoot}</Disparador>
            </Obturador>
            <button
              type="button"
              className="set-action secondary"
              onClick={onType}
              disabled={busy}
            >
              Teclearlo
            </button>
          </div>
        </div>
        <p className="hint food-screen-foot">
          {ilegible
            ? 'Sin reintento automático: repetir una foto igual cuesta lo mismo y falla igual.'
            : 'El paso caro entra aquí, cuando el gratis ya ha fallado.'}
        </p>
      </div>
    </div>
  )
}

// De dónde sale un alimento, dicho con palabras.
//
// «tu comida» —una receta guardada— todavía no existe: no hay tabla ni endpoint
// que la sostenga, así que no se nombra. Inventar la etiqueta antes que el dato
// sería prometer en pantalla algo que no se puede cumplir.
// Los resultados que comparten nombre y marca con otro de la lista. Son
// productos distintos —el catálogo trae recetas diferentes con el mismo nombre,
// 179 contra 134 kcal— y en la fila eran idénticos: sus kcal por 100 g los
// separan siempre. Sólo se dicen cuando hacen falta (2026-12-06).
export function gemelosDe(foods) {
  const clave = (f) => `${f.name.trim().toLowerCase()}\u0000${(f.brand ?? '').trim().toLowerCase()}`
  const cuantos = new Map()
  for (const f of foods) cuantos.set(clave(f), (cuantos.get(clave(f)) ?? 0) + 1)
  return new Set(foods.filter((f) => cuantos.get(clave(f)) > 1).map((f) => f.id))
}

function origen(food) {
  return food.is_mine ? 'tuyo' : 'base pública'
}

// Los resultados, agrupados por procedencia: primero lo tuyo, luego la base
// pública, y dentro de cada grupo el orden que ya trae el servidor (mejor
// coincidencia primero, `_rank` en `routers/foods.py`).
//
// Se agrupa aquí y no allí porque es una decisión de pantalla, no de búsqueda:
// el servidor sigue puntuando por lo bien que casa lo que escribiste, que es lo
// que decide **qué** treinta filas vuelven. Esto sólo decide en qué orden se
// leen. La consecuencia de esa frontera: un alimento tuyo que case mal puede
// quedarse fuera del corte del servidor y entonces no hay grupo que lo salve.
function byOrigin(foods) {
  return [...foods.filter((f) => f.is_mine), ...foods.filter((f) => !f.is_mine)]
}

// Cuánto, y a qué comida. La porción por defecto llega ya elegida cuando el
// alimento tiene una: registrar "una rebanada" no puede obligarte a pensar en
// gramos.
// Una cantidad tuya, dicha como la dirías: «2 × rebanada» si son raciones
// exactas del alimento, sus gramos si no. El diario sólo guarda gramos, así que
// la ración se deduce dividiendo; con decimales sueltos no lo es.
function usualChoice({ grams, times, measure = null, measure_count: count = null }, portions = []) {
  // Una medida casera se dice como se apuntó, aunque pese lo que una ración.
  if (measure) return { grams, times, portion: null, measure, count, label: measureLabel(measure, count) }
  for (const portion of portions ?? []) {
    const count = grams / portion.grams
    const whole = Math.round(count)
    if (whole >= 1 && Math.abs(count - whole) < 0.01) {
      return { grams, times, portion, measure: null, count: whole, label: `${whole} × ${portion.label}` }
    }
  }
  return { grams, times, portion: null, measure: null, count: null, label: formatAmount(grams) }
}

// Con qué cantidad se abre la hoja: la que más repites **en la unidad de tu
// última entrada**. Si la última fue en cucharadas, se abre en cucharadas
// aunque en gramos lo hayas apuntado más veces: volver a hacer lo de la última
// vez es lo probable (docs/medidas-caseras.md, pregunta 8).
function openingChoice(found) {
  const latest = found.find((u) => u.latest)
  if (!latest) return found[0]
  return found.find((u) => (u.measure ?? null) === (latest.measure ?? null)) ?? latest
}

function Amount({
  food: initialFood,
  initialSlot = null,
  dayIso,
  entries = [],
  source = null,
  onDone,
  onDayChanged,
  onCancel,
}) {
  // El alimento que se está registrando, que la corrección puede reescribir sin
  // salir de aquí: corriges las kcal y sigues con «cuánto», que es lo que
  // estabas haciendo cuando te diste cuenta de que estaban mal.
  const [food, setFood] = useState(initialFood)
  const [correcting, setCorrecting] = useState(false)
  const preset = food.portions?.find((p) => p.is_default) ?? null
  const [portionId, setPortionId] = useState(preset?.id ?? null)
  // Una medida casera («cda»), o `null` para gramos. Con ella, `quantity` es
  // cuántas, como con una ración.
  const [measure, setMeasure] = useState(null)
  const [quantity, setQuantity] = useState('1')
  const [grams, setGrams] = useState(preset ? '' : '100')
  // Ya contestado por el raíl del que vienes. Sigue siendo cambiable: la
  // pregunta desaparece, la libertad no.
  const [slot, setSlot] = useState(initialSlot ?? '')
  const [busy, setBusy] = useState(false)
  // Con hueso por defecto cuando el alimento lo lleva: lo que tienes en la mano
  // es la bandeja, y es lo que pesa la báscula.
  const hasBone = food.refuse_pct != null
  const [withBone, setWithBone] = useState(hasBone)
  const portion = food.portions?.find((p) => p.id === portionId) ?? null
  // Tus cantidades de este alimento. Llegan después de abrir la hoja —se piden
  // al abrirla, no en cada resultado de búsqueda—, así que sólo rellenan el
  // campo si todavía no has tocado nada: lo que llega tarde no pisa lo escrito.
  const [usual, setUsual] = useState([])
  const touched = useRef(false)
  const choices = usual.map((u) => usualChoice(u, food.portions))

  useEffect(() => {
    let alive = true
    ;(async () => {
      try {
        const found = (await usualAmounts(food.id)) ?? []
        if (!alive) return
        setUsual(found)
        if (found.length > 0 && !touched.current) apply(usualChoice(openingChoice(found), food.portions))
      } catch {
        // Sin red no hay memoria, y la hoja sigue como siempre.
      }
    })()
    return () => {
      alive = false
    }
    // Una vez por alimento: corregirlo en la hoja no cambia lo que comiste.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [food.id])

  function apply(choice) {
    if (choice.measure) {
      setPortionId(null)
      setMeasure(choice.measure)
      setQuantity(String(choice.count))
    } else if (choice.portion) {
      setMeasure(null)
      setPortionId(choice.portion.id)
      setQuantity(String(choice.count))
    } else {
      setMeasure(null)
      setPortionId(null)
      setGrams(String(choice.grams))
    }
  }

  function isCurrent(choice) {
    if (choice.measure) return measure === choice.measure && number(quantity) === choice.count
    if (choice.portion) return portionId === choice.portion.id && number(quantity) === choice.count
    return !portionId && !measure && number(grams) === choice.grams
  }

  // Cambiar a una medida empieza en una: «1 cda». Volver a gramos deja los que
  // hubiera escritos.
  function chooseUnit(value) {
    touched.current = true
    if (value === 'g') {
      setMeasure(null)
      return
    }
    setPortionId(null)
    setMeasure(value)
    setQuantity('1')
  }

  const number = (raw) => {
    const value = Number(String(raw).replace(',', '.'))
    return Number.isFinite(value) ? value : null
  }

  // El paso del stepper: de diez en diez para gramos, de uno en uno para
  // raciones. Media rebanada de pan existe; media unidad de «diez gramos» no
  // significa nada, y diez raciones de golpe tampoco.
  //
  // El suelo es lo que hay, no cero: bajar de cinco gramos a menos cinco no es
  // una cantidad más pequeña, es otra cosa.
  function step(delta) {
    touched.current = true
    // Las cucharadas, de media en media, y nunca por debajo de media.
    if (measure) {
      const next = Math.max(0.5, (number(quantity) ?? 1) + delta * 0.5)
      setQuantity(String(next))
      return
    }
    if (portionId) {
      const next = Math.max(1, (number(quantity) ?? 1) + delta)
      setQuantity(String(next))
      return
    }
    const current = number(grams) ?? 0
    const next = current + delta * 10
    if (next <= 0) return
    setGrams(String(next))
  }

  async function submit(event) {
    event.preventDefault()
    const written = number(grams)
    const counted = portionId || measure
    if (!counted && !(written > 0)) return
    setBusy(true)
    await logFood({
      foodId: food.id,
      // Gramos, porción o medida, nunca dos: son cantidades distintas y
      // adivinar cuál se quiso decir es como un diario se estropea en silencio.
      grams: counted ? null : written,
      portionId,
      measure,
      quantity: counted ? number(quantity) || 1 : 1,
      mealSlot: slot || null,
      // El día que estás mirando, no el que marca el móvil. Sin esto, lo que
      // apuntabas en un día pasado se guardaba en hoy: las kcal faltaban en la
      // pantalla que tenías delante y sobraban en otra que no.
      loggedAt: momentForDay(dayIso),
      withBone: bone.on,
    })
    await onDone()
  }

  // Decir a qué se refieren las kcal de un alimento tuyo. Se guarda en el
  // alimento —es un dato suyo, no de esta comida— y la hoja sigue donde estaba.
  async function setBasis(basis) {
    setBusy(true)
    try {
      setFood(await correctFood(food.id, { kcal_basis: basis }))
    } finally {
      setBusy(false)
    }
  }

  if (correcting) {
    return (
      <FoodEditor
        food={food}
        dayIso={dayIso}
        // Cuántas entradas de este alimento hay en el día que se está mirando.
        // Se cuenta aquí y no se pregunta al servidor: la pantalla ya tiene el
        // día cargado, y es exactamente el mismo conjunto que rehará
        // `recompute`.
        affected={entries.filter((e) => e.food_id === food.id).length}
        onSaved={async (saved, { recomputed = false } = {}) => {
          setFood(saved)
          setCorrecting(false)
          // Rehacer el día reescribe entradas que la pantalla ya tiene pintadas,
          // así que hay que volver a pedirlo o se queda enseñando lo viejo.
          if (recomputed) await onDayChanged?.()
        }}
        onCancel={() => setCorrecting(false)}
      />
    )
  }


  // Lo que se va a registrar, calculado a cada tecla. Con una ración elegida, la
  // cantidad son sus gramos por cuántas; sin ella, los gramos que escribes.
  const amount = measure
    ? gramsOfMeasure(measure, number(quantity) ?? 0)
    : number(portionId ? (portion?.grams ?? 0) * (number(quantity) ?? 0) : grams)
  const bone = {
    on: hasBone && withBone,
    edible: hasBone && withBone && food.kcal_basis === 'edible' ? edibleGrams(amount, food.refuse_pct) : null,
    // Sin saber a qué son las kcal no hay cifra honesta: la diferencia entre
    // las dos lecturas es justo el hueso.
    blocked: hasBone && withBone && food.kcal_basis === 'unknown',
  }
  const preview = bone.blocked ? null : previewNutrients(food, bone.edible ?? amount)

  return (
    <form className="sheet-body food-detail" onSubmit={submit}>
      <Asa />
      <header className="food-detail-head">
        <h2 className="food-detail-name">{food.name}</h2>
        <button type="button" className="link-btn" onClick={onCancel} disabled={busy}>
          Cerrar
        </button>
      </header>
      {/* Lo que rinde el alimento, antes de que decidas cuánto: es la cifra con
          la que se compara mentalmente todo lo demás. */}
      <p className="food-detail-per">
        {formatMacro(food.protein_100g)} P · {formatMacro(food.kcal_100g)} kcal / 100 g
      </p>
      <Procedencia source={source} />

      {/* Las raciones primero: registrar «una rebanada» no puede obligarte a
          pensar en gramos, y si el alimento trae una por defecto ya viene puesta. */}
      {food.portions?.length > 0 && (
        <div className="food-portions">
          {food.portions.map((p) => (
            <button
              type="button"
              key={p.id}
              className={`chip${portionId === p.id ? ' is-active' : ''}`}
              aria-pressed={portionId === p.id}
              onClick={() => {
                touched.current = true
                setMeasure(null)
                setPortionId(portionId === p.id ? null : p.id)
              }}
            >
              {p.label} · {formatAmount(p.grams)}
            </button>
          ))}
        </div>
      )}

      {/* Lo que tú repites, después de las raciones del alimento y antes del
          campo: son una respuesta a «cuánto», no una propiedad del alimento. */}
      {choices.length > 0 && (
        <div className="food-usual">
          <p className="food-usual-label">Tus cantidades</p>
          <div className="food-usual-chips">
            {choices.map((choice) => (
              <button
                type="button"
                key={choice.label}
                className={`chip${isCurrent(choice) ? ' is-active' : ''}`}
                aria-pressed={isCurrent(choice)}
                onClick={() => {
                  touched.current = true
                  apply(choice)
                }}
              >
                {choice.label} <span className="food-usual-times">· {choice.times === 1 ? '1 vez' : `${choice.times} veces`}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="field">
        <label htmlFor="food-qty">{portionId || measure ? 'Cuántas' : 'Cantidad'}</label>
        <div className="stepper">
          <button
            type="button"
            className="stepper-btn"
            aria-label={portionId ? 'Menos raciones' : 'Menos cantidad'}
            onClick={() => step(-1)}
          >
            −
          </button>
          <input
            id="food-qty"
            className="stepper-input"
            inputMode="decimal"
            value={portionId || measure ? quantity : grams}
            onChange={(e) => {
              touched.current = true
              if (portionId || measure) setQuantity(e.target.value)
              else setGrams(e.target.value)
            }}
          />
          <button
            type="button"
            className="stepper-btn"
            aria-label={portionId ? 'Más raciones' : 'Más cantidad'}
            onClick={() => step(1)}
          >
            +
          </button>
          {/* La unidad, junto a la cifra a la que da sentido. Con una ración
              del alimento elegida no hay unidad que escoger: ya son raciones. */}
          {!portionId && (
            <select
              className="food-unit"
              aria-label="Unidad"
              value={measure ?? 'g'}
              onChange={(e) => chooseUnit(e.target.value)}
            >
              <option value="g">g</option>
              {MEASURE_KEYS.map((key) => (
                <option key={key} value={key}>
                  {key}
                </option>
              ))}
            </select>
          )}
        </div>
        {/* Lo que pesa la medida según la tabla: aproximado, y se dice. */}
        {measure && <p className="hint food-unit-grams">≈ {formatAmount(amount)}</p>}
      </div>

      {/* Debajo de la cantidad, porque habla de ella: cuánto de lo que pesas se
          come. Sólo en alimentos con hueso. */}
      {hasBone && (
        <BoneNote
          food={food}
          amount={amount}
          bone={bone}
          busy={busy}
          onToggle={() => setWithBone(!withBone)}
          onBasis={setBasis}
        />
      )}

      {/* Los macros de **esta** cantidad, no los del alimento. La proteína en
          acento porque es la que la pantalla persigue; las otras tres en tinta,
          que el color de esta app codifica progreso y no categoría. */}
      <div className="card food-detail-macros">
        {DETAIL_ROWS.map((row) => (
          <p className={`food-detail-row${row.key === 'protein' ? ' is-lead' : ''}`} key={row.key}>
            <span className="food-detail-label">{row.label}</span>
            <span className="food-detail-value">
              {formatMacro(preview?.[row.key], { decimals: row.decimals })} g
            </span>
          </p>
        ))}
        <p className="food-detail-row food-detail-total">
          <span className="food-detail-label">Total</span>
          <span className="food-detail-value">{formatMacro(preview?.kcal)} kcal</span>
        </p>
      </div>

      <div className="food-detail-slot">
        <span className="hint">Se añade a</span>
        <div className="food-slots">
          {MEAL_SLOTS.map((s) => (
            <button
              type="button"
              key={s.key}
              className={`chip${slot === s.key ? ' is-active' : ''}`}
              aria-pressed={slot === s.key}
              onClick={() => setSlot(slot === s.key ? '' : s.key)}
            >
              {s.label}
            </button>
          ))}
          <button
            type="button"
            className={`chip${slot === '' ? ' is-active' : ''}`}
            aria-pressed={slot === ''}
            onClick={() => setSlot('')}
          >
            Sin asignar
          </button>
        </div>
      </div>

      {/* La cantidad dentro del botón: sin ella hay que mirar arriba para saber
          qué se está a punto de hacer, y el pulgar ya está abajo. */}
      <button type="submit" className="primary btn-full" disabled={busy || !preview}>
        Añadir {measure ? measureLabel(measure, number(quantity) ?? 0) : formatAmount(amount)} ·{' '}
        {formatMacro(preview?.protein)} P
      </button>

      {/* Corregir es un acto raro y registrar es el de cada comida, así que no
          compite con el botón: enlace, al pie, y sólo donde funcionaría — el
          catálogo compartido no es tuyo para corregirlo. */}
      {food.is_mine && (
        <button
          type="button"
          className="link-btn food-detail-correct"
          onClick={() => setCorrecting(true)}
          disabled={busy}
        >
          Corregir este alimento
        </button>
      )}

      {/* Las ideas de recetas vivían aquí, y desde aquí se planificaba. Desde
          el 17 oct salen en Plan → «Cambiar este plato»: planificar es de Plan. */}
    </form>
  )
}

// El hueso de lo que se va a registrar: si se pesa con él, cuánto se come, y
// —cuando hace falta— a qué se refieren las kcal de la etiqueta.
//
// Tres casos, según `kcal_basis`:
//   edible   — «300 g con hueso → 210 g comestibles»: los números salen de ahí.
//   as_sold  — la etiqueta ya cuenta el hueso; se calcula con lo pesado.
//   unknown  — se pregunta, y no se deja añadir hasta tener respuesta.
// Nadie lo supone a partir del número de la etiqueta: lo dice quien dio de alta
// el alimento. La base del catálogo no se discute: CIQUAL es comestible.
function BoneNote({ food, amount, bone, busy, onToggle, onBasis }) {
  const typical = food.refuse_source === 'referencia' ? 'típico' : 'medido'
  const canAnswer = food.is_mine && food.kcal_basis === 'unknown'
  return (
    <div className="food-bone">
      <button
        type="button"
        className={`chip${bone.on ? ' is-active' : ''}`}
        aria-pressed={bone.on}
        onClick={onToggle}
        disabled={busy}
      >
        Pesado con hueso
      </button>
      {bone.on && bone.edible != null && (
        <p className="hint food-bone-note">
          {formatAmount(amount)} con hueso → {formatAmount(bone.edible)} comestibles ·{' '}
          {formatMacro(food.refuse_pct)} % de hueso, {typical}
        </p>
      )}
      {bone.on && food.kcal_basis === 'as_sold' && (
        <p className="hint food-bone-note">
          Las kcal de la etiqueta ya cuentan el hueso: se calcula con lo que pesas.
        </p>
      )}
      {bone.on && canAnswer && (
        <div className="food-bone-basis">
          <p className="hint">{BASIS_QUESTION}</p>
          <div className="food-slots">
            {BASIS_OPTIONS.map((option) => (
              <button
                type="button"
                key={option.key}
                className={`chip${food.kcal_basis === option.key ? ' is-active' : ''}`}
                aria-pressed={food.kcal_basis === option.key}
                onClick={() => onBasis(option.key)}
                disabled={busy}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

// La pregunta que decide la cuenta de un alimento con hueso, y sus respuestas.
// Una etiqueta de 190 kcal por 100 g en una bandeja de muslos puede ser de la
// bandeja (1 kg = 1.900 kcal) o de la carne limpia (700 g = 1.330 kcal), y no lo
// dice. Antes se suponía comparando la cifra con una tabla; ahora se pregunta,
// en palabras de quien tiene la bandeja en la mano.
const BASIS_QUESTION = '¿Las kcal de la etiqueta cuentan el hueso?'
const BASIS_OPTIONS = [
  { key: 'edible', label: 'No, son solo de la carne' },
  { key: 'as_sold', label: 'Sí, son de la pieza entera' },
]

const pctNumber = (raw) => {
  const text = String(raw ?? '').trim()
  const value = Number(text.replace(',', '.'))
  return text === '' || !Number.isFinite(value) ? null : value
}
const pctText = (value) => (value == null ? '' : String(value).replace('.', ','))

// ¿Se puede guardar lo que dice el hueso? Con hueso hay que contestar la
// pregunta, y si las kcal son de la carne hace falta el % para descontarlo.
function boneProblem({ on, pct, basis }) {
  if (!on) return null
  if (!basis) return 'Contéstalo para poder guardar.'
  const n = pctNumber(pct)
  if (basis === 'edible' && n == null) return 'Falta el % de hueso para descontarlo.'
  if (n != null && !(n > 0 && n < 100)) return 'El % de hueso va entre 0 y 100.'
  return null
}

// «Lleva hueso», en el alta y en la corrección: los mismos controles en los dos
// sitios, porque es el mismo dato. Controlado por quien lo usa. `strict` dice
// si lo que falta bloquea el guardado; sólo entonces se avisa.
function BoneFields({ id, value, onChange, disabled, strict = true }) {
  const problem = strict ? boneProblem(value) : null
  return (
    <div className="food-bone food-bone-fields">
      <button
        type="button"
        className={`chip${value.on ? ' is-active' : ''}`}
        aria-pressed={value.on}
        onClick={() => onChange({ on: !value.on })}
        disabled={disabled}
      >
        Lleva hueso
      </button>
      {value.on && (
        <div className="food-bone-basis">
          <p className="hint">{BASIS_QUESTION}</p>
          <div className="food-slots">
            {BASIS_OPTIONS.map((option) => (
              <button
                type="button"
                key={option.key}
                className={`chip${value.basis === option.key ? ' is-active' : ''}`}
                aria-pressed={value.basis === option.key}
                onClick={() => onChange({ basis: option.key })}
                disabled={disabled}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>
      )}
      {/* El % sólo cuando se usa: con las kcal de la pieza entera se calcula
          con lo que pesas y el hueso no entra en la cuenta. */}
      {value.on && value.basis === 'edible' && (
        <div className="field food-bone-pct">
          <label htmlFor={`${id}-refuse`}>% de hueso</label>
          <input
            id={`${id}-refuse`}
            inputMode="decimal"
            placeholder="—"
            value={value.pct}
            onChange={(e) => onChange({ pct: e.target.value })}
            disabled={disabled}
          />
        </div>
      )}
      {problem && <p className="hint food-bone-note">{problem}</p>}
    </div>
  )
}

// Las cuatro filas de macros de la hoja de detalle, en el orden en que se leen.
const DETAIL_ROWS = [
  { key: 'protein', label: 'Proteína', decimals: 1 },
  { key: 'carbs', label: 'Hidratos', decimals: 1 },
  { key: 'fat', label: 'Grasa', decimals: 1 },
  { key: 'fiber', label: 'Fibra', decimals: 1 },
]

// De dónde ha salido este alimento, contado **después** de resolverlo.
//
// El orden importa: un menú por adelantado —«¿escaneo o leo la etiqueta?»— te
// hace elegir una tecnología antes de saber cuál funciona. Contarlo después es
// una explicación, no una pregunta, y es lo que deja que el peldaño barato pase
// desapercibido cuando acierta.
//
// Sólo aparece cuando la cámara ha hecho algo. Si has elegido el alimento en la
// lista no hay nada que contar: ya sabes de dónde salió, lo has tocado tú.
function Procedencia({ source }) {
  if (source === 'catalogo') {
    return (
      <p className="hint food-source">
        Leído del código de barras. Ya lo tenías en tus alimentos.
      </p>
    )
  }
  if (source !== 'codigo') return null
  return (
    <>
      <p className="hint food-source">Leído del código de barras. No ha hecho falta la tabla.</p>
      <p className="hint food-source">Se guarda en tus alimentos, con su código.</p>
    </>
  )
}

// El control que hace la foto, en cada sitio con lo que allí la hace.
//
// En la web, un `label` y no un botón, porque lo que abre la cámara es el
// `input`: envolverlo es la única forma de que el disparador tenga el aspecto de
// un control y siga siendo el control real. `capture` pide la trasera del
// móvil; en un ordenador el navegador lo ignora y ofrece un fichero, que para
// probar va igual de bien.
//
// En el APK no hay `input` que envolver: la cámara la abre el plugin
// (`platform/camera.js`, `platform/scanner.js`), así que es un botón y llama
// a `onShoot` sin evento.
//
// `name` fijo en los dos: el texto visible pasa a «Leyendo…» o a la cuenta
// mientras tanto, y sin esto el nombre del control se iría con él.
function Obturador({ id, className, name, busy, disabled, onShoot, children }) {
  if (usesNativeCamera()) {
    return (
      <button
        type="button"
        className={className}
        aria-label={name}
        aria-busy={busy ? true : undefined}
        disabled={disabled}
        onClick={() => onShoot()}
      >
        {children}
      </button>
    )
  }
  return (
    <label className={className} htmlFor={id} aria-busy={busy ? true : undefined}>
      {children}
      <input
        id={id}
        type="file"
        accept="image/*"
        capture="environment"
        aria-label={name}
        disabled={disabled}
        onChange={onShoot}
      />
    </label>
  )
}

// Lo que pone dentro de una cámara: su nombre, o que está leyendo.
//
// El punto es el mismo `.pending-dot` que ya lleva una serie encolada, y por la
// misma razón: una lectura puede tardar hasta veintiséis segundos —dos intentos
// de doce, más la espera de en medio (`backend/app/gemini.py`)—, y un texto
// quieto durante veintiséis segundos no se distingue de una pantalla colgada.
function Disparador({ leyendo, children }) {
  if (!leyendo) return children
  return (
    <>
      Leyendo…
      <span className="pending-dot" />
    </>
  )
}

// Qué contar del escaneo, encima del formulario.
//
// Ya casi nunca se pinta. Los rechazos del código —desconocido, sin red, ficha
// inservible— dejaron de acabar en un formulario cuando la escalada se llevó
// esos tres casos a su propio peldaño, que además ofrece volver a intentarlo
// con una foto de la tabla. Aquí sólo queda el camino que la escalada no
// cubre: la ficha llegó bien y el guardado automático no pudo escribirla, así
// que se abre el formulario con lo que traía.
//
// Lo que sí sigue haciendo falta decir es de qué unidad salen los números y si
// no cuadran entre sí, porque eso viaja con la ficha buena.
function ScanNote({ scan }) {
  return (
    <>
      {scan.per === '100ml' && (
        <p className="food-label-warn" role="alert">
          Los números son por 100 ml, no por 100 g. Los guardo tal cual.
        </p>
      )}
      <MismatchNote mismatch={scan.mismatch} />
    </>
  )
}

// Cuando las kcal y los macros de la misma etiqueta no dan lo mismo.
//
// Es la única defensa contra un dígito mal leído. Una cifra sin fila que la
// respalde se cae, una columna equivocada se rechaza y un macro absurdo se
// tira — pero `Proteínas 3,8 g` leído como `8,8` tiene su fila, es plausible y
// viene de la columna correcta: pasa todo. Lo delata que las cifras de una
// etiqueta no son independientes.
//
// Avisa y no rechaza: el producto puede llevar polioles, o la etiqueta
// redondear raro. Lo que hace falta no es impedir el guardado, es que mirar el
// bote deje de ser opcional — y para eso hay que decir **qué** no cuadra, no
// que algo no cuadra.
function MismatchNote({ mismatch }) {
  if (!mismatch) return null
  return (
    <p className="food-label-warn">
      Las cifras no cuadran: pone {formatMacro(mismatch.declared)} kcal, pero los macros suman{' '}
      {formatMacro(mismatch.computed)}. Comprueba la etiqueta.
    </p>
  )
}

// Qué contar de la lectura, encima del formulario.
//
// Las tres salidas de la cámara acaban en este mismo formulario y sólo cambian
// en cuánto viene puesto, así que lo único que las distingue es esta línea. Sin
// ella, «lo he leído todo» y «no he leído nada» se ven igual: campos con texto o
// campos sin él, que es exactamente lo que ves cuando tecleas.
// Lo que el modelo dice haber transcrito, a un toque.
//
// Existe porque un veredicto no contesta a «¿qué ha leído?». Con las filas
// delante se ve de un vistazo si leyó bien y el backend descartó las cifras, o
// si leyó mal desde el principio — y son dos problemas distintos, con dos
// arreglos distintos, que sin esto se ven exactamente igual.
//
// Plegado, porque cuando la lectura sale bien es ruido: la información que
// hace falta ya está en los siete campos.
// Lo que el modelo dice haber transcrito, a un toque.
//
// Existe porque un veredicto no contesta a «¿qué ha leído?». Con las filas
// delante se ve de un vistazo si leyó bien y el backend descartó las cifras, o
// si leyó mal desde el principio — dos problemas distintos, con dos arreglos
// distintos, que sin esto se ven exactamente igual.
//
// Plegada por defecto: cuando la lectura sale bien es ruido, porque lo que hace
// falta ya está en los campos. Y cuando sale mal, está a un toque.
function Transcripcion({ rows }) {
  const [open, setOpen] = useState(false)
  return (
    <section className="food-transcript">
      <p className="food-transcript-head">
        <span className="card-eyebrow">Lo que transcribí</span>
        <button type="button" className="link-btn" onClick={() => setOpen(!open)}>
          {open ? 'Ocultar' : 'Ver'}
        </button>
      </p>
      {open && (
        <div className="card food-transcript-rows">
          {rows.map((row, index) => (
            <p className={`food-transcript-row${backsAField(row) ? '' : ' is-aside'}`} key={index}>
              {row}
            </p>
          ))}
        </div>
      )}
    </section>
  )
}

// Las palabras con las que el backend reconoce la fila de un nutriente
// (`ROW_WORDS`, en `app/label.py`). Aquí sólo deciden **opacidad**: una fila que
// no respalda ningún campo —«de las cuales saturadas»— se lee más apagada para
// que las que sí sostienen una cifra salten a la vista.
//
// Que esta lista se separe de la del backend no rompe nada: allí decide si una
// cifra se guarda, aquí sólo cuánta tinta lleva un renglón.
const ROW_WORDS = /kcal|energ|calor|protein|grasa|lipid|hidrato|carbohidrat|glucid|fibra/i

function backsAField(row) {
  const folded = String(row).normalize('NFD').replace(/[\u0300-\u036f]/g, '')
  // «de las cuales …» es siempre un desglose de la fila de arriba, nunca la
  // fila que respalda un campo.
  if (/de (las |los )?cual/i.test(folded)) return false
  return ROW_WORDS.test(folded)
}

function LabelNote({ label }) {
  if (label.refusal === 'column') {
    // Sin cabecera no es que la columna fuera mala: es que no se leyó, y
    // decirlo con unas comillas vacías —«Esa columna es «», no por 100 g»— no
    // significa nada. Son dos fallos distintos y piden dos frases distintas.
    return (
      <p className="food-label-warn">
        {label.refused_column
          ? `Esa columna es «${label.refused_column}», no por 100 g. No me sirve: tecléalo.`
          : 'No he encontrado la cabecera de la tabla. Tecléalo.'}
      </p>
    )
  }
  // Aquí ya no llegan ni `unreadable`, ni `off`, ni `quota`. Los tres dejaron de
  // acabar en un formulario cuando cada rechazo se ganó su propia salida: la
  // foto ilegible ofrece repetirse, y las otras dos retiran la cámara en vez de
  // abrir un formulario que nadie ha pedido. Lo que queda aquí es lo que sí es
  // un alta: la columna equivocada —en blanco— y la lectura que salió bien.

  // Una lectura de la que no sale ninguna cifra no es una lectura buena, por
  // mucho que la llamada haya ido bien. Visto en producción el 2026-09-04: el
  // servidor devolvió 200, la pantalla abrió siete campos vacíos y lo único
  // escrito era un «Leído de …» en gris. Ni datos ni explicación — que es peor
  // que un error, porque un error al menos se entiende.
  const anyRead = Object.values(label.nutrients ?? {}).some((value) => value != null)
  if (!anyRead) {
    return (
      <p className="food-label-warn" role="alert">
        No he sacado ninguna cifra de la foto. Tecléalas.
      </p>
    )
  }

  // De dónde salen las cifras, en su propio bloque y antes que los campos.
  //
  // Una cifra que no dice de dónde viene no se puede confirmar, sólo firmar en
  // blanco. Así que el bloque contesta a las tres preguntas por orden: **cuántas**
  // cifras salieron de las cinco, **de qué columna**, y **qué se hizo con ellas**.
  const kept = Object.values(label.nutrients ?? {}).filter((v) => v != null).length
  const dropped = droppedNote(label.dropped)
  return (
    <div className="card food-origin">
      <p className="food-origin-head">
        <span className="card-eyebrow">Procedencia</span>
        <span className="food-origin-count">{kept} de 5 cifras</span>
      </p>
      {label.column_header && (
        <p className="food-origin-column">Leído de «{label.column_header}»</p>
      )}
      {/* «sin conversión» no es un adorno: es la afirmación de que nadie ha
          multiplicado nada por un factor que no estaba impreso. */}
      <p className="food-origin-how">
        columna única · {label.per === '100ml' ? 'por 100 ml' : 'sin conversión'}
      </p>
      {/* En tinta y no en `--muted`, y no en `--danger`: no es un error, es lo
          que pasó. Un hueco sin explicar se lee como «la etiqueta no lo
          declara», que aquí es justo lo contrario. `role="alert"` porque
          aparecen al llegar a la pantalla y hay que oírlos, no buscarlos. */}
      {label.per === '100ml' && (
        <p className="food-label-warn" role="alert">
          Los números son por 100 ml, no por 100 g. Los guardo tal cual.
        </p>
      )}
      {dropped && (
        <p className="food-label-warn" role="alert">
          {dropped}
        </p>
      )}
      <MismatchNote mismatch={label.mismatch} />
    </div>
  )
}

// Lo leído de la foto, en las cadenas que el formulario sabe pintar.
//
// `null` se convierte en cadena vacía y no en '0' — es la misma distinción de
// siempre, aquí en su forma más peligrosa: un 0 puesto por la cámara en un
// campo que nadie va a repasar es un dato inventado que ya nadie desmiente.
// Coma decimal porque es la que vas a leer en la etiqueta y la que espera
// `number()` al guardar.
function fromNutrients(read) {
  const empty = { kcal: '', protein: '', fat: '', carbs: '', fiber: '' }
  if (!read) return empty
  return Object.fromEntries(
    Object.keys(empty).map((key) => [
      key,
      read[key] == null ? '' : String(read[key]).replace('.', ','),
    ]),
  )
}

// Corregir un alimento tuyo: las cifras, el código y las raciones.
//
// La otra cara de `NewFood`, y se parece a ella a propósito — mismos campos, en
// el mismo orden, con los mismos rótulos. Es el mismo objeto: que el alta y la
// corrección se lean distinto es cómo se acaba dudando de si son la misma cosa.
//
// Sólo lo tuyo. Una fila del catálogo compartido es una medición de todos, el
// servidor la rechaza con un 403, y `is_mine` es lo que deja no ofrecer siquiera
// la puerta: un control que no puede funcionar es peor que uno que no está.
//
// Nada de lo aquí escrito toca el diario. Las entradas congelaron sus números
// al escribirse, que es exactamente para lo que los congelaron: una etiqueta
// que leíste mal en marzo no puede reescribir lo que sumaba febrero.
function FoodEditor({ food, dayIso, affected = 0, onSaved, onCancel }) {
  const [name, setName] = useState(food.name)
  const [brand, setBrand] = useState(food.brand ?? '')
  const [barcode, setBarcode] = useState(food.barcode ?? '')
  const [values, setValues] = useState(() => ({
    kcal: food.kcal_100g ?? '',
    protein: food.protein_100g ?? '',
    fat: food.fat_100g ?? '',
    carbs: food.carbs_100g ?? '',
    fiber: food.fiber_100g ?? '',
  }))
  const [portions, setPortions] = useState(() =>
    (food.portions ?? []).map((p) => ({
      label: p.label,
      grams: String(p.grams),
      is_default: p.is_default,
    })),
  )
  const [busy, setBusy] = useState(false)
  // El hueso tal como está, para mandar sólo lo que cambie. Un alimento cuya
  // pregunta nadie contestó sale con «Lleva hueso» y sin respuesta elegida.
  const boneAtStart = {
    on: food.refuse_pct != null,
    pct: pctText(food.refuse_pct),
    basis: ['edible', 'as_sold'].includes(food.kcal_basis) ? food.kcal_basis : null,
  }
  const [bone, setBone] = useState(boneAtStart)
  const boneTouched =
    bone.on !== boneAtStart.on ||
    bone.basis !== boneAtStart.basis ||
    pctNumber(bone.pct) !== pctNumber(boneAtStart.pct)
  // Sólo bloquea si lo has tocado: corregir la proteína de unos muslos no puede
  // exigir contestar lo del hueso. Lo sin contestar se pregunta al registrar.
  const boneBlocked = boneTouched && boneProblem(bone) != null
  // Lo guardado, esperando a que se decida qué hacer con lo que ya hay escrito
  // en el diario de este día. `null` mientras no haya nada que decidir.
  const [pending, setPending] = useState(null)
  // Si el intento de rehacer el día no llegó. El alimento ya está corregido —
  // eso no se deshace—, y lo que queda es volver a intentarlo o dejarlo.
  const [failed, setFailed] = useState(false)

  const number = (raw) => {
    const value = Number(String(raw).replace(',', '.'))
    return String(raw).trim() === '' || !Number.isFinite(value) ? null : value
  }

  const setPortion = (index, patch) =>
    setPortions(portions.map((p, i) => (i === index ? { ...p, ...patch } : p)))

  // Una sola por defecto: marcar otra desmarca la anterior, aquí y no en el
  // servidor, para que la pantalla no enseñe dos mientras decide.
  const makeDefault = (index) =>
    setPortions(portions.map((p, i) => ({ ...p, is_default: i === index })))

  async function submit(event) {
    event.preventDefault()
    if (!name.trim() || boneBlocked) return
    setBusy(true)
    const boneFields = {}
    if (boneTouched) {
      if (!bone.on) {
        boneFields.refuse_pct = 0
      } else {
        boneFields.kcal_basis = bone.basis
        // Vaciar el % lo devuelve a la tabla (`null`); un % distinto es tuyo.
        if (pctNumber(bone.pct) !== pctNumber(boneAtStart.pct) || !boneAtStart.on) {
          boneFields.refuse_pct = pctNumber(bone.pct)
        }
      }
    }
    const saved = await correctFood(food.id, {
      ...boneFields,
      name: name.trim(),
      brand: brand.trim() || null,
      barcode: barcode.trim() || null,
      kcal_100g: number(values.kcal),
      protein_100g: number(values.protein),
      fat_100g: number(values.fat),
      carbs_100g: number(values.carbs),
      fiber_100g: number(values.fiber),
      // La lista entera sustituye a la anterior, que es como el servidor la
      // recibe. Las que se quedaron sin nombre o sin gramos no se mandan: una
      // fila a medio escribir no es una ración.
      portions: portions
        .filter((p) => p.label.trim() && number(p.grams) !== null)
        .map((p) => ({
          label: p.label.trim(),
          grams: number(p.grams),
          is_default: p.is_default,
        })),
    })
    // El congelado sigue siendo la regla: si no hay nada de este alimento en el
    // día que se está mirando, no hay nada que preguntar y esto se comporta
    // como siempre.
    // Un provisional ya lo rehízo el servidor entero (`PATCH`, `recomputed`):
    // no queda nada que preguntar.
    if (affected > 0 && !food.needs_review) {
      setPending(saved)
      setBusy(false)
      return
    }
    onSaved(saved)
  }

  async function recompute() {
    setBusy(true)
    try {
      await recomputeFoodDay(food.id, dayIso)
    } catch {
      // Sin esto, un fallo de red dejaba «Actualizar» desactivado para siempre
      // y sin decir por qué: la corrección ya está guardada, así que lo único
      // que se ha perdido es rehacer el día, y se puede volver a intentar.
      setFailed(true)
      setBusy(false)
      return
    }
    await onSaved(pending, { recomputed: true })
  }

  // Guardado, y con algo de este alimento en el día que se está mirando. La
  // oferta sustituye al formulario en vez de colgarse debajo: lo que hay que
  // decidir ahora es una cosa y sólo una, y el formulario ya no responde a
  // ninguna pregunta abierta.
  if (pending) {
    return (
      <div className="card card-compose food-edit food-recompute">
        <p className="food-editor-name">Corregido.</p>
        <p className="hint">
          {affected === 1
            ? '1 entrada de este día usa las cifras antiguas.'
            : `${affected} entradas de este día usan las cifras antiguas.`}
        </p>
        {failed && (
          <p className="hint food-recompute-failed">
            No se ha podido actualizar. El alimento sí quedó corregido.
          </p>
        )}
        <div className="food-editor-actions">
          <button type="button" className="primary" onClick={recompute} disabled={busy}>
            {failed ? 'Reintentar' : 'Actualizar'}
          </button>
          <button
            type="button"
            className="link-btn"
            onClick={() => onSaved(pending)}
            disabled={busy}
          >
            Dejarlo como está
          </button>
        </div>
      </div>
    )
  }

  return (
    <form className="card card-compose food-edit" onSubmit={submit}>
      <div className="field">
        <label htmlFor="edit-name">Nombre</label>
        <input id="edit-name" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="edit-brand">Marca</label>
        <input
          id="edit-brand"
          autoComplete="off"
          value={brand}
          onChange={(e) => setBrand(e.target.value)}
        />
      </div>
      {EDIT_FIELDS.map((field) => (
        <div className="field" key={field.key}>
          <label htmlFor={`edit-${field.key}`}>{field.label}</label>
          <input
            id={`edit-${field.key}`}
            inputMode="decimal"
            value={values[field.key]}
            onChange={(e) => setValues({ ...values, [field.key]: e.target.value })}
          />
        </div>
      ))}
      <div className="field">
        <label htmlFor="edit-barcode">Código de barras</label>
        <input
          id="edit-barcode"
          inputMode="numeric"
          autoComplete="off"
          value={barcode}
          onChange={(e) => setBarcode(e.target.value)}
        />
      </div>

      <BoneFields
        id="edit"
        value={bone}
        strict={boneTouched}
        onChange={(patch) => setBone({ ...bone, ...patch })}
        disabled={busy}
      />

      {/* Las raciones son lo que hace que registrar «dos rebanadas» no te
          obligue a pesar el pan. La tabla existía en el servidor desde el
          principio y no había ninguna pantalla que las escribiera. */}
      <fieldset className="food-portions">
        <legend>Raciones</legend>
        {portions.map((portion, index) => (
          <div className="food-portion" key={index}>
            <input
              aria-label={`Ración ${index + 1}`}
              placeholder="rebanada"
              value={portion.label}
              onChange={(e) => setPortion(index, { label: e.target.value })}
            />
            <input
              aria-label={`Gramos de la ración ${index + 1}`}
              inputMode="decimal"
              placeholder="g"
              value={portion.grams}
              onChange={(e) => setPortion(index, { grams: e.target.value })}
            />
            {/* Con su rótulo a la vista. Sin él era un círculo ámbar suelto al
                lado de «Quitar»: el `aria-label` decía lo que hacía a quien
                navega a ciegas, y a quien mira no se lo decía nadie. */}
            <label className="food-portion-default">
              <input
                type="radio"
                name="portion-default"
                aria-label={`Ración ${index + 1} por defecto`}
                checked={portion.is_default}
                onChange={() => makeDefault(index)}
              />
              Por defecto
            </label>
            <button
              type="button"
              className="link-btn"
              aria-label={`Quitar la ración ${index + 1}`}
              onClick={() => setPortions(portions.filter((_, i) => i !== index))}
            >
              Quitar
            </button>
          </div>
        ))}
        <button
          type="button"
          className="link-btn"
          onClick={() =>
            setPortions([...portions, { label: '', grams: '', is_default: portions.length === 0 }])
          }
        >
          Añadir ración
        </button>
      </fieldset>

      <p className="hint">Lo que dejes en blanco queda como desconocido, no como cero.</p>
      <p className="hint">
        {food.needs_review
          ? 'Es provisional: al guardar, todo lo que apuntaste con él se rehace con estas cifras.'
          : 'Corregir un alimento no cambia nada de lo que ya registraste.'}
      </p>

      <div className="food-editor-actions">
        <button type="submit" className="primary" disabled={busy || boneBlocked}>
          Guardar alimento
        </button>
        <button type="button" className="link-btn" onClick={onCancel} disabled={busy}>
          Cancelar
        </button>
      </div>
    </form>
  )
}

// Los cinco macros, en el mismo orden y con los mismos rótulos que el alta.
const EDIT_FIELDS = [
  { key: 'kcal', label: 'Kcal por 100 g' },
  { key: 'protein', label: 'Proteína por 100 g' },
  { key: 'fat', label: 'Grasa por 100 g' },
  { key: 'carbs', label: 'Hidratos por 100 g' },
  { key: 'fiber', label: 'Fibra por 100 g' },
]

// El alta manual: el pan de la panadería, los piquillos de tu madre.
//
// Sólo el nombre es obligatorio. Un macro que no escribes se manda como `null`,
// nunca como 0 — nadie lo ha medido, y un cero afirmaría que sí y que no hay.
function NewFood({ name: initialName, label = null, scan = null, barcode = null, onCreated, onCancel }) {
  const box = useRef(null)
  const [name, setName] = useState(initialName)
  // La marca va aparte del nombre porque es un dato distinto: se pinta aparte
  // en los resultados y se busca por su cuenta. De un producto envasado te
  // acuerdas por el súper —«el de Hacendado»— antes que por su nombre
  // comercial, así que escribirla aquí es lo que lo hace encontrable luego.
  const [brand, setBrand] = useState(label?.brand ?? scan?.brand ?? '')
  const [values, setValues] = useState(() => fromNutrients(label?.nutrients ?? scan?.nutrients))
  const [busy, setBusy] = useState(false)
  // Lo que el servidor contestó al no guardar: «ya tienes ese producto…» (409).
  const [failed, setFailed] = useState(null)
  // El hueso típico del nombre, según la tabla del servidor. Mientras no
  // toques «Lleva hueso» ni el %, lo siguen: `on`/`pct` a `null` es «lo que diga
  // la tabla». La respuesta a la pregunta nunca viene puesta.
  const [boneRef, setBoneRef] = useState(null)
  const [boneChoice, setBoneChoice] = useState({ on: null, pct: null, basis: null })
  const bone = {
    on: boneChoice.on ?? boneRef != null,
    pct: boneChoice.pct ?? pctText(boneRef),
    basis: boneChoice.basis,
  }
  const firstLookup = useRef(true)

  // Se pregunta por el nombre al abrir y, con una pausa, cada vez que cambia.
  // Sin red no hay propuesta y el alta sigue igual que antes.
  useEffect(() => {
    const text = name.trim()
    let alive = true
    const timer = setTimeout(
      async () => {
        if (!text) return
        try {
          const found = await boneReference(text)
          if (alive) setBoneRef(found?.refuse_pct ?? null)
        } catch {
          if (alive) setBoneRef(null)
        }
      },
      firstLookup.current ? 0 : 300,
    )
    firstLookup.current = false
    return () => {
      alive = false
      clearTimeout(timer)
    }
  }, [name])

  // El formulario se trae a la vista al aparecer.
  //
  // Nació contra un defecto que la hoja ya no tiene —cuando esto era un panel
  // en línea, `AddFood` se desplazaba sólo en su primer montaje y a la segunda
  // vuelta «Guardar alimento» nacía a 1047 px de una pantalla de 932—, y sigue
  // sirviendo dentro de ella: la hoja tiene techo (`max-height: 88dvh`) y su
  // contenido rueda, así que con siete campos el principio del formulario puede
  // nacer por encima del borde.
  //
  // Y con una etiqueta leída importa el doble: lo primero que hay que ver es la
  // línea que dice de qué columna salieron las cifras, que es lo que separa
  // confirmar de firmar en blanco.
  //
  // `?.` sobre el método porque jsdom no implementa `scrollIntoView`; lo que
  // esto hace de verdad se mide en `comida.browser-test.jsx`, en Chromium.
  useEffect(() => {
    box.current?.scrollIntoView?.({ block: 'start' })
  }, [])

  const number = (raw) => {
    const value = Number(String(raw).replace(',', '.'))
    return raw.trim() === '' || !Number.isFinite(value) ? null : value
  }

  const boneBlocked = boneProblem(bone) != null

  async function submit(event) {
    event.preventDefault()
    if (!name.trim() || boneBlocked) return
    setBusy(true)
    // Sin hueso, a un nombre que la tabla daría por con hueso se le dice 0 %:
    // «no lleva», que es distinto de no haberlo dicho. Con hueso, el % de la
    // tabla sin tocar no se guarda como tuyo (`null` sigue a la tabla).
    const pct = pctNumber(bone.pct)
    const boneFields = bone.on
      ? {
          kcal_basis: bone.basis,
          refuse_pct: bone.basis === 'edible' && pct !== boneRef ? pct : null,
        }
      : { kcal_basis: null, refuse_pct: boneRef != null ? 0 : null }
    setFailed(null)
    let food
    try {
      food = await createFood({
        ...boneFields,
        name: name.trim(),
        // En blanco es `null`, no cadena vacía: no tiene marca, que es distinto
        // de tener una marca que se llama «».
        brand: brand.trim() || null,
        // El código que trajo la foto. Sin guardarlo, fotografiar el mismo yogur
        // mañana vuelve a preguntar por algo que ya tienes — y llega hasta aquí
        // aunque la escalada haya acabado en un formulario en blanco, porque el
        // código se leyó igual.
        barcode,
        kcal_100g: number(values.kcal),
        protein_100g: number(values.protein),
        fat_100g: number(values.fat),
        carbs_100g: number(values.carbs),
        fiber_100g: number(values.fiber),
        // Revisado en «Revisa la lectura»: las cifras salen de la etiqueta, aunque
        // hayas corregido alguna (era el modelo leyendo mal, no otra fuente).
        // Tecleado en blanco no dice nada: `null` es «nadie lo ha dicho».
        ...(leido ? { source_kind: 'label' } : {}),
      })
    } catch (err) {
      // Sin esto el formulario se quedaba en «ocupado» para siempre. El 409 de
      // un producto que ya tienes dice cuál es; lo demás, que no se guardó.
      const said = typeof err?.detail === 'string' ? err.detail : err?.detail?.message
      setFailed(said ? said[0].toUpperCase() + said.slice(1) : 'No se ha podido guardar el alimento.')
      setBusy(false)
      return
    }
    onCreated(food)
  }

  // ¿Vino esto de una lectura que sacó cifras, o es un formulario en blanco?
  // No es lo mismo: uno se **revisa** y el otro se rellena, y la pantalla lo
  // dice desde el título.
  const leido = Boolean(label && !label.refusal && anyValue(label.nutrients))
  const campo = (key) => ({
    id: `food-${key}`,
    inputMode: 'decimal',
    value: values[key],
    onChange: (e) => setValues({ ...values, [key]: e.target.value }),
  })

  return (
    <div className="food-screen" role="dialog" aria-modal="true" aria-label="Alta de alimento">
      <header className="food-screen-head">
        <p className="food-screen-title">
          <span className="card-eyebrow">Alta de alimento</span>
          <span className="food-screen-slot">{leido ? 'Revisa la lectura' : 'Nuevo alimento'}</span>
        </p>
        <button type="button" className="link-btn" onClick={onCancel} disabled={busy}>
          Cancelar
        </button>
      </header>

      <form className="food-screen-body food-new" ref={box} onSubmit={submit}>
        {label && <LabelNote label={label} />}
        {scan && <ScanNote scan={scan} />}

        <div className="field">
          <label htmlFor="food-name">Nombre</label>
          <input id="food-name" value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="food-brand">Marca</label>
          <input
            id="food-brand"
            autoComplete="off"
            value={brand}
            onChange={(e) => setBrand(e.target.value)}
          />
        </div>

        {/* Los cinco números, en dos filas de dos y uno.
            Cinco `.field` a lo ancho eran cinco renglones de «… por 100 g»
            repetido, que es la misma frase cinco veces para distinguir cinco
            cosas que ya se distinguen por su nombre. La unidad se dice una vez,
            arriba, y los rótulos se quedan con lo que cambia.

            El `aria-label` sí la conserva entera: quien navega a ciegas oye el
            campo suelto, sin el encabezado que lo enmarca. Y contiene el rótulo
            visible, que es lo que WCAG pide de un nombre accesible más largo. */}
        <p className="card-eyebrow food-new-unit">Por 100 g</p>
        <div className="row">
          <div className="field stepper-field">
            <label htmlFor="food-kcal">Kcal</label>
            <input {...campo('kcal')} aria-label="Kcal por 100 g" />
          </div>
          <div className="field stepper-field">
            <label htmlFor="food-protein">Proteína</label>
            <input {...campo('protein')} aria-label="Proteína por 100 g" />
          </div>
        </div>
        <div className="row">
          <div className="field stepper-field">
            <label htmlFor="food-fat">Grasa</label>
            <input {...campo('fat')} aria-label="Grasa por 100 g" />
          </div>
          <div className="field stepper-field">
            <label htmlFor="food-carbs">Hidratos</label>
            <input {...campo('carbs')} aria-label="Hidratos por 100 g" />
          </div>
        </div>
        <div className="field">
          <label htmlFor="food-fiber">Fibra</label>
          {/* Marcador de posición `—`, no `0`. Un cero ahí es una afirmación:
              «medido, y no tiene». La raya dice lo que pasa de verdad. */}
          <input {...campo('fiber')} aria-label="Fibra por 100 g" placeholder="—" />
        </div>

        <BoneFields
          id="food"
          value={bone}
          onChange={(patch) => setBoneChoice({ ...boneChoice, ...bone, ...patch })}
          disabled={busy}
        />

        <p className="hint">Lo que dejes en blanco queda como desconocido, no como cero.</p>

        {label?.rows?.length > 0 && <Transcripcion rows={label.rows} />}

        {failed && (
          <p className="food-label-warn" role="alert">
            {failed}
          </p>
        )}

        <button type="submit" className="primary btn-full" disabled={busy || boneBlocked}>
          {leido ? 'Dar de alta y continuar' : 'Guardar alimento'}
        </button>
        <p className="hint food-new-foot">
          Nada entra en tu catálogo hasta que lo confirmes aquí.
        </p>
      </form>
    </div>
  )
}

// ¿Sacó la lectura alguna cifra?
const anyValue = (nutrients) => Object.values(nutrients ?? {}).some((v) => v != null)
