# El chat en producción (fase 4a)

El mismo montaje que `docs/entorno-dev.md`, pero sobre el servicio y la base de
producción. Neon Auth autentica **sólo al chat**: la web y el APK siguen entrando con
el usuario y la contraseña de Fitit o con Google, como siempre. Pasar la app a Neon
Auth es la fase 4b, una prueba aparte (`docs/mcp-diseno.md` §6).

| Pieza | Producción |
|---|---|
| Servicio | `https://fitit-n4q0.onrender.com` (Render, desde `main`) |
| Base | `neondb` en la rama `production` (`br-ancient-dust-as55eagy`) del proyecto Neon `FitIt` (`dark-tooth-55140959`) |
| Neon Auth | En esa misma base, esquema `neon_auth`. Auth URL: `https://ep-ancient-darkness-as5q25p3.neonauth.c-4.eu-central-1.aws.neon.tech/neondb/auth` |

A diferencia de `fitit-dev`, donde la app tiene su propia base (`fitit_dev`) y Neon
Auth vive en `neondb`, aquí comparten base. No se pisan: Neon Auth sólo escribe en su
esquema y las migraciones de Fitit sólo en `public`.

## Pasos

1. **Neon Auth activado en `production`.** Hecho el 2026-12-05. Dominio de confianza
   `https://fitit-n4q0.onrender.com`. OAuth provider: login `<origen>/login`,
   consentimiento `<origen>/consent`, MCP `<origen>/mcp`, CIMD activado y registro
   dinámico desactivado. El `issuer` de `/.well-known/oauth-authorization-server`
   coincide exactamente con la Auth URL.
2. **`integration/mcp` al día con `main`** (#390), y después **`integration/mcp` →
   `main`**. Las migraciones del MCP (`external_identities`, `mcp_grants`,
   `mcp_operations`, `mcp_feedback`, columnas de `foods`) corren solas al arrancar.
3. **Render, servicio de producción:** `NEON_AUTH_URL` = la Auth URL de arriba.
   `PUBLIC_URL` no hace falta, porque usa `RENDER_EXTERNAL_URL`. Sin esa variable,
   `/mcp` no existe y producción sigue como antes, así que el orden con el paso 2 da
   igual.
4. **Comprobar el despliegue**, igual que en dev:
   - `GET /api/health` devuelve `ok`.
   - `GET /.well-known/oauth-protected-resource/mcp` devuelve `resource` =
     `<origen>/mcp` y `authorization_servers` = `[NEON_AUTH_URL]`.
   - `POST /mcp` sin token devuelve 401.
5. **Tu cuenta de Neon:** darla de alta con `/sign-up/email` en la Auth URL, con tu
   email y una contraseña tuya. La consola de Neon deja la cuenta sin contraseña. Se
   anota su `sub`.
6. **Vínculo y permisos:** el `sub` → el usuario `rlopes` (id 1), sin crear otro
   usuario. Luego `--allow-read` y `--allow-write` para Claude
   (`https://claude.ai/oauth/mcp-oauth-client-metadata`) y para ChatGPT
   (`https://chatgpt.com/oauth/client.json`), con `scripts/link_identity.py`, o en una
   transacción SQL equivalente si no se llega al puerto 5432.
7. **Cerrar el alta con email** en Neon Auth (`disable_sign_up`), una vez creada tu
   cuenta. Una cuenta nueva no vería nada sin vínculo, pero así ni se crea. Google
   compartido sigue pudiendo crear cuentas sin vínculo: no ven nada.
8. **Conectores:** en Claude y en ChatGPT, un conector nuevo con `<origen>/mcp`. El de
   `fitit-dev` se queda para probar.
9. **Aceptación,** la de la fase 1 con los dos clientes: sin permiso no se ve nada;
   con lectura, `get_day` lee tu día real; con escritura, apunta y deshace lo suyo. Y
   lo apuntado por el chat aparece en la app del móvil.
