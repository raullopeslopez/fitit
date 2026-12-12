Feature: Household measures instead of grams
  Cooking and logging with spoons, without a scale. A measure is a volume: a
  cucharadita is 5 ml, a cucharada 15 ml, a taza 240 ml and a vaso 200 ml. A food
  with a documented density (cooking oils, 0.91 g/ml) weighs those millilitres by
  it; any other food takes them as grams, approximate on purpose
  (docs/medidas-caseras.md). The diary keeps both the measure and the grams it
  stood for, and what was logged before keeps its grams.

  # --- Logging with a measure -------------------------------------------------

  Scenario: Two cucharadas of oil are weighed by its density, and the measure is kept
    Given a food "Aceite de oliva" with 900 kcal per 100 g
    When I log 2 "cda" of "Aceite de oliva"
    Then the entry weighs 27.3 g
    And the entry's measure is 2 "cda"
    And the entry has 245.7 kcal

  # 2026-12-08: decidido por el usuario. El aceite tiene densidad documentada
  # (FAO/INFOODS, 0,91 g/ml): una cucharada son 15 ml, 13,65 g.
  Scenario Outline: Each measure of oil weighs its millilitres times the oil's density
    Given a food "Aceite de girasol" with 900 kcal per 100 g
    When I log 1 "<measure>" of "Aceite de girasol"
    Then the entry weighs <grams> g

    Examples:
      | measure | grams |
      | cdta    | 4.55  |
      | cda     | 13.65 |
      | taza    | 218.4 |
      | vaso    | 182   |

  Scenario: Half a taza is a measure too
    Given a food "Arroz" with 350 kcal per 100 g
    When I log 0.5 "taza" of "Arroz"
    Then the entry weighs 120 g
    And the entry's measure is 0.5 "taza"

  Scenario Outline: A food without a documented density takes the millilitres as grams
    Given a food "Harina" with 350 kcal per 100 g
    When I log 1 "<measure>" of "Harina"
    Then the entry weighs <grams> g

    Examples:
      | measure | grams |
      | cdta    | 5     |
      | cda     | 15    |
      | taza    | 240   |
      | vaso    | 200   |

  Scenario: An entry logged in grams has no measure, not a made-up one
    Given a food "Aceite de oliva" with 900 kcal per 100 g
    When I log 27 g of "Aceite de oliva"
    Then the entry has no measure

  Scenario: Grams and a measure at once are two different amounts
    Given a food "Aceite de oliva" with 900 kcal per 100 g
    When I try to log 27 g and 2 "cda" of "Aceite de oliva" at once
    Then the request is rejected as invalid

  Scenario: A measure the app does not know is rejected
    Given a food "Ajo" with 140 kcal per 100 g
    When I try to log 1 "diente" of "Ajo"
    Then the request is rejected as invalid

  Scenario: Re-weighing in grams drops the measure
    Given a food "Aceite de oliva" with 900 kcal per 100 g
    And I logged 2 "cda" of "Aceite de oliva"
    When I re-weigh that entry to 27 g
    Then the entry weighs 27 g
    And the entry has no measure

  # --- Correcting by the measure (#475) ---------------------------------------
  # La hoja de editar cuenta en la medida de la toma: «1 cda → 2 cdas» sigue
  # siendo cucharadas. Reescala lo congelado por proporción, desde la propia
  # medida, sin volver a leer el alimento. La talla es sólo de esa toma: una
  # pequeña pesa ¾ de la medida y una grande 1¼.

  Scenario: Correcting how many spoons keeps the spoons
    Given a food "Aceite de oliva" with 900 kcal per 100 g
    And I logged 1 "cda" of "Aceite de oliva"
    When I correct that entry to 2 of its measure
    Then the entry weighs 27.3 g
    And the entry's measure is 2 "cda"
    And the entry has 245.7 kcal

  Scenario Outline: A size weighs the measure a bit less or a bit more, just this once
    Given a food "Harina" with 350 kcal per 100 g
    And I logged 2 "cda" of "Harina"
    When I correct that entry to the "<size>" size
    Then the entry weighs <grams> g
    And the entry's measure is 2 "cda", <size>

    Examples:
      | size   | grams |
      | small  | 22.5  |
      | normal | 30    |
      | large  | 37.5  |

  Scenario: A new count keeps the size it had
    Given a food "Harina" with 350 kcal per 100 g
    And I logged 2 "cda" of "Harina"
    And I corrected that entry to the "small" size
    When I correct that entry to 3 of its measure
    Then the entry weighs 33.75 g
    And the entry's measure is 3 "cda", small

  Scenario: Going back to the normal size gives the measure its weight back
    Given a food "Harina" with 350 kcal per 100 g
    And I logged 2 "cda" of "Harina"
    And I corrected that entry to the "large" size
    When I correct that entry to the "normal" size
    Then the entry weighs 30 g
    And the entry's measure is 2 "cda", normal

  Scenario: Correcting by the measure does not re-read a food corrected since
    Given a food "Harina" with 350 kcal per 100 g
    And I logged 1 "cda" of "Harina"
    And "Harina" is corrected to 400 kcal per 100 g
    When I correct that entry to 2 of its measure
    Then the entry has 105 kcal

  Scenario: Re-weighing in grams drops the size too
    Given a food "Harina" with 350 kcal per 100 g
    And I logged 2 "cda" of "Harina"
    And I corrected that entry to the "large" size
    When I re-weigh that entry to 40 g
    Then the entry has no measure

  Scenario: An entry weighed in grams has no measure to count
    Given a food "Harina" with 350 kcal per 100 g
    And I logged 30 g of "Harina"
    When I try to correct that entry to 2 of its measure
    Then the request is rejected as invalid

  Scenario: Grams and a count of the measure at once are two different amounts
    Given a food "Harina" with 350 kcal per 100 g
    And I logged 2 "cda" of "Harina"
    When I try to correct that entry to 40 g and 3 of its measure at once
    Then the request is rejected as invalid

  # --- Remembering the measure ------------------------------------------------

  Scenario: My usual amounts tell spoons apart from grams
    Given a food "Aceite de oliva" with 900 kcal per 100 g
    And I have logged 2 "cda" of "Aceite de oliva" twice and 30 g once
    When I ask for my amounts of "Aceite de oliva"
    Then the amounts are 2 cda ×2, 30 g ×1

  Scenario: The latest amount says which unit the sheet opens in
    Given a food "Aceite de oliva" with 900 kcal per 100 g
    And I have logged 30 g of "Aceite de oliva", then 1 "cda"
    When I ask for my amounts of "Aceite de oliva"
    Then the latest amount is 1 cda

  Scenario: A frequent food logged with spoons comes back with spoons
    Given a food "Aceite de oliva" with 900 kcal per 100 g
    And I have logged 2 "cda" of "Aceite de oliva" three times
    When I ask for my frequent foods
    Then "Aceite de oliva" is offered as 2 cda, 27.3 g

  # --- Recipes ----------------------------------------------------------------

  Scenario Outline: A small amount in a recipe is shown in spoons
    When I ask for the household measure of <grams> g
    Then the measure is "<shown>"

    Examples:
      | grams | shown    |
      | 3     | ½ cdta   |
      | 5     | 1 cdta   |
      | 9     | 2 cdtas  |
      | 10    | ½ cda    |
      | 27    | 2 cdas   |
      | 60    | 4 cdas   |

  Scenario Outline: No measure where a spoon would not help
    When I ask for the household measure of <grams> g
    Then there is no measure

    Examples:
      | grams |
      | 1     |
      | 61    |
      | 200   |

  Scenario: A recipe line in cucharadas arrives with its grams
    When a recipe line reads "2 cucharadas de aceite de oliva"
    Then the line weighs 30 g

  Scenario Outline: Every table measure gives a recipe line its grams
    When a recipe line reads "<line>"
    Then the line weighs <grams> g

    Examples:
      | line                      | grams |
      | 1 cucharadita de comino   | 5     |
      | 1 taza de arroz           | 240   |
      | 1 vaso de leche           | 200   |

  Scenario: A measure outside the table still has no weight
    When a recipe line reads "2 dientes de ajo"
    Then the line has no grams
