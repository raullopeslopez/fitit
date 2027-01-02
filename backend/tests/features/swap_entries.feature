Feature: What was logged becomes what was really eaten
  Changing a food, adding one or changing the whole dish takes out some entries
  and writes others, all or nothing. What stays keeps its frozen figures (#562).

  Background:
    Given the cena was 2 servings of the dish "Lentejas" with 400 g of "Lenteja cocida" and 100 g of "Chorizo"

  Scenario: Another ingredient takes its place in the dish
    When I swap "Chorizo" for 80 g of "Jamón" in its dish
    Then the cena is one dish "Lentejas" with "Lenteja cocida" and "Jamón"
    And "Lenteja cocida" reads the same as it did
    And "Jamón" has 160 kcal

  Scenario: Undoing puts the old ingredient back in its dish
    When I swap "Chorizo" for 80 g of "Jamón" in its dish
    And I swap it back
    Then the cena reads the same as it did

  Scenario: An ingredient is added to the dish
    When I add 30 g of "Jamón" to the dish
    Then the cena is one dish "Lentejas" with "Lenteja cocida" and "Chorizo" and "Jamón"

  Scenario: The only ingredient left can still be changed
    Given "Chorizo" was deleted
    When I swap "Lenteja cocida" for 80 g of "Jamón" in its dish
    Then the cena is one dish "Lentejas" with "Jamón"

  Scenario: Another dish takes the place of the whole dish
    When I swap the whole dish for the dish "Tostada" with 80 g of "Jamón"
    Then the cena is one dish "Tostada" with "Jamón"
    And it is not the old dish group

  Scenario: The plan still knows that meal was eaten
    Given the plan had another dish for that cena, and it is answered
    When I swap the whole dish for the dish "Tostada" with 80 g of "Jamón"
    Then the plan still has that cena answered by an entry that exists

  Scenario: Nothing changes when an entry is not mine
    When I swap an entry that does not exist for 80 g of "Jamón"
    Then it is refused and the cena reads the same as it did
