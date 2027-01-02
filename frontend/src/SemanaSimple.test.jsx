import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { resumenDelDia } from './PlanDia.jsx'
import PlanPantalla from './PlanPantalla.jsx'
import * as api from './api.js'

vi.mock('./api.js')

// El Plan semanal (DESIGN.md): los días arriba, las comidas del elegido debajo y
// la compra; la que viene se genera con su espera.

// Sábado: la semana en curso empieza el lunes 5 y la que viene el 12.
const HOY = '2026-10-10'
const ESTA = '2026-10-05'
const VIENE = '2026-10-12'

let n = 0
function fila(log_date, slot, dish_name, status = null, dish_id = 7) {
  n += 1
  return { id: n, log_date, slot, dish_id, dish_name, items: [], grams: [150], kcal: 600, status, log_entry_id: null }
}

function planEsta() {
  return {
    id: 1,
    week_start: ESTA,
    entries: [
      fila('2026-10-05', 'desayuno', 'Batido', 'done'),
      fila('2026-10-05', 'comida', 'Lentejas', 'done'),
      fila('2026-10-05', 'cena', 'Tortilla', null),
      fila('2026-10-10', 'desayuno', 'Batido', 'done'),
      fila('2026-10-10', 'comida', 'Macarrones', null),
      fila('2026-10-10', 'cena', 'Wrap de pollo', null),
      fila('2026-10-11', 'comida', 'Garbanzos con espinacas', null),
      fila('2026-10-11', 'cena', 'Merluza con patata', null),
    ],
  }
}

function planViene() {
  return {
    id: 2,
    week_start: VIENE,
    entries: [
      fila('2026-10-12', 'comida', 'Lentejas', null, 1),
      fila('2026-10-12', 'cena', 'Tortilla', null, 2),
      fila('2026-10-13', 'comida', 'Macarrones', null, 3),
    ],
  }
}

beforeEach(() => {
  vi.resetAllMocks()
  api.getPlan.mockImplementation(async (week) => (week === ESTA ? planEsta() : null))
  api.getAdherence.mockResolvedValue(null)
  api.listDishes.mockResolvedValue([])
  api.getTargetProfile.mockResolvedValue({ objetivo_kcal: 2569 })
  api.getShoppingList.mockResolvedValue({
    week_start: ESTA,
    aisles: [{ name: 'Carne', items: [{ food_id: 1 }, { food_id: 2 }] }, { name: 'Fruta', items: [{ food_id: 3 }] }],
  })
  api.listDays.mockResolvedValue([])
})

describe('Esta semana', () => {
  it('los siete días van arriba, y cada uno dice cómo va', async () => {
    render(<PlanPantalla hoy={HOY} />)
    const tira = await screen.findByRole('group', { name: 'Días de la semana' })
    expect(within(tira).getAllByRole('button')).toHaveLength(7)
    expect(within(tira).getByRole('button', { name: 'Lunes 5, 2 de 3 comidas' })).toBeInTheDocument()
    expect(within(tira).getByRole('button', { name: /^Sábado 10/ })).toHaveAttribute('aria-pressed', 'true')
  })

  it('el día dice sus kcal contra el objetivo, y la diferencia', async () => {
    render(<PlanPantalla hoy={HOY} />)
    const dia = await screen.findByRole('region', { name: 'Sábado' })
    expect(await within(dia).findByText(/1800 de 2569 kcal/)).toHaveTextContent('769 por debajo')
  })

  // `NULL` no es 0: una suma parcial comparada con el objetivo engaña.
  it('con una comida sin medir no suma ni compara', () => {
    expect(resumenDelDia([{ kcal: 600 }, { kcal: null }], 2000)).toEqual({ texto: '— de 2000 kcal', aviso: null })
    expect(resumenDelDia([{ kcal: 1990 }], 2000).aviso).toBeNull()
    expect(resumenDelDia([{ kcal: 2060 }], 2000).aviso).toBe('60 por encima')
    expect(resumenDelDia([{ kcal: 600 }], null)).toEqual({ texto: '600 kcal', aviso: null })
  })

  describe('cambiar un plato', () => {
    const plato = (id, name) => ({ id, name, kind: 'casa', slots: ['cena'], per_serving: { kcal: 500 } })
    const SUYOS = ['Ramen', 'Pavo con calabaza', 'Lubina', 'Tortilla', 'Crema de calabacín'].map((n, i) => plato(20 + i, n))

    async function abrir(platos = SUYOS) {
      api.listDishes.mockResolvedValue(platos)
      render(<PlanPantalla hoy={HOY} />)
      await userEvent.click(await screen.findByRole('button', { name: 'Cambiar Wrap de pollo' }))
      return screen.getByRole('region', { name: 'Sábado' })
    }

    it('dos toques: «Cambiar» abre los tuyos en su sitio, y elegir uno lo pone', async () => {
      const dia = await abrir()
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      const otros = within(dia).getByRole('list', { name: 'Tus otros platos' })
      expect(within(otros).getAllByRole('button')).toHaveLength(4)
      api.replanEntry.mockResolvedValue({})
      await userEvent.click(within(otros).getByRole('button', { name: 'Pavo con calabaza' }))
      expect(api.replanEntry).toHaveBeenCalledWith(expect.any(Number), 21, HOY)
      await waitFor(() => expect(within(dia).queryByRole('list', { name: 'Tus otros platos' })).not.toBeInTheDocument())
    })

    // #561: lo marcado delante, luego lo que más repites; siguen siendo cuatro.
    it('tus favoritos van primero y lo dicen, también en la hoja de «Algo nuevo»', async () => {
      const marcados = SUYOS.map((p) => ({ ...p, favorite: p.name === 'Crema de calabacín', times: p.name === 'Lubina' ? 3 : 0 }))
      const dia = await abrir(marcados)
      const otros = within(dia).getByRole('list', { name: 'Tus otros platos' })
      expect(within(otros).getAllByRole('button').map((b) => b.textContent)).toEqual([
        'Crema de calabacín, favorito', 'Lubina', 'Ramen', 'Pavo con calabaza',
      ])
      await userEvent.click(within(dia).getByRole('button', { name: 'Algo nuevo o comer fuera' }))
      const tuyas = within(await screen.findByRole('dialog')).getByRole('list', { name: 'Tuyas' })
      expect(within(tuyas).getAllByRole('button').slice(0, 2).map((b) => b.textContent)).toEqual([
        'Crema de calabacín, favorito500 kcal', 'Lubina500 kcal',
      ])
    })

    it('se busca sin tildes entre todos los tuyos', async () => {
      const dia = await abrir()
      await userEvent.type(within(dia).getByRole('searchbox', { name: 'Busca en tus platos' }), 'calabacin')
      const otros = within(dia).getByRole('list', { name: 'Tus otros platos' })
      expect(within(otros).getAllByRole('button').map((b) => b.textContent)).toEqual(['Crema de calabacín'])
    })

    it('«Cerrar» la deja como estaba', async () => {
      const dia = await abrir()
      await userEvent.click(within(dia).getByRole('button', { name: 'Cerrar Wrap de pollo' }))
      expect(within(dia).queryByRole('list', { name: 'Tus otros platos' })).not.toBeInTheDocument()
      expect(api.replanEntry).not.toHaveBeenCalled()
    })

    it('si no se puede, dice por qué y sigue abierta', async () => {
      const dia = await abrir()
      api.replanEntry.mockRejectedValue({ detail: { motivo: 'ese día ya pasó' } })
      await userEvent.click(within(dia).getByRole('button', { name: 'Ramen' }))
      expect(await within(dia).findByText('No se ha podido cambiar: ese día ya pasó.')).toBeInTheDocument()
      expect(within(dia).getByRole('list', { name: 'Tus otros platos' })).toBeInTheDocument()
    })

    it('lo ya comido no se cambia', async () => {
      const dia = await abrir()
      expect(within(dia).queryByRole('button', { name: 'Cambiar Batido' })).not.toBeInTheDocument()
      expect(within(dia).getByText('Desayuno · 600 kcal · Comido')).toBeInTheDocument()
    })
  })

  it('tocar el nombre enseña lo que lleva', async () => {
    api.getPlan.mockImplementation(async (week) => {
      if (week !== ESTA) return null
      const plan = planEsta()
      plan.entries.find((e) => e.dish_name === 'Macarrones').items = [{ food_name: 'Pasta, seca', grams: 90 }]
      return plan
    })
    render(<PlanPantalla hoy={HOY} />)
    const nombre = await screen.findByRole('button', { name: /^Macarrones/ })
    expect(nombre).toHaveAttribute('aria-expanded', 'false')
    await userEvent.click(nombre)
    expect(screen.getByRole('list', { name: 'Ingredientes' })).toHaveTextContent('Pasta90 g')
  })

  // #563: cuánto y qué lleva una comida del plan, sin botón de guardar.
  describe('cambiar lo que lleva', () => {
    const PASTA = { food_id: 1, food_name: 'Pasta, seca', grams: 100, kcal_100g: 350 }
    const ATUN = { food_id: 2, food_name: 'Atún', grams: 100, kcal_100g: 250 }
    const ARROZ = { food_id: 3, name: 'Arroz', grams: 80, kcal: 280 }

    async function abrir(items = [PASTA, ATUN], status = null) {
      // El mismo plan al recargar, con sus ids: guardar no cambia de comida.
      const plan = planEsta()
      Object.assign(plan.entries.find((e) => e.dish_name === 'Macarrones'), { dish_name: 'Pasta con atún', items, status })
      api.getPlan.mockImplementation(async (week) => (week === ESTA ? plan : null))
      api.myFoods.mockResolvedValue([ARROZ])
      api.changePlanItems.mockResolvedValue({})
      const vista = render(<PlanPantalla hoy={HOY} />)
      await userEvent.click(await screen.findByRole('button', { name: /^Pasta con atún/ }))
      return { ...vista, dia: screen.getByRole('region', { name: 'Sábado' }) }
    }
    const girar = async (nombre, tecla) => {
      await userEvent.click(screen.getByRole('button', { name: nombre }))
      await userEvent.keyboard(tecla)
    }

    it('girar la cifra cambia las kcal del plato y del día, y se guarda solo, una vez', async () => {
      const { dia } = await abrir()
      await girar('Cantidad de pasta: 100 g', '{ArrowDown}{ArrowDown}')
      expect(within(dia).getByText('Comida · 670 kcal')).toBeInTheDocument()
      expect(within(dia).getByText(/1870 de 2569 kcal/)).toBeInTheDocument()
      await waitFor(() => expect(api.changePlanItems).toHaveBeenCalledTimes(1))
      expect(api.changePlanItems).toHaveBeenCalledWith(
        expect.any(Number),
        {
          name: 'Pasta con atún',
          items: [
            { food_id: 1, grams: 120, with_bone: false },
            { food_id: 2, grams: 100, with_bone: false },
          ],
        },
        HOY,
      )
    })

    it('cerrarla guarda ya, sin esperar', async () => {
      const { dia } = await abrir()
      await girar('Cantidad de pasta: 100 g', '{ArrowDown}')
      await userEvent.click(within(dia).getByRole('button', { name: /^Pasta con atún/ }))
      expect(api.changePlanItems).toHaveBeenCalledTimes(1)
      expect(within(dia).getByText('Comida · 635 kcal')).toBeInTheDocument()
    })

    it('irse a otro día también', async () => {
      await abrir()
      await girar('Cantidad de pasta: 100 g', '{ArrowDown}')
      await userEvent.click(screen.getByRole('button', { name: /^Domingo 11/ }))
      expect(api.changePlanItems).toHaveBeenCalledTimes(1)
    })

    it('tocar el nombre lo cambia por otro tuyo, y el plato se llama como toca', async () => {
      const { dia } = await abrir()
      await userEvent.click(screen.getByRole('button', { name: 'Cambiar pasta' }))
      await userEvent.click(await screen.findByRole('button', { name: /^Arroz/ }))
      expect(within(dia).getByRole('button', { name: /^Arroz con atún/ })).toBeInTheDocument()
      await waitFor(() => expect(api.changePlanItems.mock.calls[0]?.[1]).toMatchObject({ name: 'Arroz con atún' }))
    })

    it('«Añadir ingrediente» lo suma', async () => {
      const { dia } = await abrir()
      await userEvent.click(screen.getByRole('button', { name: 'Añadir ingrediente' }))
      await userEvent.click(await screen.findByRole('button', { name: /^Arroz/ }))
      expect(within(dia).getByText('Comida · 880 kcal')).toBeInTheDocument()
    })

    it('el último no se puede quitar: no queda una comida vacía', async () => {
      await abrir()
      await userEvent.click(screen.getByRole('button', { name: 'Cambiar pasta' }))
      await userEvent.click(screen.getByRole('button', { name: 'Quitar' }))
      await userEvent.click(screen.getByRole('button', { name: 'Cambiar atún' }))
      expect(screen.queryByRole('button', { name: 'Quitar' })).not.toBeInTheDocument()
    })

    it('si no se guarda, lo dice y se reintenta con lo que se ve', async () => {
      const { dia } = await abrir()
      api.changePlanItems.mockRejectedValueOnce(new Error('red'))
      await girar('Cantidad de pasta: 100 g', '{ArrowDown}')
      await userEvent.click(await within(dia).findByRole('button', { name: 'Reintentar' }))
      await waitFor(() => expect(api.changePlanItems).toHaveBeenCalledTimes(2))
      expect(api.changePlanItems.mock.calls[1][1].items[0].grams).toBe(110)
      await waitFor(() => expect(within(dia).queryByText(/No se ha podido guardar/)).not.toBeInTheDocument())
    })

    it('otro plato entra con lo suyo, no con lo cambiado', async () => {
      api.listDishes.mockResolvedValue([{ id: 21, name: 'Lubina', kind: 'casa', slots: ['comida'], per_serving: { kcal: 500 } }])
      const { dia } = await abrir()
      await girar('Cantidad de pasta: 100 g', '{ArrowDown}')
      await userEvent.click(within(dia).getByRole('button', { name: 'Cambiar Pasta con atún' }))
      api.replanEntry.mockImplementation(async () => {
        // Lo cambiado se guarda antes: si llegara después, caería sobre el plato nuevo.
        expect(api.changePlanItems).toHaveBeenCalledTimes(1)
        api.getPlan.mockImplementation(async (week) => (week === ESTA ? planEsta() : null))
      })
      await userEvent.click(within(dia).getByRole('button', { name: 'Lubina' }))
      expect(await within(dia).findByText('Macarrones')).toBeInTheDocument()
      expect(within(dia).getByText('Comida · 600 kcal')).toBeInTheDocument()
    })

    it('lo ya comido sólo se lee', async () => {
      await abrir([PASTA, ATUN], 'done')
      expect(screen.getByRole('list', { name: 'Ingredientes' })).toHaveTextContent('Pasta100 g')
      expect(screen.queryByRole('button', { name: 'Añadir ingrediente' })).not.toBeInTheDocument()
    })
  })

  it('hoy viene elegido, con sus platos debajo para cambiarlos', async () => {
    render(<PlanPantalla hoy={HOY} />)
    const dia = await screen.findByRole('region', { name: 'Sábado' })
    expect(within(dia).getByRole('button', { name: 'Cambiar Macarrones' })).toBeInTheDocument()
    expect(within(dia).getByRole('button', { name: 'Cambiar Wrap de pollo' })).toBeInTheDocument()
  })

  // Fase 3b de la consulta: una comida del plan sin plato guarda su parte del
  // día. Se toca como cualquier otra para ponerle uno.
  it('un hueco de cocina se nombra así, con sus kcal, y se toca para elegirle plato', async () => {
    api.getPlan.mockImplementation(async (week) => {
      if (week !== ESTA) return null
      const plan = planEsta()
      plan.entries = plan.entries.map((e) =>
        e.log_date === HOY && e.slot === 'cena'
          ? { ...e, dish_id: null, dish_name: '', grams: [], kcal: 580, cooking: true }
          : e,
      )
      return plan
    })
    api.listDishes.mockResolvedValue([{ id: 9, name: 'Ramen', kind: 'casa', slots: ['cena'], per_serving: { kcal: 610 } }])
    render(<PlanPantalla hoy={HOY} />)
    const dia = await screen.findByRole('region', { name: 'Sábado' })
    const hueco = within(dia).getByRole('button', { name: 'Cambiar Hueco de cocina' })
    expect(within(dia).getByText('Hueco de cocina')).toBeInTheDocument()
    expect(within(dia).getByText('Cena · 580 kcal')).toBeInTheDocument()
    await userEvent.click(hueco)
    const tuyas = within(dia).getByRole('list', { name: 'Tus otros platos' })
    expect(within(tuyas).getByRole('button', { name: /Ramen/ })).toBeInTheDocument()
  })

  it('tocar otro día lo elige', async () => {
    render(<PlanPantalla hoy={HOY} />)
    await userEvent.click(await screen.findByRole('button', { name: /^Domingo 11/ }))
    const dia = screen.getByRole('region', { name: 'Domingo' })
    expect(within(dia).getByText('Garbanzos con espinacas')).toBeInTheDocument()
  })

  describe('la compra', () => {
    it('se manda a Taski de un toque', async () => {
      render(<PlanPantalla hoy={HOY} />)
      await userEvent.click(await screen.findByRole('button', { name: 'Enviar 3 cosas a Taski' }))
      expect(api.sendShoppingToTaski).toHaveBeenCalledWith(ESTA, [])
    })

    it('sin lo que ya marcaste que tienes en casa', async () => {
      localStorage.setItem('fitit_ya_lo_tengo', '[2]')
      render(<PlanPantalla hoy={HOY} />)
      await userEvent.click(await screen.findByRole('button', { name: 'Enviar 2 cosas a Taski' }))
      expect(api.sendShoppingToTaski).toHaveBeenCalledWith(ESTA, [2])
      localStorage.removeItem('fitit_ya_lo_tengo')
    })

    it('enviada, lo dice, y se puede volver a enviar', async () => {
      api.getPlan.mockImplementation(async (week) =>
        week === ESTA ? { ...planEsta(), shopping: { sent_at: '2026-10-10T10:00:00Z' } } : null,
      )
      render(<PlanPantalla hoy={HOY} />)
      expect(await screen.findByText('Compra en Taski')).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Enviar otra vez' })).toBeInTheDocument()
    })

    it('si Taski no contesta, lo dice', async () => {
      api.sendShoppingToTaski.mockRejectedValue(new Error('red'))
      render(<PlanPantalla hoy={HOY} />)
      await userEvent.click(await screen.findByRole('button', { name: 'Enviar 3 cosas a Taski' }))
      expect(await screen.findByText(/Taski no ha contestado/)).toBeInTheDocument()
    })

    it('«Ver la lista» la abre', async () => {
      render(<PlanPantalla hoy={HOY} />)
      await userEvent.click(await screen.findByRole('button', { name: 'Ver la lista' }))
      expect(await screen.findByRole('dialog', { name: 'Lista de la compra' })).toBeInTheDocument()
    })
  })

  // Es el plan de comida: los músculos no van aquí (2027-01-02).
  it('no lleva nada del entreno', async () => {
    render(<PlanPantalla hoy={HOY} />)
    await screen.findByRole('group', { name: 'Días de la semana' })
    expect(screen.queryByText('Entreno')).not.toBeInTheDocument()
    expect(screen.queryByText('Pecho')).not.toBeInTheDocument()
    expect(api.listDays).not.toHaveBeenCalled()
  })

  it('sin revisión del domingo, ni «cómo va», ni «generar otra»', async () => {
    render(<PlanPantalla hoy={HOY} />)
    await screen.findByRole('group', { name: 'Días de la semana' })
    expect(screen.queryByText('Cómo va la semana')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Generar otra' })).not.toBeInTheDocument()
  })
})

describe('La que viene', () => {
  async function abrir() {
    render(<PlanPantalla hoy={HOY} />)
    await userEvent.click(await screen.findByRole('button', { name: 'La que viene' }))
  }

  it('sin plan: lo dice, con qué objetivo se hará, y un botón', async () => {
    await abrir()
    expect(await screen.findByRole('heading', { name: 'Aún no hay plan' })).toBeInTheDocument()
    expect(await screen.findByText('2569 kcal al día')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Generar la semana' })).toBeInTheDocument()
  })

  it('generar enseña la espera y deja la semana con su compra', async () => {
    let soltar
    api.generatePlan.mockImplementation(
      () =>
        new Promise((r) => {
          soltar = r
        }),
    )
    await abrir()
    await userEvent.click(await screen.findByRole('button', { name: 'Generar la semana' }))
    expect(await screen.findByText('Eligiendo platos…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Generando…' })).toBeDisabled()
    api.getPlan.mockImplementation(async (week) => (week === ESTA ? planEsta() : planViene()))
    soltar(planViene())
    expect(await screen.findByText('Lentejas')).toBeInTheDocument()
    expect(await within(screen.getByRole('region', { name: 'La que viene' })).findByRole('button', { name: /^Enviar/ })).toBeInTheDocument()
    expect(api.generatePlan).toHaveBeenCalledWith(VIENE, null)
  })

  it('la pauta del nutricionista va plegada al pie', async () => {
    await abrir()
    const plegada = await screen.findByRole('button', { name: '¿Tienes una pauta del nutricionista?' })
    expect(screen.queryByRole('button', { name: /Subir plan/ })).not.toBeInTheDocument()
    await userEvent.click(plegada)
    expect(screen.getByRole('button', { name: /Subir plan/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Pegar plan/ })).toBeInTheDocument()
  })

  it('sin ticket ni «¿Ya compraste?»', async () => {
    await abrir()
    await screen.findByRole('heading', { name: 'Aún no hay plan' })
    expect(screen.queryByText(/ticket/i)).not.toBeInTheDocument()
  })
})
