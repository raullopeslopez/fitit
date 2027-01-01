Feature: Putting a dish from an idea into this week's plan
  The idea ends where the week is decided. A dish saved from an idea is an
  ordinary dish, so the plan already knows how to take it. What is new is
  arriving there from the idea instead of from the plan: choosing one of the
  week's slots that have not happened yet and putting the dish in it.

  Background:
    Given the catalogue has "Acelga, cruda"
    And an idea "Acelgas esparragadas" for "Acelga, cruda" saved as a dish with 250 g of "Acelga, cruda"

  # No es el `swapped` del plan: ese dice «hoy comí otra cosa» y escribe el
  # diario, y sólo vale para el día que estás viviendo. Esto es cambiar lo que
  # el plan dice que vas a comer, así que la fila queda por confirmar igual que
  # cualquier otra: el jueves se confirma o se salta como siempre.
  Scenario: The dish takes the place of an entry in this week's plan
    Given a plan for this week with a "comida" on Thursday
    When I put the dish in Thursday's "comida"
    Then Thursday's "comida" is "Acelgas esparragadas"
    And Thursday's "comida" is still to be confirmed
    And nothing was written in the food diary

  # Un plato de una idea no ha dicho en qué huecos sirve, y eso se lee como
  # «vale para cualquiera»: negárselo lo dejaría fuera del plan entero.
  Scenario: A dish from an idea fits any slot
    Given a plan for this week with a "cena" on Friday
    When I put the dish in Friday's "cena"
    Then Friday's "cena" is "Acelgas esparragadas"

  Scenario: With no plan this week the dish is still saved
    When I ask where the dish can go this week
    Then it says there is no plan for this week
    And "Acelgas esparragadas" is in my dishes

  # El pasado no se replanifica: cambiar un hueco que ya pasó reescribiría lo
  # que el plan decía que ibas a comer.
  Scenario: Only entries that have not happened yet are offered
    Given a plan for this week with a "comida" yesterday and a "comida" tomorrow
    When I ask where the dish can go this week
    Then tomorrow's "comida" is offered
    And yesterday's "comida" is not offered

  Scenario: A slot that already passed cannot be replanned
    Given a plan for this week with a "comida" yesterday and a "comida" tomorrow
    When I try to put the dish in yesterday's "comida"
    Then it is refused because that day already passed
    And yesterday's "comida" is not "Acelgas esparragadas"

  # «Las cantidades se ajustan solas a tu objetivo» lo dice la app al cambiar.
  # El plato nuevo llena la parte del día que llenaba el que había: con la
  # receta a secas, cada cambio descuadraba el día.
  Scenario: The new dish is scaled to the share of the day the old one filled
    Given my daily target is 2000 kcal
    And a plan for this week with a "comida" on Thursday
    And a dish "Lentejas suaves" with 250 g of a food of 120 kcal
    When I put "Lentejas suaves" in Thursday's "comida"
    Then Thursday's "comida" adds up to about the kcal it had before

  Scenario: Without a daily target the recipe goes in as it is
    Given a plan for this week with a "comida" on Thursday
    And a dish "Lentejas suaves" with 250 g of a food of 120 kcal
    When I put "Lentejas suaves" in Thursday's "comida"
    Then Thursday's "comida" adds up to 300 kcal
