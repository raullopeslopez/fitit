Feature: Alternatives built from the candidates
  The candidates of food_discovery.feature, already ranked (#422), turned into
  amounts I can count, with Fitit's numbers. Steps bound in #423 (amounts, dishes
  and the MCP tool). Contract: docs/descubrimiento.md §5.2.

  Background:
    Given the shared catalogue has "Skyr natural" from "Hacendado" with 63 kcal and 11 g of protein per 100 g in pots of 150 g
    And the shared catalogue has "Yogur griego" with 120 kcal and 4 g of protein per 100 g
    And the shared catalogue has "Pechuga de pavo en lonchas" with 105 kcal and 21 g of protein per 100 g

  Scenario: A high-protein snack offers dense foods in a countable amount
    Given I have logged one pot of "Skyr natural" on four days in the last two weeks
    When I ask for a snack of at most 250 kcal and at least 15 g of protein
    Then "Skyr natural" is a candidate as 1 unit of 150 g
    And its kcal and protein are the ones Fitit computes for 150 g
    And "Yogur griego" is not a candidate
    And no candidate has more than 250 kcal
