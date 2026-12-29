Feature: My target is mine, and my expenditure comes from my own data
  The daily target is a number I set; nothing else changes it. What the chat
  knows besides is how much I spend on an average day: from a formula while
  there is nothing to go on, and from my own log as soon as there is.

  Scenario: Setting my target sets its macros too
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    When I set my target to 2400 kcal
    Then my daily target is 2400 kcal
    And my macro targets are 156 g of protein, 67 g of fat and 293 g of carbohydrates

  # §31: el objetivo se congela por día.
  Scenario: Today's target is frozen, so tomorrow's change does not rewrite today
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I set my target to 2400 kcal
    And today's diary has been read
    When I set my target to 1900 kcal
    Then what today's diary says I was aiming for has not moved

  # Lo que se quitó: la app ya no propone cifras ni pregunta por la semana.
  Scenario: The app no longer proposes a target nor reviews my week
    Then the proposal, the weekly review and the day's energy are not in the app's API

  Scenario: With nothing logged, the formula answers and says so
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    When my expenditure is worked out
    Then it is my maintenance
    And it says the number came from the formula

  # Lo que sólo puede hacer una app que tenga las dos cosas.
  Scenario: Once there is a log, my own data beats the formula
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I have eaten 2600 kcal a day for three weeks and not moved on the scale
    When my expenditure is worked out
    Then it says the number came from my own data
    And it is 2600 kcal

  Scenario: Losing weight on a known intake says my maintenance is higher
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I have eaten 2000 kcal a day for three weeks and lost 1 kg
    When my expenditure is worked out
    Then it is more than 2000 kcal

  # Una pesada suelta mide el agua de ese día. Dos, separadas por tres semanas,
  # meten ese ruido multiplicado por 7.700 kcal en el gasto: no es una tendencia.
  Scenario: One weigh-in at each end is not enough to measure
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I have eaten 2600 kcal a day for three weeks and only weighed in at the start and the end
    When my expenditure is worked out
    Then it says the number came from the formula

  # Hoy todavía se está comiendo: contarlo como un día entero baja la media.
  Scenario: Today's unfinished diary does not count
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I have eaten 2600 kcal a day for three weeks and not moved on the scale
    And today I have only logged 500 kcal so far
    When my expenditure is worked out
    Then it is 2600 kcal

  Scenario: Without knowing my body there is no formula either
    When my expenditure is worked out
    Then it says it cannot work out a number yet
    And it says what it is missing

  # El widget de Android enseña pasos de hoy contra una meta. Nadie la ha
  # fijado nunca por defecto: sin ella no hay barra que pintar.
  Scenario: A daily steps goal starts unset
    When I ask for my profile
    Then my daily steps goal is not set

  Scenario: Setting a daily steps goal
    When I set my daily steps goal to 10000
    Then my daily steps goal is 10000

  Scenario: Clearing a daily steps goal
    Given I set my daily steps goal to 10000
    When I clear my daily steps goal
    Then my daily steps goal is not set

  Scenario: A daily steps goal below the floor is rejected
    When I try to set my daily steps goal to 500
    Then it is rejected

  Scenario: A daily steps goal above the ceiling is rejected
    When I try to set my daily steps goal to 200000
    Then it is rejected

  # El factor por días de entreno es un dedo al viento. Si el móvil sube tus
  # pasos, la actividad se cuenta en vez de adivinarse: el basal sedentario, más
  # lo que cuestan esos pasos, más lo que duraron tus sesiones.
  Scenario: My steps count in the formula instead of guessing my activity
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I have walked 10000 steps a day for two weeks
    When my expenditure is worked out
    Then it says the number came from the formula
    And it counts 10000 steps a day
    And it is my sedentary maintenance plus 390 kcal

  Scenario: A few days of steps are not a habit yet
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I have walked 10000 steps a day for three days
    When my expenditure is worked out
    Then it does not count my steps
    And it is my maintenance

  Scenario: The time I spent training counts too
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I have walked 10000 steps a day for two weeks
    And yesterday I trained for an hour
    When my expenditure is worked out
    Then it counts 11 kcal a day of training
    And it is my sedentary maintenance plus 401 kcal

  # Los pasos afinan la estimación; no compiten con una medición.
  Scenario: My own data still beats the steps
    Given I am a 35 year old man, 178 cm, weighing 78 kg
    And I have walked 10000 steps a day for two weeks
    And I have eaten 2600 kcal a day for three weeks and not moved on the scale
    When my expenditure is worked out
    Then it says the number came from my own data
    And it is 2600 kcal
