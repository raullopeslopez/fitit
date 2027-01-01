Feature: What I always eat
  Eating is repeating yourself. Whatever I have already logged several times
  should be one tap away, with the amount I always use, without going through
  the search box first.

  Scenario: What I log most comes first, with the amount I always use
    Given I have logged 120 g of "Huevo cocido" three times
    And I have logged 150 g of "Merluza" once
    When I ask for what I always eat
    Then "Huevo cocido" comes before "Merluza"
    And "Huevo cocido" offers 120 g

  Scenario: The amount offered is the one I repeat, not the last one I typed
    Given I have logged "Pan" at 80 g, then 80 g, then 200 g
    When I ask for what I always eat
    Then "Pan" offers 80 g

  Scenario: And the meal it usually goes to
    Given I have logged "Yogur" twice at breakfast and once at dinner
    When I ask for what I always eat
    Then "Yogur" comes back for breakfast

  Scenario: A fresh account has no repertoire, and says so with an empty list
    When I ask for what I always eat
    Then the list is empty

  Scenario: Asked for one meal, only what I eat at that meal
    Given I have logged "Mozzarella" twice at dinner
    And I have logged "Avena" three times at breakfast
    When I ask for what I usually eat at dinner
    Then "Mozzarella" is in the list
    And "Avena" is not in the list

  Scenario: The amount offered for a meal is the one I use at that meal
    Given I have logged "Leche" at 250 g for breakfast twice and at 400 g for dinner once
    When I ask for what I usually eat at dinner
    Then "Leche" offers 400 g

  # Para cambiar un ingrediente (#559): todos los míos, lo más repetido delante.
  Scenario: My foods are what I log and what I created, most repeated first
    Given I have logged 120 g of "Huevo cocido" three times
    And I have logged 150 g of "Merluza" once
    And I created "Arroz" and never logged it
    And the shared catalogue has "Faneca"
    When I ask for my foods
    Then my foods are "Huevo cocido", "Merluza" and "Arroz"
    And "Merluza" offers 150 g
    And "Arroz" offers 100 g
