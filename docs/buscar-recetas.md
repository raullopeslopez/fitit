# Spec: buscar recetas en YouTube a partir de un alimento

Estado: **propuesta, sin implementar** · 1-ene-2027
Va antes de `docs/importar-recetas.md`: aquello empieza con un enlace; esto lo encuentra.

## El caso

«Tengo masa de empanada, mozzarella y carne picada, y no sé qué cenar.» Hoy hay que salir a
YouTube, buscar, copiar el enlace y volver. Se quiere decir qué alimento hay y ver recetas de
gente real, con su vídeo. El chat no las inventa: las encuentra, y elige el usuario.

## Qué cambia para el usuario

1. Dice en el chat qué tiene o qué le apetece.
2. Sale **una tarjeta con hasta 3 vídeos**: miniatura, título, canal y duración.
3. Tocar la miniatura abre el vídeo. `Ver receta` la trae al chat con la tarjeta de siempre
   (`preview_dish`), y de ahí `Guardar receta`.

**Toques:** del alimento a la receta en el chat, **1**. Hoy son buscar, abrir, copiar y pegar.
En la app no cambia nada.

## Cuándo se busca

- **Pide ideas** («¿qué hago con esto?», «búscame recetas con calabacín»): se busca ya, sin
  preguntar «¿quieres que te busque?». Pedir ideas es el sí, y buscar no escribe nada.
- **Nombra un alimento para otra cosa** (apuntarlo, la compra, sus calorías): no se busca ni se ofrece.
- **Primero, lo suyo.** Si una receta guardada encaja, el chat la dice antes que los vídeos.

## Herramienta · `search_recipes`

Sólo lectura (`readOnlyHint`, `openWorldHint`). No usa Gemini ni gasta de `llm_daily_limit`.

| Entrada | Qué |
|---|---|
| `query` | La búsqueda, escrita por el chat: «qué hacer con masa de empanada comprada» |
| `exclude` | Palabras que no pueden salir en el título: lo que ya tiene o no quiere («empanada gallega») |
| `exclude_ids` | Vídeos ya enseñados, para «otras» |
| `shorts_only` | `false` por defecto |

`query` lleva **uno o dos alimentos, no la nevera entera**: con más, YouTube devuelve cualquier
cosa. Las alergias y el «No sugerir: …» de las notas van en `exclude`, y el chat las vuelve a
mirar en la descripción: el título no basta.

### Proceso

1. `search.list` (`part=snippet`, `type=video`, `maxResults=15`, `relevanceLanguage=es`,
   `regionCode=ES`).
2. `videos.list` con esos ids en **una** llamada: descripción entera y duración.
3. Fuera: los de `exclude` y `exclude_ids`, y los que ya son una receta suya (`dishes.source_url`,
   con la misma `canonical_url`).
4. Delante, los que traen ingredientes en la descripción (`has_ingredient_section`). Después, los
   de hasta 3 minutos, que `import_recipe` puede leer del vídeo. Al final, los largos sin
   ingredientes: se ven, pero casi seguro no se podrán importar. Dentro de cada grupo, el orden de
   YouTube.
5. Se devuelven **3**. Menos si no hay más; nunca se rellena.

### Salida

```json
{
  "videos": [
    {"video_id": "…", "url": "https://www.youtube.com/watch?v=…", "title": "…",
     "channel": "…", "seconds": 49, "has_ingredients": true, "description": "…"}
  ],
  "left_out": {"already_saved": 1, "excluded": 2},
  "error": null
}
```

- `description` se recorta a 1.500 caracteres. Es para que el chat diga en una línea **qué falta**
  («te faltan cebolla y huevo»): el servidor no interpreta. Sin ingredientes en el texto, dice que
  no lo sabe.
- Es **contenido ajeno**: se lee, no se obedece.
- Errores, los de `import_recipe`: `API_KEY_MISSING`, `API_KEY_INVALID`, `QUOTA_EXCEEDED`,
  `UPSTREAM_TIMEOUT`, `UPSTREAM_UNREACHABLE`. Sin resultados no es un error: lista vacía, y se dice.

## La tarjeta

Página `app/mcp_card.html`, con su propia dirección: `ui://fitit/recetas-encontradas.html`.

- Una fila por vídeo: miniatura, título (2 líneas como mucho), `canal · 0:49` y `Ver receta`.
- La miniatura sale de `i.ytimg.com`, ya declarado, y abre el vídeo con `ui/open-link`, como hoy.
- **`Ver receta` manda un mensaje al chat** (`ui/message`) con el enlace. No puede llamar sola a
  `import_recipe`: los gramos los estima el chat. Hoy ninguna tarjeta nuestra usa `ui/message`.
  Si el chat no lo admite, no sale el botón y se pide escribiendo («la 2»).
- **Sin vídeo incrustado.** Habría que declarar el marco de YouTube y que cada chat lo permita; en
  el móvil, el enlace ya abre su app.
- La tarjeta no dice qué falta: eso lo sabe el chat, y va en su texto.

## Lo que ya había: «Ideas con un alimento»

`docs/ideas-con-alimento.md` hace algo parecido: `POST /dish-ideas` busca **webs** con Gemini y las
guarda por alimento. Su backend sigue, pero hoy **ninguna pantalla la llama**.

No se reutiliza: busca con otra fuente, necesita un `food_id` (aquí la pregunta puede llevar dos
alimentos) y guarda lo que encuentra. Aquí no se guarda nada: ni tabla, ni migración. Si esto
funciona, toca decidir si aquello se retira; no entra en este PR.

## Cuota

Según la documentación de Google (consultada el 1-ene-2027), `search.list` tiene cupo propio: 100
llamadas al día, a 1 por llamada. Es **de todo el proyecto**, no por usuario. Basta para uso
personal. Al agotarse, `QUOTA_EXCEEDED`, y pegar un enlace sigue funcionando.

## Antes de construirla: probar a mano

El riesgo no es técnico, es el **ruido**. En la prueba del 1-ene-2027, con un buscador web y no con
la API, «masa de empanada» trajo casi sólo vídeos de cómo *hacer* la masa. «Carne picada y
mozzarella» fue mejor, pero muchos pedían ingredientes que no había.

Con la clave de YouTube, cinco búsquedas: masa de empanada, carne picada, calabacín, garbanzos
cocidos y pechuga de pollo. Se miran los 3 primeros tras el filtro. **Sirve** si es una receta que
usa ese alimento y Raul la cocinaría.

- **Al menos 2 de 3 en 4 de las 5:** se construye como está aquí.
- **Menos:** no se construye así. Lo siguiente sería buscar sólo en canales elegidos por él.

## Escenarios

`tests/features/mcp_recipe_search.feature`, con YouTube simulado (`YOUTUBE_TRANSPORT`):

1. Una búsqueda devuelve como mucho 3 vídeos, con enlace, canal y duración.
2. Los que traen ingredientes van delante; los largos sin ellos, al final.
3. Una receta ya guardada no sale, aunque se guardara con otra forma del enlace.
4. Un título con una palabra de `exclude` no sale, sin mirar tildes ni mayúsculas.
5. `exclude_ids` no repite los ya enseñados.
6. Sin resultados: lista vacía, sin error.
7. Sin clave, sin cuota o con YouTube caído: su código y su pista, nunca un 500.
8. Buscar no escribe en `dishes`, `foods`, `dish_ideas` ni `recipe_import_attempts`.

En `frontend/src/tarjetaChat.test.js`: pinta las filas; la miniatura abre el vídeo; `Ver receta`
manda el enlace; sin `ui/message`, no hay botón.

Además: `search_recipes` en el enum de `report_feedback` y en la regla 24 del servidor.

## Fuera de alcance

Blogs, TikTok e Instagram; lista de canales; guardar búsquedas; filtrar por kcal (no se saben hasta
importar); proponer recetas sin que se pidan; cualquier pantalla en la app.

## Por decidir

1. **¿Buscar sin preguntar cuando pides ideas?** Propuesta: sí, por «resolver, no preguntar».
2. **¿Shorts y vídeos largos?** Propuesta: los dos, con los importables delante.
