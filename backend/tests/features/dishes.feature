Feature: What I actually cook
  A plan made of loose foods is a shopping ticket, not a meal. What gets eaten
  is a dish — ingredients, a way of cooking them, and the servings it makes —
  and logging one has to leave the diary exactly as logging its parts would.

  Scenario: A dish's macros per serving are its ingredients, split by servings
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a food "Chorizo" with 455 kcal and 24 g of protein per 100 g
    When I save a dish "Lentejas de mi madre" for 4 servings with 400 g of "Lenteja cocida" and 100 g of "Chorizo"
    Then "Lentejas de mi madre" has 229.75 kcal per serving
    And "Lentejas de mi madre" has 15 g of protein per serving

  Scenario: A nutrient nobody measured in one ingredient is unknown in the dish
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a food "Sofrito de la abuela" with 90 kcal per 100 g and no fibre on record
    When I save a dish "Lentejas de mi madre" for 2 servings with 300 g of "Lenteja cocida" and 100 g of "Sofrito de la abuela"
    Then "Lentejas de mi madre" has unknown fibre per serving, not zero

  Scenario: Logging a dish writes one entry per ingredient
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a food "Chorizo" with 455 kcal and 24 g of protein per 100 g
    And a dish "Lentejas de mi madre" for 4 servings with 400 g of "Lenteja cocida" and 100 g of "Chorizo"
    When I log 1 serving of "Lentejas de mi madre" at comida
    Then the diary holds 2 entries
    And comida totals 229.75 kcal

  Scenario: Two servings weigh twice as much
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a dish "Lentejas simples" for 4 servings with 400 g of "Lenteja cocida"
    When I log 2 servings of "Lentejas simples" at comida
    Then the diary holds 1 entry
    And that entry records 200 g

  # La regla del congelado, sobre el objeto nuevo: el plato es de dónde salió la
  # propuesta, no una referencia viva.
  Scenario: Correcting the dish leaves what I already logged alone
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a dish "Lentejas simples" for 4 servings with 400 g of "Lenteja cocida"
    And I log 1 serving of "Lentejas simples" at comida
    When I correct "Lentejas simples" to 8 servings
    Then comida still totals 116 kcal

  Scenario: A dish says how it is weighed, and how it was cooked
    Given a food "Pollo, pechuga, cruda" with 121 kcal per 100 g
    When I save a dish "Pechuga a la air fryer" weighed raw, cooked in the air fryer, for 1 serving with 200 g of "Pollo, pechuga, cruda"
    Then "Pechuga a la air fryer" is weighed raw
    And "Pechuga a la air fryer" was cooked in the air fryer

  Scenario: A dish is not a food
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a dish "Lentejas simples" for 4 servings with 400 g of "Lenteja cocida"
    When I search the food catalogue for "Lentejas simples"
    Then the food catalogue has nothing by that name

  Scenario: A dish is not deleted, it is corrected
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a dish "Lentejas simples" for 4 servings with 400 g of "Lenteja cocida"
    Then there is no way to delete "Lentejas simples"

  # #503: un plato apuntado es un grupo en el diario. El nombre y las raciones
  # se congelan en cada toma, como las macros: son lo que apuntaste ese día.
  Scenario: Logging a dish leaves its name and servings on every entry
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a food "Chorizo" with 455 kcal and 24 g of protein per 100 g
    And a dish "Lentejas de mi madre" for 4 servings with 400 g of "Lenteja cocida" and 100 g of "Chorizo"
    When I log 1 serving of "Lentejas de mi madre" at comida
    Then every entry at comida is the dish "Lentejas de mi madre" with 1 serving

  Scenario: Changing the servings rescales what was frozen
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a food "Chorizo" with 455 kcal and 24 g of protein per 100 g
    And a dish "Lentejas de mi madre" for 4 servings with 400 g of "Lenteja cocida" and 100 g of "Chorizo"
    And I log 1 serving of "Lentejas de mi madre" at comida
    When I change "Lentejas de mi madre" in the diary to 1.5 servings
    Then every entry at comida is the dish "Lentejas de mi madre" with 1.5 servings
    And comida totals 344.62 kcal
    And "Lenteja cocida" weighs 150 g in the diary

  # El − / + no vuelve a leer el plato ni el alimento: reescala lo congelado.
  Scenario: Changing the servings does not read the food again
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a dish "Lentejas simples" for 4 servings with 400 g of "Lenteja cocida"
    And I log 1 serving of "Lentejas simples" at comida
    And I correct the food "Lenteja cocida" to 200 kcal per 100 g
    When I change "Lentejas simples" in the diary to 2 servings
    Then comida totals 232 kcal

  Scenario: Correcting an ingredient and then the servings rescales what is there now
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a food "Chorizo" with 455 kcal and 24 g of protein per 100 g
    And a dish "Lentejas de mi madre" for 4 servings with 400 g of "Lenteja cocida" and 100 g of "Chorizo"
    And I log 1 serving of "Lentejas de mi madre" at comida
    And I correct "Lenteja cocida" in the diary to 200 g
    When I change "Lentejas de mi madre" in the diary to 2 servings
    Then "Lenteja cocida" weighs 400 g in the diary
    And "Chorizo" weighs 50 g in the diary

  Scenario: Deleting most of the ingredients leaves the rest in the dish
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a food "Chorizo" with 455 kcal and 24 g of protein per 100 g
    And a dish "Lentejas de mi madre" for 4 servings with 400 g of "Lenteja cocida" and 100 g of "Chorizo"
    And I log 1 serving of "Lentejas de mi madre" at comida
    When I delete "Chorizo" from the diary
    Then every entry at comida is the dish "Lentejas de mi madre" with 1 serving

  Scenario: Moving an ingredient to another meal takes it out of the dish
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a food "Chorizo" with 455 kcal and 24 g of protein per 100 g
    And a dish "Lentejas de mi madre" for 4 servings with 400 g of "Lenteja cocida" and 100 g of "Chorizo"
    And I log 1 serving of "Lentejas de mi madre" at comida
    When I move "Chorizo" in the diary to cena
    Then "Chorizo" is not in any dish in the diary
    And every entry at comida is the dish "Lentejas de mi madre" with 1 serving

  Scenario: Renaming the dish keeps the name the diary froze
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a dish "Lentejas simples" for 4 servings with 400 g of "Lenteja cocida"
    And I log 1 serving of "Lentejas simples" at comida
    When I rename the dish "Lentejas simples" to "Lentejas del lunes"
    Then every entry at comida is the dish "Lentejas simples" with 1 serving

  Scenario: Deleting the dish from the diary deletes all of its entries
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a food "Chorizo" with 455 kcal and 24 g of protein per 100 g
    And a dish "Lentejas de mi madre" for 4 servings with 400 g of "Lenteja cocida" and 100 g of "Chorizo"
    And I log 1 serving of "Lentejas de mi madre" at comida
    When I delete "Lentejas de mi madre" from the diary
    Then the diary holds 0 entries

  # Deshacer vuelve a escribirlo como se escribió: mismo nombre, mismas raciones.
  Scenario: Undoing the deletion writes the dish back as it was
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a food "Chorizo" with 455 kcal and 24 g of protein per 100 g
    And a dish "Lentejas de mi madre" for 4 servings with 400 g of "Lenteja cocida" and 100 g of "Chorizo"
    And I log 1 serving of "Lentejas de mi madre" at comida
    When I delete "Lentejas de mi madre" from the diary and undo it
    Then the diary holds 2 entries
    And every entry at comida is the dish "Lentejas de mi madre" with 1 serving
    And comida totals 229.75 kcal

  # Un plato del diario se renombra entero: el nombre nuevo se congela en cada
  # toma, sin tocar sus gramos ni sus raciones, ni el plato de Tus platos.
  Scenario: Renaming a dish in the diary renames every entry and nothing else
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a food "Chorizo" with 455 kcal and 24 g of protein per 100 g
    And a dish "Lentejas de mi madre" for 4 servings with 400 g of "Lenteja cocida" and 100 g of "Chorizo"
    And I log 1 serving of "Lentejas de mi madre" at comida
    When I rename "Lentejas de mi madre" in the diary to "Lentejas del domingo"
    Then every entry at comida is the dish "Lentejas del domingo" with 1 serving
    And comida totals 229.75 kcal
    And the dish "Lentejas de mi madre" is still called "Lentejas de mi madre"

  Scenario: A dish in the diary cannot be renamed to nothing
    Given a food "Lenteja cocida" with 116 kcal and 9 g of protein per 100 g
    And a dish "Lentejas simples" for 4 servings with 400 g of "Lenteja cocida"
    And I log 1 serving of "Lentejas simples" at comida
    When I rename "Lentejas simples" in the diary to "   "
    Then the rename is refused
    And every entry at comida is the dish "Lentejas simples" with 1 serving

