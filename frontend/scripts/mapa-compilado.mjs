// ¿Se pinta el mapa una vez compilado? `npm run test:mapa-compilado`, sin red.
//
// Las demás pruebas corren sobre el código sin compilar, y la 0.64 y la 0.65 salieron
// con el plano en blanco: al compilar se rompía el hilo que lee las calles. Aquí se
// compila el mapa de verdad y se comprueba que ese hilo llega a pedirlas.
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import react from '@vitejs/plugin-react'
import { chromium } from 'playwright'
import { build } from 'vite'

const src = path.resolve(import.meta.dirname, '../src').replaceAll('\\', '/')
const outDir = fs.mkdtempSync(path.join(os.tmpdir(), 'mapa-'))
const entrada = 'virtual:mapa.jsx'
await build({
  configFile: false,
  logLevel: 'error',
  plugins: [
    react(),
    {
      name: 'entrada',
      resolveId: (id) => (id === entrada ? `${src}/${'\0'}mapa.jsx` : null),
      load: (id) =>
        id.endsWith('\0mapa.jsx')
          ? `import { createElement as h } from 'react'
             import { createRoot } from 'react-dom/client'
             import Mapa from '${src}/Mapa.jsx'
             const c = { lat: 40.4168, lon: -3.7038 }, nada = () => {}
             const caja = document.body.appendChild(document.createElement('div'))
             const estilo = document.head.appendChild(document.createElement('style'))
             estilo.textContent = '.mapa-plano{height:300px} .mapa{--mapa-suelo:#eee;--mapa-calle:#fff;--mapa-verde:#ded;--mapa-agua:#abc;--mapa-rotulo:#555}'
             createRoot(caja).render(h(Mapa, { centro: c, tu: c, tiendas: [], puesta: () => false, onAlternar: nada, onZona: nada, onFallo: nada }))`
          : null,
    },
  ],
  build: { outDir, emptyOutDir: true, rollupOptions: { input: entrada, output: { entryFileNames: 'm.js' } } },
})

const navegador = await chromium.launch()
const pagina = await navegador.newPage()
const TIPO = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css' }
await pagina.context().route('**/*', (ruta) => {
  const url = new URL(ruta.request().url())
  const headers = { 'access-control-allow-origin': '*' }
  if (url.hostname === 'tiles.openfreemap.org') {
    return url.pathname === '/planet'
      ? ruta.fulfill({ headers, json: { tiles: ['https://tiles.openfreemap.org/{z}/{x}/{y}.pbf'], maxzoom: 14 } })
      : ruta.fulfill({ headers, body: '' })
  }
  const archivo = path.join(outDir, url.pathname)
  return url.pathname !== '/' && fs.existsSync(archivo)
    ? ruta.fulfill({ body: fs.readFileSync(archivo), contentType: TIPO[path.extname(archivo)] })
    : ruta.fulfill({ contentType: 'text/html', body: '<!doctype html><body><script type="module" src="/m.js"></script>' })
})
const calles = pagina.context().waitForEvent('request', { predicate: (r) => r.url().endsWith('.pbf'), timeout: 15000 })
await pagina.goto('https://localhost/')
const bien = await calles.then(() => true, () => false)
await navegador.close()
fs.rmSync(outDir, { recursive: true, force: true })
console.log(bien ? 'El mapa compilado pide sus calles.' : 'MAL: el mapa compilado se queda en blanco.')
process.exit(bien ? 0 : 1)
