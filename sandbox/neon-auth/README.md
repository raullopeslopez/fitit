# Fitit · PoC de identidad MCP

Claude descubre el recurso HTTPS de Render en `/mcp`. Neon Managed Better Auth autentica al usuario y pide consentimiento mediante las páginas `/login` y `/consent` alojadas en Render. Claude intercambia el código con PKCE y llama al recurso con el access token. El SDK oficial de Python sirve Streamable HTTP y los metadatos RFC 9728. El verificador usa las claves públicas Ed25519 de la rama y exige el emisor exacto, la audiencia del recurso, caducidad, sujeto y cliente. El SDK exige el permiso `openid`. La única herramienta devuelve el `sub` de esa llamada.

El alcance `openid` basta para esta prueba de identidad. No concede permisos nutricionales. La herramienta responde sin abrir conexiones a Postgres. El proveedor OAuth administrado está en beta. Neon documenta tokens de acceso de una hora, audiencia potencialmente múltiple y tokens opacos si el cliente omite `resource`. La PoC exige un JWT destinado a este recurso. [Proveedor OAuth de Neon](https://neon.com/docs/auth/guides/plugins/oauth-provider) · [Autorización MCP](https://modelcontextprotocol.io/specification/latest/basic/authorization) · [SDK Python](https://github.com/modelcontextprotocol/python-sdk)

## Preparar el sandbox

1. Crear un **proyecto vacío** en una organización Neon Free. Activar Managed Better Auth en su rama y copiar la Auth URL pública exacta. Una rama hija del proyecto de producción podría heredar cuentas y clientes OAuth, y las ramas de un proyecto comparten claves de firma. Crear dos usuarios ficticios con email y contraseña exclusivos mediante la gestión de usuarios del proyecto. Anotar sus identificadores para contrastar el resultado con una fuente independiente. Si se exige verificar el correo, usar dos buzones de prueba controlados.
2. En un workspace Render con cuota Free disponible, crear **New → Web Service** y seleccionar el repositorio Fitit, rama `poc/mcp-neon-auth`, runtime Python, plan Free y directorio raíz `sandbox/neon-auth`. Usar `pip install -r requirements.txt` como build y `uvicorn server:create_app --factory --host 0.0.0.0 --port "$PORT" --no-access-log` como arranque. Health check en `/health`. Seleccionar Python 3.12 (por ejemplo `PYTHON_VERSION=3.12.14`). Crear un servicio independiente con su propio nombre, sin importar grupos de variables. La variable de aplicación que se introduce es `NEON_AUTH_BASE_URL` con la Auth URL de la rama. Render proporciona `RENDER_EXTERNAL_URL`. El comando desactiva el access log para evitar registrar consultas OAuth firmadas. [Render Web Services](https://render.com/docs/web-services)
3. En Neon, añadir el origen HTTPS asignado por Render como dominio de confianza. En **Settings → Better Auth → OAuth provider**, activar OAuth Provider. Configurar las URL de login y consentimiento con ese origen y las rutas `/login` y `/consent`. En **MCP server → Server URL**, introducir el mismo origen con `/mcp`, sin barra final. Activar Client ID Metadata Documents (CIMD) y mantener desactivado el registro dinámico. Comparar el campo issuer en `<Auth URL>/.well-known/oauth-authorization-server` con la variable de Render. [Configuración en Neon](https://neon.com/docs/auth/guides/plugins/oauth-provider)
4. Comprobar el despliegue. Abrir `/health`, después `/.well-known/oauth-protected-resource/mcp`. Verificar `resource`, `authorization_servers` y el scope. Un POST a `/mcp` sin Bearer debe devolver 401 con la URL del documento en WWW-Authenticate. Todos los dominios deben corresponder al sandbox.

Neon Free publica 100 CU-horas por proyecto y mes. Render Free comparte 750 horas de instancia por workspace y mes y suspende el servicio tras 15 minutos sin tráfico. Comprobar cuota, facturación y límites de transferencia del workspace antes del despliegue. Si el servicio está dormido, abrir `/health` y esperar su respuesta antes de iniciar OAuth en Claude. Si la consola exige contratar un plan, detener el alta. [Neon Free](https://neon.com/pricing) · [Render Free](https://render.com/docs/free)

## Validar en Claude

1. En Claude, abrir **Settings → Connectors → Add custom connector**. Según el workspace, un administrador debe habilitar el conector. Poner el nombre “Fitit sandbox” y la URL pública exacta acabada en `/mcp`. Elegir la identidad publicada de Claude (CIMD). [Conectores remotos de Claude](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)
2. Pulsar **Connect**. Entrar con el primer usuario ficticio y comprobar en consentimiento el cliente, el host de retorno, la audiencia y los permisos. Probar primero **Denegar** y comprobar que la conexión no se completa. Repetir y aprobar. Si el navegador bloquea las cookies entre Render y Neon, revisar el permiso de cookies para estos dos sitios o usar dominios sandbox del mismo sitio. La página envía la cookie al emisor con credentials include.
3. En una conversación nueva, habilitar únicamente el conector de prueba y pedir «Ejecuta get_current_user». Abrir el resultado de la herramienta y comparar el sub exacto con el del primer usuario en Neon.
4. En un perfil de navegador independiente y con otra conexión de Claude, repetir con el segundo usuario. Alternar las llamadas y comprobar ambos sub contra Neon. Si se dispone de una sola cuenta Claude, desconectar la integración antes de reconectarla con el segundo usuario y probar en una conversación nueva. Ese último método comprueba el cambio de identidad de forma secuencial.
5. Conservar como evidencia la revisión desplegada, fecha, estados HTTP y si coincide cada sujeto. Excluir credenciales, cabeceras Bearer, cookies, códigos y URLs de autorización completas. Registrar por separado cualquier error de descubrimiento, consentimiento, canje o llamada.
6. Si el cliente de Claude no ofrece CIMD, Neon permite registrar **un cliente de sandbox** vinculado al recurso MCP con la URI de retorno exacta indicada por Claude. Usar “Use your own OAuth client” y guardar el secreto únicamente en la configuración privada del conector. Conservar el consentimiento. Un token fijo no ejercita este criterio de aceptación.

## Ejecutar las pruebas

Desde este directorio, con Python 3.12 y un entorno virtual dedicado:

```sh
python -m pip install -r requirements.txt
PYTHONPATH=../../backend python -m unittest -v
```

Las pruebas atraviesan la aplicación ASGI y las rutas del SDK. Generan claves efímeras y sustituyen la descarga JWKS. Cubren dos identidades concurrentes, listado de herramientas, metadatos, ausencia de token, firma incorrecta, token opaco, audiencia y emisor ajenos, vencimiento y permiso insuficiente. La sesión de navegador, los tokens emitidos realmente por Neon y la concesión desde Claude requieren la validación del apartado anterior.

## Servicios del proyecto Neon

La rama Neon `production` del proyecto independiente `flat-boat-38245866` contiene Postgres y Managed Better Auth. El archivo `neon.ts` declara Auth sobre el Postgres del proyecto. La CLI requiere su propia sesión para ejecutar `neon init` y `neon deploy`; el conector de Neon también permite obtener las variables del proyecto.

Con las variables privadas de ese proyecto en el entorno, ejecutar `python check_postgres.py` para comprobar una consulta SQL por HTTPS. La sonda usa `DATABASE_URL` únicamente en el proceso local. El servidor MCP usa `NEON_AUTH_BASE_URL` y conserva compatibilidad con `SANDBOX_NEON_ISSUER`. El proceso web sigue sin necesitar la contraseña de Postgres.

Para arrancar localmente tras obtener `.env.local`, usar un entorno virtual con las dependencias de este directorio y ejecutar `uvicorn server:create_app --factory --env-file .env.local --no-access-log` con `RENDER_EXTERNAL_URL` fijada al origen HTTPS previsto para el recurso. En Render esa variable la proporciona la plataforma.

## Prueba de calorías con diarios ficticios

En Render, `PYTHONPATH=backend` permite importar los modelos, la consulta del diario y la aritmética que usa la API REST. Para ejecutar las pruebas desde este directorio, usar `PYTHONPATH=../../backend python -m unittest -v`.

Con `SANDBOX_DIARY_FIXTURE` configurada se anuncia además `get_daily_calories()`. Esta variable JSON contiene el emisor exacto (`issuer`), la lista ordenada de dos identificadores de prueba (`subjects`) y una fecha ISO (`first_day`). La primera cuenta tiene dos entradas que suman 820,5 kcal, la segunda tiene una entrada sin kcal conocidas. Las muestras se cargan en SQLite en memoria para esa fecha y la siguiente. En las demás fechas el diario está vacío. El corte son las 04:00 en Europe/Madrid. Una cuenta sin vínculo recibe un error. El permiso de identidad de esta PoC permite consultar únicamente estas muestras ficticias; conectar diarios reales requiere definir su autorización de lectura.

## Recorrido con Postgres y la web real

En el despliegue integrado, `SANDBOX_POSTGRES_DIARY=1` selecciona la base dedicada `fitit_diary_sandbox` en el proyecto Neon de pruebas. Render recibe `DATABASE_URL` con un rol específico, un `JWT_SECRET` propio, `ENV=production` para cerrar el registro y `CORS_ORIGINS` con el origen del frontend de prueba. Un sitio estático compila el frontend React de esta rama con `VITE_API_BASE` apuntando al servicio MCP. La API REST de Fitit y MCP leen las mismas entradas de Postgres.

Para entrar en la web, usar el correo del sandbox en «Usuario» y su contraseña de Neon. La sesión web se vincula mediante el sujeto verificado en Neon; las llamadas MCP siguen usando OAuth. Los vínculos y las muestras se inicializan en una transacción en la primera ejecución. Los reinicios conservan las entradas y correcciones. La primera cuenta empieza vacía; la segunda conserva las muestras incompletas del 3 y 4 de diciembre de 2026. Las pruebas de extremo a extremo pueden usar una cuenta QA independiente.

En Comida, registrar 100 g de «Alimento de prueba» (250 kcal/100 g), consultar las kcal por MCP y corregir esa misma entrada a 150 g. Para comparar, usar la misma fecha alimentaria en la web y MCP (Europe/Madrid, 04:00).
