import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import HojaToma, { AvisoDeshacer, cambioDeLaToma } from './HojaToma.jsx'
import { gramosDeOtraMedida } from './food.js'

// La hoja de editar una toma (E4.3, #475; docs/rediseno.md §5). Cambiar la
// cantidad son tres toques —tocar la toma, «+», cerrar—, sin teclado: cerrar
// guarda, y lo que cambió sale abajo con «Deshacer».

function aceite(overrides = {}) {
  return {
    id: 5,
    logged_at: '2026-12-11T07:10:00Z',
    log_date: '2026-12-11',
    meal_slot: 'desayuno',
    food_id: 3,
    food_name: 'Aceite de oliva virgen extra',
    grams: 13.65,
    kcal: 122.85,
    measure: 'cda',
    measure_count: 1,
    measure_size: null,
    quantity_source: 'standard',
    quantity_estimated: false,
    edible_grams: null,
    volume_ml: null,
    ...overrides,
  }
}

function abrir(entry, props = {}) {
  const onClose = vi.fn()
  render(<HojaToma entry={entry} onClose={onClose} onDelete={() => {}} {...props} />)
  return onClose
}

test('una cucharada más y cerrar: la toma sigue en cucharadas', async () => {
  const onClose = abrir(aceite())
  await userEvent.click(screen.getByRole('button', { name: 'Una más' }))
  expect(screen.getByTestId('toma-cifra')).toHaveTextContent('2 cdas')
  await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
  expect(onClose).toHaveBeenCalledWith({
    cambio: { measure_count: 2, measure_size: 'normal' },
    deshacer: { measure_count: 1, measure_size: 'normal' },
    texto: 'Aceite de oliva virgen extra: 1 cda → 2 cdas',
  })
})

test('debajo, los gramos y las kcal que saldrán, con «≈» si la medida es estándar y pesa', async () => {
  abrir(aceite())
  await userEvent.click(screen.getByRole('button', { name: 'Una más' }))
  expect(screen.getByTestId('toma-sub')).toHaveTextContent('≈ 27,3 g · 246 kcal')
})

test('una medida que pesa poco no lleva «≈»', () => {
  abrir(aceite({ food_name: 'Sal', grams: 5, kcal: 0, measure: 'cdta' }))
  expect(screen.getByTestId('toma-sub')).toHaveTextContent(/^5 g · 0 kcal$/)
})

test('cerrar sin tocar nada no escribe', async () => {
  const onClose = abrir(aceite())
  await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
  expect(onClose).toHaveBeenCalledWith(null)
})

test('la medida estándar tiene tallas Rasa · Normal · Colmada', async () => {
  const onClose = abrir(aceite())
  await userEvent.click(screen.getByRole('button', { name: 'Colmada' }))
  await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
  expect(onClose.mock.calls[0][0].cambio).toEqual({ measure_count: 1, measure_size: 'large' })
  expect(onClose.mock.calls[0][0].texto).toBe('Aceite de oliva virgen extra: 1 cda → 1 cda colmada')
})

test('una medida tuya dice Más pequeño · Como siempre · Más grande', () => {
  abrir(aceite({ food_name: 'Leche', measure: 'vaso', grams: 300, kcal: 138, quantity_source: 'usual' }))
  expect(screen.getByRole('button', { name: 'Como siempre' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('button', { name: 'Más grande' })).toBeInTheDocument()
})

test('las piezas del paquete no tienen tallas', () => {
  abrir(aceite({ food_name: 'Pavo', measure: 'loncha', measure_count: 3, grams: 45, quantity_source: 'package' }))
  expect(screen.queryByRole('group', { name: 'Talla' })).not.toBeInTheDocument()
})

test('la ⓘ dice de dónde sale la medida, sólo al tocarla', async () => {
  abrir(aceite())
  expect(screen.queryByText('Medida de cocina: 15 ml.')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'De dónde sale la medida' }))
  expect(screen.getByText('Medida de cocina: 15 ml.')).toBeInTheDocument()
  expect(screen.getByText((_, el) => el?.tagName === 'P' && el.textContent === '1 cda: 13,7 g')).toBeInTheDocument()
})

test('una toma pesada en gramos se cuenta de 10 en 10', async () => {
  const onClose = abrir(aceite({ food_name: 'Pan de centeno', grams: 64, kcal: 160, measure: null, measure_count: null, quantity_source: 'declared' }))
  await userEvent.click(screen.getByRole('button', { name: 'Diez gramos menos' }))
  await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
  expect(onClose.mock.calls[0][0].cambio).toEqual({ grams: 54 })
  expect(onClose.mock.calls[0][0].texto).toBe('Pan de centeno: 64 g → 54 g')
})

test('tocar la cifra deja escribir los gramos el día que se pesa', async () => {
  const onClose = abrir(aceite())
  await userEvent.click(screen.getByRole('button', { name: 'Escribir los gramos' }))
  const campo = screen.getByLabelText('Gramos')
  await userEvent.clear(campo)
  await userEvent.type(campo, '20')
  await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
  expect(onClose.mock.calls[0][0].cambio).toEqual({ grams: 20 })
  expect(onClose.mock.calls[0][0].deshacer).toEqual({ grams: 13.65 })
})

test('cambiar de comida también se guarda al cerrar', async () => {
  const onClose = abrir(aceite())
  await userEvent.click(screen.getByRole('button', { name: 'Cena' }))
  await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
  expect(onClose.mock.calls[0][0]).toEqual({
    cambio: { meal_slot: 'cena' },
    deshacer: { meal_slot: 'desayuno' },
    texto: 'Aceite de oliva virgen extra: Desayuno → Cena',
  })
})

test('sin selector de unidad, sin «Día y hora» y sin «Guardar»', () => {
  abrir(aceite())
  expect(screen.queryByText(/Guardar/)).not.toBeInTheDocument()
  expect(screen.queryByText(/Día y hora/)).not.toBeInTheDocument()
  expect(screen.queryByLabelText(/Unidad/)).not.toBeInTheDocument()
})

test('«Borrar toma» sigue el borrado de siempre', async () => {
  const onDelete = vi.fn()
  abrir(aceite(), { onDelete })
  await userEvent.click(screen.getByRole('button', { name: 'Borrar toma' }))
  expect(onDelete).toHaveBeenCalled()
})

test('el aviso ofrece «Deshacer» y se va solo a los cinco segundos', async () => {
  vi.useFakeTimers()
  const onDeshacer = vi.fn()
  const onFin = vi.fn()
  render(<AvisoDeshacer texto="Aceite de oliva: 1 cda → 2 cdas" onDeshacer={onDeshacer} onFin={onFin} />)
  expect(screen.getByRole('status')).toHaveTextContent('Aceite de oliva: 1 cda → 2 cdas')
  expect(screen.getByRole('button', { name: 'Deshacer' })).toBeInTheDocument()
  act(() => vi.advanceTimersByTime(5000))
  expect(onFin).toHaveBeenCalled()
  vi.useRealTimers()
})

test('los gramos de otra medida son los del backend', () => {
  expect(gramosDeOtraMedida(30, 2, 2, null, 'large')).toBe(37.5)
  expect(gramosDeOtraMedida(22.5, 2, 3, 'small', 'small')).toBe(33.75)
  expect(gramosDeOtraMedida(37.5, 2, 2, 'large', 'normal')).toBe(30)
})

test('cambioDeLaToma no manda nada si nada cambió', () => {
  expect(cambioDeLaToma(aceite(), { count: 1, size: 'normal', slot: 'desayuno' })).toBeNull()
})
