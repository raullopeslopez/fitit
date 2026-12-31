Feature: Logging food by voice
  I say what I ate; the audio goes to the model, which hears it and splits it into
  lines; the server matches each line against my foods and proposes amounts. Nothing
  is saved until I confirm (docs/registro-por-voz.md). The model is replaced by a
  stub that returns what it would have heard.

  # --- Hearing ----------------------------------------------------------------

  Scenario: What was heard comes back, and nothing is saved
    Given a food "Huevo" I have logged at 60 g three times
    And the model hears "un huevo" as 1 "unidad" of "huevo"
    When I send a voice note
    Then the transcript is "un huevo"
    And there is 1 line
    And my diary has 3 entries

  Scenario: Without a model key the voice is not available
    Given there is no model key
    When I send a voice note
    Then the answer is 503

  Scenario: Out of daily quota, it says so
    Given the model is out of its daily quota
    When I send a voice note
    Then the refusal is "quota" for the day

  Scenario: A saturated model is not "I did not understand"
    Given the model is saturated
    When I send a voice note
    Then the refusal is "busy"

  Scenario: Heard, but the model is saturated: what was heard still comes back
    Given the transcriber heard "dos huevos" but the model is saturated
    When I send a voice note
    Then the refusal is "busy"
    And the transcript is "dos huevos"

  Scenario: Heard nothing usable
    Given the model hears nothing
    When I send a voice note
    Then the refusal is "unreadable"

  Scenario: An audio over the size limit is refused before reaching the model
    When I send a voice note of 3 MB
    Then the answer is 413

  # --- Which food ---------------------------------------------------------------

  # Por nombre: lo dicho tiene que estar en el nombre o en un alias. «pasta» no
  # encuentra «Macarrón», y eso es un alias que falta, no algo que adivinar.
  Scenario: What I usually eat is chosen for me
    Given a food "Pasta espagueti Hacendado" I have logged at 90 g twice
    And a shared food "Pasta, cocida"
    And the model hears "pasta" as "pasta" with no amount
    When I send a voice note
    Then the line "pasta" is chosen as "Pasta espagueti Hacendado"
    And the line "pasta" weighs 90 g, not estimated

  Scenario: Without a habit, it asks which, mine first, then my supermarket, then CIQUAL
    Given I shop at "Mercadona"
    And a food "Pasta fresca" of mine I never logged
    And a shared food "Pasta Spaghetti" by "Hacendado"
    And a shared food "Pasta, cocida"
    And the model hears "pasta" as "pasta" with no amount
    When I send a voice note
    Then the line "pasta" asks which among "Pasta fresca", "Pasta Spaghetti", "Pasta, cocida"

  Scenario: A food that exists nowhere is missing, and nothing is created
    Given the model hears "lomo embuchado" as "lomo embuchado" with no amount
    When I send a voice note
    Then the line "lomo embuchado" is missing
    And no food called "lomo embuchado" exists

  # --- How much ---------------------------------------------------------------

  Scenario: Grams I say are the grams
    Given a food "Avena" I have logged at 40 g twice
    And the model hears "cien gramos de avena" as 100 "g" of "avena"
    When I send a voice note
    Then the line "cien gramos de avena" weighs 100 g, not estimated

  Scenario: Spoons are a household measure
    Given a food "Aceite de oliva" I have logged at 10 g twice
    And the model hears "dos cucharadas de aceite" as 2 "cda" of "aceite"
    When I send a voice note
    Then the line "dos cucharadas de aceite" is 2 "cda", 27.3 g

  Scenario: Units use my portion of that food
    Given a food "Huevo" I have logged at 60 g three times
    And I have a portion "unidad" of 55 g on "Huevo"
    And the model hears "dos huevos" as 2 "unidad" of "huevo"
    When I send a voice note
    Then the line "dos huevos" weighs 110 g, not estimated

  # El catálogo llama «huevo» a la ración del huevo: es una pieza, con otro nombre.
  Scenario: Units use a portion named after the food itself
    Given a food "Huevo, crudo" I have logged at 60 g three times
    And I have a portion "huevo" of 55 g on "Huevo, crudo"
    And the model hears "dos huevos" as 2 "unidad" of "huevo"
    When I send a voice note
    Then the line "dos huevos" weighs 110 g, not estimated

  Scenario: A portion that is not the whole food is not a unit of it
    Given a food "Pan integral" I have logged at 60 g three times
    And I have a portion "rebanada" of 30 g on "Pan integral"
    And the model hears "dos panes" as 2 "unidad" of "pan" weighing 80 g each
    When I send a voice note
    Then the line "dos panes" asks how much one weighs, suggesting 80 g

  Scenario: Units without a portion ask for one, with the model's weight ready
    Given a food "Huevo" I have logged at 60 g three times
    And the model hears "dos huevos" as 2 "unidad" of "huevo" weighing 60 g each
    When I send a voice note
    Then the line "dos huevos" asks how much one weighs, suggesting 60 g

  Scenario: No amount said, and it is a habit: my usual amount
    Given a food "Café con leche" I have logged at 200 g twice and 250 g once
    And the model hears "café con leche" as "café con leche" with no amount, 150 g a portion
    When I send a voice note
    Then the line "café con leche" weighs 200 g, not estimated

  Scenario: No amount said, and it is new: the model's portion, marked as estimated
    Given a food "Pasta fresca" of mine I never logged
    And the model hears "pasta fresca" as "pasta fresca" with no amount, 80 g a portion
    When I send a voice note
    Then the line "pasta fresca" weighs 80 g, estimated

  Scenario: My usual amount is never multiplied by what I say
    Given a food "Huevo" I have logged at 120 g three times
    And the model hears "dos huevos" as 2 "unidad" of "huevo" weighing 60 g each
    When I send a voice note
    Then the line "dos huevos" asks how much one weighs, suggesting 60 g

  # --- My portions ------------------------------------------------------------

  Scenario: A portion on a shared food is mine, and only mine
    Given a shared food "Huevo, crudo"
    When I save a portion "unidad" of 60 g on "Huevo, crudo"
    Then "Huevo, crudo" shows my portion "unidad" of 60 g
    And someone else sees no portions on "Huevo, crudo"

  Scenario: Someone else cannot log with my portion
    Given a shared food "Huevo, crudo"
    And I saved a portion "unidad" of 60 g on "Huevo, crudo"
    When someone else logs 2 of my portion on "Huevo, crudo"
    Then the answer is 404

  # Corregir y olvidar una medida tuya (#410). Por la misma puerta que el chat
  # (app/my_measures.py), y sin tocar nada de lo ya apuntado.

  Scenario: Saving my portion again corrects it, whatever the capitals
    Given a shared food "Lentejas cocidas"
    And I saved a portion "Cuenco" of 250 g on "Lentejas cocidas"
    When I save a portion "cuenco" of 350 g on "Lentejas cocidas"
    Then "Lentejas cocidas" shows only my portion "Cuenco" of 350 g
    And the portion "Cuenco" on "Lentejas cocidas" is marked as mine

  Scenario: Logging a different amount once leaves my portion as it was
    Given a shared food "Lentejas cocidas"
    And I saved a portion "cuenco" of 250 g on "Lentejas cocidas"
    When I log 300 g of "Lentejas cocidas"
    Then "Lentejas cocidas" shows only my portion "cuenco" of 250 g

  Scenario: Forgetting my portion leaves what I logged with it
    Given a shared food "Lentejas cocidas"
    And I saved a portion "cuenco" of 250 g on "Lentejas cocidas"
    And I logged 1 of my portion on "Lentejas cocidas"
    When I forget my portion on "Lentejas cocidas"
    Then the answer is 204
    And "Lentejas cocidas" shows no portions
    And my diary still has 250 g of "Lentejas cocidas"

  Scenario: Forgetting my portion twice finds nothing the second time
    Given a shared food "Lentejas cocidas"
    And I saved a portion "cuenco" of 250 g on "Lentejas cocidas"
    And I forgot my portion on "Lentejas cocidas"
    When I forget my portion on "Lentejas cocidas"
    Then the answer is 404

  Scenario: Someone else cannot forget my portion
    Given a shared food "Huevo, crudo"
    And I saved a portion "unidad" of 60 g on "Huevo, crudo"
    When someone else forgets my portion on "Huevo, crudo"
    Then the answer is 404
    And "Huevo, crudo" shows my portion "unidad" of 60 g

  Scenario: A food's own portion is not mine to forget
    Given a food "Pan de molde" of mine with a portion "rebanada" of 30 g
    When I forget the portion "rebanada" on "Pan de molde"
    Then the answer is 404
    And "Pan de molde" shows my portion "rebanada" of 30 g
    And the portion "rebanada" on "Pan de molde" is not marked as mine

  # --- Saving -----------------------------------------------------------------

  Scenario: Confirmed lines are logged together, as voice
    Given a food "Huevo" I have logged at 60 g three times
    And a food "Pan" I have logged at 80 g twice
    When I log by voice 120 g of "Huevo" and 80 g of "Pan"
    Then my diary has 7 entries
    And the last 2 entries come from "voice"

  Scenario: A line with the model's grams is logged as estimated
    Given a food "Pasta fresca" of mine I never logged
    When I log by voice 80 g of "Pasta fresca" estimated
    Then the last entry comes from "estimated"

  Scenario: If one line fails, none is logged
    Given a food "Pan" I have logged at 80 g twice
    When I log by voice 80 g of "Pan" and 50 g of a food that does not exist
    Then the answer is 404
    And my diary has 2 entries

  # --- Written instead of said (comida simple, «Apuntar lo que has escrito») ---

  Scenario: A written sentence comes back as lines, and nothing is saved
    Given a food "Huevo" I have logged at 60 g three times
    And the model hears "un huevo" as 1 "unidad" of "huevo"
    When I write "un huevo"
    Then the transcript is "un huevo"
    And there is 1 line
    And my diary has 3 entries

  Scenario: Without a model key, writing a sentence is not available either
    Given there is no model key
    When I write "un huevo"
    Then the answer is 503

  Scenario: Written, but the model is saturated
    Given the model is saturated
    When I write "dos huevos"
    Then the refusal is "busy"
    And the transcript is "dos huevos"

  Scenario: An empty sentence is not sent to the model
    When I write ""
    Then the answer is 422
