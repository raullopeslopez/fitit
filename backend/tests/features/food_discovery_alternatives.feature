Feature: Alternatives the chat can offer
  The ranked candidates of food_discovery.feature, turned into amounts I can
  count with Fitit's numbers, for the chat to compose up to three alternatives
  from. A suggestion is not something I ate: nothing is logged until I say so,
  and the numbers come from Fitit, never from the chat.

  Contract: docs/descubrimiento.md §5.2 (#423).

  Background:
    Given my chat account is linked to my Fitit diary
    And reading is granted to client "claude"
    And the shared catalogue has "Skyr natural" from "Hacendado" with 63 kcal and 11 g of protein per 100 g in pots of 150 g
    And the shared catalogue has "Yogur griego" in the dairy family with 120 kcal and 4 g of protein per 100 g
    And the shared catalogue has "Pechuga de pavo" in the meat family with 105 kcal and 21 g of protein per 100 g

  Scenario: The chat sees a read-only tool for it
    When the chat lists its tools
    Then "discover_foods" is among them, marked read-only

  Scenario: A single-serve package is offered as one unit
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    Then "Skyr natural" is offered as 1 "unidad" of 150 g, from its package
    And "Skyr natural" brings 94.5 kcal and 16.5 g of protein

  Scenario: A package too big for one serving is not offered as one unit
    Given the shared catalogue has "Queso de cabra" from "Hacendado" with 300 kcal and 20 g of protein per 100 g in pots of 200 g
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    Then "Queso de cabra" has no amount, and says the amount is unknown

  Scenario: A small package with the calories of a meal is not one serving
    Given the shared catalogue has "Turrón de almendra" from "Hacendado" with 557 kcal and 18 g of protein per 100 g in pots of 150 g
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    Then "Turrón de almendra" has no amount, and says the amount is unknown

  Scenario: A pack of cold cuts is never one serving, however small
    Given the shared catalogue has "Jamón cocido" from "Hacendado" with 101 kcal and 18.6 g of protein per 100 g in pots of 100 g
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    Then "Jamón cocido" has no amount, and says the amount is unknown

  Scenario: A unit too big for one serving is not offered either
    Given the shared catalogue has "Pechuga de pollo" from "Hacendado" with 110 kcal and 23 g of protein per 100 g
    And "Pechuga de pollo" comes in units of 400 g
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    Then "Pechuga de pollo" has no amount, and says the amount is unknown

  Scenario: A package too big for one serving falls back to my usual amount
    Given the shared catalogue has "Jamón cocido" from "Hacendado" with 101 kcal and 18.6 g of protein per 100 g in pots of 200 g
    And I have logged 60 g of "Jamón cocido" on 3 days and 100 g on 1 day
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    Then "Jamón cocido" is offered as 60 g, as I usually have it

  Scenario: A drink is one serving up to a can
    Given the shared catalogue has "Batido de cacao" from "Hacendado" with 70 kcal and 10 g of protein per 100 g in pots of 330 g
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    Then "Batido de cacao" is offered as 1 "unidad" of 330 g, from its package

  Scenario: What I usually have comes in the amount I repeat
    Given I have logged 200 g of "Pechuga de pavo" on 3 days and 100 g on 1 day
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    Then "Pechuga de pavo" is offered as 200 g, as I usually have it
    And "Pechuga de pavo" brings 210 kcal and 42 g of protein

  # --- La merienda (#426) --------------------------------------------------------------
  # Lo nuevo tiene que parecer una merienda; lo que yo meriendo lo es, sea lo que sea.

  Scenario: A snack is not raw meat or fish for the oven
    Given the shared catalogue has "Bacalao" from "Hacendado" with 80 kcal and 20.5 g of protein per 100 g in pots of 120 g
    When the chat asks for a snack with at least 10 g of protein per 100 g
    Then the alternatives are "Skyr natural"

  Scenario: A snack knows the dairy family of the catalogue
    Given the shared catalogue has "Especialidad láctea" in the dairy family with 90 kcal and 12 g of protein per 100 g
    When the chat asks for a snack with at least 10 g of protein per 100 g
    Then the alternatives are "Skyr natural" and "Especialidad láctea"

  Scenario: Grated or powdered, it is for cooking and not a snack
    Given the shared catalogue has "Queso rallado" from "Hacendado" with 380 kcal and 28 g of protein per 100 g
    When the chat asks for a snack with at least 10 g of protein per 100 g
    Then the alternatives are "Skyr natural"

  Scenario: What I have as a snack is one, whatever it is
    Given I have had 80 g of "Pechuga de pavo" as a snack on 2 days
    When the chat asks for a snack with at least 10 g of protein per 100 g
    Then the alternatives are "Skyr natural" and "Pechuga de pavo"

  Scenario: Asked for by family, a snack can be anything of it
    When the chat asks for a snack of the meat family
    Then the alternatives are "Pechuga de pavo"

  Scenario: Dinner is not limited to snacks
    When the chat asks for a dinner with at least 10 g of protein per 100 g
    Then the alternatives are "Skyr natural" and "Pechuga de pavo"

  Scenario: A measure I repeat stays a measure
    Given I have logged 2 "cda" of "Yogur griego" weighing 30 g on 2 days
    When the chat asks for alternatives without filters
    Then "Yogur griego" is offered as 2 "cda" of 30 g, as I usually have it

  Scenario: With no known amount, nothing is invented
    When the chat asks for alternatives without filters
    Then "Yogur griego" has no amount, and says the amount is unknown
    And "Yogur griego" still has its figures per 100 g

  Scenario: Limits on the amount use Fitit's numbers, and an unknown amount does not pass them
    Given I have logged 200 g of "Pechuga de pavo" on 3 days and 100 g on 1 day
    When the chat asks for alternatives of at most 120 kcal and at least 15 g of protein
    Then the alternatives are "Skyr natural"
    And the answer says 1 food was left out for an unknown amount

  Scenario: With limits on the amount, a big catalogue does not hide what can be counted
    Given the shared catalogue has 320 more foods with every figure and no package
    When the chat asks for alternatives of at most 120 kcal and at least 15 g of protein
    Then the alternatives are "Skyr natural"

  Scenario: An alternative I can count comes before one without an amount
    Given the shared catalogue has "Bacalao salado, seco" with 206 kcal and 47.6 g of protein per 100 g
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    Then every alternative with an amount comes before any without one

  Scenario: Each alternative can be previewed as it is, and previewing writes nothing
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    And the chat previews the alternative "Skyr natural" as offered
    Then the preview has the same kcal as the alternative
    And my diary is still empty

  Scenario: The app and the chat get the same answer
    Given I have logged 200 g of "Pechuga de pavo" on 3 days and 100 g on 1 day
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    And the app asks for the same alternatives
    Then both answers are the same

  Scenario: A batch of questions in one call
    When the chat asks in one call for dairy alternatives and meat alternatives
    Then the first answer has "Yogur griego" and the second "Pechuga de pavo"

  Scenario: The answer stays small
    Given the shared catalogue has 20 more foods with 20 g of protein per 100 g
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    Then the answer has 6 alternatives and is under 3200 bytes

  Scenario: Asking reaches nothing outside Fitit
    Given nothing outside Fitit can be reached
    When the chat asks for alternatives with at least 10 g of protein per 100 g
    Then there are alternatives

  # --- Fuera de Fitit (#424) -----------------------------------------------------------

  Scenario: Habitual never sends the chat outside, even when asked
    Given I have logged 200 g of "Pechuga de pavo" on 3 days and 100 g on 1 day
    When the chat asks for habitual alternatives, ready to look outside
    Then the chat may not look outside Fitit, because "habitual_mode"

  Scenario: With enough inside, the chat stays inside
    When the chat asks for alternatives without filters
    Then the chat may not look outside Fitit, because "enough_internal"

  Scenario: With too few inside, the chat may look outside, within a budget
    When the chat asks for alternatives with at least 15 g of protein per 100 g
    Then the chat may look outside Fitit, because "few_internal_candidates"
    And the budget is 2 searches and 3 products
    And the logs count the question without naming any food

  Scenario: The user can rule it out
    When the chat asks for alternatives with at least 15 g of protein per 100 g, without looking outside
    Then the chat may not look outside Fitit, because "not_permitted"

  Scenario: The user can ask for it
    When the chat asks for alternatives without filters, ready to look outside
    Then the chat may look outside Fitit, because "requested"

  Scenario: What was found outside once is inside the next time
    When the chat asks for 2 alternatives with at least 15 g of protein per 100 g
    Then the chat may look outside Fitit, because "few_internal_candidates"
    When the product found outside is saved as "Batido proteico" with 70 kcal and 15 g of protein per 100 g in bottles of 250 g
    And the chat asks for 2 alternatives with at least 15 g of protein per 100 g
    Then "Batido proteico" is offered as 1 "unidad" of 250 g, from its package
    And the chat may not look outside Fitit, because "enough_internal"

  # --- Preferencias (#425): las que dije, en mis notas; nada deducido ----------------

  Scenario: Without a saved preference, híbrido
    When the chat asks for alternatives without saying a mode
    Then the answer used mode "hibrido", by default

  Scenario: The mode I chose in my notes is used when the chat does not say one
    Given my notes say "Ceno tarde.\nSugerencias: descubrimiento"
    When the chat asks for alternatives without saying a mode
    Then the answer used mode "descubrimiento", from my notes

  Scenario: What I ask for now beats what I chose
    Given my notes say "Sugerencias: descubrimiento"
    When the chat asks for habitual alternatives
    Then the answer used mode "habitual", from the request

  Scenario: I can change it
    Given my notes say "Sugerencias: habitual"
    And writing is granted to client "claude"
    When the chat saves my notes as "Ceno tarde.\nSugerencias: híbrido"
    And the chat asks for alternatives without saying a mode
    Then the answer used mode "hibrido", from my notes

  Scenario: A mode written any other way is not taken as chosen
    Given my notes say "Creo que le gustan las cosas nuevas: descubrimiento"
    When the chat asks for alternatives without saying a mode
    Then the answer used mode "hibrido", by default

  Scenario: What I said not to suggest is never suggested
    Given my notes say "No sugerir: skyr"
    When the chat asks for alternatives without saying a mode
    Then "Skyr natural" is not among them
    And the answer says "skyr" was left out by my notes

  Scenario: My notes add to the exclusions of the question, never loosen them
    Given my notes say "No sugerir: pavo"
    When the chat asks for alternatives excluding "skyr"
    Then "Skyr natural" is not among them
    And "Pechuga de pavo" is not among them
    And "Yogur griego" is among them

  Scenario: Someone else's notes do not change my suggestions
    Given another user's notes say "Sugerencias: habitual\nNo sugerir: skyr"
    When the chat asks for alternatives without saying a mode
    Then the answer used mode "hibrido", by default
    And "Skyr natural" is among them
