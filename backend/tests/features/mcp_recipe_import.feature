Feature: Import a recipe from a link, from the chat (MCP)
  I share a link with the chat (above all a YouTube Short) and say «guárdala»,
  and I end up with a dish of mine in Fitit, for one serving, ready for the
  cooking slots of the plan (docs/importar-recetas.md). The server only brings
  text (import_recipe): the description, a linked page or, when there is neither,
  what a model transcribes from the video. The chat reads it and estimates what
  the source does not say, and the server matches and keeps it (preview_dish,
  save_dish). Every import leaves a trace so that when one goes
  wrong anyone can see where (diagnose_import).

  YouTube is read through its Data API with a key, never the page: from a cloud
  IP the page is not served reliably. Blogs are read through their JSON-LD.

  Background:
    Given my chat account is linked to my Fitit diary
    And the chat calls as client "claude"
    And writing is granted to client "claude"
    And the YouTube key is set

  Scenario: The new tools say whether they read or write
    When the chat lists the tools
    Then import_recipe, preview_dish and diagnose_import are marked read-only
    And save_dish is marked as writing, not destructive

  # --- import_recipe --------------------------------------------------------------

  # Caso real (PHUDLyNWtIA): la descripción trae los ingredientes sin cantidades
  # y ningún enlace. Lo normal será que el chat estime los gramos.
  Scenario: A Short whose description lists the ingredients without amounts
    Given the video "PHUDLyNWtIA" is titled "Ramen? de supermercado mejorado" by "Charlito Cooks" with the description:
      """
      Ramen de supermercado mejorado 🍜

      Ingredients:
      - A good beef ribeye
      - Butter
      - Instant ramen
      - Soy sauce
      - Green onion

      #ramen #receta #shorts
      """
    When the chat imports "https://youtube.com/shorts/PHUDLyNWtIA?is=abc123XYZ"
    Then the import is ok
    And its source is the YouTube video "PHUDLyNWtIA" at "https://www.youtube.com/watch?v=PHUDLyNWtIA"
    And it says the description has an ingredient section
    And it brings the description with "A good beef ribeye"
    And it brings no linked recipe

  Scenario Outline: The same video by any of its links is the same recipe
    Given the video "PHUDLyNWtIA" has a description listing its ingredients
    When the chat imports "<link>"
    Then its source is the YouTube video "PHUDLyNWtIA" at "https://www.youtube.com/watch?v=PHUDLyNWtIA"

    Examples:
      | link                                                       |
      | https://www.youtube.com/watch?v=PHUDLyNWtIA&t=12s          |
      | https://youtu.be/PHUDLyNWtIA?si=Zx81kq                     |
      | https://m.youtube.com/shorts/PHUDLyNWtIA                   |

  Scenario: Importing a recipe I already saved says so
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the video "PHUDLyNWtIA" has a description listing its ingredients
    And the chat imported "https://youtube.com/shorts/PHUDLyNWtIA" and saved it as "Ramen de Charlito" with 150 g of "Pechuga de pollo"
    When the chat imports "https://youtu.be/PHUDLyNWtIA"
    Then it says it is already saved as "Ramen de Charlito"

  Scenario: A link in the description to a blog that publishes its recipe
    Given the video "abcdefghijk" has the description:
      """
      Receta completa en el blog 👇
      https://blog.example.com/pollo-al-curry?utm_source=youtube
      Sígueme en https://instagram.com/cocinillas
      """
    And the page "https://blog.example.com/pollo-al-curry?utm_source=youtube" publishes its recipe in a @graph with @type ["Recipe", "NewsArticle"]:
      | name           | Pollo al curry                                   |
      | recipeYield    | 4 raciones                                       |
      | ingredients    | 600 g de pechuga de pollo; 1 cebolla; 200 ml de leche de coco |
      | instructions   | Dora el pollo. Añade la cebolla. Cuece con la leche de coco. |
    When the chat imports "https://www.youtube.com/watch?v=abcdefghijk"
    Then the import is ok
    And it brings one linked recipe "Pollo al curry" for "4 raciones" with 3 ingredients, the first "600 g de pechuga de pollo"
    And the linked recipe summarises its steps starting "Dora el pollo."
    And the page "https://instagram.com/cocinillas" was never fetched

  Scenario: A link to a blog without JSON-LD gives what there is, with a warning
    Given the video "abcdefghijk" has the description:
      """
      Ingredientes: arroz, pollo, pimentón y caldo.
      Todos los pasos en https://blog.example.com/arroz
      """
    And the page "https://blog.example.com/arroz" has no JSON-LD
    When the chat imports "https://youtu.be/abcdefghijk"
    Then the import is partial
    And it warns "NO_JSONLD" for "https://blog.example.com/arroz"
    And it brings the description with "arroz, pollo"

  Scenario: A blog that cannot be read still leaves the description
    Given the video "abcdefghijk" has the description:
      """
      Ingredientes: arroz, pollo, pimentón y caldo.
      https://blog.example.com/arroz
      """
    And the page "https://blog.example.com/arroz" answers HTTP 403
    When the chat imports "https://youtu.be/abcdefghijk"
    Then the import is partial
    And it warns "UPSTREAM_HTTP_403" for "https://blog.example.com/arroz"

  Scenario: A blog shared directly
    Given the page "https://blog.example.com/pollo-al-curry" publishes its recipe in a @graph with @type ["Recipe", "NewsArticle"]:
      | name           | Pollo al curry                       |
      | recipeYield    | 4                                    |
      | ingredients    | 600 g de pechuga de pollo; 1 cebolla |
      | instructions   | Dora el pollo.                       |
    When the chat imports "https://blog.example.com/pollo-al-curry#comments"
    Then the import is ok
    And its source is the web page "https://blog.example.com/pollo-al-curry"
    And it brings one linked recipe "Pollo al curry" for "4" with 2 ingredients, the first "600 g de pechuga de pollo"

  Scenario: A description with nothing but hashtags
    Given the video "abcdefghijk" has the description:
      """
      #ramen #receta #shorts #foodtok
      """
    When the chat imports "https://youtu.be/abcdefghijk"
    Then the import fails with "NO_RECIPE_TEXT" and a hint "captura"

  Scenario: A link that is not a recipe link
    When the chat imports "esto no es un enlace"
    Then the import fails with "INVALID_URL" and a hint "link"

  Scenario: A private video
    Given the video "privatevid1" is private
    When the chat imports "https://youtu.be/privatevid1"
    Then the import fails with "VIDEO_PRIVATE" and a hint "public"

  Scenario: A video that does not exist
    When the chat imports "https://youtu.be/doesnotexst"
    Then the import fails with "VIDEO_NOT_FOUND" and a hint "link"

  Scenario: Without the YouTube key
    Given the YouTube key is not set
    When the chat imports "https://youtu.be/abcdefghijk"
    Then the import fails with "API_KEY_MISSING" and a hint "YOUTUBE_API_KEY"

  Scenario: With a key YouTube does not accept
    Given the YouTube key is not valid
    When the chat imports "https://youtu.be/abcdefghijk"
    Then the import fails with "API_KEY_INVALID" and a hint "YOUTUBE_API_KEY"

  Scenario: Out of YouTube quota
    Given YouTube's daily quota is spent
    When the chat imports "https://youtu.be/abcdefghijk"
    Then the import fails with "QUOTA_EXCEEDED" and a hint "tomorrow"

  Scenario: The same import request twice is one attempt
    Given the video "PHUDLyNWtIA" has a description listing its ingredients
    When the chat imports "https://youtu.be/PHUDLyNWtIA" twice with the same request id
    Then both answers have the same attempt id
    And there is 1 import attempt

  # --- import_recipe: la receta que sólo está en el vídeo -----------------------------

  Scenario: A Short with no description is read from the video
    Given the video "OJIuSDgylfs" lasts "PT49S" and has no description
    And the model reads in the video for 2 servings:
      | text                     | amount_given | seen_in |
      | 500 g de ternera picada  | yes          | speech  |
      | yogur griego             | no           | screen  |
    When the chat imports "https://youtube.com/shorts/OJIuSDgylfs"
    Then the import is ok
    And the recipe comes from the video, for 2 servings, with "500 g de ternera picada"
    And "yogur griego" comes from the video without an amount
    And the model was asked once, for "https://www.youtube.com/watch?v=OJIuSDgylfs"
    And that import used 1 of today's model calls

  Scenario: A description with the recipe never calls the model
    Given the video "PHUDLyNWtIA" has a description listing its ingredients
    When the chat imports "https://youtu.be/PHUDLyNWtIA"
    Then the import is ok
    And no recipe comes from the video
    And the model was not asked

  Scenario: A linked blog with the recipe never calls the model
    Given the video "abcdefghijk" has the description:
      """
      https://blog.example.com/pollo-al-curry
      """
    And the page "https://blog.example.com/pollo-al-curry" publishes its recipe in a @graph with @type ["Recipe", "NewsArticle"]:
      | name           | Pollo al curry            |
      | recipeYield    | 4                         |
      | ingredients    | 600 g de pechuga de pollo |
      | instructions   | Dora el pollo.            |
    When the chat imports "https://youtu.be/abcdefghijk"
    Then the import is ok
    And the model was not asked

  Scenario: A video without a recipe still asks for a screenshot
    Given the video "OJIuSDgylfs" lasts "PT49S" and has no description
    And the model finds no recipe in the video
    When the chat imports "https://youtu.be/OJIuSDgylfs"
    Then the import fails with "NO_RECIPE_TEXT" and a hint "captura"
    And it warns "VIDEO_NO_RECIPE" about the video

  Scenario Outline: Only a video of up to 3 minutes is read
    Given the video "OJIuSDgylfs" lasts "<duration>" and has no description
    And the model finds no recipe in the video
    When the chat imports "https://youtu.be/OJIuSDgylfs"
    Then the import fails with "NO_RECIPE_TEXT" and a hint "captura"
    And it warns "<warning>" about the video

    Examples:
      | duration | warning         |
      | PT3M     | VIDEO_NO_RECIPE |
      | PT3M1S   | VIDEO_TOO_LONG  |
      | PT1H     | VIDEO_TOO_LONG  |
      | P0D      | VIDEO_TOO_LONG  |

  Scenario: Without the Gemini key it asks for a screenshot, as before
    Given the video "OJIuSDgylfs" lasts "PT49S" and has no description
    And the Gemini key is not set
    When the chat imports "https://youtu.be/OJIuSDgylfs"
    Then the import fails with "NO_RECIPE_TEXT" and a hint "captura"
    And it warns "VIDEO_READ_OFF" about the video

  Scenario: Out of today's model calls it asks for a screenshot, as before
    Given the video "OJIuSDgylfs" lasts "PT49S" and has no description
    And today's model calls are spent
    When the chat imports "https://youtu.be/OJIuSDgylfs"
    Then the import fails with "NO_RECIPE_TEXT" and a hint "captura"
    And it warns "VIDEO_READ_QUOTA" about the video
    And the model was not asked

  Scenario: A saturated model gives way to the fallback
    Given the video "OJIuSDgylfs" lasts "PT49S" and has no description
    And the main video model is saturated
    And the model reads in the video for 2 servings:
      | text         | amount_given | seen_in |
      | yogur griego | no           | screen  |
    When the chat imports "https://youtu.be/OJIuSDgylfs"
    Then the import is ok
    And "yogur griego" comes from the video without an amount
    And that import used 1 of today's model calls

  Scenario: With every model saturated it asks for a screenshot
    Given the video "OJIuSDgylfs" lasts "PT49S" and has no description
    And every video model is saturated
    When the chat imports "https://youtu.be/OJIuSDgylfs"
    Then the import fails with "NO_RECIPE_TEXT" and a hint "captura"
    And it warns "VIDEO_READ_FAILED" about the video

  Scenario: The same import request twice reads the video once
    Given the video "OJIuSDgylfs" lasts "PT49S" and has no description
    And the model reads in the video for 2 servings:
      | text         | amount_given | seen_in |
      | yogur griego | no           | screen  |
    When the chat imports "https://youtu.be/OJIuSDgylfs" twice with the same request id
    Then both answers have the same attempt id
    And the model was asked once, for "https://www.youtube.com/watch?v=OJIuSDgylfs"

  # --- preview_dish / save_dish ----------------------------------------------------

  Scenario: The preview gives each ingredient with Fitit's figures and the total
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And a food "Arroz blanco" with 350 kcal per 100 g
    When the chat previews the dish "Arroz con pollo" with:
      | ingredient       | grams | estimated | source_text         |
      | Pechuga de pollo | 150   | yes       | A good chicken      |
      | Arroz blanco     | 80    | no        | 80 g de arroz       |
    Then the preview has "Pechuga de pollo" at 150 g, 165 kcal, estimated, from "A good chicken"
    And the preview has "Arroz blanco" at 80 g, 280 kcal, not estimated, from "80 g de arroz"
    And the preview totals 445 kcal for one serving
    And no dish was saved

  Scenario: Without the user's yes nothing is saved
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    When the chat saves the dish "Pollo a la plancha" with 150 g of "Pechuga de pollo" without the user's yes
    Then the chat is told it needs the user's yes
    And no dish was saved

  # #530: «guárdala» guarda. Lo que Fitit no reconoce queda en la receta sin
  # cifras —«—», nunca 0— y el chat lo resuelve después sobre la misma receta.
  Scenario: An ambiguous ingredient does not stop the recipe from being saved
    Given a food "Queso fresco" with 98 kcal per 100 g
    And a food "Queso fresco batido" with 46 kcal per 100 g
    When the chat saves the dish "Tostada" with 50 g of "Queso" with the user's yes
    Then the recipe is saved with "Queso" unresolved, "Queso fresco" among its candidates
    And its kcal per serving are unknown

  Scenario: An ingredient Fitit does not have stays in the recipe without figures
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    When the chat saves a recipe "Pollo al yuzu" for 2 servings with the steps "Dora el pollo.":
      | ingredient       | grams | estimated | source_text |
      | Pechuga de pollo | 300   | no        | 300 g       |
      | Yuzu             | 20    | yes       | un chorrito |
    Then the app shows "Pollo al yuzu" with "Yuzu" at 20 g without figures, estimated
    And the app shows "Pollo al yuzu" with unknown kcal per serving

  Scenario: An unresolved ingredient without grams asks the chat for them
    When the chat saves the dish "Limonada" with 1 "vaso" of "Yuzu"
    Then the chat is told to send the grams
    And no dish was saved

  Scenario: A recipe for four goes in whole and Fitit divides it
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    When the chat saves a recipe "Pollo al curry" for 4 servings with the steps "Dora el pollo.":
      | ingredient       | grams | estimated | source_text |
      | Pechuga de pollo | 600   | no        | 600 g       |
    Then the saved recipe is for 4 servings at 165 kcal each
    And the dish "Pollo al curry" has 600 g of "Pechuga de pollo"

  Scenario: Long steps are kept whole
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    When the chat saves "Pollo largo" with 150 g of "Pechuga de pollo" and steps of 3900 characters
    Then the app shows the 3900 characters of "Pollo largo"

  # La tarjeta de la vista previa enseña lo mismo que la de guardada, y guarda desde ahí.
  Scenario: The preview says where the recipe comes from and how it is cooked
    Given a food "Yogur griego" with 97 kcal per 100 g
    And the video "OJIuSDgylfs" lasts "PT49S" and has no description
    And the model reads in the video for 2 servings:
      | text         | amount_given | seen_in |
      | yogur griego | no           | speech  |
    And the chat imported "https://youtu.be/OJIuSDgylfs"
    When the chat previews the import as "Brochetas" with 150 g of "Yogur griego", cooked:
      | how       | heat   | time   |
      | Air fryer | 180 °C | 12 min |
    Then the saved recipe says it comes from the video
    And the saved recipe says "Air fryer, 180 °C, 12 min"
    And no dish was saved

  # Una receta inventada en el chat no tiene enlace: se corrige por su id.
  # La tarjeta del chat corrige gramos: necesita saber de dónde salió la receta y
  # no perder lo que decía cada línea.
  Scenario: A recipe read from the video says so when it is saved
    Given a food "Yogur griego" with 97 kcal per 100 g
    And the video "OJIuSDgylfs" lasts "PT49S" and has no description
    And the model reads in the video for 2 servings:
      | text         | amount_given | seen_in |
      | yogur griego | no           | speech  |
    And the chat imported "https://youtu.be/OJIuSDgylfs"
    When the chat saves the import as "Brochetas" with 150 g of "Yogur griego"
    Then the saved recipe says it comes from the video

  Scenario: A recipe that was written down does not say it comes from a video
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the video "PHUDLyNWtIA" has a description listing its ingredients
    And the chat imported "https://youtu.be/PHUDLyNWtIA"
    When the chat saves the import as "Ramen" with 150 g of "Pechuga de pollo"
    Then the saved recipe does not say it comes from the video

  Scenario: Correcting the grams of one ingredient keeps the rest as it was
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the chat saved a recipe with "Yuzu" unresolved
    When the card sets "Pechuga de pollo" to 200 g
    Then the recipe has "Pechuga de pollo" at 200 g, not estimated
    And the recipe still has "Yuzu" as it was, with its own line

  # Cocinar pide saber con qué, a cuánto y cuánto rato, antes de leer los pasos.
  Scenario: A recipe says how it is cooked
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    When the chat saves "Pollo crujiente" with 150 g of "Pechuga de pollo", cooked:
      | how       | heat        | time          |
      | Sartén    | fuego medio | 3 min por lado |
      | Air fryer | ≈ 180 °C    | 12 min        |
    Then the saved recipe says "Sartén, fuego medio, 3 min por lado; Air fryer, ≈ 180 °C, 12 min"
    And reading it says the same
    And the app shows "Pollo crujiente" cooked "Sartén, fuego medio, 3 min por lado; Air fryer, ≈ 180 °C, 12 min"

  Scenario: The app does not guess how an older recipe is cooked
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the chat saved "Pollo de martes" with 150 g of "Pechuga de pollo" and the steps "Dora el pollo."
    Then the app does not say how "Pollo de martes" is cooked

  Scenario: Correcting an amount does not forget how it is cooked
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the chat saved "Pollo crujiente" with 150 g of "Pechuga de pollo", cooked:
      | how       | heat   | time   |
      | Air fryer | 180 °C | 12 min |
    When the card sets "Pechuga de pollo" to 200 g
    Then the saved recipe says "Air fryer, 180 °C, 12 min"

  Scenario: A recipe without a link is corrected in place
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the chat saved "Pollo de martes" with 150 g of "Pechuga de pollo" and the steps "Dora el pollo."
    When the chat corrects that recipe to 200 g of "Pechuga de pollo"
    Then the answer is the dish "Pollo de martes", replaced
    And I have 1 dish
    And the dish "Pollo de martes" has 200 g of "Pechuga de pollo"
    And its steps are still "Dora el pollo."

  Scenario: Correcting only the steps leaves the ingredients alone
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the chat saved "Pollo de martes" with 150 g of "Pechuga de pollo" and the steps "Dora el pollo."
    When the chat corrects that recipe's steps to "Al horno, 20 min."
    Then the dish "Pollo de martes" has 150 g of "Pechuga de pollo"
    And its steps are still "Al horno, 20 min."

  Scenario: Correcting a recipe leaves what I ate alone
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the chat saved "Pollo de martes" with 150 g of "Pechuga de pollo" and the steps "Dora el pollo."
    And I logged that recipe
    When the chat corrects that recipe to 200 g of "Pechuga de pollo"
    Then the diary still says 150 g and 165 kcal

  # El plan guarda los gramos por el orden de los ingredientes.
  Scenario: A recipe already planned keeps its ingredients, but not its amounts
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And a food "Arroz blanco" with 350 kcal per 100 g
    And the chat saved "Pollo de martes" with 150 g of "Pechuga de pollo" and the steps "Dora el pollo."
    And that recipe is planned for today, not answered yet
    When the chat corrects that recipe to 80 g of "Arroz blanco"
    Then the chat is told it is planned
    When the chat corrects that recipe to 200 g of "Pechuga de pollo"
    Then the answer is the dish "Pollo de martes", replaced

  Scenario: A taken name says which recipe has it, to correct that one
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the chat saved "Pollo de martes" with 150 g of "Pechuga de pollo" and the steps "Dora el pollo."
    When the chat saves the dish "Pollo de martes" with 200 g of "Pechuga de pollo" with the user's yes
    Then the chat is told the dish_id to correct
    And the dish "Pollo de martes" has 150 g of "Pechuga de pollo"

  Scenario: Another day the chat reads the recipe to go on with it
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the chat saved "Pollo de martes" with 150 g of "Pechuga de pollo" and the steps "Dora el pollo."
    When the chat reads the recipe "pollo martes"
    Then it gets "Pollo de martes" with its ingredients and the steps "Dora el pollo."

  Scenario: A name that fits several recipes gives them to choose
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the chat saved "Pollo de martes" with 150 g of "Pechuga de pollo" and the steps "Dora el pollo."
    And the chat saved "Pollo de jueves" with 150 g of "Pechuga de pollo" and the steps "Dora el pollo."
    When the chat reads the recipe "pollo"
    Then it gets 2 recipes to choose from

  Scenario: The chat does not log a recipe with something unresolved
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the chat saved a recipe with "Yuzu" unresolved
    When the chat logs that recipe
    Then the chat is told "Yuzu" is unresolved

  Scenario: In the app it can be logged, and what is unresolved has no figures
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the chat saved a recipe with "Yuzu" unresolved
    When I log that recipe in the app, delete the meal and undo it
    Then the diary has "Yuzu" at 10 g without figures, estimated
    And the diary has "Pechuga de pollo" at 150 g, not estimated

  Scenario: A recipe with something unresolved does not go into the plan
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the chat saved a recipe with "Yuzu" unresolved
    When the plan looks at which dishes it can use
    Then that recipe is not one of them

  Scenario: A saved dish keeps its source, its estimates and is one of my dishes
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And a food "Arroz blanco" with 350 kcal per 100 g
    And the video "PHUDLyNWtIA" has a description listing its ingredients
    And the chat imported "https://youtube.com/shorts/PHUDLyNWtIA"
    When the chat saves the import as "Arroz con pollo" with the user's yes:
      | ingredient       | grams | estimated | source_text         |
      | Pechuga de pollo | 150   | yes       | A good chicken      |
      | Arroz blanco     | 80    | no        | 80 g de arroz       |
    Then the dish "Arroz con pollo" is saved from "https://www.youtube.com/watch?v=PHUDLyNWtIA"
    And its "Pechuga de pollo" is estimated and comes from "A good chicken"
    And its "Arroz blanco" is not estimated and comes from "80 g de arroz"
    And the profile lists "Arroz con pollo" among my dishes
    And the import attempt is closed as saved, with 2 ingredients, 1 estimated and 1 from the source

  Scenario: Saving the same recipe again gives the dish I already have
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the video "PHUDLyNWtIA" has a description listing its ingredients
    And the chat imported "https://youtube.com/shorts/PHUDLyNWtIA" and saved it as "Ramen de Charlito" with 150 g of "Pechuga de pollo"
    When the chat saves "https://youtu.be/PHUDLyNWtIA" again as "Ramen otra vez" with 200 g of "Pechuga de pollo"
    Then the answer is the dish "Ramen de Charlito", not replaced
    And I have 1 dish

  Scenario: Saving it again with replace corrects the dish I already have
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the video "PHUDLyNWtIA" has a description listing its ingredients
    And the chat imported "https://youtube.com/shorts/PHUDLyNWtIA" and saved it as "Ramen de Charlito" with 150 g of "Pechuga de pollo"
    When the chat saves "https://youtu.be/PHUDLyNWtIA" again as "Ramen otra vez" with 200 g of "Pechuga de pollo", replacing it
    Then the answer is the dish "Ramen otra vez", replaced
    And I have 1 dish
    And the dish "Ramen otra vez" has 200 g of "Pechuga de pollo"

  Scenario: What the user changed after the first preview is counted
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And a food "Arroz blanco" with 350 kcal per 100 g
    And the video "PHUDLyNWtIA" has a description listing its ingredients
    And the chat imported "https://youtube.com/shorts/PHUDLyNWtIA"
    And the chat previewed the import as "Arroz con pollo" with:
      | ingredient       | grams | estimated | source_text    |
      | Pechuga de pollo | 150   | yes       | A good chicken |
      | Arroz blanco     | 80    | yes       | Rice           |
    And the chat previewed the import again as "Arroz con pollo" with:
      | ingredient       | grams | estimated | source_text    |
      | Pechuga de pollo | 120   | yes       | A good chicken |
      | Arroz blanco     | 80    | yes       | Rice           |
    When the chat saves the import as "Arroz con pollo" with the user's yes:
      | ingredient       | grams | estimated | source_text    |
      | Pechuga de pollo | 180   | yes       | A good chicken |
      | Arroz blanco     | 80    | yes       | Rice           |
    Then the import attempt counts 1 ingredient changed by the user

  # --- diagnose_import -------------------------------------------------------------

  Scenario: The trace of an attempt, step by step
    Given the video "abcdefghijk" has the description:
      """
      Ingredientes: arroz, pollo, pimentón y caldo.
      https://blog.example.com/arroz
      """
    And the page "https://blog.example.com/arroz" answers HTTP 403
    And the chat imported "https://youtu.be/abcdefghijk"
    When the chat diagnoses that attempt
    Then the trace has the steps normalize, yt_api, link_fetch
    And the step link_fetch is an error "UPSTREAM_HTTP_403" with HTTP status 403
    And the trace says 1 link found and 1 tried

  Scenario: Rerunning a link verbose does not count as an attempt
    Given the video "abcdefghijk" has the description:
      """
      Ingredientes: arroz, pollo, pimentón y caldo.
      https://blog.example.com/arroz
      """
    And the page "https://blog.example.com/arroz" has no JSON-LD
    And the chat imported "https://youtu.be/abcdefghijk"
    When the chat diagnoses "https://www.youtube.com/watch?v=abcdefghijk" with rerun
    Then it gets 1 earlier attempt for that link
    And the rerun shows the first characters of the description
    And there is 1 import attempt

  Scenario: The summary of the last attempts
    Given a food "Pechuga de pollo" with 110 kcal per 100 g
    And the video "PHUDLyNWtIA" has a description listing its ingredients
    And the video "abcdefghijk" has the description:
      """
      #ramen #shorts
      """
    And the chat imported "https://youtube.com/shorts/PHUDLyNWtIA" and saved it as "Ramen de Charlito" with 150 g of "Pechuga de pollo"
    And the chat imported "https://youtu.be/abcdefghijk"
    When the chat asks for the import summary
    Then the summary counts 2 attempts, 1 ok and 1 error "NO_RECIPE_TEXT"
    And the summary counts 1 attempt never saved
    And a finding mentions "NO_RECIPE_TEXT"

  Scenario: The summary says how many recipes came from the video
    Given the video "OJIuSDgylfs" lasts "PT49S" and has no description
    And the model reads in the video for 2 servings:
      | text         | amount_given | seen_in |
      | yogur griego | no           | screen  |
    And the chat imported "https://youtu.be/OJIuSDgylfs"
    When the chat asks for the import summary
    Then the summary counts 1 recipe read from the video
    And a finding mentions "vídeo"

  Scenario: The self-test finds a missing key
    Given the YouTube key is not set
    When the chat runs the import self-test
    Then the self-test says the key is missing

  Scenario: The self-test finds a key YouTube does not accept
    Given the YouTube key is not valid
    When the chat runs the import self-test
    Then the self-test says the key is not valid

  Scenario: The self-test passes with a good key
    When the chat runs the import self-test
    Then the self-test says the key works

  # --- report_feedback ---------------------------------------------------------------

  Scenario: A note about an import points at its trace
    Given the video "PHUDLyNWtIA" has a description listing its ingredients
    And the chat imported "https://youtube.com/shorts/PHUDLyNWtIA"
    When the chat reports a gap about import_recipe for that attempt
    Then the note is about import_recipe and points at that attempt
