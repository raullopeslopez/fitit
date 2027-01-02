# Dónde compras: los sitios cercanos, elegidos una vez

Objetivo escrito el 2026-12-31 y reescrito el mismo día, con el diseño ya aprobado. **Construidos los
tres pasos**: la elección en Ajustes, el mapa y la pregunta al empezar.

## Objetivo

**Que Fitit sepa dónde compras y lo use en todo: las recetas, la semana, la lista de la compra y
el chat.** Se elige una vez, al empezar, y queda en Ajustes.

**Fitit no depende de ningún supermercado.** Vale para Mercadona, Dia, Lidl, un mercado de abastos
o una cadena de otro país: lo que hay cerca lo dice el mapa, no una lista nuestra.

Es una pieza de la épica #550: un chef que hace la compra tiene que saber dónde se compra.

## La pantalla

«¿Dónde sueles comprar?» sale al empezar, y después en **Tú → Ajustes → Dónde compras**.

1. **La pregunta.** «Fitit usará los alimentos de esos sitios en tus recetas, tu semana y tu
   lista.» Botón «Buscar sitios cerca»; debajo, «Ahora no».
2. **El permiso de ubicación**, el de Android. Se pide aquí, cuando se entiende para qué es.
3. **«Buscando sitios cerca…»**: el mapa contigo en el centro y las filas de la lista vacías.
4. **«Elige uno o varios. El primero es el principal.»** Arriba, el mapa; debajo, las mismas
   tiendas con su distancia. Lo que se marca en un sitio se marca en el otro. Al final de la lista,
   «No está mi tienda».
5. **«Seguir»**, y queda guardado.

Reglas del diseño:

- **Se elige cadena, no tienda.** El mapa enseña sólo la más cercana de cada una. En una prueba en
  el centro de Madrid salieron 59 supermercados a 1,2 km, 19 de ellos Dia: todos a la vez no se
  leen.
- **Toques:** uno por tienda, igual en el mapa que en la lista. Desde la pregunta hasta quedar
  guardado con una tienda, cuatro (buscar, permiso, tienda, seguir), y sólo una vez.
- **La lista no sobra:** da la distancia y sirve si el mapa no carga o si se usa un lector de
  pantalla.
- **Sin permiso** se puede mover el mapa, buscar una calle o escribir la tienda.
- **«Ahora no»** deja todo como hoy. No se vuelve a preguntar: queda la fila en Ajustes.

## Dónde se nota después

| Sitio | Qué se ve |
|---|---|
| Tú → Ajustes | Fila «Dónde compras», con «Mercadona y Lidl» |
| La semana | «Con alimentos de Mercadona y Lidl» bajo el título |
| La compra | La lista, agrupada por sitio |
| El chat | Usa lo guardado, dice de dónde son los alimentos y dónde se cambia |

## Qué no resuelve

El mapa dice qué tiendas hay y dónde están. **No dice qué venden, si les queda ni a qué precio.**
Fitit no puede dar a entender lo contrario («en este tienen salmón»).

Elegir una cadena tampoco trae sus productos. Hoy el catálogo sólo tiene marca blanca de Mercadona
(Hacendado) y Eroski (`docs/catalogo-supermercado.md`). Con las demás, la lista usa alimentos
genéricos, los que ya tienes apuntados y los que se resuelven por su código de barras.

## Con qué se hace: OpenStreetMap, no Google

Comprobado el 2026-12-31. Hay que volver a mirar las condiciones al construir.

| Pieza | Elección | Condiciones |
|---|---|---|
| Dibujar el mapa | MapLibre GL JS | Código abierto (BSD-3), sin clave |
| Fondo del mapa | OpenFreeMap | Gratis, sin clave y con uso comercial; [sin garantías](https://openfreemap.org/tos/) |
| Qué tiendas hay | OpenStreetMap, en los mismos trozos de OpenFreeMap (`frontend/src/cerca.js`) | No dicen la marca: es cadena el nombre conocido o el súper que se repite |

**Por qué no Google Places.** No deja guardar los nombres de las tiendas, sólo su identificador, y
aquí guardar la elección es justo lo que hace falta. Además pide clave y facturación: 5.000
búsquedas gratis al mes y luego 32 $ por cada 1.000
([precios](https://developers.google.com/maps/billing-and-pricing/pricing)). A cambio, sus datos
pueden ser más completos.

**Los datos de OpenStreetMap**, en tres pruebas de una sola consulta, cada una en menos de medio
segundo:

| Zona | Supermercados | Con la cadena identificada |
|---|---|---|
| Madrid, centro (1,2 km) | 59 | 41 |
| Cuenca (1,5 km) | 13 | 7 |
| Lyon (1 km) | 21 | 15 |

Los mantienen voluntarios: puede faltar una tienda o seguir una que cerró. No se ha probado en
pueblos. Por eso existe «No está mi tienda».

**Hay que citarlo:** «© OpenMapTiles © OpenStreetMap», siempre visible en el mapa. Los datos van
con licencia ODbL; antes de guardar algo más que la elección de cada uno, mirar qué obliga a
compartir.

## Cómo se construye

- **Las tiendas las lee el móvil del propio mapa.** Cada trozo trae sus comercios con nombre. Se mira a 1,5 km y,
  con menos de tres, a 10 km. Vale en cualquier país y se renueva solo.
- **Dónde estás no llega a nuestro servidor.** Se guarda la cadena, no el sitio.
- **El fondo del mapa lo pide el móvil**, así que su proveedor ve la zona que se mira. Se dice en
  la política de privacidad.
- **Las cadenas se agrupan por su identificador** (`brand:wikidata`) y, si no lo tienen, por el
  nombre plegado: «Dia» y «Dia Market» no son dos sitios para quien compra. Las tiendas sin cadena
  se guardan por su nombre.
- **No queda ninguna cadena fija.** La preferencia por Hacendado y Eroski que tenían la voz y el chat
  es ahora la de cada uno (`backend/app/shops.py`, columna `users.shops`), y la principal desempata.
- **Ubicación en Android:** hoy la app no la pide. Hacen falta el permiso y una APK nueva.
- **El mapa se carga sólo en esta pantalla**, para no hacer más lento el arranque.
- **Los tests, sin red**, con una dependencia inyectable, como `get_label_reader`.

## Por qué orden

Cada paso sirve por sí solo.

1. **La elección guardada, sin mapa.** *Hecho.* Fila en Ajustes, con una lista corta de cadenas y
   sitio para escribir otra. La semana, la lista, la voz y el chat la usan.
2. **El mapa y la búsqueda cerca**, en esa misma fila. *Hecho*: `frontend/src/cerca.js`,
   `frontend/src/Mapa.jsx`. En el móvil hace falta una APK nueva, por el permiso.
3. **La pregunta al empezar.** *Hecho*: `frontend/src/PreguntaTiendas.jsx`.

## Lo que se decidió al construir el paso 1

- **Llega con la respuesta puesta.** Si nunca has dicho dónde compras, lo dice tu diario: una cadena
  que sale en al menos 5 días de los últimos 60. La pantalla cuenta que es deducido. Lo que eliges
  manda, y «ninguna» también es una respuesta.
- **Cada cosa se compra donde se vende su marca** (Milbona, en Lidl), y lo demás, en la principal. La
  marca blanca de una cadena que no es tuya sale con el nombre de esa cadena.
- **Si todo es de una tienda, la lista sigue por pasillos.**
- **Sin tiendas, nada desempata:** el chat pregunta cuál, en vez de suponer Mercadona.

## Lo que se decidió al construir el paso 2

- **Hasta 1,5 km; si hay menos de tres sitios, hasta 5 y luego hasta 15.** Los dos últimos salen de
  una sola consulta, que incluye también las tiendas de barrio: en un pueblo, el supermercado suele
  estar apuntado como una de ellas.
- **Doce sitios como mucho.** Las tuyas salen siempre que estén; después, las cadenas, con hueco para
  el mercado o las tiendas sueltas. En el centro de Madrid, sin esto, las pequeñas echaban a las
  cadenas de la lista.
- **Los formatos de una cadena son la misma:** «Migros Partner» es Migros. Lo dicen los datos, no una
  lista nuestra. «Mi Alcampo» todavía sale aparte de «Alcampo».
- **Al servicio de mapas le llega la zona, no la calle:** dos decimales, ~1,1 km. La respuesta se
  guarda un día en memoria. Si está ocupado, se reintenta una vez.
- **«No está mi tienda» no hace falta en Ajustes:** el campo «Otra tienda» está a la vista.
- **No se puede buscar una calle:** sin permiso, el mapa se acerca a mano.

## Lo que se decidió al construir el paso 3

- **No sale si tu diario ya lo dice.** Lo que se puede deducir no se pregunta: en `Tú` están marcadas y
  se cambian. Lo decide el servidor (`ask_shops` en `GET /targets`).
- **Sale al abrir la app, sobre Comida,** con el servidor ya despierto. No sale sin conexión, con un
  entreno abierto ni si ya has tocado algo: queda para la próxima vez que abras.
- **«Ahora no» se guarda en tu cuenta** (`users.shops_asked`), así que tampoco se repite en otro móvil.
  No es «en ninguna»: el diario puede seguir diciendo dónde compras.
- **En vez de «No está mi tienda», el campo «Otra tienda»**, como en `Tú`: un toque menos.

## El mapa: dónde va y cómo se ve (#554)

Decidido y construido el 2027-01-02, en la 0.65.0.

**El mapa se queda en Ajustes y en la pregunta al empezar.** No sale ni en la semana ni en la compra:

- «30 cosas en Mercadona, 8 en Lidl» ya lo dice la lista, agrupada por tienda. Un mapa no decide nada más.
- Quien compra ahí suele saber dónde está, y el mapa no sabe qué venden ni a qué precio.
- Se guarda la cadena, no dónde estás: enseñarlo en otra pantalla obligaría a pedir la ubicación cada vez.

| Referencia | Qué se toma | Qué no |
|---|---|---|
| [mapcn](https://www.mapcn.dev/docs/markers) | Fondo casi de un color, calles finas, pocos rótulos en gris | Ventanas al tocar: un toque más |
| [Apple, guía de mapas](https://developer.apple.com/design/human-interface-guidelines/maps.md) | Mapa apagado para que destaque lo propio; lo elegido cambia claramente | Fichas con horario y teléfono |
| [Airbnb](https://airbnb.tech/?p=683) | Dos niveles: con nombre o sólo un punto | Fotos e iconos de colores |
| [Flighty](https://apps.apple.com/us/app/flighty-live-flight-tracker/id1358823008) | Mapa y lista, una sola pieza | Satélite y globo |

Airbnb y Flighty, vistas en sus capturas del App Store, no en uso.

**Qué cambia** (maqueta en ArtCraft, `fitit/mapa`): el mapa pasa de 256 a 300 px, con el nombre de las
calles principales y del barrio. Se abre bajo el título y la lista baja con él. Al tocar una fila cuya
tienda queda fuera, el mapa va hasta ella; al tocar una tienda, la lista se desliza hasta su fila. Toques,
los mismos: 3 con una tienda, 0 si ya la dice el diario.

## Por qué no se pregunta a otro servicio (2027-01-02)

Todas las búsquedas hechas desde Render fallaron, con tres servicios que desde casa contestaban:
`overpass-api.de` (hasta la 0.64), Private.coffee (429, demasiadas peticiones) y Photon (ni acepta la conexión).
Se descartó guardar una lista de España en Fitit: envejece y hay que renovarla.

- **Límites:** una tienda nueva sale cuando alguien la apunta en OpenStreetMap. En un pueblo puede salir poco o nada.
- **El plano en blanco** de la 0.64 y la 0.65.0 era otro fallo: la compilación rompía el hilo de MapLibre que lee
  las calles. Lo vigila `npm run test:mapa-compilado`, que hay que pasar al tocar el mapa o subir MapLibre.

## Por decidir

1. **Qué más cuenta como sitio:** el diseño ya incluye el mercado de abastos. ¿También frutería,
   carnicería y pescadería?
2. **De viaje:** si la elección cambia por unos días o se deja como está.

## Cómo sabremos que va bien

Que la lista se use en la tienda sin rehacerla, y que casi nadie tenga que pasar por «No está mi
tienda».
