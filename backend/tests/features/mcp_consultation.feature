Feature: The first consultation and the plan, from the chat (MCP)
  A nutritionist starts by asking, writes down what they learn about you and
  gives you a plan: which dish goes in each meal of each day, the same every
  week until there is a new one. The chat does the same through Fitit
  (docs/mcp-diseno.md §9). It reads my profile —targets, training days, what I
  usually eat and my dishes—, keeps its notes about me in Fitit so any chat
  knows me, previews a plan with Fitit's amounts and saves it once I say yes.
  The routine is the skeleton and cooking has its own slots: a meal of the plan
  can be left for me to cook, with its part of the day kept, and a dish I cook
  for pleasure can be fixed so the rest of the day makes room for it.
  The model asks and proposes what to eat; Fitit says how much, adds it up and
  keeps it.

  Background:
    Given my chat account is linked to my Fitit diary
    And the chat calls as client "claude"
    And reading is granted to client "claude"

  Scenario: Every new tool says whether it reads or writes
    When the chat lists the tools
    Then get_profile, preview_plan and get_shopping_list are marked read-only
    And save_notes, save_plan and plan_dish are marked as writing, not destructive

  # --- The profile -------------------------------------------------------------

  Scenario: The profile says my targets and the days I train
    Given my targets are 2100 kcal and 180 g of protein a day
    And I trained on each of the last four Mondays, Wednesdays and Fridays
    When the chat reads my profile
    Then it gets a target of 2100 kcal and 180 g of protein
    And it gets that I train on Monday, Wednesday and Friday

  # Un día suelto no es costumbre: entrena «los martes» quien lo hizo al menos
  # dos de las últimas cuatro semanas.
  Scenario: A single training day is not a training weekday
    Given I trained on each of the last four Mondays
    And I trained on one Tuesday of the last four weeks
    When the chat reads my profile
    Then it gets that I train on Monday

  # Lo que comes de verdad es la materia prima del plan. Los 17 platos que
  # generó Groq no se usaron ni una vez: no eran tu comida.
  Scenario: The profile says what I usually eat at each meal
    Given a food "Leche sin lactosa" with 47 kcal per 100 g
    And a food "Lentejas" with 116 kcal per 100 g
    And I logged 250 g of "Leche sin lactosa" for breakfast on 6 days of the last 8 weeks
    And I logged 300 g of "Lentejas" for comida on 3 of those days
    When the chat reads my profile
    Then its usual desayuno has "Leche sin lactosa", usually 250 g, on 6 days
    And its usual comida has "Lentejas", usually 300 g, on 3 days
    And it says the habits come from 6 logged days of the last 8 weeks

  Scenario: Without a diary the profile says it has no habits, it does not guess them
    When the chat reads my profile
    Then its usual meals are empty
    And it says the habits come from 0 logged days of the last 8 weeks

  Scenario: The profile lists my dishes and the plan in force
    Given I have the dish "Tortilla de patatas"
    And a plan in force with "Tortilla de patatas" for the cena of every day
    When the chat reads my profile
    Then it lists the dish "Tortilla de patatas" with its id
    And its plan has "Tortilla de patatas" for the cena of every day

  Scenario: Reading the profile freezes nothing
    Given my kcal target is 2000 and today's target has not been frozen yet
    When the chat reads my profile
    Then no daily target has been stored

  # --- The notes (la ficha) ------------------------------------------------------

  # Lo que un nutricionista apunta de ti. Vive en Fitit y no en la memoria de un
  # chat, para que ChatGPT, Claude o una tarea programada te conozcan sin volver
  # a preguntar. Texto libre: Fitit la guarda y la devuelve, no calcula con ella.
  Scenario: The chat keeps its notes about me, and another chat reads them
    Given writing is granted to client "claude"
    And reading is granted to client "chatgpt"
    When the chat saves the notes "Cena sobre las 22. Pica por la tarde. No le gusta el pescado azul."
    And the chat reads my profile as client "chatgpt"
    Then its notes are "Cena sobre las 22. Pica por la tarde. No le gusta el pescado azul."

  # Se manda la ficha entera, no un añadido: lo que ya no vale se sustituye y la
  # ficha no crece sin fin.
  Scenario: Saving the notes replaces them
    Given writing is granted to client "claude"
    And the chat saved the notes "Cena a las 22."
    When the chat saves the notes "Cena a las 21:30."
    Then my notes are "Cena a las 21:30."

  Scenario: Notes that are too long are refused, not cut
    Given writing is granted to client "claude"
    And the chat saved the notes "Cena a las 22."
    When the chat saves notes of 2001 characters
    Then the chat is told the notes are longer than 2000 characters
    And my notes are "Cena a las 22."

  Scenario: Reading does not let the chat write the notes
    When the chat saves the notes "Cena a las 22."
    Then the chat is told writing is not granted to client "claude"
    And I have no notes

  # --- Previewing a plan -----------------------------------------------------------

  # El modelo dice qué; Fitit dice cuánto. Las cantidades son del ajustador, como
  # en la pauta de un PDF (pauta.feature): la receta da las proporciones y cada
  # comida cae en su parte del día. Más hidrato el día de pierna no se escribe en
  # el plan: la semana ya lo mueve a la comida de después del primer set
  # (plan_week.feature).
  Scenario: The preview gives every meal its grams and every day its total
    Given my targets add up to 2000 kcal a day
    And I have a dish for every meal I can scale
    When the chat previews a plan with one of my dishes for every meal of every day
    Then every meal of the preview says its dish, the grams of each ingredient, its kcal and its protein
    And every day of the preview adds up to 2000 kcal, give or take 2%
    And nothing has been saved

  Scenario: The preview says when the plan would start
    Given today is Wednesday 2026-12-09
    And I have a dish for every meal I can scale
    When the chat previews a plan with one of my dishes for every meal of every day
    Then the preview starts on Thursday 2026-12-10

  # Un plato nuevo trae sus ingredientes con su nombre, como se dicen en la
  # conversación, y Fitit los casa igual que log_food. Lo que no casa vuelve
  # para resolverlo, y ese plato no suma hasta entonces: nunca se inventa.
  Scenario: A new dish brings its ingredients by name and Fitit matches them
    Given my targets add up to 2000 kcal a day
    And I have a dish for every meal I can scale
    And a food of mine "Lentejas" with 116 kcal per 100 g
    And a food of mine "Zanahoria" with 41 kcal per 100 g
    When the chat previews a plan with a new dish "Lentejas con verduras" of 80 g of "lentejas" and 50 g of "zanahoria" for the comida of every day, and one of my dishes for every other meal
    Then every comida of the preview is "Lentejas con verduras", with "Lentejas" and "Zanahoria" by their food ids

  Scenario: An ingredient Fitit cannot pin down comes back with its candidates
    Given I have a dish for every meal I can scale
    And a food of mine "Nata para cocinar" with 195 kcal per 100 g
    And a food of mine "Nata montada" with 340 kcal per 100 g
    When the chat previews a plan with a new dish "Pasta con nata" of 80 g of "pasta" and 40 g of "nata" for the cena of every day, and one of my dishes for every other meal
    Then the preview says "nata" is ambiguous, with "Nata para cocinar" and "Nata montada" as candidates
    And the preview says "pasta" is missing
    And no cena of the preview is counted

  # Un plan del chat dice las cuatro comidas de cada día: un plato o un hueco
  # de cocina. Con el PDF, lo que la pauta calla lo elige el generador; aquí eso
  # traería platos que nadie habló —los de Groq, justo lo que no se usó.
  Scenario: A plan has to say every meal of every day
    Given I have a dish for every meal I can scale
    When the chat previews a plan with one of my dishes for the desayuno, comida and cena of every day
    Then the chat is told the snack of every day has no dish and no cooking slot
    And nothing has been saved

  # Un hueco, un plato. El PDF se queda con el primero en silencio; el chat no
  # puede, porque luego anunciaría uno y apuntaría otro.
  Scenario: Two dishes for the same meal of the same day are refused
    Given I have a dish for every meal I can scale
    And I have the dishes "Lentejas con verduras" and "Pollo con arroz"
    When the chat previews a plan with both for the comida of Monday, and one of my dishes for every other meal
    Then the chat is told the comida of Monday has two dishes
    And nothing has been saved

  Scenario: A dish that is not mine cannot go in the plan
    When the chat previews a plan with a dish that is not mine
    Then the chat is told there is no such dish

  Scenario: A new dish without ingredients is refused
    When the chat previews a plan with a new dish "Merluza al horno" and no ingredients
    Then the chat is told "Merluza al horno" has no ingredients

  # --- Saving the plan --------------------------------------------------------------

  # Al revés que un alimento, no hay plan provisional: un plan que nadie ha
  # aceptado no se sigue. El «vale» se da en el chat, después de ver la vista
  # previa con las cifras de Fitit (§9: la app no se abre).
  Scenario: The plan is not saved without my yes
    Given writing is granted to client "claude"
    And I have a dish for every meal I can scale
    When the chat saves a plan with one of my dishes for every meal of every day, without my confirmation
    Then the chat is told the plan needs the user's yes
    And there is no plan in force

  Scenario: With my yes the plan is saved and tomorrow follows it
    Given writing is granted to client "claude"
    And today is Wednesday 2026-12-09
    And a food of mine "Lentejas" with 116 kcal per 100 g
    And I have a dish for every meal I can scale
    And I have the dish "Tortilla de patatas"
    When the chat saves, with my confirmation, a plan with a new dish "Lentejas con verduras" of 80 g of "Lentejas" by its id for the comida of every day, "Tortilla de patatas" for the cena of every day, and one of my dishes for every other meal
    Then I have the dishes "Lentejas con verduras" and "Tortilla de patatas"
    And the comida of 2026-12-10 is planned as "Lentejas con verduras"
    And the cena of 2026-12-10 is planned as "Tortilla de patatas"
    And the answer says what is planned for 2026-12-10, meal by meal, with its grams

  # Lo pasado no se replanifica (plans.py, «entries/ahead»), y hoy ya ha empezado.
  Scenario: Today and the days before keep what they had
    Given writing is granted to client "claude"
    And today is Wednesday 2026-12-09
    And this week has "Pollo con arroz" planned for the comida of every day
    And I confirmed the comida of 2026-12-08
    And I have a dish for every meal I can scale
    And I have the dish "Lentejas con verduras"
    When the chat saves, with my confirmation, a plan with "Lentejas con verduras" for the comida of every day, and one of my dishes for every other meal
    Then the comida of 2026-12-08 is still "Pollo con arroz", confirmed
    And the comida of 2026-12-09 is still "Pollo con arroz"
    And the comida of 2026-12-10 is planned as "Lentejas con verduras"

  Scenario: With nothing planned this week, the days before tomorrow stay unplanned
    Given writing is granted to client "claude"
    And today is Wednesday 2026-12-09
    And I have a dish for every meal I can scale
    When the chat saves, with my confirmation, a plan with one of my dishes for every meal of every day
    Then no meal of 2026-12-07, 2026-12-08 or 2026-12-09 is planned
    And every meal from 2026-12-10 to 2026-12-13 is planned

  # La consulta del domingo es la de la semana que viene: se planifica entera.
  Scenario: Saved on a Sunday, it plans the whole next week
    Given writing is granted to client "claude"
    And today is Sunday 2026-12-06
    And I have a dish for every meal I can scale
    When the chat saves, with my confirmation, a plan with one of my dishes for every meal of every day
    Then the plan is in force from Monday 2026-12-07
    And every meal from 2026-12-07 to 2026-12-13 is planned

  Scenario: The newest plan is the one in force
    Given writing is granted to client "claude"
    And I have a dish for every meal I can scale
    And I have the dishes "Lentejas con verduras" and "Pollo con arroz"
    And a plan in force with "Pollo con arroz" for the comida of every day
    When the chat saves, with my confirmation, a plan with "Lentejas con verduras" for the comida of every day, and one of my dishes for every other meal
    Then the profile's plan has "Lentejas con verduras" for the comida of every day

  # Guardar es todo o nada, como el PDF: un plan a medias pondría en la semana
  # platos que no dijiste.
  Scenario: An ingredient given only by name is not saved, and neither is the plan
    Given writing is granted to client "claude"
    And I have a dish for every meal I can scale
    And a food of mine "Lentejas" with 116 kcal per 100 g
    When the chat saves, with my confirmation, a plan with a new dish "Lentejas con verduras" of 80 g of "lentejas" by name for the comida of every day, and one of my dishes for every other meal
    Then the chat is told every ingredient needs its food id from the preview
    And there is no plan in force
    And I have no dish "Lentejas con verduras"

  Scenario: A dish named like one of mine is mine, not a second one
    Given writing is granted to client "claude"
    And a food of mine "Lentejas" with 116 kcal per 100 g
    And I have a dish for every meal I can scale
    And I have the dish "Lentejas con verduras"
    When the chat saves, with my confirmation, a plan with a new dish "lentejas con verduras" of 80 g of "Lentejas" by its id for the comida of every day, and one of my dishes for every other meal
    Then I have 1 dish named "Lentejas con verduras"

  Scenario: Repeating the same request does not save a second plan
    Given writing is granted to client "claude"
    And I have a dish for every meal I can scale
    When the chat saves, with my confirmation, a plan with one of my dishes for every meal of every day, with request id "consulta-1"
    And the chat repeats that save with request id "consulta-1"
    Then I have 1 plan
    And both answers are the same

  Scenario: Reading does not let the chat save a plan
    Given I have a dish for every meal I can scale
    When the chat saves, with my confirmation, a plan with one of my dishes for every meal of every day
    Then the chat is told writing is not granted to client "claude"
    And there is no plan in force

  # --- Cooking slots and fixed dishes ------------------------------------------------

  # La rutina es el esqueleto y la cocina tiene sus huecos (§9). Un hueco de
  # cocina es una comida del plan sin plato: guarda su parte del día y se
  # rellena más tarde, hablando. Cocinar así está planificado, no es improvisar.
  Scenario: A cooking slot is a meal of the plan and keeps its part of the day
    Given my targets add up to 2000 kcal a day
    And I have a dish for every meal I can scale
    When the chat previews a plan with one of my dishes for every meal of every day but a cooking slot for the cena of Saturday
    Then the cena of Saturday in the preview is a cooking slot of 580 kcal, give or take 2%, with its protein
    And Saturday in the preview adds up to 2000 kcal, give or take 2%

  Scenario: A saved cooking slot is planned with its part of the day and no dish
    Given writing is granted to client "claude"
    And today is Sunday 2026-12-06
    And my targets add up to 2000 kcal a day
    And I have a dish for every meal I can scale
    When the chat saves, with my confirmation, a plan with one of my dishes for every meal of every day but a cooking slot for the cena of Saturday
    Then the cena of 2026-12-12 is planned as a cooking slot of 580 kcal, give or take 2%
    And the cena of 2026-12-12 has no dish
    And the plan in my profile has a cooking slot for the cena of Saturday

  # Un hueco sin plato no tiene nada que apuntar en el diario: la app no enseña
  # «Hecho» hasta que lleva uno, y si se lo piden igual lo rechaza.
  Scenario: A cooking slot without a dish cannot be confirmed
    Given today is Saturday 2026-12-12
    And this week follows a plan with a cooking slot for the cena of Saturday
    When I confirm the cena of 2026-12-12 in the app
    Then the app answers that the cooking slot needs a dish first
    And nothing was written in the food diary

  # Lo que cocinas por gusto es lo que es: el ajustador no le baja los fideos al
  # ramen. Cuadran el día las otras comidas, que sí escalan (dieta-planificada.md
  # §39, decisión 21): es `is_block` de los platos, que el generador ya respetaba.
  Scenario: A fixed dish keeps its grams and the rest of the day makes room
    Given my targets add up to 2000 kcal a day
    And I have a dish for every meal I can scale
    And a fixed dish "Lentejas de mamá" of 900 kcal
    When the chat previews a plan with "Lentejas de mamá" for the comida of every day, and one of my dishes for every other meal
    Then every comida of the preview is "Lentejas de mamá" with the grams of its recipe
    And every day of the preview adds up to 2000 kcal, give or take 2%

  Scenario: A new dish can be declared fixed
    Given I have a dish for every meal I can scale
    And a food of mine "Fideos de trigo" with 360 kcal per 100 g
    When the chat previews a plan with a new fixed dish "Ramen" of 150 g of "fideos de trigo" for the comida of every day, and one of my dishes for every other meal
    Then every comida of the preview is "Ramen" with 150 g of "Fideos de trigo"

  # Las otras comidas ceden hasta la mitad de lo suyo, como en cualquier ajuste.
  # Si ni así cabe, no se recorta a escondidas ni se prohíbe: un cocido de domingo
  # es legítimo. Se dice cuánto se pasa ese día, y el «vale» es tuyo.
  Scenario: A fixed dish too big for its day says by how much the day goes over
    Given my targets add up to 2000 kcal a day
    And I have a dish for every meal I can scale
    And a fixed dish "Cocido completo" of 1800 kcal
    When the chat previews a plan with "Cocido completo" for the comida of Sunday, and one of my dishes for every other meal
    Then Sunday in the preview adds up to 2490 kcal, give or take 2%
    And Sunday in the preview says it goes 490 kcal over its target, give or take 2%

  # --- Putting a dish in a meal that has not happened --------------------------------

  # Rellenar el hueco de cocina, o cambiar el plato de mañana. Es «Otros platos»
  # del plan (PUT /plans/entries/{id}/dish): cambia lo que el plan dice, no el
  # diario, y sólo en lo que no ha pasado. Anuncia y hace, como edit_entry: la
  # respuesta trae el día antes y después, y se deshace poniendo otro plato.
  Scenario: A dish fills a cooking slot and the day still adds up
    Given writing is granted to client "claude"
    And today is Wednesday 2026-12-09
    And my targets add up to 2000 kcal a day
    And this week follows a plan with a cooking slot for the cena of Saturday
    And I have the dish "Ramen" I can scale
    When the chat plans "Ramen" for the cena of 2026-12-12
    Then the cena of 2026-12-12 is planned as "Ramen", still to be confirmed
    And 2026-12-12 adds up to 2000 kcal, give or take 2%
    And the answer shows 2026-12-12 before and after
    And nothing was written in the food diary

  Scenario: A fixed dish in a cooking slot keeps its grams and the rest of that day gives way
    Given writing is granted to client "claude"
    And today is Wednesday 2026-12-09
    And my targets add up to 2000 kcal a day
    And this week follows a plan with a cooking slot for the cena of Saturday
    And a fixed dish "Ramen" of 900 kcal
    When the chat plans "Ramen" for the cena of 2026-12-12
    Then the cena of 2026-12-12 is "Ramen" with the grams of its recipe
    And the other meals of 2026-12-12 give way, so the day adds up to 2000 kcal, give or take 2%
    And the meals of 2026-12-11 and 2026-12-13 do not move

  Scenario: A new dish is planned straight away, its ingredients matched by name
    Given writing is granted to client "claude"
    And today is Wednesday 2026-12-09
    And this week follows a plan with a cooking slot for the cena of Saturday
    And a food of mine "Fideos de trigo" with 360 kcal per 100 g
    And a food of mine "Huevo" with 141 kcal per 100 g
    When the chat plans a new fixed dish "Ramen" of 120 g of "fideos de trigo" and 110 g of "huevo" for the cena of 2026-12-12
    Then I have the dish "Ramen", fixed
    And the cena of 2026-12-12 is planned as "Ramen"

  Scenario: An ingredient Fitit cannot pin down plans nothing
    Given writing is granted to client "claude"
    And today is Wednesday 2026-12-09
    And this week follows a plan with a cooking slot for the cena of Saturday
    And a food of mine "Nata para cocinar" with 195 kcal per 100 g
    And a food of mine "Nata montada" with 340 kcal per 100 g
    When the chat plans a new dish "Carbonara" of 40 g of "nata" for the cena of 2026-12-12
    Then the chat is told "nata" is ambiguous, with "Nata para cocinar" and "Nata montada" as candidates
    And the cena of 2026-12-12 is still a cooking slot
    And I have no dish "Carbonara"

  Scenario: Any meal that has not happened can take another dish
    Given writing is granted to client "claude"
    And today is Wednesday 2026-12-09
    And this week has "Pollo con arroz" planned for the comida of every day
    And I have the dish "Lentejas con verduras" I can scale
    When the chat plans "Lentejas con verduras" for the comida of 2026-12-10
    Then the comida of 2026-12-10 is planned as "Lentejas con verduras", still to be confirmed

  # Lo pasado no se replanifica, y lo ya dicho tiene su respuesta: lo comido se
  # corrige en el diario (edit_entry), no en el plan.
  Scenario Outline: A meal that has passed or was already said keeps its dish
    Given writing is granted to client "claude"
    And today is Wednesday 2026-12-09
    And this week has "Pollo con arroz" planned for the comida of every day
    And I confirmed the comida of 2026-12-09
    And I have the dish "Lentejas con verduras" I can scale
    When the chat plans "Lentejas con verduras" for the comida of <day>
    Then the chat is told the comida of <day> <reason>
    And the comida of <day> is still "Pollo con arroz"

    Examples:
      | day        | reason                |
      | 2026-12-08 | has already passed    |
      | 2026-12-09 | has already been said |

  Scenario: Reading does not let the chat plan a dish
    Given today is Wednesday 2026-12-09
    And this week has "Pollo con arroz" planned for the comida of every day
    And I have the dish "Lentejas con verduras" I can scale
    When the chat plans "Lentejas con verduras" for the comida of 2026-12-10
    Then the chat is told writing is not granted to client "claude"
    And the comida of 2026-12-10 is still "Pollo con arroz"

  # --- Where I shop ---------------------------------------------------------------

  Scenario: The chat knows where I shop, and what to buy at each shop
    Given today is Sunday 2026-12-06
    And I shop at "Lidl, Mercadona"
    And a food of mine "Pechuga de pollo" from "Mercadona", sold in packs of 500 g
    And the week of 2026-12-07 has 120 g of "Pechuga de pollo" planned for the comida of every day
    Then the profile says I shop at "Lidl, Mercadona"
    And the chat's list says to buy "Pechuga de pollo" at "Mercadona"

  # --- The shopping list ------------------------------------------------------------

  # «¿Qué tengo que comprar?» se contesta con la lista de la app, no con una que
  # el chat sume por su cuenta: la misma función que `GET /plans/{semana}/shopping`,
  # para que chat y app no digan nunca cosas distintas. Sólo se lee: mandarla a
  # Taski sigue siendo de la app (2026-12-06).
  Scenario: The chat reads the app's shopping list, item by item
    Given today is Sunday 2026-12-06
    And a food of mine "Pechuga de pollo" from "Mercadona", sold in packs of 500 g
    And the week of 2026-12-07 has 120 g of "Pechuga de pollo" planned for the comida of every day
    When the chat reads the shopping list for the week of 2026-12-07
    Then the chat's list is the app's list for the week of 2026-12-07
    And the list has "Pechuga de pollo" from "Mercadona": 840 g in 2 packs, in the aisle "Carne"
    And nothing was sent to Taski

  # Sin semana, la que se va a comprar: la que viene si ya está planificada
  # —el domingo se compra para el lunes—, y si no, la que está en curso.
  Scenario Outline: Without a week, the chat reads the coming week if it is planned, else this one
    Given today is <today>
    And a food of mine "Pechuga de pollo" from "Mercadona", sold in packs of 500 g
    And the week of <planned> has 120 g of "Pechuga de pollo" planned for the comida of every day
    When the chat reads the shopping list without saying the week
    Then the list is for the week of <planned>

    Examples:
      | today                | planned    |
      | Sunday 2026-12-06    | 2026-12-07 |
      | Wednesday 2026-12-09 | 2026-12-07 |
      | Wednesday 2026-12-09 | 2026-12-14 |

  # Una semana sin plan no es una lista vacía: no hay nada de dónde sacarla, y
  # el chat lo tiene que decir en vez de contestar «no hace falta nada».
  Scenario: A week with no plan says so instead of an empty list
    Given today is Sunday 2026-12-06
    When the chat reads the shopping list for the week of 2026-12-14
    Then the chat is told there is no plan for the week of 2026-12-14
