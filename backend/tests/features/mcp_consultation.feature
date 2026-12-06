Feature: The first consultation and the pauta, from the chat (MCP)
  A nutritionist starts by asking, writes down what they learn about you and
  gives you a pauta: which dish goes in each meal of each day, the same every
  week until there is a new one. The chat does the same through Fitit
  (docs/mcp-diseno.md §9). It reads my profile —targets, training days, what I
  usually eat and my dishes—, keeps its notes about me in Fitit so any chat
  knows me, previews a pauta with Fitit's amounts and saves it once I say yes.
  The model asks and proposes what to eat; Fitit says how much, adds it up and
  keeps it.

  Background:
    Given my chat account is linked to my Fitit diary
    And the chat calls as client "claude"
    And reading is granted to client "claude"

  Scenario: Every new tool says whether it reads or writes
    When the chat lists the tools
    Then get_profile and preview_pauta are marked read-only
    And save_notes and save_pauta are marked as writing, not destructive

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

  # Lo que comes de verdad es la materia prima de la pauta. Los 17 platos que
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

  Scenario: The profile lists my dishes and the pauta in force
    Given I have the dish "Tortilla de patatas"
    And a pauta in force with "Tortilla de patatas" for the cena of every day
    When the chat reads my profile
    Then it lists the dish "Tortilla de patatas" with its id
    And its pauta has "Tortilla de patatas" for the cena of every day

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

  # --- Previewing a pauta ----------------------------------------------------------

  # El modelo dice qué; Fitit dice cuánto. Las cantidades son del ajustador, como
  # en la pauta de un PDF (pauta.feature): la receta da las proporciones y cada
  # comida cae en su parte del día. Más hidrato el día de pierna no se escribe en
  # la pauta: el plan ya lo mueve a la comida de después del primer set
  # (plan_week.feature).
  Scenario: The preview gives every meal its grams and every day its total
    Given my targets add up to 2000 kcal a day
    And I have a dish for every meal I can scale
    When the chat previews a pauta with one of my dishes for every meal of every day
    Then every meal of the preview says its dish, the grams of each ingredient, its kcal and its protein
    And every day of the preview adds up to 2000 kcal, give or take 2%
    And nothing has been saved

  Scenario: The preview says when the pauta would start
    Given today is Wednesday 2026-12-09
    And I have a dish for every meal I can scale
    When the chat previews a pauta with one of my dishes for every meal of every day
    Then the preview starts on Thursday 2026-12-10

  # Un plato nuevo trae sus ingredientes con su nombre, como se dicen en la
  # conversación, y Fitit los casa igual que log_food. Lo que no casa vuelve
  # para resolverlo, y ese plato no suma hasta entonces: nunca se inventa.
  Scenario: A new dish brings its ingredients by name and Fitit matches them
    Given my targets add up to 2000 kcal a day
    And a food of mine "Lentejas" with 116 kcal per 100 g
    And a food of mine "Zanahoria" with 41 kcal per 100 g
    When the chat previews a pauta with a new dish "Lentejas con verduras" of 80 g of "lentejas" and 50 g of "zanahoria" for the comida of every day
    Then every comida of the preview is "Lentejas con verduras", with "Lentejas" and "Zanahoria" by their food ids

  Scenario: An ingredient Fitit cannot pin down comes back with its candidates
    Given a food of mine "Nata para cocinar" with 195 kcal per 100 g
    And a food of mine "Nata montada" with 340 kcal per 100 g
    When the chat previews a pauta with a new dish "Pasta con nata" of 80 g of "pasta" and 40 g of "nata" for the cena of every day
    Then the preview says "nata" is ambiguous, with "Nata para cocinar" and "Nata montada" as candidates
    And the preview says "pasta" is missing
    And no cena of the preview is counted

  # Una comida que la pauta no dice la sigue eligiendo el generador, como con el
  # PDF. La vista previa lo dice, para que no aparezca un plato que nadie habló.
  Scenario: A meal the pauta leaves empty is said to be left to the generator
    Given I have a dish for every meal I can scale
    When the chat previews a pauta with one of my dishes for the desayuno, comida and cena of every day
    Then every snack of the preview says the generator chooses it

  # Un hueco, un plato. El PDF se queda con el primero en silencio; el chat no
  # puede, porque luego anunciaría uno y apuntaría otro.
  Scenario: Two dishes for the same meal of the same day are refused
    Given I have the dishes "Lentejas con verduras" and "Pollo con arroz"
    When the chat previews a pauta with both for the comida of Monday
    Then the chat is told the comida of Monday has two dishes
    And nothing has been saved

  Scenario: A dish that is not mine cannot go in the pauta
    When the chat previews a pauta with a dish that is not mine
    Then the chat is told there is no such dish

  Scenario: A new dish without ingredients is refused
    When the chat previews a pauta with a new dish "Merluza al horno" and no ingredients
    Then the chat is told "Merluza al horno" has no ingredients

  # --- Saving the pauta -------------------------------------------------------------

  # Al revés que un alimento, no hay pauta provisional: una pauta que nadie ha
  # aceptado no es un plan. El «vale» se da en el chat, después de ver la vista
  # previa con las cifras de Fitit (§9: la app no se abre).
  Scenario: The pauta is not saved without my yes
    Given writing is granted to client "claude"
    And I have a dish for every meal I can scale
    When the chat saves a pauta with one of my dishes for every meal of every day, without my confirmation
    Then the chat is told the pauta needs the user's yes
    And there is no pauta in force

  Scenario: With my yes the pauta is saved and tomorrow follows it
    Given writing is granted to client "claude"
    And today is Wednesday 2026-12-09
    And a food of mine "Lentejas" with 116 kcal per 100 g
    And I have the dish "Tortilla de patatas"
    When the chat saves, with my confirmation, a pauta with a new dish "Lentejas con verduras" of 80 g of "Lentejas" by its id for the comida of every day and "Tortilla de patatas" for the cena of every day
    Then I have the dishes "Lentejas con verduras" and "Tortilla de patatas"
    And the comida of 2026-12-10 is planned as "Lentejas con verduras"
    And the cena of 2026-12-10 is planned as "Tortilla de patatas"
    And the answer says what is planned for 2026-12-10, meal by meal, with its grams

  # Lo pasado no se replanifica (plans.py, «entries/ahead»), y hoy ya ha empezado.
  Scenario: Today and the days before keep what they had
    Given writing is granted to client "claude"
    And today is Wednesday 2026-12-09
    And this week's plan has "Pollo con arroz" for the comida of every day
    And I confirmed the comida of 2026-12-08
    And I have the dish "Lentejas con verduras"
    When the chat saves, with my confirmation, a pauta with "Lentejas con verduras" for the comida of every day
    Then the comida of 2026-12-08 is still "Pollo con arroz", confirmed
    And the comida of 2026-12-09 is still "Pollo con arroz"
    And the comida of 2026-12-10 is planned as "Lentejas con verduras"

  Scenario: Without a plan this week, the days before tomorrow stay unplanned
    Given writing is granted to client "claude"
    And today is Wednesday 2026-12-09
    And I have a dish for every meal I can scale
    When the chat saves, with my confirmation, a pauta with one of my dishes for every meal of every day
    Then no meal of 2026-12-07, 2026-12-08 or 2026-12-09 is planned
    And every meal from 2026-12-10 to 2026-12-13 is planned

  # La consulta del domingo es la de la semana que viene: se planifica entera.
  Scenario: Saved on a Sunday, it plans the whole next week
    Given writing is granted to client "claude"
    And today is Sunday 2026-12-06
    And I have a dish for every meal I can scale
    When the chat saves, with my confirmation, a pauta with one of my dishes for every meal of every day
    Then the pauta is in force from Monday 2026-12-07
    And every meal from 2026-12-07 to 2026-12-13 is planned

  Scenario: The newest pauta is the one in force
    Given writing is granted to client "claude"
    And I have the dishes "Lentejas con verduras" and "Pollo con arroz"
    And a pauta in force with "Pollo con arroz" for the comida of every day
    When the chat saves, with my confirmation, a pauta with "Lentejas con verduras" for the comida of every day
    Then the profile's pauta has "Lentejas con verduras" for the comida of every day

  # Guardar es todo o nada, como el PDF: una pauta a medias pondría en la semana
  # platos que no dijiste.
  Scenario: An ingredient given only by name is not saved, and neither is the pauta
    Given writing is granted to client "claude"
    And a food of mine "Lentejas" with 116 kcal per 100 g
    When the chat saves, with my confirmation, a pauta with a new dish "Lentejas con verduras" of 80 g of "lentejas" by name for the comida of every day
    Then the chat is told every ingredient needs its food id from the preview
    And there is no pauta in force
    And I have no dish "Lentejas con verduras"

  Scenario: A dish named like one of mine is mine, not a second one
    Given writing is granted to client "claude"
    And a food of mine "Lentejas" with 116 kcal per 100 g
    And I have the dish "Lentejas con verduras"
    When the chat saves, with my confirmation, a pauta with a new dish "lentejas con verduras" of 80 g of "Lentejas" by its id for the comida of every day
    Then I have 1 dish named "Lentejas con verduras"

  Scenario: Repeating the same request does not save a second pauta
    Given writing is granted to client "claude"
    And I have a dish for every meal I can scale
    When the chat saves, with my confirmation, a pauta with one of my dishes for every meal of every day, with request id "consulta-1"
    And the chat repeats that save with request id "consulta-1"
    Then I have 1 pauta
    And both answers are the same

  Scenario: Reading does not let the chat save a pauta
    Given I have a dish for every meal I can scale
    When the chat saves, with my confirmation, a pauta with one of my dishes for every meal of every day
    Then the chat is told writing is not granted to client "claude"
    And there is no pauta in force
