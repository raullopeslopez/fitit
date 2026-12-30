Feature: Only whole days count in my measured expenditure
  My measured expenditure is what I ate on average, corrected by what the scale
  did. A day logged by halves makes it come out too low, so only whole days
  count. The app used to ask once a week whether I had logged everything; it no
  longer does, but the answers I gave still hold for those weeks.

  # Dos semanas distintas para que la cifra se note: 2000 kcal las dos semanas
  # anteriores y 1000 la última.
  Scenario: A week I once answered "No" to still does not count
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I ate 2000 kcal a day in the two weeks before and 1000 in the last week
    And I once answered "none" to having logged that last week
    When my expenditure is worked out
    Then it comes from my own data
    And it is 2000 kcal

  Scenario: A week I once answered "Casi todo" to counts
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I ate 2000 kcal a day in the two weeks before and 1000 in the last week
    And I once answered "most" to having logged that last week
    When my expenditure is worked out
    Then it is 1667 kcal

  Scenario: A week nobody asked about counts
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I ate 2000 kcal a day in the two weeks before and 1000 in the last week
    When my expenditure is worked out
    Then it is 1667 kcal

  # Opción B (7 oct): un día cuenta para el gasto medido si tiene al menos tres
  # de las cuatro comidas apuntadas.
  Scenario: Days with fewer than three meals logged do not count
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I ate 2000 kcal a day in the two weeks before and 1000 in 2 meals a day in the last week
    When my expenditure is worked out
    Then it is 2000 kcal
    And 7 days were left out as half-logged

  Scenario: Three meals logged is a whole day
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I ate 2000 kcal a day in the two weeks before and 1000 in 3 meals a day in the last week
    When my expenditure is worked out
    Then it is 1667 kcal
    And 0 days were left out as half-logged

  # Registro sin huecos, fase 1: un día cuyas comidas del plan están todas
  # dichas es un día entero aunque tenga pocas apuntadas — saltarse la cena es
  # un dato, no un hueco.
  Scenario: A day with every planned meal said counts even with few meals logged
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I ate 2000 kcal a day in the two weeks before and 1000 in 2 meals a day in the last week
    And I said something about every planned meal of the last week
    When my expenditure is worked out
    Then it is 1667 kcal
    And 0 days were left out as half-logged

  # Fase 2: «No sé» es una respuesta, no un dato.
  Scenario: A day with a meal I don't know does not count by the plan
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I ate 2000 kcal a day in the two weeks before and 1000 in 2 meals a day in the last week
    And I said I don't know about every planned meal of the last week
    When my expenditure is worked out
    Then it is 2000 kcal
    And 7 days were left out as half-logged
