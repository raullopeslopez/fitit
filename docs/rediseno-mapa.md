# Mapa de funciones del rediseño (E4.0)

Issue #472, épica #471. Red de seguridad de la migración (`docs/rediseno.md` §7.1):
**nada sale de este mapa sin una decisión.** Destinos según el reparto de §3:
**Resumen**, **Entreno**, **Comida**, **Tú** o **sin pantalla**.

## Cómo está hecho

- **Fuente de funciones:** los títulos `Feature:` / `Scenario:` de los 54 `.feature`
  (todos en `backend/tests/features/`; el frontend no tiene `.feature`). 949 escenarios.
- **Fuente de pantallas:** qué monta `App.jsx` por pestaña y qué importa cada pantalla,
  más sus controles visibles (`aria-label`, títulos, textos de botón) leídos con grep.
- **Granularidad:** una fila por `Feature`, no por escenario. Cuando los escenarios de una
  feature van a sitios distintos, la fila se parte. Los escenarios de pura regla (validación,
  aislamiento entre usuarios, idempotencia) siguen a su feature: no tienen pantalla propia.
- **No leído:** el cuerpo de los escenarios ni los componentes enteros. Donde un destino
  depende de un detalle que no he visto, está en «Por decidir».

## Hoy: qué monta cada pestaña

| Pestaña hoy | Componente | Dentro (lo que se ve) |
|---|---|---|
| **Hoy** | `Comida` | `ObjetivoLinea` (→ `ObjetivoSheet`), `Marcador`, `Voz` (dictar), `SinDecir`, `HoyComida`; buscar alimento, alta de alimento (código de barras, foto del envase), editar entrada, «Tus cantidades», raciones, hueso que ha sobrado, procedencia |
| **Semana** | `PlanPantalla` | `SemanaSimple` / `Plan` (con `Fuera`, `Dish`, `EsperaIA`), `TusPlatos`, `ListaCompra` (→ Taski), `ImportarPlan` (PDF / texto); «Esta semana no hay plan» |
| **Historial** | `Days` | Lista ESTA SEMANA / ANTES, «Anotar otra fecha», acciones del día, `DiaDetalle` (comida del día + entrenos, «Toca un ejercicio para corregirlo»), pasos del día |
| **Progreso** | `Progress` | Evolución, Marcas / Récords, Series por músculo, Sesiones, Ejercicio (fusionar con otro), periodo ←/→, `Rhythm`, `Weight`, `OchoSemanas`, `DiasCuidados` |
| **Tú** | `Perfil` | Tu objetivo (`Objetivo`), Tus datos (sexo…), Tu comida (`TusSitios` → «Comer fuera»), Entreno (descanso, semana de descarga, pantalla activa), Apariencia (tema), cerrar sesión |
| (pantalla completa) | `Workout` | Series (sumar/restar rep, peso, km, minuto), descanso ±15 s, nota, «¿Cuántas te quedaban?», fuerza o cardio, ejercicios de hoy, nombres de otros días |
| (sin pestaña) | `Login`, `Register`, `GoogleSignIn`, `ColdStart` | Entrar, registrarse, Google, espera del arranque en frío |

## El mapa

| Función (feature · nº escenarios) | Dónde está hoy | Dónde va |
|---|---|---|
| **Entreno** | | |
| Apuntar una serie (`log_set` 5, `bodyweight_set` 3, `set_moment` 4) | `Workout` | Entreno (pantalla completa, como hoy) |
| Corregir una serie (`correct_set` 2) | `Workout`; `DiaDetalle` «Toca un ejercicio» | Entreno |
| Nota del ejercicio (`exercise_note` 3) | `Workout` → Editar nota | Entreno |
| Marcas anteriores (`previous_marks` 8) | `Workout` | Entreno |
| Mejores marcas (`best_marks` 6) | `Workout` (título «Más peso que nunca»); Progreso → Marcas/Récords | Entreno → récords |
| Qué sueles hacer después (`next_exercise` 10) | `Workout` → ejercicios de hoy | Entreno |
| Entrenado estos días (`recently_trained` 8) | `Workout` / seguir o empezar | Entreno → seguir o empezar |
| Quitar un ejercicio de un entreno (`remove_exercise_from_workout` 5) | `Workout` | Entreno |
| Series por músculo (`secondary_muscles` 14) | Progreso → Series por músculo | Entreno → series por músculo |
| Ritmo por músculo: días de las últimas 4 semanas y hace cuánto, lo más olvidado primero; una fila abre su calendario y su última sesión | Progreso → `Rhythm` | Entreno → junto a series por músculo |
| Duración de la sesión (`session_length` 6) | Historial (feed de días); Progreso → Sesiones | Entreno → todos tus entrenos |
| Lo más nuevo primero (`newest_first` 3) | Historial | Entreno → todos tus entrenos |
| Limpiar ejercicios: borrar, fusionar, renombrar (`manage_exercises` 5) | Progreso → Ejercicio → Fusionar con otro | Entreno (ver *Por decidir* 5) |
| Entreno de otra fecha | Historial → «Anotar otra fecha» | Entreno → todos tus entrenos |
| Ajustes de entreno: descanso, descarga, pantalla activa | Tú → Entreno | Tú |
| **Comida** | | |
| Apuntar lo que como (`food_log` 4, `meal_subtotals` 5) | Hoy | Comida → el día |
| Lo de siempre (`frequent_foods` 6) | Hoy | Comida → el día |
| Tus cantidades (`usual_amounts` 5) | Hoy → «Tus cantidades» | Comida |
| Medidas caseras (`household_measures` 16) | Hoy → cantidad / unidad | Comida |
| Formatos comerciales (`commercial_formats` 12) | Hoy → cantidad | Comida |
| Alimentos con hueso (`bone_in_foods` 15) | Hoy → «Hueso que ha sobrado» | Comida |
| Escanear código (`scan_barcode` 21) | Hoy → Alta → Código de barras | Comida |
| Leer la etiqueta (`read_label` 10) | Hoy → Alta → Foto del envase | Comida |
| Qué producto es (`product_identity` 27) | Hoy → detalle del alimento / marca | Comida |
| Procedencia y corregir alimento (`food_provenance` 19) | Hoy → detalle → Procedencia, Corregir | Comida |
| Dictar (`voice_logging` 32) | Hoy → Dictar (`Voz`) | Comida |
| Energía: escenario y cierre del día (`energy_v2` 10; 1 es del chat) | Hoy → `Marcador` | Comida → el día (el escenario del chat: sin pantalla) |
| Objetivo del día en la cabecera | Hoy → `ObjetivoLinea` | Comida (ver *Por decidir* 3) |
| Días de comida pasados | Historial → `DiaDetalle` (parte Comida) | Comida → historial de comidas (tira de días) |
| Tus platos (`dishes` 8) | Semana → `TusPlatos`; Tú | Comida → Semana y compra (ver *Por decidir* 6) |
| Ideas de platos (`dish_ideas` 12, `dish_from_idea` 18, `idea_to_plan` 5) | Semana / Hoy | Comida → Semana y compra |
| Proponer platos (`propose_dishes` 23) | Semana → `TusPlatos` | Comida → Semana y compra |
| La semana generada (`plan_week` 54) | Semana → `Plan` / `SemanaSimple` | Comida → Semana y compra (sólo con plan) |
| Pauta del nutricionista (`pauta` 7) | Semana | Comida → Semana y compra |
| Plan desde PDF (`plan_import` 11) | Semana → PDF del plan / Plan en texto | Comida → Semana y compra |
| Lista de la compra (`shopping_list` 4, `shopping_to_taski` 9) | Semana → `ListaCompra` | Comida → Semana y compra |
| Ticket del súper (`ticket` 11) | Semana / Hoy | Comida → Semana y compra |
| Revisión semanal (`weekly_review` 17) | Semana al planificar (y aviso en Hoy) | Por decidir 4 |
| Comer fuera / tus sitios | Tú → `TusSitios`; `Plan` → `Fuera` | Tú (sitios); Comida → Semana (comida fuera del plan) |
| **Resumen** | | |
| Días que me cuidé (`cared_days` 4) | Progreso → `DiasCuidados` | Retirado de la pantalla (#532); la ruta sigue para los APK de antes |
| Ocho semanas / evolución | Progreso → Evolución, `OchoSemanas` | Resumen → la fase en cifras |
| Peso: pesarse, tendencia, último (`body_weight` 11) | Progreso → `Weight` | Resumen → puerta Cuerpo (ver *Por decidir* 1) |
| Pasos del día (`daily_steps` 14) | Historial (por día); los sube la app nativa | Resumen → puerta Cuerpo (ver *Por decidir* 2) |
| **Tú** | | |
| Calorías derivadas, aceptar propuesta, plan de peso (`derived_target` 31; 5 son objetivo de pasos) | Tú → Tu objetivo; Hoy → `ObjetivoSheet` | Tú → tu fase y objetivo |
| Objetivo de pasos (5 escenarios de `derived_target`) | Tú | Tú |
| Reglas con las que como (`rules` 10) | Tú / App | Tú (config.); el veredicto, en Comida → el día |
| Tus datos (sexo…), tema | Tú | Tú |
| Cerrar sesión | Tú | Tú |
| **Fuera de las pestañas** | | |
| Entrar, registro, Google (`auth` 3, `register` 5, `google_login` 12) | `Login` / `Register` | Igual que hoy, fuera de las pestañas |
| **Sin pantalla** | | |
| Chat MCP (`mcp_food` 180, `mcp_consultation` 45, `mcp_activity` 34, `mcp_sets` 20) | Chat | Sin pantalla. Lo que apuntan sale en Comida / Entreno como cualquier entrada |
| Formatos desde el chat (`formats_from_chat` 15) | Chat | Sin pantalla (el resultado se ve en Comida → cantidad) |
| Límite diario de LLM (`llm_daily_limit` 5) | — | Sin pantalla |
| App nativa (`native_client` 9) | — | Sin pantalla |

## Por decidir

1. **Peso corporal no tiene casa clara.** §3 pone una puerta «Cuerpo» en Resumen, pero
   no hay pestaña Cuerpo: ¿adónde lleva? **Propuesta:** la puerta abre `Weight` como
   pantalla de detalle (igual que Entreno abre `Workout`), y pesarse se hace ahí. El
   camino de pesarse queda igual de largo que hoy (pestaña + entrar), no sube.
2. **Pasos.** Hoy se ven por día en Historial, que desaparece; el objetivo vive en Tú.
   **Propuesta:** la cifra del día en la puerta Cuerpo del Resumen, la serie por día
   dentro del detalle de Cuerpo junto al peso; el objetivo sigue en Tú.
3. **El objetivo aparece en dos sitios** (línea en Hoy y Tu objetivo en Tú), y aceptar la
   propuesta de calorías hoy se puede hacer desde la hoja de la línea. **Propuesta:**
   Comida conserva la línea y su hoja tal cual (aceptar sigue costando lo mismo); Tú es el
   sitio de la fase y el plan de peso. No se quita ningún camino.
4. **Revisión semanal sin plan.** Hoy se pregunta al planificar la semana, y «Semana y
   compra» sólo existe con el plan encendido. Pero la respuesta alimenta el gasto medido
   (`weekly_review`: una semana «No» no cuenta), así que importa también sin plan.
   **Propuesta:** la pregunta sale en Comida → el día, una vez por semana, con plan o sin
   él; con plan, además, al planificar como hoy. Toques: los mismos (un toque para
   contestar).
5. **Limpiar ejercicios** (borrar, fusionar, renombrar) cuelga hoy de Progreso →
   Ejercicio. **Propuesta:** en Entreno, dentro del detalle de un ejercicio (desde récords
   o desde todos tus entrenos). Borrar un ejercicio borra sus series: sigue con su
   confirmación.
6. **Tus platos con el plan apagado.** Si sólo viven en «Semana y compra», sin plan no se
   llega a ellos, y hoy también se abren desde Tú. **Propuesta:** el repertorio
   (crear, ideas, proponer) dentro de Semana y compra; los platos se siguen encontrando en
   la búsqueda de Comida para apuntarlos, con plan o sin él. El acceso desde Tú se quita.
7. ~~**`Rhythm` (Progreso).**~~ **Cerrado:** es sólo entreno. Una frase por músculo
   (cuántos días lo tocaste en cuatro semanas y hace cuánto), ordenada de lo más olvidado a
   lo más reciente; tocar una fila abre su calendario día a día y su última sesión por
   ejercicio. No cruza comida, así que no va a Resumen. Va a **Entreno, junto a series por
   músculo**: las dos miran por músculo y se reparten la pregunta (Ritmo dice *cada cuánto*,
   Series *cuánto*; el propio componente evita el volumen para no contradecirla). Se mueve
   tal cual, sin cambiar toques. Que su orden alimente «seguir o empezar» es rediseño, no
   mudanza: queda para después.
8. **El día cruzado.** `DiaDetalle` hoy enseña comida y entrenos del mismo día juntos; al
   partir Historial se pierde esa vista. **Propuesta:** aceptarlo — cada mitad va a su
   dominio y el cruce vive en Resumen → Conocerte (comida cruzada con entreno), que es
   para lo que está.
