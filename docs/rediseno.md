# Rediseño: el sistema de diseño nuevo

Decidido en conversación el 2026-12-11. Este documento es el traspaso: una sesión
nueva lee su issue y la sección que la issue cita, no la conversación.

**El objetivo es el sistema de diseño nuevo.** Reestructurar la app es una
consecuencia: al aplicarlo se vio que las pestañas están ordenadas por tiempo y
mezclan entreno y comida sin que ninguna sea del todo de nada. La lógica de negocio
sólo cambia cuando el diseño lo pide, y cada vez que lo haga la issue lo dice.

Referencia visual: canvas «Propuesta Hoy · Comida»,
<https://claude.ai/artifact/WLnRd9CsEUYDZsjUKuoVKj>, página **Estilo iOS**. Los
tableros se citan por su archivo (`project/<Nombre>.dc.html`).

## 1. Para quién y para qué

- Fitit es un **asistente de salud**: cuantos más datos, más útil. No se renuncia a
  juntar entreno, comida y cuerpo; se cambia cómo se ordenan.
- Hoy la app se abre sobre todo **para entrenar**, en el gimnasio, con una mano. La
  comida se apunta casi siempre **en un chat con el MCP** (ChatGPT o Claude).
- Eso no convierte la app en plan B: **chat y app son dos puertas a lo mismo** y cada
  una vale sola. Si mañana se deja el chat, apuntar en la app tiene que ser igual de
  fácil.
- La necesidad de fondo es **conocerse** para ir cambiando de fase (ahora bajar 5 kg;
  después, volumen). No hace falta refuerzo positivo: las métricas ya dicen si va bien.

## 2. Principios (valen para toda la app)

1. **Fitit decide; tú corriges.** Lo probable ya viene puesto: la medida, lo de
   siempre, la talla. Es la regla de los mínimos toques de CLAUDE.md llevada a las
   decisiones.
2. **Lo esencial primero; el detalle al tocar.** Un número a la vista, el desglose
   detrás.
3. **Nombres y medidas de persona.** «Aceite · 2 cdas», no «Aceite de oliva virgen
   extra · 20 g».
4. **Hechos, sin juicio.** Colores neutros, nada rojo por pasarse, sin rachas, sin
   «vas bien». Nada de recordar lo que no se ha hecho.
5. **Tocar abre, cerrar guarda, siempre se deshace.** Sin «Guardar», sin diálogos para
   lo que tiene «Deshacer».
6. **La explicación, si la pides.** Una ⓘ, nunca un aviso ni una notificación de
   «he aprendido».
7. **La fase es el contexto.** Lo que se mide se lee respecto a la fase actual y se
   compara con las anteriores.

## 2b. La mirada Apple

Cada decisión se revisa como lo haría **un jefe de producto senior de Apple que lleva
toda la vida en iOS** (y, cuando ayude, macOS): no qué se puede añadir, sino qué
sobra; no qué hace la app, sino qué necesita la persona en ese momento.

- **Claridad, deferencia, profundidad** (Human Interface Guidelines). El contenido
  —tus tomas, tus series— manda y la interfaz se aparta; la jerarquía la dan las capas
  (hoja sobre lista) y el movimiento, no los adornos.
- **Las convenciones del sistema antes que las propias.** Títulos grandes, listas
  agrupadas, hojas con altura media y grande, acciones al deslizar, barra de pestañas,
  menús al mantener pulsado. Lo que ya conoces de iOS no hay que aprenderlo.
- **Decir que no.** Una función que no se usa cuesta en todas las pantallas. Lo
  opcional (el plan) aparece sólo encendido.
- **Los valores por defecto son el diseño.** La primera semana, sin nada aprendido,
  tiene que parecer ya lista.
- **Inteligencia invisible.** Aprende sin decirlo (como la zancada del Apple Watch);
  se explica sólo si preguntas.
- **Accesibilidad y modo oscuro desde el principio**: tamaños de letra del sistema,
  VoiceOver con etiquetas reales, contraste comprobado sobre el color pintado.

### Animación

Apple anima para **explicar**, no para decorar. Reglas:

- **Con propósito:** cada movimiento dice de dónde viene algo y adónde va. La hoja
  sube desde la toma que tocaste; lo apuntado se asienta en su comida.
- **Física y que se pueda interrumpir:** muelles (*springs*), no curvas lineales; un
  gesto a medias sigue al dedo y se puede deshacer a mitad.
- **Corta:** 200–350 ms. Nunca se espera a una animación para seguir.
- **Háptica ligera al confirmar**, nunca al navegar (ya existe `platform/haptics.js`).
- **Respeta «Reducir movimiento»:** con `prefers-reduced-motion: reduce` todo pasa a
  fundido o a nada. La app ya lo respeta en `styles.css` y `ui/Indice.jsx`; lo nuevo
  también.

Momentos concretos (a dibujar o prototipar cuando toque cada issue):

| Momento | Animación |
|---|---|
| «+» en lo de siempre | El icono pasa de borde discontinuo a relleno y la fila se asienta en su comida; háptica ligera. |
| Abrir una toma | La hoja sube desde la fila tocada; el fondo se atenúa. |
| − / + en la hoja | La cifra cambia rodando (transición numérica), sin saltos de ancho. |
| Cerrar la hoja | La fila cambiada se ilumina un instante; sale «Deshacer» desde abajo. |
| «kcal quedan» | El número baja rodando al apuntar algo. |
| La barra de hoy | Crece hasta su altura nueva. |
| Récord o fase cumplida | Celebración breve y sobria (un destello, una háptica), sin confeti. |
| Cambiar de pestaña | Sin animación lateral: en iOS las pestañas no se deslizan. |

## 2c. Cómo se decide la interfaz: por apartado

Las decisiones de cómo **es** la interfaz (no sólo qué hace) se toman **apartado a
apartado**, con la pantalla real delante, no en abstracto y por adelantado.

- **Base común, una sola vez, en E4.1:** tipografía, acento y uso del color,
  superficies (listas agrupadas o sin tarjetas) y barra de pestañas. Todos los
  apartados la heredan.
- **Cada apartado decide sus piezas antes de construir**, con 2–3 opciones lado a lado
  en el canvas, y yo elijo:

  | Issue | Piezas |
  |---|---|
  | E4.2 Comida | fila de toma, tira de la semana, el número, lo de siempre |
  | E4.3 Hoja de editar | la hoja, el − / +, el segmentado de tallas, la ⓘ, «Deshacer» |
  | E4.4 Entreno | fila de entreno, «seguir», listas de récords y series |
  | E4.5 Resumen | las puertas por dominio, «Conocerte», la fase en Tú |

- **Lo decidido se reutiliza.** Si un apartado quiere cambiar algo ya elegido, lo dice
  y se revisa en todos; nunca en silencio.
- **Lo ya decidido no se reabre:** icono circular por familia (`IosColor3`), nada a la
  derecha de las tomas, la hoja de editar (§5), el reparto (§3).
- **Dos canvas:** el de exploración (el actual) queda como archivo; uno nuevo,
  «Sistema de diseño Fitit», recoge **sólo lo elegido**, apartado a apartado. Lo crea
  E4.1.
- **DESIGN.md se actualiza al cerrar cada apartado**, con mi visto bueno; E4.6 sólo
  repasa que esté completo.

Lenguaje visual de las propuestas: el de la página Estilo iOS del canvas (listas
agrupadas, títulos grandes, barra de pestañas flotante). Lo que choque con DESIGN.md
se decide antes de construirlo, no después (ver §9).

## 3. El reparto

Las pestañas dejan de ser tiempo (Hoy, Semana, Historial, Progreso) y pasan a ser
**un resumen que cruza todo y un sitio por dominio**, como la app Salud. El tiempo va
dentro de cada sitio, como una tira de días.

| Pestaña | Qué es | Tablero |
|---|---|---|
| **Resumen** | Tu fase arriba; una puerta por dominio con su cifra (Entreno, Comida, Cuerpo); debajo «Conocerte»: la fase en cifras y comida cruzada con entreno. | `RepResumen` |
| **Entreno** | Cuánto hace de Pull, Push y Pierna; tus entrenos; y, fijo abajo, apuntar (#526). | `RepEntreno` |
| **Comida** | El día (§4). Dentro, el historial de comidas y, **sólo con el plan encendido**, «Plan semanal». | `RepComida` |
| **Tú** | Tu fase y objetivo, tus datos, ajustes. | `RepTu` |

Dejan de ser pestaña: **Hoy** (se reparte entre Comida y Resumen), **Semana** (entra
en Comida), **Historial** (entrenos a Entreno, días de comida a Comida), **Progreso**
(a Resumen y Entreno). Entreno sigue abriendo su pantalla completa como hoy.

## 4. Comida

Tableros: `IosHoyNuevo`, `IosHoyTarde`, `RepComida` (y `IosHoyAntes` para comparar).

- **Arriba:** la fase («BAJAR · SEMANA 2») y **un número**: «1.635 kcal quedan».
  Tocarlo abre el desglose (ya dibujado en `IosCifras`). Fuera de la vista: las
  faltas de P/H/G, la fecha larga repetida, cualquier frase de juicio.
- **La semana:** una barra por día con lo comido frente al objetivo (línea
  discontinua). Mismo gris aunque se pase; hoy en tinta. Tocar un día lleva a él.
- **Las tomas:** icono circular con el color de su familia (variante 3, tablero
  `IosColor3`), **nombre corto** y **sólo la medida** («2 rebanadas», «1 vaso»).
  Los gramos sólo si la toma está en gramos. Nada a la derecha.
- **Cabeceras de comida** sin kcal («DESAYUNO · 08:10»): DESIGN.md, total o partes.
- **Lo de siempre:** en las comidas aún vacías, lo que sueles tomar a esa hora, con
  borde discontinuo (previsto) y «+». **Un toque lo apunta.** Si ya está apuntado
  (por ejemplo desde el chat), no sale. Debajo, «Otra cosa…».

## 5. La hoja de editar una toma

Tableros: `IosEdit1`…`IosEdit5`.

- Tocar la toma abre una hoja: icono, nombre, «Desayuno · 08:10 · marca».
- **Cantidad en la medida de la toma** con − / + («2 cdas», «1 vaso», «3 lonchas»);
  debajo gramos o ml y kcal. Tocar la cifra deja escribir gramos el día que se pesa.
- **Tallas sólo si la medida las admite:** medida estándar → «Rasa · Normal ·
  Colmada»; medida tuya → «Más pequeño · Como siempre · Más grande» (sólo para hoy).
  Las piezas del producto (lonchas, yogur) no tienen tallas.
- **«≈»** sólo si la medida aún es estándar **y** el error pesa en calorías.
- **De dónde sale la medida**, sólo al tocar la ⓘ («Lo dice el paquete: 150 g en 10
  lonchas»).
- Comida (Desayuno · Comida · Snack · Cena), hueso y «Cifras sin revisar» cuando
  tocan, «Borrar toma».
- **Sin selector de unidad y sin «Día y hora»** (el día lo cambia el chat).
- Cerrar guarda; abajo «Aceite de oliva: 1 cda → 2 cdas» con «Deshacer».

**Lógica de negocio que pide:** hoy corregir la cantidad borra la medida
(`routers/food_log.py::correct`, «ya no es 2 cdas»). Hay que poder corregir **por
medida y talla conservando la medida**, en `PATCH /food-log/{id}` y en `edit_entry`
del MCP.

## 6. Medidas que aprenden (épica aparte)

Resumen para tener el contexto; no entra en esta épica.

- **Se usa siempre la medida más concreta que se conozca.**
  Pieza: producto (etiqueta, paquete ÷ unidades) → tu ajuste → estándar del tipo.
  Recipiente: tu medida con ese alimento → con uno parecido → estándar del tipo.
- **Recipientes** (vaso, taza, cuenco, plato, cucharada) frente a **piezas** (loncha,
  huevo, yogur). El vaso va ligado a cada alimento, no hay «un vaso tuyo» global.
- **Elegir la talla la primera vez es apuntar**: «Vaso pequeño · Vaso · Vaso grande»
  fija tu vaso de leche sin paso aparte.
- **Aprende sin pedir, sólo de fuentes fiables:** etiqueta, tandas de cocina
  (`batches.cooked_grams`), tus elecciones, el re-centrado por correcciones repetidas.
- Tabla nueva de **medidas por tipo de alimento** (~20 tipos, ~80 filas, a mano, en el
  repo), tipo sacado de `subgroup_code` de CIQUAL o puesto al dar de alta.
- **Lo que más repites = el diario.** No se guarda: se cuenta sobre `log_entries` (90 días;
  medido: 0,4 ms con 10 años de diario sintético).
- **Favoritos = lo que marcas** (#561, 2027-01-02). Antes eran lo mismo que lo de arriba; ahora
  llevan estrella y se guardan aparte (`favorite_foods`, `favorite_dishes`). Van delante en todas
  las listas; detrás, lo que más repites.
- Lo aprendido **nunca reescribe el pasado** (`log_entries` congela).

## 7. Migración

1. **Mapa de funciones** (issue E4.0): títulos de escenarios `.feature` + qué pantalla
   monta cada componente → tabla «función · dónde está · dónde va». Nada sale del
   mapa sin una decisión.
2. **Mover antes que reescribir.** Primero las pestañas nuevas con las pantallas de
   hoy recolocadas; los tests de cada componente siguen valiendo. Después se rediseña
   pieza a pieza.
3. **Interruptor «Diseño nuevo»** en Tú, por dispositivo. Se prueba en producción con
   datos reales; apagado, todo como hoy. La APK no se publica hasta quitarlo.
   `fitit-dev.onrender.com` queda para cambios de backend con riesgo (base vacía).
4. **Pasos pequeños**, cada uno con su rama, tests, verificación en navegador y
   prueba con el interruptor.

## 8. Descartado, y por qué

- **Un LLM propio en la app o un clasificador tipo Jev:** las medidas se resuelven con
  tabla + historial, que es exacto, instantáneo y comprobable.
- **Tabla de contadores de lo que más repites:** ahorra menos de 1 ms y añade una fuente de
  desincronización (borrar, deshacer, corregir, el chat).
- **Deducir medidas del paquete que se acaba:** ruidoso (más gente en casa, lo no
  apuntado). Una medida absurda rompe la confianza.
- **Pantalla de calibrar, avisos de «he aprendido», el «vas bien»:** el sistema
  aprende en silencio y enseña hechos.
- **RAG:** los datos son estructurados y el MCP ya es su recuperación. Sólo tendría
  sentido con mucho texto libre (notas), y entonces con pgvector en el mismo Postgres.
- **Más reglas globales en las instrucciones del MCP:** ya llegan cortadas a algunos
  clientes; la guía va en la descripción de cada campo y en las respuestas.

## 9. Pendiente de visto bueno

- Iconos con **color por familia**: excepción a DESIGN.md («Color por comida»
  retirado; el color es de los músculos).
- **Lenguaje visual iOS** frente al «Marcador» de DESIGN.md (Bricolage, Geist, sin
  tarjetas): qué se adopta y qué se queda. Decidirlo en E4.1, antes de rediseñar.
- Copy de las tallas: «Rasa · Normal · Colmada», «Más pequeño · Como siempre · Más
  grande».
- «≈» sólo cuando el error pesa en kcal (umbral propuesto: 50 kcal).
- Qué señal lleva la tira de la semana en cada fase (propuesta: kcal frente al
  objetivo, sin color de juicio).

## 10. Aparcado (otras épicas)

- **Medidas que aprenden** (§6).
- **MCP:** que Fitit devuelva una línea por alimento ya escrita para la
  previsualización («Leche · 1 vaso (tu vaso, 300 ml) · 138 kcal»), para que
  ChatGPT y Claude enseñen lo mismo; `edit_entry` por medida; adelgazar las
  instrucciones globales.
- **Disfrute:** la sorpresa vive en el chat, con datos ciertos (temporada, platos
  olvidados, primeras veces, récords). Referentes: El Tiempo, Fotos (Recuerdos),
  Fitness/Strava (récords), Oura (tono). Sin rachas ni retos.
