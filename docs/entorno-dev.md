# Entorno de desarrollo con Claude (MCP)

Un Fitit de verdad, separado de producción, al que Claude se conecta con OAuth de
Neon Auth para leer el diario. Sale de la PoC `poc/mcp-neon-auth`, que validó el
recorrido completo: se registró leche en la web y `get_daily_calories` devolvió las
mismas 98 kcal con `status: complete`. Las piezas que se quedan viven ya en el
backend; las de la PoC que no (diarios precargados, fechas fijas, cuentas de prueba
cableadas en variables, tablas creadas al arrancar) no se han traído.

Hacia dónde crece: `docs/mcp-diseno.md`.

Trabajo en la rama `integration/mcp`. Producción no cambia hasta que se decida
mergear: sin `NEON_AUTH_URL`, `/mcp` no existe.

## Piezas

| Pieza | Qué es |
|---|---|
| Servicio web | La **misma imagen Docker que producción** (`Dockerfile`): API + web + `/mcp`. Migra con `alembic upgrade head` al arrancar. |
| Base de datos | Base `fitit_dev` en el proyecto Neon `fitit-mcp-sandbox` (`flat-boat-38245866`), separado del proyecto de producción. |
| Neon Auth | La de ese mismo proyecto. Emite los tokens con los que Claude llama a `/mcp`. |
| Vínculos | Tabla `external_identities`: `(issuer, subject)` de Neon → usuario de Fitit. Sólo los crea `scripts/link_identity.py`. |

La web y el APK siguen entrando con el usuario y la contraseña de Fitit; Neon sólo
autentica a Claude. Decidir si las cuentas de producción pasan a Neon Auth es
posterior, y se decidirá usando este entorno.

**La base del sandbox (`fitit_diary_sandbox`) no se reutiliza.** La PoC la creó con
`create_all`, sin `alembic_version`, y la imagen de producción haría
`alembic upgrade head` desde cero sobre tablas que ya existen. `fitit_dev` nace vacía
y la construyen las migraciones; la del sandbox queda como evidencia de la PoC hasta
que se borre.

## Variables del servicio

| Variable | Valor |
|---|---|
| `ENV` | `production` (cierra el registro abierto y exige un `JWT_SECRET` real) |
| `DATABASE_URL` | Cadena *pooled* de `fitit_dev`, tal como la da Neon |
| `JWT_SECRET` | Propio, distinto del de producción |
| `AUTH_USERNAME`, `AUTH_PASSWORD` | **Obligatorias en una base nueva**, con valores aleatorios: la migración `a1b2c3d4e5f6` siempre crea esa cuenta, y con los valores por defecto (`fitit`/`changeme`) sería un acceso conocido en una URL pública. Nadie la usa |
| `NEON_AUTH_URL` | La Auth URL exacta de la rama de Neon; es el emisor de los tokens |
| `PUBLIC_URL` | No hace falta en Render: usa `RENDER_EXTERNAL_URL` |
| `CORS_ORIGINS` | La de producción si se prueba el APK contra este entorno; si no, no hace falta |

Las claves de los modelos (`GEMINI_API_KEY`, `GROQ_API_KEY`) y `TASKI_DEVICE_ID` se
quedan vacías salvo que se quiera probar esa función: vacías, la función está apagada.

## Montarlo (una vez)

1. **Neon.** En `fitit-mcp-sandbox`, crear la base `fitit_dev` con un rol propio y
   copiar su cadena *pooled*. Hecho el 2026-12-03: rol `fitit_dev_app` (no es
   superusuario; sólo lee `public` de `neondb`, que está vacío) y dueño de `fitit_dev`.
2. **Render.** Web Service Docker, plan Free, repositorio Fitit, rama
   `integration/mcp`, `Dockerfile` de la raíz, health check `/api/health`, con las
   variables de arriba. **Auto-deploy apagado**: se despliega a mano una revisión
   conocida (abajo). Hecho el 2026-12-03: `fitit-dev`
   (`https://fitit-dev.onrender.com`, Ohio, junto a Neon `us-east-2`). Hasta que
   `mcp/entorno-dev` entre en `integration/mcp`, despliega `mcp/entorno-dev`; después
   hay que cambiarle la rama. El health check se pone en el panel (la API de
   creación no lo admite).
3. **Neon Auth → OAuth provider**, con el origen del servicio:
   - dominio de confianza: el origen HTTPS;
   - login y consentimiento: `<origen>/login` y `<origen>/consent`;
   - MCP server URL: `<origen>/mcp`, sin barra final;
   - Client ID Metadata Documents activado y registro dinámico desactivado.
   Comprobar que el `issuer` de `<NEON_AUTH_URL>/.well-known/oauth-authorization-server`
   es exactamente `NEON_AUTH_URL`.
   Hecho el 2026-12-03 para `https://fitit-dev.onrender.com`; desde entonces el
   servicio de la PoC (`fitit-mcp-sandbox`) ya no completa el OAuth. Queda en Neon un
   cliente de la PoC (`Fitit sandbox · prueba PKCE`) ligado al recurso antiguo, sin uso.
4. **Cuentas.** Crear dos usuarios ficticios en Neon Auth, anotar su `sub` y
   vincularlos a dos usuarios de Fitit (el registro está cerrado, así que el script
   los crea; la contraseña la pide por teclado):

   ```bash
   cd backend
   DATABASE_URL=<cadena de fitit_dev> NEON_AUTH_URL=<auth url> \
     uv run python -m scripts.link_identity --subject <sub 1> --username qa-1 --create
   ```
   Hecho el 2026-12-03: `fitit-dev-qa1@example.com` ↔ `qa-1` y
   `fitit-dev-qa2@example.com` ↔ `qa-2`, con la misma contraseña en Neon y en Fitit
   (no está en el repo). Las cuentas de Neon se crearon con el registro de Neon Auth
   (`/sign-up/email`), porque el alta desde la consola o el conector de Neon las deja
   sin contraseña. El script necesita llegar a Postgres por el puerto 5432; desde un
   entorno que sólo sale por HTTPS (una sesión de Claude en la nube) no llega, y se
   hizo lo mismo que hace el script —usuario con `hash_password` y vínculo— en una
   transacción SQL por la API de Neon.
5. **Claude.** Settings → Connectors → conector personalizado con `<origen>/mcp` e
   identidad publicada de Claude (CIMD).

El registro con email de Neon Auth está abierto (`allow_sign_up`). Una cuenta nueva
de Neon no ve nada sin vínculo, pero si molesta se cierra en Neon Auth.

Si se cambia de servicio en Render, cambia el origen: hay que repetir los pasos 3 y 5.

## Desplegar una revisión conocida

Con auto-deploy apagado, cada despliegue es un commit elegido de `integration/mcp`:
Render → el servicio → *Manual Deploy* → *Deploy a specific commit* (o la API de
Render con `commitId`). Se anota el SHA desplegado junto a cualquier prueba. Las
migraciones corren solas al arrancar el contenedor.

Comprobar después:

- `GET /api/health` → `{"status": "ok"}`.
- `GET /.well-known/oauth-protected-resource/mcp` → `resource` es `<origen>/mcp` y
  `authorization_servers` es `[NEON_AUTH_URL]`.
- `POST /mcp` sin token → 401 con esa URL en `WWW-Authenticate`.

## En local

`docker compose up` levanta la app como siempre, sin `/mcp`. El servidor MCP exige un
origen HTTPS público (es la audiencia de los tokens), así que el flujo con Claude se
prueba en Render. Los tests lo cubren sin red:

```bash
cd backend
uv run python -m pytest tests/test_mcp.py tests/step_defs/test_mcp_food.py tests/unit/test_mcp_food_unit.py tests/unit/test_link_identity.py tests/unit/test_identity_migration.py tests/unit/test_mcp_migration.py
```

## Lo que falta

- **Paso 2, permiso del diario: decidido el 2026-12-04, sin permiso propio.** Neon
  Auth no lo admite: «The scopes are fixed» y «Scopes, token lifetimes, and other
  provider options aren't configurable» (docs del plugin OAuth Provider,
  actualizadas el 2026-11-06). Sólo existen `openid`, `profile`, `email` y
  `offline_access`. `/mcp` sigue exigiendo `openid`, y leer el diario lo conceden
  tres piezas que ya están: el token sólo vale para `<origen>/mcp` (`aud`), el
  usuario lo autoriza en `/consent`, que ahora dice «Claude podrá leer las calorías
  de tu diario de Fitit. No podrá cambiar nada.», y el vínculo de
  `external_identities`, sin el que no se ve ningún diario. Si hiciera falta un
  permiso más fino (por ejemplo, herramientas que escriban), iría en el vínculo,
  no en el token. Disparador: la primera herramienta que cambie datos.
  **Cumplido en la fase 1 (2026-12-04):** leer y escribir se conceden por vínculo
  **y cliente** (`mcp_grants`), no en el token: el consentimiento de Neon no se
  puede comprobar desde el servidor (ver `docs/mcp-diseno.md` §4). Sin permiso, un
  chat no ve nada, tampoco los que se autorizaron antes, así que `qa-1` y `qa-2`
  necesitan `--allow-read` para Claude. `/consent` dice ahora «este chat podrá leer
  tu diario de comidas de Fitit cuando le des permiso en Fitit. Sólo podrá apuntar
  comidas si le das permiso de escritura, y sólo podrá deshacer lo que apunte él.»
  Para conceder o quitar, con el `client_id` que da el error del MCP:

  ```bash
  cd backend
  DATABASE_URL=<cadena de fitit_dev> NEON_AUTH_URL=<auth url> \
    uv run python -m scripts.link_identity --subject <sub 1> --allow-read <client_id>
  # ... --allow-write <client_id>  ·  --revoke <client_id>
  ```

  Las herramientas `get_current_user` y `get_daily_calories` de la prueba de abajo ya
  no existen: las sustituye `get_day`.
- **Aceptación de la fase 1: hecha el 2026-12-04 sobre `df83309`, con Claude (Desktop)
  y ChatGPT (modo desarrollador)**, como `qa-1`. Los dos se registran por CIMD, sin
  DCR: sus `client_id` son `https://claude.ai/oauth/mcp-oauth-client-metadata` y
  `https://chatgpt.com/oauth/client.json` (se ven también en
  `neon_auth."oauthConsent"`). Con cada uno, y comprobando la base tras cada paso:
  sin permiso, el error dice el `client_id` y no se ve nada; con `read`, `get_day` lee
  el día sin guardar `daily_targets` y apuntar o deshacer se niega sin escribir nada;
  con `write`, apunta y deshace lo suyo (`mcp_operations` con su `client_id` y
  `request_id`, la entrada con `entry_source = 'mcp'`). ChatGPT, con `write`, no pudo
  deshacer una entrada apuntada por Claude: se rechazó entera y no quedó ni la
  operación. «aguacate» volvió `ambiguous` (con «Aceite de aguacate») y dejó la señal
  `ambiguous: "aguacate"` sin cantidades; media pieza volvió `needs_amount`.
  Pendiente de esa prueba, sin bloquear: con Claude Haiku, el modelo eligió 70 g por
  su cuenta y no llamó a `report_feedback` (no se ha repetido con un modelo mayor); `needs_amount` no deja señal (era justo el hueco de las
  fracciones de pieza), y pedido por `food_id` el `unresolved` devuelve el id en vez
  del nombre.
  **La cuenta de Neon de `qa-1` es ahora `fitit-dev-qa1b@example.com`** (sub
  `e76445a7-…`): la contraseña de la anterior no se recordaba y Neon Auth no la deja
  ver, así que se dio de alta otra con `/sign-up/email` y se movió el vínculo de
  `external_identities`. `fitit-dev-qa1@example.com` queda sin vínculo y no ve nada.
- **Paso 3, prueba de aceptación: hecha el 2026-12-03 sobre `cad2ca9`.** Claude se
  conectó a `fitit-dev` con OAuth de Neon como `fitit-dev-qa1@example.com`;
  `get_current_user` devolvió su `sub` (el vinculado a `qa-1`) y, tras registrar en la
  web 100 g de «Leche» (49 kcal/100 g, alimento propio de `qa-1`),
  `get_daily_calories` devolvió `49`, `complete`, el mismo total que la entrada de
  `log_entries`. Se decidió no repetir en el entorno real la corrección de gramos ni
  el aislamiento con `qa-2`: los cubren los tests (`tests/test_mcp.py`), igual que el
  403 sin permiso.
- **Catálogo CIQUAL en `fitit_dev`: cargado el 2026-12-04, copiado de producción.**
  ANSES seguía respondiendo 503, así que se copiaron las 3185 filas de catálogo
  (`source = 'ciqual'`, `user_id IS NULL`, ya traducidas) del proyecto `FitIt` a
  `fitit_dev`: lectura con la sesión en sólo lectura e inserción en una transacción
  con `ON CONFLICT (source, source_ref) DO NOTHING`. Comprobado después: mismo número
  de filas, misma suma de kcal y mismo `nutrients_json` en los dos lados. El catálogo
  de Open Food Facts (7865 filas) no se ha copiado: el entorno sólo lo necesita si
  Claude acaba buscando alimentos de marca.
- `get_daily_calories` toma el día de Madrid (corte a las 04:00): Claude no manda el
  reloj del usuario.
