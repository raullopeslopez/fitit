# Fitit desde cualquier chat de IA (MCP)

Diseño del 2026-12-04, acordado en conversación. Parte de lo que ya funciona en
`docs/entorno-dev.md` (servidor `/mcp`, OAuth de Neon Auth, vínculo
`external_identities`) y dice hacia dónde crece. Es dirección, no alcance: cada fase
entra con su spec.

## 0. En una frase

> **Desde cualquier chat que hable MCP (Claude, ChatGPT, Cursor…) se usa Fitit: el
> modelo entiende y decide, Fitit guarda, calcula y hace cumplir sus reglas. Y cuando la
> app no da para lo que se le pide, queda registrado para mejorarla.**

## 1. Reparto del trabajo

| El modelo | Fitit |
|---|---|
| Entender lo que dices o una foto, preguntar si duda, planificar, analizar, explicar | Los datos, la aritmética nutricional (`nutrition.py`), emparejar con tus alimentos, validar |
| Proponer | Las reglas de siempre: `NULL` no es `0`, `log_entries` congela, `POST /foods` es la única puerta para tus alimentos |

El MCP es la frontera. **Ninguna herramienta tiene lógica propia**: cada una llama a la
misma función que la ruta REST, como ya hace `food_day.py` con `get_daily_calories`.

## 2. Principios

1. **Para cualquier cliente, no para Claude.** La descripción de cada herramienta se
   entiende sola: qué hace, qué devuelve, cuándo usarla. Para el modelo es la única
   documentación.
2. **Pocas herramientas y por tarea, no un espejo de la API.** Al modelo cada
   herramienta le cuesta contexto y es una opción más entre las que equivocarse: el
   objetivo es del orden de 15.
3. **Anotadas.** `readOnlyHint`, `destructiveHint`, etc. del protocolo, para que los
   clientes pidan confirmación antes de escribir.
4. **Datos, no texto maquetado.** Respuestas compactas, con unidades, con
   `complete`/`incomplete` cuando falte algún nutriente, y con el día de Madrid.
5. **Rangos acotados.** Fecha o intervalo con tope (31 días) para que una pregunta no se
   coma el contexto.
6. **Lo que escribe se deshace.** Toda escritura devuelve sus ids y tiene su deshacer.
7. **Nada destructivo por el MCP.** Ver §4.

## 3. Herramientas por dominio

| Dominio | Leer | Hacer |
|---|---|---|
| Comida | `get_day(fecha)`, `get_days(desde, hasta)` (hasta 31 días), `search_foods(texto, marca)`, `preview_food(items)` (§8) | `log_food(items)` (nombre o `food_id` + cantidad; Fitit empareja con tus costumbres y devuelve lo apuntado y lo que no supo resolver), `edit_entry`, `undo_entries(ids)`, `create_food`, `correct_food`, `correct_measure` (§8) |
| Entreno | `get_training(fecha)` (qué toca y la última vez), `get_exercise_history(ejercicio)` | `log_sets(...)`, `undo_sets(ids)` |
| Actividad | `get_activity(desde, hasta)` (hasta 31 días) | `log_activity`, `correct_activity`: sesiones contadas en resumen, en bloques y sin series; `log_sets`, `correct_sets`: series con ejercicio, carga y repeticiones (`docs/actividad.md` §5). `get_day`/`get_days` traen además `energy`: gasto y balance del día (§8 de ese doc) |
| Cuerpo | `get_trends(desde, hasta)` (kcal y proteína frente al objetivo, peso, pasos, entrenos) | `log_weight`, `log_steps` |
| Planificar | `get_profile()`, `preview_plan(...)`, `get_shopping_list(semana)` (§9) | `save_notes(...)`, `save_plan(...)`: se acepta en el chat, no en la app (§9) |
| Contexto | `get_profile()`: objetivos y reglas | — |
| Mejora | — | `report_feedback(...)`, ver §5 |

`get_daily_calories` se queda en `get_day`.

Decidido al implementar la fase 1 (2026-12-04):

- **Las escrituras llevan `request_id`**, que pone el cliente. Si la respuesta se pierde y
  repite la llamada con la misma clave, Fitit contesta lo mismo sin escribir otra vez
  (`mcp_operations`); la misma clave con otra petición se rechaza.
- **`log_food` apunta cada línea resuelta** y devuelve el resto sin apuntar: `ambiguous`
  (con candidatos, para volver a llamar con su `food_id`), `missing` (no está: darlo de
  alta es de la app) y `needs_amount`. No es todo o nada, a diferencia del lote de la voz:
  ahí una persona revisa la lista entera antes; aquí el chat ve qué entró y qué no, y lo
  apuntado se deshace. Cantidad: gramos, piezas o, sin nada, la tuya de siempre; nunca se
  inventa.
- **`undo_entries` sólo deshace lo que apuntó ese mismo cliente** (cada entrada guarda su
  operación, `log_entries.mcp_operation_id`), todo o nada, y devuelve el plan a como
  estaba con la misma regla que borrar en la app. Lo apuntado en la app o por otro chat no
  se toca. Borrar bloquea antes las filas del plan de esa comida (`FOR UPDATE`): dos
  deshacer de la misma comida a la vez van en serie y la comida no se queda en `swapped`
  sin entrada. Un lote bloquea todas sus comidas de una vez y por id antes de borrar
  ninguna, para que dos lotes que comparten comidas no se interbloqueen.

## 4. Permisos y lo que no entra

- **Leer y escribir se conceden por cliente**, no por vínculo: tabla `mcp_grants`
  (vínculo + `client_id` del token + `access`: `read` o `write`), vacía por defecto. Una
  misma cuenta de Neon puede autorizar a varios chats, y lo que se da a uno no se da a los
  demás. Sin permiso, el cliente no ve nada.
- **Por qué también leer:** el consentimiento de `/consent` lo guarda Neon, que lo
  recuerda por cliente y renueva tokens sin volver a preguntar. Un chat que autorizó el
  texto anterior («leer las calorías») no se distingue por su token de uno que leyó el
  nuevo, y `get_day` da ya el diario entero y días pasados. Lo que el servidor sí puede
  comprobar es una fila suya: el consentimiento explícito es el comando, que sólo ejecuta
  el dueño, `scripts/link_identity.py --subject <sub> --allow-read <client_id>` (o
  `--allow-write`, y `--revoke`). El error del MCP dice el `client_id`. Se comprueba en
  cada llamada; las anotaciones (`readOnlyHint`, `destructiveHint`) sólo orientan al
  cliente sobre cuándo pedir confirmación. Cierra el disparador que el paso 2 de
  `docs/entorno-dev.md` dejó para la primera herramienta que escribe.
- **Leer no escribe nada.** `get_day` no pasa por la ruta de la app, que congela el
  objetivo de hoy al leerlo (`frozen_target`): usa `read_target`, la misma cifra sin
  guardarla.
- **Fuera del MCP**, porque se deciden en la app con su pantalla: borrar historial,
  cambiar objetivos o reglas, corregir o confirmar un alimento y el catálogo. Dar de
  alta un alimento sí entra desde el 2026-12-04, provisional y con su fuente (§8).

## 5. El modelo como catalizador de mejoras

Cuando un chat intenta hacer algo con Fitit y la app no da para ello, ese tropiezo es la
información que hoy se pierde. Se guarda, se cuenta y se decide.

### Qué se registra

Una tabla, `mcp_feedback`, con tres clases:

| Clase | Quién la escribe | Cuándo |
|---|---|---|
| `gap` | El modelo, con `report_feedback` | Una petición concreta tuya no se pudo cumplir con las herramientas o los datos que hay. Ej.: «medio aguacate: no hay fracciones de unidad» |
| `idea` | El modelo, con `report_feedback` | Propone una mejora a raíz de lo que estabas haciendo. Ej.: «`get_day` debería dar la proteína por comida» |
| `signal` | El servidor, solo | Una herramienta falla validando, un alimento queda en «falta», un emparejado duda, o se repite la misma cadena de llamadas (pide una herramienta nueva) |

Cada fila: la herramienta (`tool`), qué se quería hacer (`intent`, 200 caracteres), qué
faltó o qué se propone (`detail`, 500), un ejemplo concreto (`example`, 300), el cliente
(`client_id` del token: qué chat), las fechas y su **evaluación** (`status`, `resolution`,
`resolved_at`). Un texto más largo se rechaza, no se recorta.

- **Datos del diario, los justos.** La descripción de `report_feedback` pide al modelo no
  meter más datos personales que los necesarios. Las `signal` guardan sólo el nombre de lo
  que no se resolvió, sin cantidades ni el resto de la comida. Piezas de un alimento sin
  peso por pieza también dejan señal (`no weight per piece`); una línea sin cantidad, no:
  preguntarla es cosa del chat, no un hueco de Fitit.
- **Quién lo lee:** sólo el dueño, desde la base (Claude Code). Ninguna herramienta MCP
  lee `mcp_feedback`, y cada fila es de su usuario (se borra con él).
- **Cuánto dura:** lo evaluado (`rejected`, `duplicate`, `done`) se borra a los 90 días de
  cerrarse; lo que nadie ha mirado se queda hasta que se evalúe. Se purga al escribir otra
  nota, sin tareas programadas.
- **Un fallo repetido es un incidente:** misma clase, herramienta y texto clave (`intent`,
  o `detail` en una `signal`), sin mayúsculas ni espacios de más, suma `occurrences` a la
  fila abierta en vez de crear otra. Un reintento cuenta, pero no ensucia la lista. Un
  índice único parcial (`uq_mcp_feedback_open_incident`) impide dos incidentes abiertos
  iguales y el recuento sube en una sola sentencia, así que dos llamadas a la vez ni
  duplican la fila ni pierden una ocurrencia. Las señales de una llamada se registran en
  orden de huella (sin repetir) y la purga salta lo bloqueado, para que dos `log_food`
  con los mismos incidentes no se interbloqueen y pierdan lo que sí se apuntó.

- **Gap e idea van separados** y no pesan igual: un `gap` es evidencia de algo que pediste
  y falló; una `idea` es una propuesta que se evalúa. Las dos se guardan.
- **Siempre con el ejemplo real** del momento: ni ideas en abstracto ni conversaciones
  enteras. Lo justo para entender el hueco.
- **Escribir pide confirmación** en los clientes (herramienta anotada como escritura): ves
  cada informe antes de que se guarde.

### Cómo se evalúa

`status`: `new` → `accepted` | `rejected` | `duplicate` → `done`. Toda decisión lleva
su `resolution` (por qué), también los rechazos: es el registro de lo que se evaluó.

1. **Ver.** Cuando lo pidas, Claude Code lee `mcp_feedback` en la base y trae la lista
   agrupada por tema y ordenada por frecuencia: diez `gap` iguales pesan más que una
   `idea` suelta. Sin pantallas nuevas.
2. **Decidir.** Tú decides; lo aceptado entra por el ciclo normal (spec, rama, PR). El
   modelo propone y **nunca cambia la app por su cuenta**, ni abre issues solo.
3. **Comprobar.** Al cerrar algo como `done`, los `gap` y `signal` de ese tema deben
   dejar de aparecer. Si siguen, no estaba arreglado.

Las fases siguientes (§6) se reordenan por lo que diga esta tabla, no por suposición.

## 6. Fases

1. **Comida + mejora**: `get_day`, `search_foods`, `log_food`, `undo_entries`,
   permiso de escritura por cliente y `report_feedback` con la tabla. Entra la `signal`
   barata (lo que `log_food` no encontró o no supo elegir); los fallos de validación y las
   cadenas repetidas, en la siguiente. Spec: `backend/tests/features/mcp_food.feature`.
   **Aceptación en `fitit-dev`, con Claude y con ChatGPT**: OAuth; nada visible sin
   permiso; lectura tras `--allow-read` con la escritura rechazada; escritura aceptada
   tras `--allow-write` de ese cliente. Se adelanta de la fase 4 porque las siguientes dependen de que el flujo valga
   para más de un cliente.
2. **Entreno y cuerpo.**
3. **Tendencias y planificación.**
4. **Producción.** Partida en dos el 2026-12-05. El usuario había pedido «Neon Auth para
   todo», y eso incluía el login de la web y del APK.
   - **4a, el chat en producción.** `integration/mcp` → `main` con `NEON_AUTH_URL`.
     Neon Auth autentica sólo al chat, como en `fitit-dev`, y la web y el APK entran
     como siempre. Se repite con los dos clientes la prueba de la fase 1. Pasos y
     estado: `docs/mcp-produccion.md`.
   - **4b, la app con Neon Auth: es una prueba, no un plan.** La web podría (el SDK
     soporta Vite + React y el backend ya comprueba JWT de Neon por JWKS). El APK es
     lo que la frena. Con Neon sólo hay un plugin de la comunidad
     (`@capgo/capacitor-neon`), y su Google abre el navegador del sistema y vuelve
     por App Links: no acepta el token de Google nativo que usa hoy el APK. Eso son
     más toques para entrar y una dependencia que Neon no mantiene. Además, las
     contraseñas no se importan, y el alta con Google compartido no se cierra.
     Se prueba en `fitit-dev` con el APK de verdad, contando los toques para entrar.
     Sólo sigue adelante si entrar no empeora; si empeora, el login de la app se
     queda como está.

## 7. Abierto

- **ChatGPT y el registro de clientes.** Neon admite CIMD por defecto y DCR si se activa
  (`mcp.dynamic_registration`). Sin verificar, ChatGPT podría necesitar DCR: se comprueba
  en la aceptación de la fase 1. Si hace falta activarlo, cualquier cliente podría
  registrarse, pero sin vínculo y sin permiso de ese cliente no ve ningún diario.
- **Orden de las fases 2 y 3**: lo decide la tabla de §5 en cuanto haya uso.

## 8. Uso diario: contarle al chat lo que has comido

Decidido el 2026-12-04, tras la aceptación de la fase 1. El uso de cada día es abrir el
chat (a menudo por voz, en el móvil) y contar lo comido de un tirón: «esta mañana café
con leche y dos tostadas, a mediodía lentejas y un yogur de Mercadona». Hablar es el
único gesto; el chat **anuncia lo que va a apuntar** y lo apunta.

Contratos de P0 (épica #408) que este apartado usa; la validación conjunta está en
`docs/p0-validacion.md` (#415):

- `docs/identidad-producto.md` (#409): qué producto es un alimento, búsqueda y EAN.
- `docs/trazabilidad-catalogo.md` (#412): de dónde salen las cifras y cómo se corrigen.
- `docs/formatos-comerciales.md` (#413): «medio bote», «una lata», neto y escurrido.
- `docs/cantidades.md` (#411): de dónde sale una cantidad y si es estimación.
- `docs/cocina.md` (#414): aceite por volumen, pulverizador, grasa con alcance, crudo/cocinado.

- **Anuncia y hace; espera sólo si hay algo que decidir.** Antes de escribir, el chat
  llama a `preview_food` (sólo lee) y dice qué va a apuntar con las cifras de Fitit y la
  marca de cada producto. Luego llama a `log_food` con los `food_id` y gramos de esa
  vista previa, así lo anunciado y lo apuntado no pueden diferir. Pide tu «vale» antes
  sólo con un alimento dudoso, una cantidad estimada o al deshacer. Es la regla de los
  mínimos toques llevada al chat: el caso normal no cuesta un turno de más.
- **Las instrucciones del servidor** (`instructions` del MCP, que el cliente carga al
  conectar) dicen todo esto al modelo, para que no dependa de cuál sea: un modelo pequeño
  estimaba 70 g sin decirlo en la aceptación. También: respuestas cortas, para oírse
  (una línea por comida, el total y lo que queda, sin tablas).
- **El día y la franja se dicen.** `log_food` y `preview_food` aceptan `day`, de 7 días
  atrás a hoy (un día que no ha llegado no se apunta); otro día se apunta a su mediodía.
- **La respuesta dice cómo va el día** (`day`: kcal, proteína, objetivo y lo que queda),
  para cerrar con «te quedan 580» sin otra llamada. Desconocido es `null`, no cero.
- **La marca.** Mercadona por defecto, cualquier marca si la dices. En orden: la marca
  dicha manda (`brand`, aparte del nombre), y si no hay ninguno de esa marca no se cambia
  por otro: vuelve `missing` con los que sí hay y su marca. Una cadena se traduce a su
  marca blanca (Mercadona → Hacendado). Sin marca, la voz decide (costumbres, lo tuyo) y,
  si duda, gana uno claro de tu súper (Hacendado, Eroski). La voz de la app no cambia.
  Precisado el 2026-12-08 (#409): ese desempate sólo elige entre lo que puede ser lo
  pedido, así que un fiambre no gana solo a «pollo»; si no queda uno claro, vuelve
  `ambiguous` con candidatos y su identidad. La búsqueda es la misma que la de la app y
  dice cómo casó cada resultado (`match`). Contrato completo: `docs/identidad-producto.md`.

- **Una cantidad estimada se marca, no se pregunta.** Si no dices cuánto y Fitit no tiene
  tu cantidad de siempre, el chat estima una ración y la pasa con `estimated: true`; la
  dice con «≈» («lentejas ≈300 g»). Se apunta como lo comido fuera
  (`entry_source = 'estimated'`, que la app ya enseña «~300 g · estimado») y `get_day` y
  `preview_food` lo devuelven en cada línea. Sigue siendo del chat (se deshace con
  `undo_entries`): «de un chat» lo dice la operación MCP de la entrada, no su origen.
  Sin cantidad no hay estimación: `estimated` sin gramos ni piezas se rechaza.

- **Una corrección se corrige, no se deshace.** «Las lentejas eran 200 g», «eso fue la
  cena de ayer»: `edit_entry` cambia la cantidad (gramos o piezas), la franja o el día de
  **cualquier entrada** de la última semana, también la apuntada en la app. Es «Corregir»
  de la app (`correct`): la cantidad reescala lo congelado y no vuelve a leer el alimento;
  las piezas se pesan con su peso por pieza, que no se adivina. La respuesta trae la
  entrada antes y después, así que una corrección equivocada se corrige de vuelta: borrar
  sigue siendo sólo `undo_entries` de lo suyo. Una cantidad dicha deja de ser estimada.
  No es destructiva para el cliente (anuncia y hace); cambiar de alimento es deshacer y
  apuntar otra vez.

- **Un alimento que falta lo busca el chat y lo da de alta, provisional.** Cuando
  `log_food` devuelve `missing`, el chat busca las cifras por 100 g en una fuente fiable
  (la etiqueta, la web de la marca o del súper) y llama a `create_food` con esa fuente;
  luego lo apunta con su `food_id`, en el mismo turno. Nunca de memoria: sin fuente,
  pregunta. Entra por la misma puerta que `POST /foods` (`add_food`), como
  `source = 'chat'`, con `source_note` y `needs_review`: se apunta ya y queda marcado
  hasta que lo revisas en la app (`POST /foods/{id}/confirm`, o corregirlo con
  `PATCH /foods/{id}`). Fitit no inventa ni completa nada: un nutriente que la fuente no
  da queda desconocido; rechaza kcal que no cuadran con los macros (`kcal_disagreement`)
  y un alimento que ya tienes con ese nombre y marca, dando su id. Con `piece_grams`
  lleva su ración «unidad», y se apunta por piezas. Deshacer lo apuntado no borra el
  alimento: un alimento no se borra, se corrige. Decidido el 2026-12-04: la fuente la
  pone el chat (no Fitit consultando Open Food Facts), se apunta antes de revisar, y la
  pantalla de revisión va en el PR siguiente.

- **Se confirma en el chat, antes de darlo de alta.** Decidido el 2026-12-05, más tarde
  y por encima del punto siguiente: la revisión en la app no la hacía nadie, porque la
  app no se abre. El chat enseña nombre, marca, cifras por 100 g, el peso de la unidad y
  la fuente, y espera tu «vale» o tu corrección; con él llama a `create_food` con
  `user_confirmed` y el alimento entra revisado. Cuesta un turno más, sólo la primera vez
  que aparece un alimento. Sin «vale» (no hubo a quién preguntar) entra provisional, y
  vale lo de abajo.
- **Se revisa en la fila del diario.** Decidido el 2026-12-05. La fila de un provisional
  dice «· provisional»; su hoja enseña las cifras por 100 g y la fuente, con «Confirmar
  cifras» (tocar la fila y confirmar: 2 toques) y «Corregir alimento». Sin pantalla nueva
  ni lista aparte. Corregirlo rehace **todas** sus entradas, de cualquier día, porque sus
  cifras no fueron ciertas ninguno; revisado, vuelve a congelar (`CLAUDE.md`,
  «`log_entries` congela»).

- **Nadie pesa: medidas de casa.** Decidido el 2026-12-05. Por voz se dicen cosas que
  se cuentan, y el chat no pide pesar ni hacer fotos. `log_food` acepta `measure` y
  `count` («dos cucharadas», «medio plato»). Las de cocina (cucharada, cucharadita, vaso,
  taza) tienen su tamaño estándar. Una de casa («plato», «cuenco», «cucharón») la estima
  el chat la primera vez (`measure_grams`), entra como estimada y queda como ración tuya
  de ese alimento; las siguientes pesan lo mismo y **siguen siendo estimación** hasta que
  la confirmas o la recalibras (rediscutido el 2026-12-08, #411: repetir una cifra que
  nadie midió no la hace cierta; `docs/cantidades.md`). Lo que hace
  fiable el registro es que la medida no cambie, no que sea exacta: la tendencia del peso
  corrige el resto. Pesar el plato una vez en la app (tu ración) la fija para siempre.
  Comiendo fuera, el chat estima la ración de restaurante, aceite incluido, sin preguntar.
- **Corregir una medida, no una ingesta.** Decidido el 2026-12-08 (#410). Una medida
  aprendida sólo cambia por una acción explícita: «mi cuenco es de 350 g» la corrige con
  `correct_measure(food_id, measure, grams)`, y `forget: true` la olvida (vuelve a valer la
  del alimento si la tiene; si no, el chat la estima otra vez con `measure_grams`). Una vez
  distinta («hoy el cuenco iba más lleno, unos 300 g») no es una corrección: se apunta en
  gramos y la medida no se toca; un `measure_grams` con la medida ya guardada se ignora,
  y desde el 2026-12-08 (decisión del usuario) la línea lo dice: si difiere de la tuya,
  `ignored_measure_grams` trae lo que mandó el chat y `measure_note` le dice que use
  `correct_measure` si tu medida cambió o gramos si fue una vez.
  En la app, guardar la ración (`POST /foods/{id}/portions`, también al pesarla una vez) es
  la misma corrección explícita, y `DELETE /foods/{id}/portions/{portion_id}` la olvida
  (sólo las tuyas: `PortionOut.mine`). Las dos puertas escriben por `app/my_measures.py`.
  Nada de esto mueve lo ya apuntado: las entradas guardan sus gramos y no apuntan a
  `portions`.
- **De dónde salen las cifras.** Decidido el 2026-12-08 (#412). `search_foods`,
  `find_barcode`, `preview_food`, `create_food` y `correct_food` devuelven
  `provenance` (origen, referencia, por 100 g o 100 ml, revisión y su fecha) y sólo
  CIQUAL es `official`: el chat no presenta como oficial lo que viene de Open Food
  Facts, una etiqueta, una web o del usuario. `correct_food` corrige también la
  identidad (variante, estado, súper, fabricante) y la base (`per`), por la misma
  `fix_food` que la app, y cada alta, corrección o confirmación queda en el historial
  del alimento. Contrato: `docs/trazabilidad-catalogo.md`.
- **Lo mismo que ayer.** «Lo mismo que ayer en la cena», «el desayuno de siempre»: el
  chat lee ese día con `get_day` (para «el de siempre», el último día que tuvo esa
  comida) y apunta sus entradas otra vez por `food_id` y gramos, en una llamada. No hay
  herramienta nueva: sólo que cada entrada de `get_day` dice de qué alimento es.
- **El peso, en una frase.** «Hoy 98,6»: `log_weight` guarda la pesada del día como la
  app (una por día; la segunda la corrige; hasta 7 días atrás) y devuelve la tendencia
  (`app/weight.py`), que es lo que el chat contesta, no el número suelto. Es lo que
  hace fiable un registro a ojo, así que pesarse no puede costar abrir la app.
- **Quitar la franja.** `edit_entry` con `clear_meal_slot` deja una entrada sin comida
  asignada (`meal_slot` vacío no podía distinguirse de «no cambiar»). Lo pidió ChatGPT
  en la primera nota de producción.

### La tarjeta de lo apuntado (prueba, 2026-12-29)

`log_food` puede contestar con una tarjeta que se toca, en los chats que admiten MCP Apps
(Claude, ChatGPT). En los demás no cambia nada: sigue el texto.

- **Qué hace.** Una fila por entrada, con `−` y `+`, y `Deshacer`. Corregir un número pasa de
  otro mensaje a un toque. Llama a `edit_entry`, `undo_entries` y `get_day`: ni permisos ni
  herramientas nuevos.
- **No calcula calorías.** Las de cada fila y las del día las dice Fitit al guardar; mientras,
  `…`. Por eso no lleva el total de la comida. Lo desconocido es `—`.
- **En qué cuenta.** La medida de la entrada; si dijiste piezas, piezas; si no, gramos de 10 en 10.
- **Al reabrir la conversación** el chat repite el resultado de entonces, así que mira en
  `get_day` cómo está ahora.
- **Le cuenta al modelo** lo que tocaste (`ui/update-model-context`), si el chat lo admite.
- Una sola página sin nada de fuera: `app/mcp_card.html`, probada en
  `frontend/src/tarjetaChat.test.js`. La letra es la del sistema: el marco no deja cargar otra.
- **Por comprobar en `fitit-dev`:** que se ve en el móvil en Claude y en ChatGPT, y si piden
  permiso en cada toque.

### La tarjeta de la receta guardada (2026-12-31)

`save_dish` contesta con otra tarjeta, de la misma página (`app/mcp_card.html`) y con su propia
dirección, `ui://fitit/receta.html`: el chat puede tener guardada la de antes.

- **Qué enseña.** El nombre; `Guardada` (o `Ya la tenías`, o `Corregida`), las raciones y, si se
  leyó del vídeo, `sacada del vídeo`; cada ingrediente con su cantidad para todas las raciones,
  con `≈` si es estimada; y `529 kcal por ración`, arriba y en grande.
- **Los pasos**, plegados al final: `Ver los 7 pasos` los abre ahí mismo, 1 toque. Para cocinar está la
  app, que no apaga la pantalla y resalta el paso por el que vas.
- **Cómo se cocina**, entre las kcal y los ingredientes: `Air fryer 180 °C · 12 min`, una etiqueta por
  aparato o técnica. Lo manda el chat en `cooking` y se guarda en `dishes.cooking_json`; `≈` en lo que
  deduce. Se respeta el aparato de la receta: no pasa el horno a air fryer si no se lo pides. En las
  recetas de antes no se sabe, y no sale.
- **La miniatura**, sólo si la receta viene de YouTube: sale del enlace guardado, y tocarla abre el
  vídeo (`ui/open-link`). El recurso declara `https://i.ytimg.com`, lo único que carga de fuera. De una
  web no hay imagen: habría que declarar su dominio de antemano. Si no carga, la tarjeta va sin ella.
- **Tocar `−` o `+` corrige esa cantidad**, que deja de ser estimada. De 1 en 1 g por debajo de
  10, de 5 en 5 hasta 50, de 10 en 10 hasta 500 y de 50 en 50 desde ahí. No quita ingredientes ni
  borra la receta: un plato se corrige, no se borra. Corregir un número: de otro mensaje a 1 toque.
- **Una receta es un solo objeto.** Lo tocado se guarda junto con `save_dish`, sobre lo que
  `get_dish` dice en ese momento. Si ya no lleva los mismos ingredientes, no escribe: enseña la de
  ahora y `La receta ha cambiado. Prueba otra vez.`
- **Lo que Fitit no conoce** se ve con su cantidad, deja las kcal en `—` y conserva su línea.
- **`sacada del vídeo`** lo sabe por el intento de importarla: cuando se purga, deja de decirse.

### La tarjeta de la receta, antes de guardarla (propuesta, 2026-12-31, sin implementar)

**El caso.** Al importar un Short sin decir «guárdala», el chat llama a `preview_dish`, que no tiene
tarjeta: enseña las cifras en una tabla suya. La tarjeta llega con `save_dish`, cuando ya está
decidido. Y cada `save_dish` del modelo pinta otra: ese día salieron dos de la misma receta, una al
guardar y otra al añadirle `cooking`, que el chat no conocía porque tenía cargada la definición
anterior de la herramienta.

**Qué cambia.** `preview_dish` contesta con la misma tarjeta, sin guardar, y se guarda desde ella.

| Camino | Hoy | Propuesta |
|---|---|---|
| Enlace + «guárdala» | 0 toques, 1 tarjeta | igual: va directo a `save_dish` |
| Enlace, mirar y guardar | tabla + un mensaje («sí») | 1 toque en `Guardar receta`, 1 tarjeta |
| Corregir gramos antes de guardar | otro mensaje | 1 toque por paso en `−` o `+` |

`Guardar receta` no es un trámite: es la decisión de tenerla o no. Después, `−` y `+` siguen
guardando solos, como ahora.

**Qué se ve**

- **Sin guardar:** `Sin guardar · 1 ración · sacada del vídeo`, las kcal, cómo se cocina, los
  ingredientes con `−` y `+`, los pasos y, al pie, `Guardar receta`.
- **Al tocarlo:** `Guardando…`, desactivado. Después el sello pasa a `Guardada` y el botón se va. La
  tarjeta es la misma y sigue siendo la de siempre.
- **Si ya la tenías** (`already_saved`): enseña la guardada, con `Ya la tenías` y sin botón. No se pisa.
- **Si falla:** `No se ha podido guardar. Prueba otra vez.` El botón vuelve y no se pierde lo tocado.
- **Lo que Fitit no reconoce** no impide guardar, igual que hoy: kcal en `—` y su aviso.

**Cómo**

1. `preview_dish` lleva `meta.ui.resourceUri` con una dirección nueva, `ui://fitit/receta-previa.html`,
   la misma `mcp_card.html` y el mismo permiso para `i.ytimg.com`. `save_dish` pasa también a una
   dirección nueva si su página cambia: el chat puede tener guardada la anterior.
2. `preview_dish` acepta `cooking` y devuelve además `cooking`, `notes`, `source_url` (la canónica) y
   `from_video`. `unresolved` sólo trae el texto: sus gramos y su `source_text` salen de lo pedido
   (`ui/notifications/tool-input`).
3. **La tarjeta no calcula.** Tocar `−` o `+` sin guardar vuelve a llamar a `preview_dish` con esos
   gramos; mientras, `…`. Quien cambia una cantidad la deja de tener estimada.
4. `Guardar receta` llama a `save_dish` con la receta entera, los `food_id` ya emparejados,
   `import_attempt_id` y `user_confirmed: true`: el toque es el «sí». Reintenta con la misma
   `request_id`. Desde ahí usa el `dish_id` y el código que ya corrige la guardada.
5. **Al modelo** se le dice por `ui/update-model-context` que está guardada y su `dish_id`, para que un
   «guárdala» posterior no la guarde otra vez.
6. `import_recipe` dice al chat: sin «guárdala», llama a `preview_dish` y no repitas su tabla.
   `save_dish` dice: manda todo en una llamada; no la repitas para completar algo que el usuario no ha
   pedido.
7. `n_changed_by_user` no cambia: compara la **primera** vista previa del intento con lo guardado, así
   que cuenta también lo tocado en la tarjeta.

**Al volver a abrir la conversación** el chat repite la vista previa de entonces. Con enlace, la
tarjeta vuelve a llamar a `preview_dish` y `already_saved` dice si ya está. Sin enlace, mira en
`get_dish` por nombre y sólo la da por guardada si el nombre es idéntico (no puede haber dos).

**Lo que no arregla.** Si pides un cambio escribiendo, `save_dish` pinta otra tarjeta: la tarjeta la
decide la herramienta, no la llamada. La anterior se queda como estaba hasta reabrir la conversación.
Tocarla no pisa nada: antes de escribir lee `get_dish`, y si han cambiado los ingredientes avisa.

**Por comprobar antes de construir,** en un chat real del móvil: que `save_dish` llamada desde la
tarjeta no pinta otra, y si el chat pide permiso en cada toque. Si lo pide, el paso 3 no compensa y
las cantidades se tocan sólo una vez guardada.

**Pruebas**

- `preview_dish` anuncia la tarjeta, devuelve lo nuevo y sigue sin escribir ningún plato.
- Un toque en `Guardar receta` hace una sola `save_dish`; dos toques seguidos, también una.
- Tocar `+` antes de guardar no llama a `save_dish`, y lo guardado lleva esa cantidad sin `≈`.
- Con `already_saved` no hay botón. Con un fallo, el botón vuelve y lo tocado sigue ahí.
- Al reabrir después de guardar, sale `Ya la tenías` y no `Sin guardar`.
- `n_changed_by_user` cuenta lo cambiado en la tarjeta.

**Fuera:** elegir en la tarjeta entre los candidatos de un ingrediente, cambiar raciones o el nombre, y
quitar ingredientes. Se siguen pidiendo escribiendo. Sin migraciones ni permisos nuevos.

### Platos caseros: dictarlos y repetirlos por su nombre (#504)

Decidido el 2026-12-19. Cocinas al día y casi siempre lo mismo. `log_food` y
`preview_food` aceptan un `dish` opcional (`app/mcp_dish.py`); sin él se comportan
exactamente igual que antes.

- **`{name}` + `items`:** la primera vez («lentejas con chorizo: lentejas, chorizo,
  patata y aceite»). Se apunta como siempre y las tomas quedan en el diario como **un
  plato** con ese nombre y 1 ración: el mismo grupo de #503, con su fila, su − / + y su
  deslizar para borrar.
- **`{name}` sin `items`:** las siguientes. El servidor busca tu **última vez** con ese
  nombre plegado (`fold_exercise_name`, sin FTS5) y repite los gramos que quedaron en el
  diario, correcciones incluidas; las cifras se calculan al apuntar, como cualquier toma.
  `preview_food` lo enseña como una línea con su total y `from_day`, para el «Como el
  martes: …». Con `servings`, escala los gramos respecto a las raciones de esa vez.
- **`{dish_id, servings}`:** un plato de Tus platos (p. ej. el que guardó `save_dish`).
- **Prioridad:** tu última vez gana a la receta guardada del mismo nombre; sin última
  vez, Tus platos por nombre. Un nombre que sólo **se parece** a otros nunca se elige:
  vuelve `dish_unresolved` «ambiguous» con los candidatos y el chat pregunta.
- **Sin nombre, lo nombra el chat** (2026-12-19): si le das sólo los ingredientes de un plato
  cocinado («lentejas, chorizo, patata y aceite»), le pone un nombre corto de menú y lo dice al
  anunciarlo, sin preguntar. Cosas comidas a la vez («un yogur y una manzana») no son un plato.
  El nombre se cambia en la app (hoja del plato → tocar el nombre, `PATCH
  /food-log/groups/{id}` con `name`), y el chat lo reconoce después por el nombre nuevo.
- **Entero o nada:** un plato con un ingrediente sin resolver no apunta nada. Apuntar la
  mitad y arreglar el resto con otra llamada haría un segundo plato.
- **Los dictados no entran en Tus platos ni en `foods`:** viven en las tomas. Qué parte
  de lo apuntado por el chat entra agrupado se mide por `group_id` no nulo en las tomas
  con `mcp_operation_id`.

## 9. La primera consulta y el plan

Decidido el 2026-12-06. Spec: `backend/tests/features/mcp_consultation.feature`.

**Por qué.** El plan de la app está construido entero y no se usó: de 140 comidas
planificadas en cinco semanas se contestaron 2, y no hay plan desde octubre. Los 17
platos que generó Groq no se han apuntado ni una vez. No falló la idea de un plan —la
rutina es lo que sostiene la adherencia y lo que evita los deslices de improvisar—,
falló que el plan dejaba todo el trabajo al usuario: montar platos, generar la semana,
abrir la app para confirmar cada comida. Lo que sí revivió el registro fue hablar: cero
días apuntados en noviembre, y vuelta en cuanto existió el chat.

El modelo es un nutricionista: una primera consulta en la que pregunta, una ficha con
lo que aprende, un plan, una charla corta cada día y una revisión cada semana. Esta
sección es la consulta y el plan; la charla diaria y la revisión del domingo van en
sus propios specs. El chat que piensa lo paga el usuario en su suscripción: Fitit no
llama a ningún modelo para esto.

**Nombre.** En el chat esto se llama **plan** (decidido el 2026-12-06; se escribió como
«pauta»): qué plato va en cada comida de cada día, igual todas las semanas hasta que
haya otro. En la base sigue siendo `Pauta`, y lo que la app llama plan —la semana con
sus gramos, `plans`— sale de él. La importación del PDF del nutricionista sigue
hablando de pauta, porque eso es lo que trae el PDF.

**Herramientas nuevas** (14 en total):

| Herramienta | Qué hace |
|---|---|
| `get_profile` (lee) | Objetivos, días en que entrenas, lo que sueles comer en cada comida, tus platos, el plan vigente y la ficha |
| `save_notes` (escribe) | Guarda la ficha entera, sustituyendo la anterior |
| `preview_plan` (lee) | El plan propuesto con las cantidades de Fitit, día a día, sin guardar nada |
| `save_plan` (escribe) | Guarda los platos nuevos y el plan, con el «vale» del usuario |
| `plan_dish` (escribe) | Pone un plato en una comida que aún no ha pasado: rellena un hueco de cocina o cambia el plato de mañana |
| `get_shopping_list` (lee) | La lista de la compra de la app para una semana planificada (sin semana: la que viene si tiene plan, si no la actual), con marca, gramos, envases y pasillo. Sin plan lo dice. Mandarla a Taski sigue siendo de la app (2026-12-06) |

**Decisiones:**

- **El plan es un menú fijo por día y comida, no una lista de opciones.** Es el
  modelo que ya existe (`Pauta`, el del PDF), y es lo que pide la rutina: no hay que
  decidir nada en cada comida. Además, «hoy todo según el plan» tiene que tener un
  solo significado para la charla de la noche. Cambiar un plato un día concreto es de
  esa charla, no del plan.
- **Lo que comes de verdad es la materia prima.** `get_profile` da, por comida, lo que
  más se repite en tu diario de las últimas 8 semanas, con su cantidad habitual y en
  cuántos días se basa. Sin diario lo dice, no lo adivina. Una costumbre de
  entrenamiento es un día de la semana entrenado al menos dos de las últimas cuatro.
- **El modelo dice qué; Fitit dice cuánto.** Los platos llevan proporciones y el
  ajustador pone los gramos contra tu objetivo, como en una pauta del PDF. Los
  ingredientes de un plato nuevo se dicen por su nombre y Fitit los casa como en
  `log_food`; lo que no casa vuelve como `ambiguous` o `missing` y ese plato no suma.
  Más hidrato el día de entreno no se escribe: el plan ya lo mueve tras el primer set.
- **El «vale» se da en el chat, y sin él no hay plan.** Es el mismo motivo que movió
  la revisión de los alimentos al chat (§8): la app no se abre. A diferencia de un
  alimento no hay plan provisional, porque un plan que nadie aceptó no se sigue.
  Guardar exige `user_confirmed` y cada ingrediente por el `food_id` que dio la vista
  previa, así lo anunciado y lo guardado no pueden diferir. Es todo o nada.
- **Empieza mañana.** Lo pasado no se replanifica y hoy ya ha empezado. Guardada en
  domingo, es la semana siguiente entera. Si esta semana no tenía plan, los días hasta
  hoy se quedan sin él, en vez de ganar un plan que no existía cuando se vivieron.
- **El plan dice las cuatro comidas de cada día**: un plato o un hueco de cocina.
  Con el PDF, lo que la pauta del PDF calla lo elige el generador; desde el chat eso traería
  platos de los que nadie habló, que es justo lo que no se usó. Un hueco lleva un
  plato: dos en el mismo se rechazan diciendo cuál, en vez de quedarse con el primero
  en silencio como hace el PDF.
- **La rutina es el esqueleto y la cocina tiene sus huecos.** Para quien cocina por
  gusto, la variedad no se improvisa: se reserva. Un **hueco de cocina** es una comida
  del plan sin plato que guarda su parte del día. Se rellena después, hablando
  («el sábado quiero hacer ramen»), con `plan_dish`. Por defecto el chat propone dos:
  la cena del sábado y la comida del domingo. La idea la pone el usuario: el modelo
  propone platos correctos pero sorprende poco (dieta-planificada.md §39).
- **Un plato puede ser intocable** (`fixed`). Lo que se cocina por gusto es lo que es:
  el ajustador no le baja los fideos al ramen, y el día lo cuadran las otras comidas,
  que sí escalan. Es la decisión 21 del §39, que ya estaba construida: es `is_block`
  de los platos, y el generador ya le dejaba los gramos y hacía que el resto del día
  compensara. El chat sólo la usa (`fixed` en un plato nuevo, `fixed` en cada comida
  de la respuesta). Si ni cediendo las otras comidas hasta la
  mitad cabe, no se recorta a escondidas ni se prohíbe (un cocido de domingo es
  legítimo): la vista previa dice cuánto se pasa ese día y el «vale» es del usuario.
- **`plan_dish` cambia el plan, no el diario**, y sólo lo que no ha pasado ni se ha
  dicho. Es «Otros platos» del plan (`PUT /plans/entries/{id}/dish`). Anuncia y hace,
  como `edit_entry`: devuelve el día antes y después y se deshace poniendo otro plato.
- **La ficha** es texto libre de hasta 2000 caracteres: horarios, lo que no comes,
  dónde fallas. Vive en Fitit para que cualquier chat, o una tarea programada, te
  conozca sin volver a preguntar. Se manda entera cada vez (no crece sin fin), lo que
  sobra se rechaza y no se recorta, y Fitit no calcula con ella.
- **Sigue en la app** (§4 no cambia): los objetivos y las reglas. La consulta los lee.
  Quitar una comida del día («no meriendo») tampoco entra: el plan reparte el día en
  cuatro y cambiar eso es otra decisión.

**Decidido al implementar la vista previa y el guardado (2026-12-06):**

- **La vista previa es el guardado deshecho.** `preview_plan` da de alta los platos y
  el plan, propone la semana con el mismo generador que `POST /plans`
  (`proponer_semana`, `routers/plans.py`) y deshace la transacción al acabar. Así lo
  que se enseña es lo que se guardaría, sin una segunda cuenta que se pueda separar.
- **Enseña la semana entera del día en que empieza**, de lunes a domingo, y marca
  `planned` en los días que guardar planifica. Una consulta del sábado vería si no un
  solo día, y el plan es de siete.
- **Un plato a medio casar guarda su parte del día.** Mientras un ingrediente no casa,
  esa comida no suma (`counted: false`) y el resto del día se ajusta como si su parte ya
  estuviera comida: una comida reservada, que es la misma pieza que usará el hueco de
  cocina. El total del día deja fuera lo que no cuenta, a propósito.
- **Guardar planifica de mañana al domingo** (`planificar_desde`): lo anterior a mañana
  y lo ya contestado (hecho, cambiado, saltado) se quedan; lo demás se sustituye. Sin
  plan esa semana, se crea sólo con los días desde mañana. Un plan ya generado de una
  semana posterior no se toca: se rehace al abrirlo o en la revisión del domingo.
- **El día que se pasa lo dice la vista previa** (`off_target_kcal`): cuánto se aleja
  del objetivo cuando es más de un 2 %, en positivo si se pasa. Un 2 % es menos de lo
  que mueven el redondeo de los gramos y una ración a ojo.
- **`plan_dish` pone la receta** en una comida normal: una ración, como «Cambiar» en
  Semana, con la misma función (`poner_plato`), y la comida queda por confirmar. En un
  hueco de cocina, no: ver abajo.
- **Un plato nuevo se da de alta como los del PDF** (`_plato_de`), con las comidas en
  que el plan lo pone como sus `slots`. Un nombre que ya tienes es ese plato, con su
  receta; un sitio donde comes fuera no entra en un plan.

**Decidido al implementar los huecos de cocina (2026-12-06, fase 3b):**

- **Un hueco de cocina es una comida sin plato**: `dish_id` NULL en la pauta y en el
  plan (migración `e8b3f1a6d274`). En el plan congela su parte del día en
  `reserved_json`, como un plato congela sus gramos: el día suma con ella, la compra no
  la cuenta y el generador la trata como una comida reservada. La pauta del PDF sigue
  sin escribir casillas vacías: lo que calla lo elige el generador.
- **Rellenarlo** es lo mismo desde la app («Cambiar la comida» en Semana) que desde el
  chat (`plan_dish`): `poner_plato` → `_llenar_hueco`. Un plato que escala se ajusta a
  la parte del hueco, con la holgura de un plato de pauta (×0,5–×2, también lo que no
  tiene banda), y el resto del día no se mueve. Uno intocable entra con su receta y las
  demás comidas sin decir de ese día le hacen sitio, con el mismo reajuste que una
  comida fuera (`_reservar_fuera`). Si el que había era intocable, cambiarlo reajusta
  también, para que las demás vuelvan a lo suyo. Los otros días no se mueven nunca.
  La parte guardada se queda en la fila aunque ya tenga plato: el hueco lo sigue siendo
  si se cambia de plato.
- **`plan_dish` acepta un plato nuevo** (`dish`), casado por nombre como en
  `preview_plan`. Con un ingrediente sin casar no se planifica ni se da de alta nada, y
  el rechazo dice los candidatos con su `food_id`.
- **Un hueco sin plato no se confirma** (422, «un hueco de cocina se confirma con su
  plato»): no hay nada que apuntar. La app lo llama «Hueco de cocina», con sus kcal, y
  no enseña «Lo comí» ni «Comido»; sí «Lo cambié», «Fuera», «Me lo salté», «No sé» y,
  en Hoy, «Otra cosa». `get_profile` enseña los huecos del plan vigente (`cooking`).
- **Queda como está:** rellenar con un intocable reajusta las demás comidas desde la
  receta, así que un día al que el entreno ya le movió el hidrato lo pierde, igual que
  al reservar una comida fuera.

**Toques.** Hoy, tener un plan es montar platos (o importar un PDF), generar la semana y
confirmar cada comida en la app. Con la consulta, 0 toques: una conversación de unos
15 minutos una vez y un «vale». Rellenar un hueco de cocina es una frase.

**Queda fuera, para los specs siguientes:**

- **La charla de la noche:** `get_day` con lo planificado del día, y apuntar «según el
  plan» con los gramos que el plan congeló.
- **La revisión del domingo:** balance de la semana, ajustar el plan y planificar la
  semana siguiente. Hasta que exista, sólo la primera semana de un plan queda
  planificada por el chat.
- **Comprobar que la tarea programada del chat** puede usar el conector sola. De eso
  depende que la charla y la revisión las empiece el chat.
- **Lo que rodea a la cocina:** que el viernes el chat pregunte «¿qué cocinas
  mañana?»; guardar como plato lo que te salió bien («esto me ha salido buenísimo»);
  una propuesta semanal marcada como «prueba algo distinto» en la revisión (decisión
  22 del §39); leer la receta de un enlace sin que el modelo invente los ingredientes,
  como ya hace `dish_from_idea`; y que la olla del domingo cubra comidas de la semana
  (tandas).
