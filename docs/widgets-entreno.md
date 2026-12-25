# Fitit fuera de la app: widgets, cola y aviso del descanso (Android)

**Desde 2026-12-25 (#519) nada controla el entreno desde fuera.** Hasta la 0.53 hubo una
notificación fija con `+1` y ajuste de peso, y los widgets hacían lo mismo. Se retiró: un
widget da para cuatro acciones, cada marca trata a su manera el bloqueo y los avisos, y el
usuario no sigue un plan fijo, así que registrar pide escribir, dictar o el marcador, dentro.
La especificación de aquello, versión a versión, está en la historia:
`git show 47cc0de:docs/widgets-entreno.md`.

Lo que se ve y sus textos: `DESIGN.md` → «Fuera de la app». Aquí, cómo funciona. Sólo el
APK; en la web cada llamada no hace nada.

## Qué queda

| Pieza | Qué hace |
|---|---|
| Widgets 4×2, 3×2 y 4×1 | Enseñan pasos, comida y último entreno. `Empezar entreno` abre el de hoy |
| Cola de series | La envía el sistema con la app cerrada |
| `Descanso terminado` | El único aviso del entreno |
| Revisión semanal | `ReviewWorker`, una comprobación al día |

## Las piezas (`frontend/android/…/fitit/session/`)

- **`SessionStore`**: la cola, el token (cifrado con una clave del Android Keystore) y el
  resumen que pintan los widgets, en `SharedPreferences`.
- **`QueueDrainer`**, **`SessionWorker`** y **`SessionSender`**: vacían la cola en orden contra
  `POST /workouts/{id}/sets`, con `WorkManager` y trabajo *expedited* (si no, Android lo
  aplaza minutos con la pantalla apagada). Cada serie lleva su `client_id`, así que un
  reintento no la repite. 401: espera a una sesión nueva y los widgets dicen `Sesión
  caducada`. 404: el entreno ya no existe y sus series se tiran.
- **`RestAlarm`**: la alarma y el aviso del descanso.
- **`SessionWidget`**, **`SessionWidget4x2`**, **`SessionWidget3x2`**, **`IdleSummary`** y
  **`FoodRings`**: los widgets. Se repintan cuando la app les da un dato, al cambiar de día, al
  tocar una pestaña, al encender el teléfono y al actualizar. No consultan el servidor.
- **`SessionActionReceiver`**: despierta con el fin del descanso, una pestaña o el cambio de día.
- **`SessionLaunch`**: abrir la app con una orden (`start`, `food`, `review`).
- **`SessionPlugin`**: lo que llama la página (`platform/session.js`).

Las **correcciones** (cambiar o quitar una serie ya enviada) no pasan por aquí: van en la cola
de la página (`cambios.js`) y salen con la app abierta.

## El aviso

El descanso es una **hora de fin**, no una cuenta (`descanso.js`). La página se la da al
sistema con `restAlarm({ at })`; ajustar el descanso la mueve y saltarlo la quita
(`clearRestAlarm()`), igual que cerrar sesión.

Con la app delante no sale: vibra el marcador. Lo sabe el plugin al pasar la app a primer o
segundo plano; si el sistema ha cerrado la app, nadie mira y el aviso sale.

Lo que costó aprender en el Xiaomi, y que no hay que deshacer:

- **La alarma tiene que ser exacta** (`setExactAndAllowWhileIdle`, `USE_EXACT_ALARM`, que se
  concede solo). La inexacta, con el móvil bloqueado, llegaba con minutos de retraso (0.13.1).
- **Vibra la notificación, por su canal.** Vibrar directamente desde la alarma, con el teléfono
  bloqueado, no llegaba (0.10.7).
- **Toques cortos o medianos.** Los largos no llegaban enteros (0.18.0). Hoy: tres de 200 ms.
- **Un canal no se cambia, se sustituye.** Android guarda sus ajustes para siempre: para otra
  vibración hace falta otro id y borrar el viejo (`RestAlarm.RETIRED`).

Al actualizar desde una versión anterior, `RestAlarm.retireOldCard` quita la tarjeta fija y sus
canales.

## Comprobar en el teléfono

Las pruebas (Robolectric) fijan lo que se pide a Android, no lo que hace cada móvil. Con el APK
nuevo:

1. Apuntar una serie en el marcador, bloquear y esperar: a la hora vibra y se lee `Descanso
   terminado`. Tocarlo abre Fitit.
2. Lo mismo con Fitit delante: vibra una vez y no aparece aviso.
3. `Saltar` y bloquear: no llega nada.
4. En Ajustes → Fitit → Notificaciones sólo quedan «Descanso terminado», «Revisión semanal» y,
   en Android 11 o anterior, «Envío de series».
5. Los widgets de antes siguen puestos, sin botones de entreno; `Empezar entreno` abre el de hoy.
