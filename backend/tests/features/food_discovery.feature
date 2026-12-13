Feature: What could I eat
  Asking "what do I have for a high-protein snack" should come back with a few
  real foods, in amounts I can count, with Fitit's numbers, and without logging
  anything. The diary only changes when I say I ate it.

  Contract and decisions: docs/descubrimiento.md (#420). Steps bound in #421.

  Background:
    Given the shared catalogue has "Skyr natural" from "Hacendado" with 63 kcal and 11 g of protein per 100 g in pots of 150 g
    And the shared catalogue has "Yogur griego" with 120 kcal and 4 g of protein per 100 g
    And the shared catalogue has "Pechuga de pavo en lonchas" with 105 kcal and 21 g of protein per 100 g
    And the shared catalogue has "Queso fresco batido" with 46 kcal and 8 g of protein per 100 g

  Scenario: A high-protein snack offers dense foods in a countable amount
    Given I have logged one pot of "Skyr natural" on four days in the last two weeks
    When I ask for a snack of at most 250 kcal and at least 15 g of protein
    Then "Skyr natural" is a candidate as 1 unit of 150 g
    And its kcal and protein are the ones Fitit computes for 150 g
    And "Yogur griego" is not a candidate
    And no candidate has more than 250 kcal

  Scenario: Swapping a dairy keeps to dairy and says how it matched
    When I ask for something like "lácteo" in discovery mode
    Then every candidate is a dairy
    And a candidate without a food family matched by its name, not by its family

  Scenario: A quick dinner in hybrid mode mixes what I eat with something new
    Given I have logged "Pechuga de pavo en lonchas" three times in the last four weeks
    When I ask for a dinner with at least 25 g of protein
    Then the candidates include one I know and one that is new to me

  Scenario: Without any history there are still candidates, all new to me
    Given I have logged nothing
    When I ask for a snack with at least 15 g of protein
    Then there are candidates
    And every candidate is new to me
    And every candidate's availability is unknown

  Scenario: An express restriction is a hard filter
    When I ask for a snack excluding "lactosa"
    Then no candidate is a dairy
    And no candidate's name says "leche", "yogur" or "queso"

  Scenario: A preference never overrides a restriction
    Given I have logged "Skyr natural" every day this week
    When I ask for a snack excluding "lácteo"
    Then "Skyr natural" is not a candidate

  Scenario: An unknown nutrient never passes a filter on it
    Given the shared catalogue has "Barrita misteriosa" with 200 kcal and unknown protein per 100 g
    When I ask for a snack with at least 10 g of protein
    Then "Barrita misteriosa" is not a candidate

  Scenario: An unknown nutrient outside the filter stays unknown, not zero
    Given the shared catalogue has "Pan de centeno" with 250 kcal, 9 g of protein and unknown fiber per 100 g
    When I ask for a snack with at least 5 g of protein
    Then "Pan de centeno" is a candidate with fiber unknown

  Scenario: The same product twice comes back once
    Given I have created "Skyr natural" from "Hacendado" with the same barcode as the catalogue's
    When I ask for a snack with at least 15 g of protein
    Then "Skyr natural" is a candidate once, and it is mine

  Scenario: Another user's foods never appear
    Given another user has created "Batido secreto" with 60 kcal and 12 g of protein per 100 g
    When I ask for a snack with at least 15 g of protein
    Then "Batido secreto" is not a candidate

  Scenario: Ten by default, never more than thirty
    When I ask for candidates without saying how many
    Then I get at most 10 candidates
    When I ask for 31 candidates
    Then the request is refused as invalid

  Scenario: The same question twice gives the same order
    When I ask for a snack with at least 15 g of protein twice
    Then both answers list the same foods in the same order

  Scenario: Asking writes nothing
    When I ask for a snack with at least 15 g of protein
    Then my diary, my foods, the catalogue and my pantry are unchanged
