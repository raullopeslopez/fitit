# Validación de P0: plan de pruebas (#415)

Épica #408. Qué se valida, con qué datos, en qué capa y qué tarea lo desbloquea.
Esto es el **diseño**: #409, #410 y #411 están en marcha y #412, #413 y #414 van
después, así que aquí no hay ni un test que falle contra `main`. Cada fila se
convierte en escenario (pytest-bdd) o test cuando su tarea entre, dentro de esa
misma tarea; #415 cierra cuando todas estén verdes y pasen dev y el humo de
producción de abajo.

## Datos sintéticos

`backend/tests/sinteticos.py`, comprobado por `tests/unit/test_sinteticos.py`
(verde en `main`). Sólo trae lo que la app acepta **hoy**; lo que añadan las tareas
(peso escurrido, formatos, calibración) se suma ahí cuando exista.

| Fixture | Qué es | Para |
|---|---|---|
| `POLLO_FRESCO` | «Pechuga de pollo troceada», `Granja Ficticia`, 110 kcal, envase 400 g | fresco frente a fiambre |
| `POLLO_FIAMBRE` | «Pechuga de pollo en lonchas», misma marca, 95 kcal, envase 150 g | ídem; kcal distintas para que una confusión se vea |
| `CATALOGO` + `sembrar_catalogo()` | Dos pollos genéricos con `user_id NULL` | genérico frente a producto, catálogo protegido |
| `GARBANZOS_360` | «Garbanzos cocidos», `Súper Ficticio`, `package_grams=360`, fibra `None` | medio envase, `NULL` ≠ 0 |
| `ACEITE` + `ACEITE_DENSIDAD_G_ML=0.91` | Aceite de oliva, 900 kcal, 100 g de grasa | conversión ml→g, pulverizador |
| `LENTEJAS` + `item_cuenco()` | Alimento casero sin marca; línea `measure="cuenco"` de 250 g | medidas personales e incertidumbre |
| `EAN_*`, `EAN_DESCONOCIDO`, `ean13()` | Códigos GS1 `200…` (circulación restringida: nunca un producto real) con dígito de control válido | resolución por código |
| `ficha_off()` | La respuesta cruda de Open Food Facts de cualquiera de los anteriores | los dos OFF falsos que ya existen |
| `alta()` / `alta_todos()` | `POST /foods` (o `/api/foods` con `prefix`) | sembrar por la única puerta |

Se reutiliza lo que ya hay y no se duplica: el cliente REST (`client`,
`unauthed_stack`, `db_sessionmaker` en `tests/conftest.py`), el chat MCP completo con
tokens efímeros (`chat` y `Chat.call/log/undo/grant` en
`tests/step_defs/test_mcp_food.py`), el OFF falso (`off` ahí mismo, `_install` en
`test_scan_barcode.py`) y Alicia/Bob de `test_food_isolation.py` para el aislamiento.

Capas: **REST** = `TestClient` contra `/foods`, `/food-log`; **MCP** = `tools/call`
por `/mcp` con el fixture `chat`; **Mig.** = Alembic (`test_*_migration.py` y
`alembic upgrade head` sobre `fitit_dev`).

## Matriz

«Hoy» dice si ya hay un escenario que cubre parte (regresión que no debe romperse) o
si no hay nada. Los números `mcp_food:N` son líneas de `tests/features/mcp_food.feature`.

### Identificación comercial — desbloquea #409

| ID | Criterio | Escenario | Fixture | Capa | Hoy |
|---|---|---|---|---|---|
| V1 | #415 «fresco frente a fiambre»; #409 «diferenciar pollo fresco troceado de fiambre» | «pechuga de pollo» de `Granja Ficticia` → **candidatos** con los dos, ninguno apuntado; «pollo en lonchas» → el fiambre sin preguntar; `preview_food` y `log_food` dicen lo mismo | `POLLO_FRESCO`, `POLLO_FIAMBRE`, `CATALOGO` | MCP + REST (`GET /foods?q=`) | Nada específico; `mcp_food:314` («una marca que no hay no se cambia por otra») es la regresión cercana |
| V2 | #409 buscar por nombre, marca, súper y EAN sin fusionar | La misma búsqueda por marca, por súper, por código; dos productos con nombre parecido siguen siendo dos ids | todos los `TUYOS` | MCP + REST | Parcial: `mcp_food:296–314`, `:865–886` |
| V3 | #409 EAN existente inequívoco; si falta, fuente/estado | `find_barcode(EAN_POLLO_FRESCO)` → ese alimento sin preguntar a OFF; `EAN_DESCONOCIDO` → «no resuelto» con su estado, sin escribir | `EAN_*`, `ficha_off()` | MCP + REST (`GET /foods/barcode/{ean}`) | Mayormente: `mcp_food:745–762`. Falta el **estado** de resolución explícito |
| V4 | #409 falsos positivos y duplicados | Un nombre parecido de otra marca no casa; dar de alta otra vez el mismo código → 409 | `POLLO_*` | REST + MCP | Parcial: `mcp_food:650`, `:796`, `:1040` |
| V5 | #409 compatibilidad con hábitos y favoritos | La suite de siempre sigue verde | — | REST + MCP | `frequent_foods.feature`, `usual_amounts.feature`, `mcp_food:308` |

### Trazabilidad del catálogo — desbloquea #412 (contrato de #409)

| ID | Criterio | Escenario | Fixture | Capa | Hoy |
|---|---|---|---|---|---|
| V6 | Consulta devuelve origen y revisión | Leer un alimento (REST y `search_foods`) trae `source_kind`, `needs_review` y lo que #412 añada (referencia, fecha) | `TUYOS` | REST + MCP | Parcial: `source_kind`, `needs_review` ya salen |
| V7 | Alta/corrección valida y conserva `null` | Corregir sin fibra la deja `null`; incoherencias (p. ej. macros > 100 g) → 422 | `GARBANZOS_360` | REST + MCP (`correct_food`) | Parcial: `mcp_food:639` |
| V8 | Corrección autorizada sólo hacia delante | Apunto `POLLO_FRESCO`, lo corrijo, apunto otra vez: la primera entrada conserva sus kcal | `POLLO_FRESCO` | REST + MCP | Sí para alimentos revisados (`mcp_food:707–716`); el provisional es la excepción documentada en CLAUDE.md |
| V9 | Catálogo compartido protegido, fichas privadas aisladas, cambios auditables | Bob no lee ni corrige lo de Alicia; nadie corrige `CATALOGO`; la corrección deja rastro | `CATALOGO`, Alicia/Bob | REST + MCP | Parcial: `test_food_isolation.py`. Auditoría: nada |
| V10 | Datos antiguos | Una fila sin las columnas nuevas se lee como «desconocido», no como verificada | fila sembrada a mano | Mig. | Nada |

### Formatos comerciales — desbloquea #413 (contrato de #409)

| ID | Criterio | Escenario | Fixture | Capa | Hoy |
|---|---|---|---|---|---|
| V11 | #415 «medio envase de 360 g = 180 g con origen verificable» | «medio bote de garbanzos» → 180 g, y la línea dice que el peso viene del envase y de qué fuente | `GARBANZOS_360` (+ `ficha_off(…, quantity="360 g")`) | MCP | Nada. **Hueco REST:** `package_grams` se guarda pero `FoodOut` no lo devuelve |
| V12 | Neto frente a escurrido | Con peso escurrido y base de nutrientes escurrida, medio bote usa el escurrido; nunca mezcla | `GARBANZOS_360` + columna nueva de #413 | MCP | Nada (no hay columna) |
| V13 | Formatos ambiguos pendientes | Mismo producto en 360 g y 570 g sin decir cuál → pendiente con los dos | dos formatos, de #413 | MCP | Nada |
| V14 | Preview no escribe; log reutiliza el resultado | Ver V25 y V26 aplicados a «medio envase» | `GARBANZOS_360` | MCP | — |

### Medidas personales — desbloquea #410

| ID | Criterio | Escenario | Fixture | Capa | Hoy |
|---|---|---|---|---|---|
| V15 | Equivalencia aprendida en preview y log | El segundo cuenco pesa lo que el primero | `LENTEJAS`, `item_cuenco()` | MCP | Sí: `mcp_food:487–509` |
| V16 | #415 «corrección explícita surte efecto sin cambiar el histórico»; #410 cuenco 250→350 | Cuenco a 250 g, acción explícita a 350, el preview siguiente da 350 y la entrada de 250 sigue en 250 | `LENTEJAS`, `item_cuenco()` | MCP + REST | Nada (no hay acción explícita) |
| V17 | Excepción de 300 g no toca la medida | Un cuenco «de 300 g esta vez» se apunta a 300; el siguiente sigue en 250 | ídem | MCP | Nada. Ojo: `mcp_food:509` fija que **pesar en la app** sí la cambia; #410 decide si eso sigue |
| V18 | Borrar/resetear | Sin medida vuelve a pedir `measure_grams` (no a pesar: CLAUDE.md, regla 4 del MCP) | ídem | MCP | `mcp_food:517` es el estado «sin medida» |
| V19 | Aislamiento, idempotencia | La medida de Alicia no la ve Bob; repetir la corrección con el mismo `request_id` no duplica | Alicia/Bob | MCP | Parcial: `Portion.user_id` ya aísla |

### Incertidumbre — desbloquea #411 (coordina con #410 y #413)

| ID | Criterio | Escenario | Fixture | Capa | Hoy |
|---|---|---|---|---|---|
| V20 | #415 «medida estimada reutilizada mantiene incertidumbre» | El primer cuenco es estimado (`measure_grams`); el segundo **sigue** estimado hasta confirmar o calibrar | `LENTEJAS`, `item_cuenco()` | MCP + REST | **Contradice hoy:** `mcp_food:495` fija «…and is no longer an estimate». #411 tiene que reescribir ese escenario, no sólo añadir uno |
| V21 | Pesada o confirmada ≠ estimada | `grams` dicho → no estimado; tras confirmar la medida → no estimado | ídem | MCP | Parcial: `mcp_food:330–349` |
| V22 | Preview y log coherentes | La bandera del preview es la del log, línea a línea | ídem | MCP | Parcial: `mcp_food:338` |
| V23 | Nutriente desconocido sigue `null` | Garbanzos sin fibra: total del día con fibra desconocida, nunca 0 | `GARBANZOS_360` | MCP + REST | Sí: `mcp_food:28` |
| V24 | Migración conservadora | Entradas antiguas de origen desconocido quedan «desconocido», no «pesado» | filas sembradas antes de migrar | Mig. | Nada |

### Cocina y aceite — desbloquea #414 (tras #410 y #411)

| ID | Criterio | Escenario | Fixture | Capa | Hoy |
|---|---|---|---|---|---|
| V27 | 10 ml de aceite | 10 ml → 9,1 g (0,91 g/ml), con el origen de la cantidad | `ACEITE`, `ACEITE_DENSIDAD_G_ML` | MCP | Nada |
| V28 | Calibración del pulverizador | Guardar 0,25 g/pulsación, corregirla; 6 pulsaciones → 1,5 g; sin calibración → pendiente, no un número inventado | `ACEITE` | MCP + REST | Nada |
| V29 | Sin duplicar grasa | Un frito cuyo perfil ya incluye la grasa no suma aceite solo; aceite declarado aparte pide alcance | `ACEITE` + un frito de #414 | MCP | Nada |
| V30 | Reparto entre raciones; crudo/cocido | 10 ml para 2 raciones → la mitad a cada una; peso crudo/cocido explícito o pendiente | `ACEITE`, `POLLO_FRESCO` | MCP | Nada |

### Transversales — todas las tareas

| ID | Criterio | Escenario | Capa | Hoy |
|---|---|---|---|---|
| V25 | **Preview no persiste** | Contar `foods`, `portions`, `log_entries`, `mcp_operations` antes y después de cada `preview_food` nuevo (medida, envase, aceite): iguales | MCP | Sí para el preview básico (`mcp_food:261`, `:524`); cada camino nuevo añade el suyo |
| V26 | Log respeta lo confirmado + idempotencia | Lo que dijo el preview es lo que entra (gramos y kcal); el mismo `request_id` devuelve lo mismo sin duplicar; con otro cuerpo, rechazo | MCP | Sí: `mcp_food:155`, `:181` |
| V31 | Deshacer respeta la propiedad | Un cliente no deshace lo de otro, ni Bob lo de Alicia | MCP + REST | Sí: `mcp_food:198`, `test_food_isolation.py` |
| V32 | Migraciones | Una sola cabeza; modelo y migración dicen lo mismo (nulabilidad) por cada migración nueva; `alembic upgrade head` sobre una copia de `fitit_dev` con datos | Mig. | `test_migrations.py`, patrón `test_food_migration.py` |
| V33 | Regresión | `uv run python -m pytest -n auto` y `npm test` (no se espera cambio de UI) | todas | — |

## Lo que bloquea cada tarea

- **#409:** V1–V5, y el contrato de identidad del que dependen V6–V14.
- **#410:** V15–V19, y la parte de medidas de V25.
- **#411:** V20–V24; reescribe `mcp_food:495`.
- **#412:** V6–V10.
- **#413:** V11–V14; exponer `package_grams` por REST si el contrato lo pide.
- **#414:** V27–V30 (necesita #410 y #411).
- **Ya verde hoy y a vigilar:** V5, V15, V23, V26, V31 y la parte cubierta de V3, V8 y V25.

## E2E en `fitit_dev`

Antes de autorizar producción. Montaje y cuentas en `docs/entorno-dev.md`
(`fitit-dev.onrender.com`, base `fitit_dev`, cuentas `qa-1` y `qa-2`).

1. **Desplegar** el SHA de `main` candidato en `fitit-dev` (*Deploy a specific
   commit*) y anotarlo. Las migraciones corren al arrancar; comprobar
   `select version_num from alembic_version` = la cabeza del repo.
2. **Sembrar** como `qa-1` por la única puerta, `POST /api/foods`, con los cuerpos de
   `sinteticos.py`:

   ```bash
   cd backend
   FITIT_URL=https://fitit-dev.onrender.com FITIT_USER=qa-1 FITIT_PASS=... \
   uv run python -c "
   import os, httpx
   from tests import sinteticos as s
   u = os.environ['FITIT_URL']
   t = httpx.post(u + '/api/auth/login', json={'username': os.environ['FITIT_USER'],
       'password': os.environ['FITIT_PASS']}).json()['access_token']
   c = httpx.Client(base_url=u + '/api', headers={'Authorization': 'Bearer ' + t})
   print({k: s.alta(c, b)['id'] for k, b in s.TUYOS.items()})
   "
   ```

   Repetirlo choca con el 409 de código repetido: es la idempotencia que se quiere.
   El catálogo de `fitit_dev` es el que haya cargado (`import_ciqual`); no se siembra
   catálogo sintético fuera de los tests.
3. **Recorrer la matriz por el chat** con el conector `fitit-dev` de Claude, como
   `qa-1`, en el orden V1 → V30, en una conversación por bloque. Por cada fila:
   frase dicha, herramienta llamada, resultado, y si coincide. Los consumos van a días
   de `qa-1`; se deshacen con `undo_entries` al terminar cada bloque.
4. **Aislamiento con `qa-2`:** V9, V19 y V31 cruzando las dos cuentas.
5. **Anotar** resultados y SHA en el issue #415; lo que no pase vuelve a su tarea.

## Humo de producción, sólo lectura

Después del despliegue autorizado, con `https://fitit-n4q0.onrender.com` y el
conector de producción. **No se escribe nada:** ni consumos, ni alimentos, ni peso,
ni notas, ni feedback. Ni siquiera «uno para probar y lo deshago».

Herramientas permitidas: las anotadas `READS` (`get_day`, `get_days`, `search_foods`,
`preview_food`, `get_profile`, `preview_plan`, `get_shopping_list`) y `find_barcode`,
que no escribe en Fitit (sólo pregunta a Open Food Facts). Prohibidas: `log_food`,
`edit_entry`, `undo_entries`, `create_food`, `correct_food`, `log_weight`,
`save_notes`, `save_plan`, `plan_dish`, `report_feedback`.

- [ ] `GET /api/health` → `ok`.
- [ ] `GET /.well-known/oauth-protected-resource/mcp` → `resource` = `<origen>/mcp`.
- [ ] `POST /mcp` sin token → 401.
- [ ] Migraciones: `select version_num from alembic_version` (consulta de lectura en
      Neon) = cabeza del repo.
- [ ] Anotar `select count(*)` de `foods`, `portions`, `log_entries`,
      `mcp_operations` y `mcp_feedback` **antes** de empezar.
- [ ] `tools/list` (el conector lo enseña): están las herramientas nuevas de #409–#414
      con sus descripciones.
- [ ] `get_day` de hoy y `get_days` de la semana: cuadran con lo que enseña la app.
- [ ] `search_foods` por un nombre, por una marca y por un súper de alimentos que ya
      tengas: devuelve candidatos y no elige en silencio.
- [ ] `find_barcode` de un producto que ya tienes con código: lo devuelve sin preguntar
      a OFF.
- [ ] `preview_food` de algo habitual (con medida casera, con un envase, con aceite si
      #414 está): cifras y banderas de estimado coherentes. **No** se apunta.
- [ ] Repetir los `count(*)` del principio: **idénticos**. Si cambia uno, el humo
      falla y se mira qué escribió.

## Limitaciones conocidas

- La suite corre sobre SQLite en memoria (`Base.metadata.create_all`): no recorre la
  cadena de Alembic contra datos. Eso sólo lo prueba el paso 1 del E2E en `fitit_dev`.
- El OAuth real (Neon Auth, consentimiento) sólo se prueba en Render; los tests usan
  tokens Ed25519 efímeros.
- `FoodOut` (REST) no devuelve `package_grams`; sólo lo enseña `create_food` por MCP.
