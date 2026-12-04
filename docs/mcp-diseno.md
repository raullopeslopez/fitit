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
2. **Pocas herramientas y por tarea, no un espejo de la API.** La API tiene 89
   endpoints (contados el 2026-12-04), lo normal para unos 16 recursos. Al modelo cada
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
| Comida | `get_day(fecha)`, `search_foods(texto)` | `log_food(items)` (nombre o `food_id` + cantidad; Fitit empareja con tus costumbres y devuelve lo apuntado y lo que no supo resolver), `edit_entry`, `undo_entries(ids)` |
| Entreno | `get_training(fecha)` (qué toca y la última vez), `get_exercise_history(ejercicio)` | `log_sets(...)`, `undo_sets(ids)` |
| Cuerpo | `get_trends(desde, hasta)` (kcal y proteína frente al objetivo, peso, pasos, entrenos) | `log_weight`, `log_steps` |
| Planificar | `get_plan(semana)`, `get_pantry()` | `draft_plan(...)`: queda en borrador y se confirma en la app |
| Contexto | `get_profile()`: objetivos y reglas | — |
| Mejora | — | `report_feedback(...)`, ver §5 |

`get_daily_calories` se queda en `get_day`.

## 4. Permisos y lo que no entra

- **Escribir se activa por vínculo**: columna `can_write` en `external_identities`, apagada
  por defecto, que enciende `scripts/link_identity.py`. Un chat conectado sólo lee hasta
  que lo actives. Es la decisión que el paso 2 de `docs/entorno-dev.md` dejó con su
  disparador (la primera herramienta que escribe).
- **Fuera del MCP**, porque se deciden en la app con su pantalla: borrar historial,
  cambiar objetivos o reglas, dar de alta alimentos (`POST /foods`) y el catálogo.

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

Cada fila: qué se quería hacer, qué se intentó, qué faltó o qué se propone, un ejemplo
concreto, el cliente (`client_id` del token: qué chat), la fecha y su **evaluación**
(`status`, `resolution`, `resolved_at`).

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
   `can_write` y `report_feedback` con la tabla. Las `signal` del servidor, en la misma
   fase si salen baratas; si no, en la siguiente.
2. **Entreno y cuerpo.**
3. **Tendencias y planificación.**
4. **Producción**: `integration/mcp` → `main` con `NEON_AUTH_URL`, y prueba con un
   segundo cliente además de Claude.

## 7. Abierto

- **Qué chats además de Claude.** Neon admite CIMD por defecto y DCR si se activa
  (`mcp.dynamic_registration`). Hay que comprobar con qué se conecta cada cliente antes
  de la fase 4; sin verificar, ChatGPT podría necesitar DCR.
- **Orden de las fases 2 y 3**: lo decide la tabla de §5 en cuanto haya uso.
