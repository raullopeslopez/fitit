Feature: Candidate foods for a question
  Asking "what could I have that is high in protein" starts with a short list of
  real foods that pass every filter, each saying where it comes from, what is
  unknown about it and whether I know it. Filters come before any ordering, an
  unknown figure never passes a filter on it, and asking writes nothing.

  Contract and decisions: docs/descubrimiento.md (#420, #421). The amounts and
  the alternatives built from these candidates are food_discovery_alternatives.feature.

  Background:
    Given the shared catalogue has "Skyr natural" from "Hacendado" with 63 kcal and 11 g of protein per 100 g
    And the shared catalogue has "Yogur griego" in the dairy family with 120 kcal and 4 g of protein per 100 g
    And the shared catalogue has "Pechuga de pavo" in the meat family with 105 kcal and 21 g of protein per 100 g
    And the shared catalogue has "Queso fresco batido" in the dairy family with 46 kcal and 8 g of protein per 100 g

  Scenario: Only what passes every filter, per 100 g
    When I ask for foods with at least 10 g of protein per 100 g
    Then the candidates are "Skyr natural" and "Pechuga de pavo"

  Scenario: Filters combine
    When I ask for foods with at least 8 g of protein and at most 80 kcal per 100 g
    Then the candidates are "Skyr natural" and "Queso fresco batido"

  Scenario: A family is exact where the catalogue knows it and by name where it does not
    When I ask for foods in the dairy family
    Then the candidates are "Yogur griego", "Queso fresco batido" and "Skyr natural"
    And "Yogur griego" matched by its family
    And "Skyr natural" matched by its name, with its family unknown

  Scenario: A brand filter keeps to that brand or its supermarket
    When I ask for foods from "Mercadona"
    Then the candidates are "Skyr natural"

  Scenario: Habitual mode only offers what I have eaten lately
    Given I have eaten "Pechuga de pavo" twice in the last four weeks
    And I ate "Yogur griego" forty days ago
    When I ask for habitual foods
    Then the candidates are "Pechuga de pavo"
    And "Pechuga de pavo" is known to me, eaten 2 times

  Scenario: Discovery mode only offers what I have not eaten lately
    Given I have eaten "Pechuga de pavo" twice in the last four weeks
    When I ask for foods to discover with at least 10 g of protein per 100 g
    Then the candidates are "Skyr natural"
    And "Skyr natural" is new to me

  Scenario: Without any history, habitual says why it is empty
    When I ask for habitual foods
    Then there are no candidates
    And the answer says there is no history in the window

  Scenario: Without any history, discovery still answers and nothing is known to be at home
    When I ask for foods to discover with at least 10 g of protein per 100 g
    Then the candidates are "Skyr natural" and "Pechuga de pavo"
    And every candidate's availability is unknown

  Scenario: What I eat every week is probably at home
    Given I have eaten "Pechuga de pavo" this week and last week
    When I ask for habitual foods
    Then "Pechuga de pavo" is probably available

  Scenario: An express restriction is a hard filter, by family and by name
    When I ask for foods excluding "lactosa"
    Then the candidates are "Pechuga de pavo"

  Scenario: A restriction I can only check by name says so
    Given the shared catalogue has "Barrita de avena" from "Hacendado" with 380 kcal and 9 g of protein per 100 g
    When I ask for foods with at least 9 g of protein per 100 g excluding "lactosa"
    Then "Pechuga de pavo" passed the restriction
    And "Barrita de avena" could only be checked by name

  Scenario: Missing results are explained, never filled by relaxing a restriction
    When I ask for foods in the dairy family excluding "lactosa"
    Then there are no candidates
    And the answer says nothing passed the filters

  Scenario: An unknown nutrient never passes a filter on it
    Given the shared catalogue has "Barrita misteriosa" with 200 kcal and unknown protein per 100 g
    When I ask for foods with at least 5 g of protein per 100 g
    Then "Barrita misteriosa" is not a candidate
    And the answer says 1 food was left out for an unknown protein

  Scenario: An unknown nutrient outside the filter stays unknown, not zero
    Given the shared catalogue has "Pan de centeno" with 250 kcal, 9 g of protein and unknown fiber per 100 g
    When I ask for foods with at least 9 g of protein per 100 g
    Then "Pan de centeno" is a candidate with fiber unknown

  Scenario: The same product twice comes back once, and it is mine
    Given the shared catalogue's "Skyr natural" has barcode "2000000000015"
    And I have created "Skyr natural" from "Hacendado" with barcode "2000000000015"
    When I ask for foods with at least 10 g of protein per 100 g
    Then "Skyr natural" is a candidate once, and it is mine

  Scenario: Two variants of a product are two candidates
    Given the shared catalogue has "Skyr natural" from "Hacendado" with variant "fresa" with 80 kcal and 10 g of protein per 100 g
    When I ask for foods with at least 10 g of protein per 100 g
    Then "Skyr natural" is a candidate twice

  Scenario: A product and a generic food say which is which
    When I ask for foods with at least 10 g of protein per 100 g
    Then "Skyr natural" is a product from "off"
    And "Pechuga de pavo" is a generic food from "ciqual"

  Scenario: Another user's foods never appear
    Given another user has created "Batido secreto" with 60 kcal and 12 g of protein per 100 g
    When I ask for foods with at least 10 g of protein per 100 g
    Then "Batido secreto" is not a candidate

  Scenario: Ten by default
    Given the shared catalogue has 15 more foods with 20 g of protein per 100 g
    When I ask for foods with at least 10 g of protein per 100 g
    Then I get 10 candidates
    And the answer says 17 foods passed the filters

  Scenario: Never more than thirty
    When I ask for 31 candidates
    Then the request is refused as invalid

  Scenario: A batch shares one limit
    When I ask in one batch for 20 dairy foods and 20 meat foods
    Then the request is refused as invalid
    When I ask in one batch for 10 dairy foods and 10 meat foods
    Then the first answer is the dairy foods and the second the meat foods

  Scenario: The same question twice gives the same order
    When I ask for foods with at least 5 g of protein per 100 g twice
    Then both answers list the same foods in the same order

  Scenario: Asking writes nothing
    Given I have eaten "Pechuga de pavo" twice in the last four weeks
    When I ask for foods with at least 5 g of protein per 100 g
    Then my diary, the foods and my pantry are unchanged

  # --- Ranking (#422) ---------------------------------------------------------------

  Scenario: Habitual puts what I eat most first
    Given I have eaten "Pechuga de pavo" on 3 days in the last four weeks
    And I have eaten "Yogur griego" on 1 day in the last four weeks
    When I ask for habitual foods
    Then the order is "Pechuga de pavo", "Yogur griego"
    And "Pechuga de pavo" says "eaten_often"

  Scenario: Discovery puts what fits best first
    When I ask for foods to discover with at least 5 g of protein per 100 g
    Then the order is "Pechuga de pavo", "Skyr natural", "Queso fresco batido"
    And "Pechuga de pavo" says "fits_goals"

  Scenario: A new user is not penalised for having no history
    When I ask for foods with at least 5 g of protein per 100 g
    Then the order is "Pechuga de pavo", "Skyr natural", "Queso fresco batido"

  Scenario: Hybrid mixes what I know with something new
    Given I have eaten "Yogur griego" on 3 days in the last four weeks
    And I have eaten "Queso fresco batido" on 3 days in the last four weeks
    When I ask for foods with at least 1 g of protein per 100 g
    Then the first three include one I know and one that is new to me

  Scenario: Hybrid keeps one I know in the first three even when new foods fit better
    Given I have eaten "Pechuga de pavo" yesterday and ten days ago
    And the shared catalogue has 5 more foods with 40 g of protein per 100 g
    When I ask for foods with at least 1 g of protein per 100 g
    Then the first three include one I know and one that is new to me

  Scenario: Protein per 100 kcal ignores foods with almost no calories
    Given the shared catalogue has "Bicarbonato" with 0.4 kcal and 0.1 g of protein per 100 g
    When I ask for foods with at least 8 g of protein per 100 kcal
    Then "Bicarbonato" is not a candidate
    And "Skyr natural" is a candidate

  Scenario: An ingredient is not something to eat, even with protein to spare
    Given the shared catalogue has "Gelatina neutra" from "Hacendado" with 357 kcal and 89 g of protein per 100 g
    And the shared catalogue has "Café molido intenso" from "Hacendado" with 50 kcal and 8.75 g of protein per 100 g
    And the shared catalogue has "Gelatina, seca" in the culinary ingredients group with 350 kcal and 85 g of protein per 100 g
    When I ask for foods with at least 8 g of protein per 100 kcal
    Then "Gelatina neutra" is not a candidate
    And "Café molido intenso" is not a candidate
    And "Gelatina, seca" is not a candidate
    And "Skyr natural" is a candidate

  Scenario: An ingredient I name is still found
    Given the shared catalogue has "Gelatina neutra" from "Hacendado" with 357 kcal and 89 g of protein per 100 g
    When I ask for foods like "gelatina"
    Then "Gelatina neutra" is a candidate

  Scenario: Never eaten comes before eaten long ago, in discovery
    Given I ate "Skyr natural" sixty days ago
    When I ask for foods to discover with at least 5 g of protein per 100 g
    Then "Skyr natural" is not eaten lately
    And "Queso fresco batido" comes before "Skyr natural"

  Scenario: What I ate in the last three days goes down, not out
    Given I have eaten "Pechuga de pavo" yesterday and ten days ago
    And I have eaten "Yogur griego" on 1 day in the last four weeks
    When I ask for habitual foods
    Then the order is "Yogur griego", "Pechuga de pavo"
    And "Pechuga de pavo" says "eaten_recently"

  Scenario: A food with figures missing goes below an equal one with them all
    Given the shared catalogue has "Pavo sin datos" with 105 kcal and 21 g of protein and nothing else known per 100 g
    When I ask for foods to discover with at least 5 g of protein per 100 g
    Then "Pechuga de pavo" comes before "Pavo sin datos"
    And "Pavo sin datos" says "data_incomplete"

  Scenario: Variety: the same family does not fill the top
    Given the shared catalogue has 3 dairy foods with 100 kcal and 25 g of protein per 100 g
    When I ask for foods to discover with at least 5 g of protein per 100 g
    Then the first two candidates are of different families

  Scenario: Only a recent purchase counts as at home
    Given I bought "Queso fresco batido" two days ago
    And I bought "Yogur griego" twenty days ago
    When I ask for foods in the dairy family
    Then "Queso fresco batido" is known to be at home
    And "Yogur griego" availability is unknown
    And "Queso fresco batido" comes before "Yogur griego"

  Scenario: The answer says which ranking ordered it, and every candidate why
    When I ask for foods with at least 5 g of protein per 100 g
    Then the answer was ordered by "ranking/1"
    And every candidate has at least one reason
