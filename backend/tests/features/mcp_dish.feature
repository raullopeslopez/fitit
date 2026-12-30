Feature: Dictate a dish to the chat and repeat it by its name (#504)
  I cook day to day. The first time I tell the chat what went into my dish
  («lentejas con chorizo: lentejas, chorizo, patata y aceite») and it is logged
  as one dish in the diary, under that name. The next times I only say its
  name and the chat brings back my last time: «Como el martes: …». A change
  («hoy sin chorizo») is that last time edited. A dish saved in Tus platos is
  logged the same way, by its id and servings.

  The dictated dish stays in the history (its entries), not in Tus platos nor
  in my foods. My last time wins over the saved recipe of the same name.
  Everything new is optional: log_food without a dish works as it always did.

  Background:
    Given my chat account is linked to my Fitit diary
    And the chat calls as client "claude"
    And writing is granted to client "claude"
    And a food "Lenteja cocida" with 116 kcal per 100 g
    And a food "Chorizo" with 455 kcal per 100 g

  Scenario: A dictated dish is logged as one dish with its name
    When the chat logs the dish "Lentejas con chorizo" for lunch with 300 g of "Lenteja cocida" and 50 g of "Chorizo"
    Then every entry at lunch is the dish "Lentejas con chorizo" with 1 serving
    And the chat is told it logged the dish "Lentejas con chorizo", 575.5 kcal

  Scenario: Items without a dish are logged as always, in no dish
    When the chat logs 300 g of "Lenteja cocida"
    Then no entry is in a dish

  Scenario: Naming the dish again brings back the last time
    Given the chat logged the dish "Lentejas con chorizo" 2 days ago with 300 g of "Lenteja cocida" and 50 g of "Chorizo"
    When the chat previews the dish "lentejas con CHORIZO" by its name alone
    Then the preview is the dish "Lentejas con chorizo" from 2 days ago, 575.5 kcal
    And it previews 300 g of "Lenteja cocida" and 50 g of "Chorizo"
    And only the 2 entries of 2 days ago are in the diary

  Scenario: Logging it by its name alone logs the last time again
    Given the chat logged the dish "Lentejas con chorizo" 2 days ago with 300 g of "Lenteja cocida" and 50 g of "Chorizo"
    When the chat logs the dish "Lentejas con chorizo" for lunch by its name alone
    Then every entry at lunch is the dish "Lentejas con chorizo" with 1 serving
    And lunch today has 300 g of "Lenteja cocida" and 50 g of "Chorizo"

  # Corregido en el diario (la app o edit_entry): lo que vuelve es lo que quedó.
  Scenario: The last time is what is left after correcting it
    Given the chat logged the dish "Lentejas con chorizo" 2 days ago with 300 g of "Lenteja cocida" and 50 g of "Chorizo"
    And "Chorizo" was deleted from that dish in the diary
    When the chat previews the dish "Lentejas con chorizo" by its name alone
    Then it previews 300 g of "Lenteja cocida" only

  # El nombre que el chat le puso se cambia en la app; el chat lo reconoce por
  # el nuevo, y el viejo ya no es ese plato.
  Scenario: Renamed in the diary, the dish is found by its new name
    Given the chat logged the dish "Lentejas con chorizo" 2 days ago with 300 g of "Lenteja cocida" and 50 g of "Chorizo"
    And that dish was renamed in the diary to "Lentejas de la abuela"
    When the chat previews the dish "lentejas de la abuela" by its name alone
    Then the preview is the dish "Lentejas de la abuela" from 2 days ago, 575.5 kcal

  Scenario: Renamed in the diary, the old name is no longer that dish
    Given the chat logged the dish "Lentejas con chorizo" 2 days ago with 300 g of "Lenteja cocida" and 50 g of "Chorizo"
    And that dish was renamed in the diary to "Lentejas de la abuela"
    When the chat logs the dish "Lentejas con chorizo" for lunch by its name alone
    Then the chat is told there is no dish "Lentejas con chorizo"

  Scenario: Half a serving of the last time halves every ingredient
    Given the chat logged the dish "Lentejas con chorizo" 2 days ago with 300 g of "Lenteja cocida" and 50 g of "Chorizo"
    When the chat logs 0.5 servings of the dish "Lentejas con chorizo" for lunch by its name alone
    Then every entry at lunch is the dish "Lentejas con chorizo" with 0.5 servings
    And lunch today has 150 g of "Lenteja cocida" and 25 g of "Chorizo"

  Scenario: An estimate stays an estimate when repeated
    Given the chat logged the dish "Lentejas con chorizo" 2 days ago with an estimated 300 g of "Lenteja cocida"
    When the chat previews the dish "Lentejas con chorizo" by its name alone
    Then the previewed "Lenteja cocida" is an estimate

  Scenario: My last time wins over the saved dish of the same name
    Given a saved dish "Lentejas con chorizo" for 4 servings with 800 g of "Lenteja cocida" and 400 g of "Chorizo"
    And the chat logged the dish "Lentejas con chorizo" 2 days ago with 300 g of "Lenteja cocida" and 50 g of "Chorizo"
    When the chat previews the dish "Lentejas con chorizo" by its name alone
    Then it previews 300 g of "Lenteja cocida" and 50 g of "Chorizo"

  Scenario: Never eaten before, a saved dish of that name is a serving of it
    Given a saved dish "Lentejas con chorizo" for 4 servings with 800 g of "Lenteja cocida" and 400 g of "Chorizo"
    When the chat previews the dish "Lentejas con chorizo" by its name alone
    Then the preview is the saved dish "Lentejas con chorizo", 1 serving
    And it previews 200 g of "Lenteja cocida" and 100 g of "Chorizo"

  Scenario: A saved dish is logged by its id and servings as one dish
    Given a saved dish "Lentejas con chorizo" for 4 servings with 800 g of "Lenteja cocida" and 400 g of "Chorizo"
    When the chat logs 2 servings of the saved dish "Lentejas con chorizo" for lunch
    Then every entry at lunch is the dish "Lentejas con chorizo" with 2 servings
    And lunch today has 400 g of "Lenteja cocida" and 200 g of "Chorizo"

  Scenario: Two dishes like the name are asked about, not guessed
    Given the chat logged the dish "Lentejas con chorizo" 2 days ago with 300 g of "Lenteja cocida" and 50 g of "Chorizo"
    And the chat logged the dish "Lentejas con verduras" 3 days ago with 300 g of "Lenteja cocida"
    When the chat logs the dish "Lentejas" for lunch by its name alone
    Then the chat is asked which dish: "Lentejas con chorizo" or "Lentejas con verduras"
    And only the 3 entries of before are in the diary

  Scenario: A name with no dish behind it logs nothing
    When the chat logs the dish "Cocido madrileño" for lunch by its name alone
    Then the chat is told there is no dish "Cocido madrileño"
    And nothing is logged

  # Un plato se apunta entero o no se apunta: medio plato en el diario no se
  # arregla luego con otra llamada, que haría un segundo plato.
  Scenario: A dish with an ingredient Fitit cannot find logs nothing
    When the chat logs the dish "Lentejas con chorizo" for lunch with 300 g of "Lenteja cocida" and 50 g of "Morcilla de Burgos"
    Then "Morcilla de Burgos" comes back unresolved
    And nothing is logged

  Scenario: Neither items nor a dish is refused
    When the chat logs nothing at all
    Then the chat is told to give the items eaten, or a dish
