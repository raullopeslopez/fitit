Feature: Import a recipe from a link, from the chat (MCP)
  I share a link with the chat (above all a YouTube Short) and say «guárdala»,
  and I end up with a dish of mine in Fitit, for one serving, ready for the
  cooking slots of the plan (docs/importar-recetas.md). There is no model on the
  server: the server brings the text (import_recipe), the chat reads it and
  estimates what the source does not say, and the server matches and keeps it
  (preview_dish, save_dish). Every import leaves a trace so that when one goes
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

  Scenario: An ambiguous ingredient gives its candidates and nothing is saved
    Given a food "Queso fresco" with 98 kcal per 100 g
    And a food "Queso fresco batido" with 46 kcal per 100 g
    When the chat saves the dish "Tostada" with 50 g of "Queso" with the user's yes
    Then the chat is told "Queso" is ambiguous, with "Queso fresco" among the candidates
    And no dish was saved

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
