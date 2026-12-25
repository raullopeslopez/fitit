Feature: Eating the same as another day
  Yesterday's dinner is the likeliest guess for tonight's when there is no habit
  to go by, so it is logged whole with one tap: the same foods, dishes and
  amounts, read the same way they were read then.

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
