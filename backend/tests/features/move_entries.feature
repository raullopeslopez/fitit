Feature: What was logged in the wrong meal moves whole
  Moving changes where it was eaten, never what it was: the frozen figures
  stay, and a dish moved whole is still that dish (#562).

  Scenario: A whole meal moves, and its dish is still a dish
    Given the cena was 2 servings of the dish "Lentejas" and 125 g of "Yogur"
    When I move the whole cena to the comida
    Then the comida reads the same as the cena did
    And the cena is empty

  Scenario: Moving never reads the food again
    Given the cena was 2 servings of the dish "Lentejas" and 125 g of "Yogur"
    And "Yogur" is corrected to 300 kcal afterwards
    When I move the whole cena to the comida
    Then the comida reads the same as the cena did

  Scenario: One ingredient leaves its dish, and undoing puts it back in
    Given the cena was 2 servings of the dish "Lentejas" and 125 g of "Yogur"
    When I move one ingredient of "Lentejas" to the comida
    Then the comida is that ingredient, outside any dish
    When I move it back to its dish in the cena
    Then the cena reads the same as it did

  Scenario: Somebody else's entry does not exist
    Given the cena was 2 servings of the dish "Lentejas" and 125 g of "Yogur"
    When I move an entry that is not mine together with the cena
    Then it is refused and nothing has moved

  Scenario: An ingredient taken out of its dish goes back into it
    Given the cena was 2 servings of the dish "Lentejas" and 125 g of "Yogur"
    When I delete one ingredient of "Lentejas" and undo it
    Then "Lentejas" is still one dish with the same ingredients
