Feature: A whole meal at once: again, gone, and back
  A meal of another day is logged again whole: the same foods, dishes and
  amounts, read the same way they were read then. And a meal is deleted whole
  without a question, because undoing brings it back exactly as it read (#528).

  Scenario: Yesterday's dinner, again tonight
    Given yesterday's cena was 150 g of "Merluza" and 2 "cda" of "Aceite de oliva"
    When I repeat yesterday's cena today
    Then today's cena reads the same as yesterday's
    And yesterday's cena is still there

  Scenario: What was a guess is still a guess
    Given yesterday's cena was about 300 g of "Lentejas"
    When I repeat yesterday's cena today
    Then today's "Lentejas" is still an estimate

  Scenario: A dish comes back as a dish of its own
    Given yesterday's cena was 2 servings of the dish "Lentejas estofadas"
    When I repeat yesterday's cena today
    Then today's cena is one dish, "Lentejas estofadas", with 2 servings
    And changing today's dish leaves yesterday's alone

  Scenario: Weighed with its bone, it is weighed with its bone again
    Given yesterday's cena was 400 g of "Costillas" weighed with the bone
    When I repeat yesterday's cena today
    Then today's cena reads the same as yesterday's

  Scenario: A corrected food counts with the figures it has now
    Given yesterday's cena was 150 g of "Merluza" and 2 "cda" of "Aceite de oliva"
    And I correct "Merluza" to 200 kcal per 100 g
    When I repeat yesterday's cena today
    Then today's "Merluza" has 300 kcal

  Scenario: A meal nobody logged cannot be repeated
    When I repeat yesterday's cena today
    Then it says there is nothing to repeat
    And today's cena is still empty

  Scenario: Somebody else's dinner is not mine to repeat
    Given somebody else's cena yesterday was 150 g of "Merluza"
    When I repeat yesterday's cena today
    Then it says there is nothing to repeat

  Scenario: Deleting a meal and thinking better of it
    Given yesterday's cena was 150 g of "Merluza" and 2 "cda" of "Aceite de oliva"
    When I delete yesterday's cena
    Then yesterday's cena is empty
    When I undo the deletion
    Then yesterday's cena reads as it did

  Scenario: A deleted guess comes back as a guess
    Given yesterday's cena was about 300 g of "Lentejas"
    When I delete yesterday's cena
    And I undo the deletion
    Then yesterday's cena reads as it did

  Scenario: A deleted dish comes back as one dish, next to the loose food
    Given yesterday's cena was 2 servings of the dish "Lentejas estofadas"
    And yesterday's cena also had 160 g of "Mandarina"
    When I delete yesterday's cena
    And I undo the deletion
    Then yesterday's cena reads as it did
    And only the dish is grouped

  Scenario: What was weighed with its bone comes back with its bone
    Given yesterday's cena was 400 g of "Costillas" weighed with the bone
    When I delete yesterday's cena
    And I undo the deletion
    Then yesterday's cena reads as it did

  Scenario: Deleting a meal leaves the others alone
    Given yesterday's cena was 150 g of "Merluza" and 2 "cda" of "Aceite de oliva"
    And yesterday's snack was 160 g of "Mandarina"
    When I delete yesterday's cena
    Then yesterday's snack is still there

  Scenario: Food with no meal can be deleted together too
    Given yesterday 160 g of "Mandarina" went to no meal
    When I delete what went to no meal yesterday
    Then nothing is left without a meal yesterday

  Scenario: Somebody else's dinner is not mine to delete
    Given somebody else's cena yesterday was 150 g of "Merluza"
    When I delete yesterday's cena
    Then it says there is nothing to delete

  Scenario: Undoing is all or nothing
    Given yesterday's cena was 150 g of "Merluza" and 2 "cda" of "Aceite de oliva"
    When I delete yesterday's cena
    And I undo the deletion with a food that is not mine
    Then yesterday's cena is empty
