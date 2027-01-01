// Comida, segunda vuelta (#528): los nombres a la vista, al día al volver, lo
// último guardado sin conexión, y borrar una comida entera sin preguntar.
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Comida from './Comida.jsx'
import * as api from './api.js'
import { olvidarComida } from './comidaGuardada.js'
import { CASILLA, abreSemana } from './pruebaComida.js'

vi.mock('./api.js')

const NADA = { kcal: null, protein: null, fat: null, carbs: null, fiber: null }
const CERO = { kcal: 0, protein: 0, fat: 0, carbs: 0, fiber: 0 }
const HOY = '2026-08-31'
const AYER = '2026-08-30'
const toma = (id, meal_slot, food_name, kcal, extra = {}) => ({
  id, meal_slot, food_name, food_id: id, grams: 100, kcal, protein: 1, fat: 1, carbs: 1, fiber: 1,
  logged_at: `${HOY}T09:00:00Z`, log_date: HOY, ...extra,
})
const dia = (entries = [], extra = {}) => {
  const suma = (slot) => {
    const de = entries.filter((e) => e.meal_slot === slot)
    return de.some((e) => e.kcal == null) || !de.length ? null : de.reduce((s, e) => s + e.kcal, 0)
  }
  return {
    date: HOY, entries, totals: { ...NADA, kcal: 500 }, unknown: CERO, target_kcal: 2300, remaining_kcal: 1800,
    label_reading: true,
    by_slot: ['desayuno', 'comida', 'cena', 'snack', null].map((slot) => ({ slot, totals: { ...NADA, kcal: suma(slot) } })),
    ...extra,
  }
}
const semanaHasta = (fin) =>
  Array.from({ length: 7 }, (_, i) => {
    const d = new Date(`${fin}T12:00:00Z`)
    d.setUTCDate(d.getUTCDate() - 6 + i)
    return { date: d.toISOString().slice(0, 10), kcal: 1000 + i, target_kcal: 2300 }
  })
const fajita = (id, food_name, kcal) =>
  toma(id, 'cena', food_name, kcal, { group_id: 'g1', group_name: 'fajitas de carne', group_servings: 2, dish_id: 3 })
const CENA = [fajita(1, 'Aceite', 90), fajita(2, 'Relleno de carne', 700), toma(3, 'cena', 'Yogur', 120)]

let red = true
beforeEach(() => {
  vi.resetAllMocks()
  olvidarComida()
  red = true
  vi.spyOn(navigator, 'onLine', 'get').mockImplementation(() => red)
  vi.setSystemTime(new Date(2026, 7, 31, 15, 0))
  api.getFoodDay.mockImplementation(async (date) => dia([], { date }))
  api.getFoodWeek.mockImplementation(async (fin) => semanaHasta(fin))
  api.frequentFoods.mockResolvedValue([])
  api.habitualFoods.mockResolvedValue([])
  api.listDishes.mockResolvedValue([])
  api.getPlan.mockResolvedValue(null)
  api.deleteFoodEntry.mockResolvedValue(null)
  api.deleteFoodGroup.mockResolvedValue(null)
  api.deleteMeal.mockResolvedValue(null)
  api.restoreFood.mockResolvedValue([])
})
afterEach(() => vi.useRealTimers())

const pon = (entries, extra) => api.getFoodDay.mockImplementation(async (date) => dia(date === HOY ? entries : [], { date, ...extra }))
const alVolver = () => act(async () => void document.dispatchEvent(new Event('visibilitychange')))
const cuando = (tipo) => act(async () => void window.dispatchEvent(new Event(tipo)))
const comida = (nombre) => screen.findByRole('button', { name: new RegExp(`^${nombre}, `) })

describe('la fila dice qué comiste', () => {
  it('los nombres, de más a menos kcal y sin repetir; un plato, por su nombre', async () => {
    pon([...CENA, toma(4, 'cena', 'Yogur', 60), toma(5, 'cena', 'Pan', 300)])
    render(<Comida />)
    const fila = await comida('Cena')
    expect(fila.querySelector('.comida-que')).toHaveTextContent(/^Fajitas de carne, Pan, Yogur$/)
    expect(fila).toHaveAccessibleName('Cena, 1270 kcal: Fajitas de carne, Pan, Yogur')
    expect(fila.querySelector('.toma-icono')).toBeNull()
  })

  it('con algo sin medir, empieza por qué es', async () => {
    pon([toma(1, 'comida', 'Pollo', 300), toma(2, 'comida', 'Judía verde', null)])
    render(<Comida />)
    const fila = await comida('Comida')
    expect(fila.querySelector('.comida-que')).toHaveTextContent(/^Judía verde sin medir\. Pollo$/)
    expect(fila).toHaveTextContent('— kcal')
  })

  it('abierta, el plato es una fila con lo que lleva debajo, y las demás su icono', async () => {
    pon(CENA)
    render(<Comida />)
    await userEvent.click(await comida('Cena'))
    const plato = screen.getByRole('button', { name: /Fajitas de carne/ })
    expect(plato).toHaveTextContent('Fajitas de carne2 racionesRelleno de carne, Aceite')
    expect(document.querySelectorAll('.comida-dentro .toma-icono')).toHaveLength(2)
    expect(document.querySelector('.comida-que')).toBeNull()
  })
})

describe('al día', () => {
  it('volver a la app trae lo que apuntó el chat, sin cerrar lo abierto', async () => {
    pon([toma(1, 'desayuno', 'Pan', 100)])
    render(<Comida />)
    await userEvent.click(await comida('Desayuno'))
    pon([toma(1, 'desayuno', 'Pan', 100), toma(2, 'comida', 'Pollo', 300)])
    await alVolver()
    expect(await comida('Comida')).toHaveTextContent('Pollo')
    expect(await comida('Desayuno')).toHaveAttribute('aria-expanded', 'true')
  })

  it('a la mañana siguiente, «Hoy» es el día nuevo', async () => {
    pon([toma(1, 'cena', 'Pan', 100)])
    render(<Comida />)
    await comida('Cena')
    vi.setSystemTime(new Date(2026, 8, 1, 8, 0))
    await alVolver()
    await waitFor(() => expect(api.getFoodDay).toHaveBeenLastCalledWith('2026-09-01'))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Hoy')
    expect(await screen.findByText('Nada apuntado')).toBeInTheDocument()
  })

  it('mirando otro día, se queda en ese día', async () => {
    render(<Comida />)
    await abreSemana()
    await userEvent.click(await screen.findByRole('button', { name: /^domingo 30/ }))
    vi.setSystemTime(new Date(2026, 8, 1, 8, 0))
    await alVolver()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Domingo 30')
    expect(api.getFoodDay).toHaveBeenLastCalledWith(AYER)
  })

  it('una respuesta vieja no pisa a la nueva', async () => {
    const lentas = []
    api.getFoodDay.mockImplementation((date) => new Promise((ok) => lentas.push(() => ok(dia([toma(lentas.length, 'cena', `v${date}`, 1)], { date })))))
    render(<Comida />)
    await alVolver()
    api.getFoodDay.mockImplementation(async (date) => dia([toma(9, 'cena', 'Nueva', 1)], { date }))
    await alVolver()
    await screen.findByText('Nueva')
    await act(async () => lentas.forEach((l) => l()))
    expect(screen.getByText('Nueva')).toBeInTheDocument()
  })
})

it('cerrada la pantalla, no pide ni guarda nada más', async () => {
  pon([toma(1, 'comida', 'Pollo', 300)])
  const { unmount } = render(<Comida />)
  await userEvent.click(await comida('Comida'))
  await userEvent.click(screen.getByRole('button', { name: 'Borrar comida' }))
  await screen.findByText('Comida borrada')
  unmount()
  api.getFoodDay.mockClear()
  await new Promise((ok) => setTimeout(ok, 600))
  expect(api.getFoodDay).not.toHaveBeenCalled()
})

describe('sin conexión', () => {
  const guardado = async () => {
    pon([toma(1, 'comida', 'Pollo', 300)])
    const { unmount } = render(<Comida />)
    await abreSemana()
    await comida('Comida')
    await waitFor(() => expect(screen.getByRole('group', { name: 'Esta semana' })).toBeInTheDocument())
    unmount()
  }

  it('se ve lo último guardado y la casilla dice por qué no se apunta', async () => {
    await guardado()
    red = false
    api.getFoodDay.mockRejectedValue(new Error('red'))
    api.getFoodWeek.mockRejectedValue(new Error('red'))
    render(<Comida />)
    await abreSemana()
    expect(await comida('Comida')).toHaveTextContent('Pollo')
    expect(await screen.findByText('Sin conexión')).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Esta semana' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Apuntar necesita conexión' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Recetas' })).toBeEnabled()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('al volver la red se pone al día sola', async () => {
    await guardado()
    red = false
    api.getFoodDay.mockRejectedValue(new Error('red'))
    render(<Comida />)
    await screen.findByText('Sin conexión')
    red = true
    pon([toma(1, 'comida', 'Pollo', 300), toma(2, 'cena', 'Merluza', 200)])
    await cuando('online')
    expect(await comida('Cena')).toBeInTheDocument()
    expect(screen.queryByText('Sin conexión')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: CASILLA })).toBeEnabled()
  })

  it('perderla se dice al momento, y sin ella no se borra nada', async () => {
    pon([toma(1, 'comida', 'Pollo', 300)])
    render(<Comida />)
    await userEvent.click(await comida('Comida'))
    red = false
    api.getFoodDay.mockRejectedValue(new Error('red'))
    await cuando('offline')
    expect(await screen.findByText('Sin conexión')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Borrar comida' }))
    expect(screen.getByText('Sin conexión no se puede borrar')).toBeInTheDocument()
    expect(api.deleteMeal).not.toHaveBeenCalled()
  })

  it('si falla el servidor, lo guardado sigue ahí con «Reintentar», y se puede apuntar', async () => {
    await guardado()
    api.getFoodDay.mockRejectedValueOnce(Object.assign(new Error('500'), { status: 500 }))
    render(<Comida />)
    expect(await screen.findByText('No se ha podido actualizar')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: CASILLA })).toBeEnabled()
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    await waitFor(() => expect(screen.queryByText('No se ha podido actualizar')).not.toBeInTheDocument())
  })
})

describe('borrar no pregunta, y se deshace', () => {
  const borradas = () => api.restoreFood.mock.calls.at(-1)[0].map((e) => e.id)

  it('la comida entera desde su final: dos toques, y «Deshacer» devuelve todo', async () => {
    pon(CENA)
    render(<Comida />)
    await userEvent.click(await comida('Cena'))
    pon([])
    await userEvent.click(screen.getByRole('button', { name: 'Borrar cena' }))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(api.deleteMeal).toHaveBeenCalledWith({ date: HOY, mealSlot: 'cena' })
    const aviso = await screen.findByText('Cena borrada')
    await waitFor(() => expect(screen.queryByRole('button', { name: /^Cena, / })).not.toBeInTheDocument())
    pon(CENA.map((e) => ({ ...e, id: e.id + 100 })))
    await userEvent.click(within(aviso.closest('[role=status]')).getByRole('button', { name: 'Deshacer' }))
    expect(borradas()).toEqual([1, 2, 3])
    expect(await comida('Cena')).toBeInTheDocument()
    expect(screen.queryByText('Cena borrada')).not.toBeInTheDocument()
  })

  it('mantener pulsada ofrece lo mismo; hoy, sólo borrar', async () => {
    pon([toma(1, 'snack', 'Pan', 100)])
    render(<Comida />)
    fireEvent.contextMenu(await comida('Snack'))
    const menu = screen.getByRole('menu', { name: 'Snack' })
    expect(within(menu).getAllByRole('menuitem').map((b) => b.textContent)).toEqual(['Borrar'])
    await userEvent.click(within(menu).getByRole('menuitem', { name: 'Borrar' }))
    expect(api.deleteMeal).toHaveBeenCalledWith({ date: HOY, mealSlot: 'snack' })
    expect(await screen.findByText('Snack borrado')).toBeInTheDocument()
  })

  it('soltar una pulsación larga no abre la comida', async () => {
    pon([toma(1, 'snack', 'Pan', 100)])
    render(<Comida />)
    const fila = await comida('Snack')
    fireEvent.pointerDown(fila, { button: 0 })
    await act(() => new Promise((ok) => setTimeout(ok, 500)))
    expect(screen.getByRole('menu')).toBeInTheDocument()
    fireEvent.pointerUp(fila)
    fireEvent.click(fila, { detail: 1 })
    expect(fila).toHaveAttribute('aria-expanded', 'false')
  })

  it('un alimento, desde su hoja: sin diálogo', async () => {
    pon([toma(1, 'comida', 'Pollo', 300)])
    render(<Comida />)
    await userEvent.click(await comida('Comida'))
    await userEvent.click(screen.getByRole('button', { name: /^Pollo/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Borrar toma' }))
    expect(api.deleteFoodEntry).toHaveBeenCalledWith(1)
    const aviso = await screen.findByText('Borrado: Pollo')
    await userEvent.click(within(aviso.closest('[role=status]')).getByRole('button', { name: 'Deshacer' }))
    expect(borradas()).toEqual([1])
  })

  it('un plato, desde el final de su hoja', async () => {
    pon(CENA)
    render(<Comida />)
    await userEvent.click(await comida('Cena'))
    await userEvent.click(screen.getByRole('button', { name: /Fajitas de carne/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Borrar plato' }))
    expect(api.deleteFoodGroup).toHaveBeenCalledWith('g1')
    const aviso = await screen.findByText('Borrado: Fajitas de carne')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await userEvent.click(within(aviso.closest('[role=status]')).getByRole('button', { name: 'Deshacer' }))
    expect(borradas()).toEqual([1, 2])
  })

  it('si no se puede, lo dice y la comida sigue', async () => {
    api.deleteMeal.mockRejectedValue(new Error('500'))
    pon(CENA)
    render(<Comida />)
    await userEvent.click(await comida('Cena'))
    await userEvent.click(screen.getByRole('button', { name: 'Borrar cena' }))
    expect(await screen.findByText('No se ha podido borrar')).toBeInTheDocument()
    expect(await comida('Cena')).toBeInTheDocument()
  })
})

describe('otro día', () => {
  const alAyer = async () => {
    await abreSemana()
    await userEvent.click(await screen.findByRole('button', { name: /^domingo 30/ }))
  }
  beforeEach(() => {
    api.getFoodDay.mockImplementation(async (date) => dia(date === AYER ? [toma(1, 'cena', 'Merluza', 200)] : [], { date }))
    api.repeatMeal.mockResolvedValue([toma(50, 'cena', 'Merluza', 200)])
  })

  it('«Repetir hoy» la apunta hoy, y se deshace', async () => {
    render(<Comida />)
    await alAyer()
    fireEvent.contextMenu(await comida('Cena'))
    expect(screen.getAllByRole('menuitem').map((b) => b.textContent)).toEqual(['Repetir hoy', 'Borrar'])
    await userEvent.click(screen.getByRole('menuitem', { name: 'Repetir hoy' }))
    expect(api.repeatMeal).toHaveBeenCalledWith({ fromDate: AYER, mealSlot: 'cena' })
    const aviso = await screen.findByText('Cena repetida hoy')
    await userEvent.click(within(aviso.closest('[role=status]')).getByRole('button', { name: 'Deshacer' }))
    await waitFor(() => expect(api.deleteFoodEntry).toHaveBeenCalledWith(50))
  })

  it('también al final de la comida abierta; hoy no sale', async () => {
    render(<Comida />)
    await alAyer()
    await userEvent.click(await comida('Cena'))
    expect(screen.getByRole('button', { name: 'Repetir hoy' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Borrar cena' })).toBeInTheDocument()
  })

  it('la semana va hacia atrás, y «Ir a hoy» vuelve de un toque', async () => {
    const onSemana = vi.fn()
    render(<Comida onSemana={onSemana} />)
    await abreSemana()
    await userEvent.click(await screen.findByRole('button', { name: 'Semana anterior' }))
    expect(api.getFoodWeek).toHaveBeenLastCalledWith('2026-08-24')
    expect(await screen.findByRole('group', { name: 'Semana del 18 al 24 de agosto' })).toBeInTheDocument()
    // Mirando hoy: la semana es lo único que se ha movido.
    await userEvent.click(screen.getByRole('button', { name: 'Esta semana' }))
    expect(await screen.findByRole('group', { name: 'Esta semana' })).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Semana anterior' }))
    await userEvent.click(await screen.findByRole('button', { name: /^jueves 20/ }))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Jueves 20')
    await userEvent.click(screen.getByRole('button', { name: 'Ir a hoy' }))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Hoy')
    expect(await screen.findByRole('group', { name: 'Esta semana' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Plan semanal' }))
    expect(onSemana).toHaveBeenCalled()
  })

  it('deslizar la semana la pasa, sin elegir el día de debajo del dedo', async () => {
    render(<Comida />)
    await abreSemana()
    const semana = await screen.findByRole('group', { name: 'Esta semana' })
    const boton = within(semana).getAllByRole('button')[2]
    fireEvent.pointerDown(boton, { clientX: 100, clientY: 10 })
    fireEvent.pointerMove(boton, { clientX: 220, clientY: 12 })
    fireEvent.pointerUp(boton, { clientX: 220, clientY: 12 })
    fireEvent.click(boton)
    expect(await screen.findByRole('group', { name: 'Semana del 18 al 24 de agosto' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Hoy')
  })

  it('si la semana anterior no llega, lo dice y se queda en ésta', async () => {
    render(<Comida />)
    await abreSemana()
    await screen.findByRole('group', { name: 'Esta semana' })
    api.getFoodWeek.mockRejectedValue(new Error('red'))
    await userEvent.click(screen.getByRole('button', { name: 'Semana anterior' }))
    expect(await screen.findByText('No se ha podido cargar la semana anterior')).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Esta semana' })).toBeInTheDocument()
  })
})
