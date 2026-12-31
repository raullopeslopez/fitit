# Súper cercanos por ubicación

Objetivo escrito el 2026-12-31. **No hay nada construido**: se hace en otra sesión, y ahí se
cierran los límites. Lo que sigue separa lo que pidió el usuario de lo que sólo se propone.

## Objetivo

**Que Fitit resuelva la compra donde estés de verdad: que sepa qué supermercados y sitios
donde comprar comida tienes cerca, sin que tengas que decírselo.**

Es una pieza de algo mayor: que Fitit deje de ser sólo un registro y se vaya haciendo cargo,
poco a poco, de decidir qué se come y qué hay que comprar, como haría un chef en casa que
conoce tus objetivos. Un chef que hace la compra tiene que saber dónde se compra.

## Lo que pidió el usuario

- La app tiene acceso a la **ubicación**.
- Con ella busca **supermercados o sitios donde comprar comida** cercanos.
- Con una **API de Google**, en su **propia PR**.
- El producto **se hace cargo, no pregunta**: llega con la solución.
- **Sin alucinar y práctico**: nada que una persona vería sin sentido.

## Qué no resuelve

Una API de sitios dice qué tiendas hay y dónde están. **No dice qué venden, si les queda ni a
qué precio.** Fitit no puede dar a entender lo contrario («en este tienen salmón»).

Tampoco hace falta para la compra de siempre en el súper de siempre. Donde más puede aportar es
fuera de casa, o al pasar junto a un súper con la compra pendiente.

## Lo que se sabe de Google Places

Leído en su documentación el 2026-12-31. Hay que volver a mirarlo al construir.

- **Búsqueda:** Nearby Search (New), `places:searchNearby`. Un círculo de hasta 50 km, de 1 a 20
  resultados, ordenados por cercanía con `rankPreference: DISTANCE` (por defecto, popularidad).
- **Se cobra según los campos que se piden**, por el más caro de ellos. Al mes, gratis:

  | Campos | Nivel | Llamadas gratis |
  |---|---|---|
  | Nombre, dirección, posición, enlace a Maps | Pro | 5.000 |
  | Lo anterior y el horario (`currentOpeningHours`) | Enterprise | 1.000 |

- **No se puede guardar lo que devuelve**, ni nombres ni direcciones. Sí el identificador del
  sitio (`place_id`), sin límite, y las coordenadas hasta 30 días.
- **Hay que decir de dónde sale**: sin un mapa de Google, el logo o el texto «Google Maps» junto a
  la lista, siempre visible. Un pie general de página no vale.

## Propuesta para empezar (sin decidir)

- **La clave, sólo en el servidor**, como las de Gemini y YouTube. Vacía, la función está apagada.
- **La ubicación se usa y se olvida:** ni en la base ni en los logs. En los logs ya se escribió una
  vez la clave de YouTube por ir en la dirección; las coordenadas, en el cuerpo.
- **Sólo con la app abierta y aproximada.** Avisar al pasar por un súper pide la ubicación en
  segundo plano: es otro permiso y otra decisión.
- **Sin permiso, todo sigue igual**: la lista de la compra no depende de esto.
- **Los tests, sin red ni clave**, con una dependencia inyectable, como `get_label_reader`.

## Por decidir

1. **Qué cambia al saberlo.** Enseñar los cercanos, elegir uno por ti o adaptar la lista a su
   cadena (Mercadona → Hacendado). Es la pregunta que decide si esto sirve.
2. **Dónde sale**, y cuántos toques cuesta. Candidata: Comida → «Semana y compra», junto a la
   lista. ¿También en el chat? El chat no tiene la ubicación del móvil por el MCP.
3. **Cuándo se pide el permiso.**
4. **Qué cuenta como sitio donde comprar:** ¿sólo supermercados, o también mercado, carnicería,
   frutería?
5. **Hasta qué distancia**, y si es andando o en coche.
6. **Si el horario merece la pena:** «abierto ahora» es útil y baja las llamadas gratis de 5.000 a
   1.000 al mes.
7. **Google u OpenStreetMap.** El usuario se inclina por Google. OpenStreetMap no se ha mirado:
   compararlo en precio, condiciones y calidad de los datos antes de dar de alta la facturación.
8. **Tope de gasto** por usuario y por día, si se abre a más gente.

## Cómo sabremos que va bien

Que con ello se compre distinto: en otro súper, o algo que faltaba. Si sólo se mira una vez, no
resolvía un problema.
