Feature: Comida in the new design
  The new Comida screen (docs/rediseno.md §4, issue #474) reads the day the way
  a person says it: a short name, only the measure, an icon coloured by food
  family, the week as one bar per day against that day's target, and «lo de
  siempre» — what I usually have at a meal — logged in one tap.

  Scenario: What I have most mornings is my usual breakfast
    Given I had breakfast on 5 days, with "Evocasein" on 4 of them and "Mandarina" on 1
    When I ask for what I usually have at each meal
    Then "Evocasein" is usual at breakfast
    And "Mandarina" is not usual

  Scenario: Forty per cent of the days is enough
    Given I had breakfast on 10 days, with "Pan" on 4 of them and "Tostada" on 3
    When I ask for what I usually have at each meal
    Then "Pan" is usual at breakfast
    And "Tostada" is not usual

  Scenario: Two days are not a habit, however few the breakfasts
    Given I had breakfast on 2 days, with "Kéfir" on 2 of them and "Pera" on 0
    When I ask for what I usually have at each meal
    Then "Kéfir" is not usual

  Scenario: Usual comes with the amount I repeat and the meal it is usual at
    Given I had breakfast on 3 days, with "Evocasein" on 3 of them and "Pera" on 0
    And I had dinner on 3 days, with "Tortilla" on 3 of them and "Pera" on 0
    When I ask for what I usually have at each meal
    Then "Evocasein" is usual at breakfast
    And "Tortilla" is usual at dinner
    And "Evocasein" is offered at 60 g

  Scenario: What goes inside a dish is not a habit of its own
    Given I had dinner on 4 days, always the dish "Fajitas de carne" with "Tomate frito"
    When I ask for what I usually have at each meal
    Then "Tomate frito" is not usual

  Scenario: A catalogue food goes by its shortest alias that no other food shares
    Given the catalogue has "Pollo, contramuslo, carne, crudo" in subgroup "0402" also called "contramuslo de pollo" and "pollo"
    And the catalogue has "Pollo, pechuga, cruda" in subgroup "0402" also called "pollo"
    When I log 290 g of "Pollo, contramuslo, carne, crudo" and read the day
    Then the entry reads "Contramuslo de pollo"
    And the entry is in the family "proteina"

  Scenario: A catalogue food goes by the name it has in Spain
    Given the catalogue has "Plátano, pulpa, crudo" in subgroup "0202" also called "guineo" and "platano"
    When I log 120 g of "Plátano, pulpa, crudo" and read the day
    Then the entry reads "Plátano"

  Scenario: With no Spanish alias, what comes before the first comma
    Given the catalogue has "Pomelo, pulpa, crudo" in subgroup "0202" also called "toronja"
    When I log 120 g of "Pomelo, pulpa, crudo" and read the day
    Then the entry reads "Pomelo"

  Scenario: The short name keeps the accents of the food
    Given the catalogue has "Judía verde, cocida" in subgroup "0201" also called "judias verdes"
    When I log 200 g of "Judía verde, cocida" and read the day
    Then the entry reads "Judías verdes"

  Scenario: Without an alias of its own, what comes before the first comma
    Given the catalogue has "Patata nueva, cruda" in subgroup "0202"
    When I log 340 g of "Patata nueva, cruda" and read the day
    Then the entry reads "Patata nueva"
    And the entry is in the family "pan"

  Scenario: My own food keeps its name and borrows its family from the catalogue
    Given the catalogue has "Aceite de oliva virgen extra" in subgroup "0902"
    And I have added my own food "Aceite oliva virgen extra"
    When I log 10 g of "Aceite oliva virgen extra" and read the day
    Then the entry reads "Aceite oliva virgen extra"
    And the entry is in the family "grasa"

  Scenario: My own food with nothing like it in the catalogue has no family
    Given the catalogue has "Aceite de oliva virgen extra" in subgroup "0902"
    And I have added my own food "Evocasein 2.0"
    When I log 60 g of "Evocasein 2.0" and read the day
    Then the entry has no family

  Scenario: Two equally good matches in different families decide nothing
    Given the catalogue has "Leche, entera" in subgroup "0501"
    And the catalogue has "Arroz, blanco, cocido" in subgroup "0301"
    And I have added my own food "Arroz con leche casero"
    When I log 150 g of "Arroz con leche casero" and read the day
    Then the entry has no family

  Scenario: The day says which phase I am in
    Given my goal is to lose weight
    When I read the day
    Then the day's goal is "cut"

  Scenario: The week is seven days of what I ate against each day's target
    Given my daily target is 2000 kcal
    And I have logged 500 kcal today
    When I read the food week ending today
    Then the week has 7 days, ending today
    And today has 500 kcal against a target of 2000
    And a day with nothing logged has unknown kcal, not zero
