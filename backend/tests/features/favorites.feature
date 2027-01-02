Feature: Favourites
  What you reach for most, marked by you. The mark is yours and lives outside
  the food: the shared catalogue belongs to nobody, and marking it writes
  nothing in it (#561).

  Scenario: A food is marked and unmarked
    Given my food "Yogur natural"
    When I mark the food "Yogur natural"
    Then the food "Yogur natural" is a favourite wherever it is read
    When I unmark the food "Yogur natural"
    Then the food "Yogur natural" is not a favourite wherever it is read

  Scenario: Marking twice is the same as marking once
    Given my food "Yogur natural"
    When I mark the food "Yogur natural"
    And I mark the food "Yogur natural"
    Then the food "Yogur natural" is a favourite wherever it is read
    When I unmark the food "Yogur natural"
    And I unmark the food "Yogur natural"
    Then the food "Yogur natural" is not a favourite wherever it is read

  Scenario: A food of the shared catalogue is marked without being written
    Given the shared catalogue has "Merluza, cruda"
    When I mark the food "Merluza, cruda"
    Then the food "Merluza, cruda" is a favourite wherever it is read
    And the catalogue still says the same about "Merluza, cruda"

  Scenario: Somebody else's favourite is not mine
    Given the shared catalogue has "Merluza, cruda"
    When I mark the food "Merluza, cruda"
    Then "Merluza, cruda" is not a favourite of somebody else
    When somebody else unmarks the food "Merluza, cruda"
    Then the food "Merluza, cruda" is a favourite wherever it is read

  Scenario: What does not exist for me cannot be marked
    Given somebody else's food "Bizcocho"
    Then marking or unmarking the food "Bizcocho" answers that it does not exist
    And marking or unmarking a food nobody has answers that it does not exist

  Scenario: Searching brings my favourites first, even one the cut would have dropped
    Given 35 foods of mine match "yogur"
    When I mark the last of them and one in the middle
    And I search "yogur"
    Then my favourites come first, in the order they had
    And the rest follow in the order they had, 30 foods in all
    And the chat still finds "yogur" in the order it had

  Scenario: With nothing marked the search answers what it always did
    Given 35 foods of mine match "yogur"
    When I search "yogur"
    Then the 30 foods come in the order they had

  Scenario: My foods, with nothing marked, are the ones of always
    Given I had "Pollo" for breakfast on 5 days and "Arroz" on 4
    And my food "Almendras"
    And the shared catalogue has "Merluza"
    When I ask for my foods
    Then my foods are "Pollo, Arroz, Almendras"
    And the favourites among them are ""

  Scenario: My favourites lead my foods, the ones I never logged too
    Given I had "Pollo" for breakfast on 5 days and "Arroz" on 4
    And my food "Almendras"
    And my food "Zumo"
    And the shared catalogue has "Merluza"
    When I mark the food "Zumo"
    And I mark the food "Merluza"
    And I mark the food "Arroz"
    And I ask for my foods
    Then my foods are "Arroz, Merluza, Zumo, Pollo, Almendras"
    And the favourites among them are "Arroz, Merluza, Zumo"
    And "Merluza" is offered at 100 g, 70 kcal, never logged

  Scenario Outline: What I repeat carries the mark and keeps its order
    Given I had "Pollo" for breakfast on 5 days and "Arroz" on 4
    When I mark the food "Arroz"
    And I ask for my <which> foods
    Then my foods are "Pollo, Arroz"
    And the favourites among them are "Arroz"

    Examples:
      | which    |
      | frequent |
      | habitual |

  Scenario: A dish is marked and unmarked, and my dishes keep their order
    Given my dishes "Arroz con pollo", "Lentejas" and "Tortilla"
    When I mark the dish "Tortilla"
    And I mark the dish "Tortilla"
    Then the dish "Tortilla" is a favourite wherever it is read
    And the dish "Lentejas" is not a favourite wherever it is read
    And my dishes are still listed as "Arroz con pollo, Lentejas, Tortilla"
    When I unmark the dish "Tortilla"
    And I unmark the dish "Tortilla"
    Then the dish "Tortilla" is not a favourite wherever it is read

  Scenario: Somebody else's dish cannot be marked
    Given somebody else's dish "Cocido"
    Then marking or unmarking the dish "Cocido" answers that it does not exist
    And marking or unmarking a dish nobody has answers that it does not exist

  Scenario: A dish counts once each time I log it, not once per ingredient
    Given my dishes "Arroz con pollo", "Lentejas" and "Tortilla"
    When I log the dish "Lentejas" today
    And I log the dish "Lentejas" yesterday
    And I log the dish "Tortilla" yesterday
    Then the dish "Lentejas" has been logged 2 times wherever it is read
    And the dish "Tortilla" has been logged 1 times wherever it is read
    And the dish "Arroz con pollo" has been logged 0 times wherever it is read

  Scenario: A dish eaten from the plan counts too, as planned or changed before logging it
    Given a week planned with 12 dishes
    When I log the comida and the cena of today from the plan, the cena with half of everything
    Then each of those two dishes has been logged 1 times wherever it is read
    And no other dish has been logged

  Scenario: A dish logged by its name alone counts for the dish with that name
    Given my dishes "Arroz con pollo", "Lentejas" and "Tortilla"
    When I log the dish "Lentejas" today
    And the diary gets a dish called "  LENTEJAS " that says no dish of mine
    And the diary gets a dish called "Lentejas con arroz" that says no dish of mine
    Then the dish "Lentejas" has been logged 2 times wherever it is read

  Scenario: The dish a meal came from wins over the name it has in the diary
    Given my dishes "Arroz con pollo", "Lentejas" and "Tortilla"
    When I log the dish "Lentejas" today
    And that meal is renamed in the diary to "Tortilla"
    Then the dish "Lentejas" has been logged 1 times wherever it is read
    And the dish "Tortilla" has been logged 0 times wherever it is read

  Scenario: What somebody else ate does not count for me
    Given my dishes "Arroz con pollo", "Lentejas" and "Tortilla"
    When somebody else logs a dish called "Lentejas"
    Then the dish "Lentejas" has been logged 0 times wherever it is read
