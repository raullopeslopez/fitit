// Entrenando (#519, DESIGN.md → «Entrenando»), medida donde se pinta: que se lea
// de día y de noche, que todo se acierte con el pulgar, que nada se salga con la
// letra del móvil al 130 % y que lo de abajo no tape lo de arriba.
import { page, userEvent as dedo } from '@vitest/browser/context'
import { screen, waitFor } from '@testing-library/react'

import { mountEntreno } from './screen.jsx'
import { clearForcedTheme, controlsIn, forceTheme, isVisible, ownsText, settle, textContrastReport } from './geometry.js'

const uno = (q) => document.querySelector(q)
const espera = (ms) => new Promise((r) => setTimeout(r, ms))
const boton = (name) => screen.getByRole('button', { name })

let vista
const abre = async (opciones) => {
  vista = await mountEntreno(opciones)
}
afterEach(async () => {
  clearForcedTheme()
  vista?.restore?.()
  await page.viewport(430, 932)
})

// Desde el marcador, tocando su nombre.
const abreEjercicio = async () => {
  await dedo.click(uno('.ent-linea'))
  await dedo.click(boton('Añadir serie'))
  await espera(500)
  await dedo.click(uno('.marc-nombre'))
  await espera(400)
}

const ESTADOS = {
  'la lista': async () => {},
  'una línea abierta, con una serie elegida': async () => {
    await dedo.click(uno('.ent-linea'))
    await dedo.click(boton('Serie 2'))
  },
  'el buscador': async () => {
    await dedo.fill(uno('.ent-casilla input'), 'remo')
  },
  'lo entendido': async () => {
    await dedo.fill(uno('.ent-casilla input'), 'press militar 4x8 55')
  },
  'el marcador descansando': async () => {
    await dedo.click(uno('.ent-linea'))
    await dedo.click(boton('Añadir serie'))
    await espera(500)
    await dedo.click(uno('.marc-apuntar'))
  },
  'corregir una serie en el marcador': async () => {
    await dedo.click(uno('.ent-linea'))
    await dedo.click(boton('Añadir serie'))
    await espera(500)
    await dedo.click(boton(/^Corregir serie 1/))
  },
  'la hoja del entreno': async () => {
    await dedo.click(boton('Fecha y duración'))
  },
  'la hoja del ejercicio': async () => {
    await abreEjercicio()
  },
  'la hoja del ejercicio, juntando con otro': async () => {
    await abreEjercicio()
    await dedo.fill(screen.getByLabelText('Nombre'), 'Remo con barra')
    await dedo.click(boton('Hecho'))
    await screen.findByRole('button', { name: 'Juntar' })
  },
  'la hoja del ejercicio, borrándolo': async () => {
    await abreEjercicio()
    await dedo.click(boton('Borrar ejercicio'))
    await screen.findByRole('button', { name: 'Solo de este entreno' })
  },
}
// Lo que se ve encima de todo: lo de detrás no se lee ni se toca.
const encima = () => uno('.sheet') ?? uno('.marc') ?? uno('.ent')

describe('Entrenando', () => {
  for (const [estado, llegar] of Object.entries(ESTADOS)) {
    it(`${estado}: se lee de día y de noche, y cada botón mide 44 px`, async () => {
      await abre()
      await llegar()
      await espera(600)
      for (const tema of ['light', 'dark']) {
        forceTheme(tema)
        await settle()
        await espera(180)
        const filas = textContrastReport(encima())
        expect(filas.length).toBeGreaterThan(3)
        // Un botón apagado no tiene que cumplir.
        const mal = filas
          .filter((f) => !f.el.closest(':disabled') && f.ratio < f.floor - 0.01)
          .map((f) => `${tema}: «${f.text}» ${f.ratio.toFixed(2)}`)
        expect(mal).toEqual([])
      }
      const chicos = controlsIn(encima())
        .filter((el) => el.tabIndex >= 0 && !el.matches('.marc-cifra input'))
        .map((el) => [el.getAttribute('aria-label') || el.textContent, el.getBoundingClientRect()])
        .filter(([, r]) => r.height < 43.5 || r.width < 43.5)
        .map(([n, r]) => `${n}: ${r.width.toFixed(0)}×${r.height.toFixed(0)}`)
      expect(chicos).toEqual([])
    })

    it(`${estado}: en un móvil estrecho con la letra al 130 %, nada se sale`, async () => {
      await page.viewport(360, 740)
      await abre()
      await llegar()
      await espera(600)
      const raiz = encima()
      const con = [...raiz.querySelectorAll('*')].filter((el) => ownsText(el) || el.matches('input'))
      // Primero medir, luego agrandar: si no, lo heredado crecería dos veces.
      const letras = con.map((el) => parseFloat(getComputedStyle(el).fontSize))
      con.forEach((el, i) => el.style.setProperty('font-size', `${letras[i] * 1.3}px`, 'important'))
      await settle()
      const ancho = raiz.getBoundingClientRect()
      const fuera = con
        .filter((el) => isVisible(el) && !el.closest('.marc-hechas') && !el.matches('input[type=date]'))
        .filter((el) => {
          const r = el.getBoundingClientRect()
          const corta = el.matches('.marc-cifra input, .ent-paso input') && el.scrollWidth > el.clientWidth + 1
          return r.right > ancho.right + 0.5 || r.left < ancho.left - 0.5 || corta
        })
        .map((el) => el.textContent || el.value)
      expect(fuera).toEqual([])
    })
  }

  // El defecto que jsdom no veía: un estilo de paso encogía el botón bajo el
  // dedo, y el toque acababa en lo de detrás.
  it('un botón mide lo mismo con el dedo encima, y «Hecho» cierra la hoja', async () => {
    await abre()
    await dedo.click(boton('Fecha y duración'))
    await espera(400)
    const hecho = boton('Hecho')
    const alto = hecho.getBoundingClientRect().height
    await dedo.hover(hecho)
    await espera(150)
    expect(hecho.getBoundingClientRect().height).toBeCloseTo(alto, 0)
    await dedo.click(hecho)
    await waitFor(() => expect(uno('.ent .sheet')).toBeNull())
  })

  it('la casilla está siempre a la vista y la lista se desliza por detrás', async () => {
    await page.viewport(360, 640)
    await abre()
    const lista = uno('.ent-lista')
    expect(lista.scrollHeight).toBeGreaterThan(lista.clientHeight)
    lista.scrollTop = lista.scrollHeight
    await settle()
    const pie = uno('.ent-pie').getBoundingClientRect()
    expect(pie.bottom).toBeLessThanOrEqual(window.innerHeight + 0.5)
    // La última fila se puede dejar entera por encima.
    const ultima = [...document.querySelectorAll('.ent-lista .ent-fila')].at(-1).getBoundingClientRect()
    expect(ultima.bottom).toBeLessThanOrEqual(pie.top + 0.5)
  })

  it('en el marcador, «Apuntar» no pisa las cifras ni en un móvil bajo', async () => {
    await page.viewport(360, 640)
    await abre()
    await ESTADOS['el marcador descansando']()
    await espera(600)
    const aviso = uno('.marc-pie').getBoundingClientRect()
    const reps = [...document.querySelectorAll('.marc-cifra')].at(-1).getBoundingClientRect()
    const cual = uno('.marc-cual').getBoundingClientRect()
    const hechas = uno('.marc-hechas').getBoundingClientRect()
    expect(reps.bottom).toBeLessThanOrEqual(aviso.top + 0.5)
    expect(cual.top).toBeGreaterThanOrEqual(hechas.bottom - 0.5)
  })

  it('con un descanso en marcha lo dice la cabecera de la lista', async () => {
    await abre({ restSeconds: 80 })
    expect(uno('.ent-titulo p').textContent).toMatch(/descanso 1:(20|19)/)
  })

  it('con «reducir movimiento», el marcador aparece sin crecer ni desplazarse', async () => {
    const real = window.matchMedia
    window.matchMedia = (q) => (q.includes('reduced-motion') ? { matches: true, addEventListener() {}, removeEventListener() {} } : real.call(window, q))
    try {
      await abre()
      await dedo.click(uno('.ent-linea'))
      await dedo.click(boton('Añadir serie'))
      const cuadros = uno('.marc')
        .getAnimations({ subtree: true })
        .flatMap((a) => a.effect.getKeyframes())
      expect(cuadros.some((c) => (c.transform && c.transform !== 'none') || (c.clipPath && c.clipPath !== 'none'))).toBe(false)
    } finally {
      window.matchMedia = real
    }
  })
})
