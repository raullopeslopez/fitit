Feature: Where I shop
  I choose my shops once and everything uses them: which product is meant when a
  name fits several, and where each thing on the shopping list is bought. No chain
  is built in: a market or a shop in another country is as good as any
  (docs/super-cercanos.md).

  # --- Choosing them ---------------------------------------------------------------

  Scenario: My shops are kept in the order I chose them
    When I say I shop at "Mercadona, Lidl"
    Then my shops are "Mercadona, Lidl"
    And Fitit knows them because I said so

  Scenario: A shop Fitit has never heard of is as good as any
    When I say I shop at "Mercado de abastos, Coop Zürich"
    Then my shops are "Mercado de abastos, Coop Zürich"

  Scenario: The same shop written twice is one shop, with its usual name
    When I say I shop at " mercadona , Lidl, MERCADONA"
    Then my shops are "Mercadona, Lidl"

  Scenario: Changing something else of my profile leaves my shops alone
    Given I shop at "Lidl"
    When I change my height
    Then my shops are "Lidl"

  # --- Not asking what the diary already says -----------------------------------------

  Scenario: What I log says where I shop
    Given I have logged a "Hacendado" product on 5 different days
    Then my shops are "Mercadona"
    And Fitit knows them from my diary

  Scenario: A few times is not enough to guess
    Given I have logged a "Hacendado" product on 4 different days
    Then I have no shops

  Scenario: What I say wins over what I log
    Given I have logged a "Hacendado" product on 5 different days
    When I say I shop at "Lidl"
    Then my shops are "Lidl"
    And Fitit knows them because I said so

  Scenario: Saying none is an answer, not a gap to fill
    Given I have logged a "Hacendado" product on 5 different days
    When I say I shop nowhere in particular
    Then I have no shops

  # --- Asking, once -----------------------------------------------------------------------

  Scenario: Someone whose shops nobody knows is asked
    Then Fitit asks me where I shop

  Scenario: Choosing them answers the question
    When I say I shop at "Lidl"
    Then Fitit does not ask me where I shop

  Scenario: Saying not now is not asked again, and leaves everything as it was
    When I say not now
    Then Fitit does not ask me where I shop
    And I have no shops

  Scenario: After not now, what I log still says where I shop
    Given I have logged a "Hacendado" product on 5 different days
    When I say not now
    Then my shops are "Mercadona"
    And Fitit knows them from my diary

  # Lo que se puede deducir no se pregunta (CLAUDE.md).
  Scenario: What the diary already says is not asked
    Given I have logged a "Hacendado" product on 5 different days
    Then Fitit does not ask me where I shop

  # --- The shopping list -----------------------------------------------------------------

  Scenario: Each thing is bought where its brand is sold, and the rest at the main shop
    Given I shop at "Mercadona, Lidl"
    And a planned week with "Pollo" without a brand, "Yogur" from "Milbona" and "Arroz" from "Hacendado"
    When I ask for what to buy that week
    Then "Pollo" is bought at "Mercadona"
    And "Yogur" is bought at "Lidl"
    And "Arroz" is bought at "Mercadona"

  # Un producto de Eroski no se compra en Mercadona: se dice dónde está.
  Scenario: A shop's own brand is not sent to another shop
    Given I shop at "Mercadona"
    And a planned week with "Pollo" without a brand, "Yogur" from "Eroski" and "Arroz" from "Hacendado"
    When I ask for what to buy that week
    Then "Yogur" is bought at "Eroski"

  Scenario: Without shops the list does not send me anywhere
    Given a planned week with "Pollo" without a brand, "Yogur" from "Milbona" and "Arroz" from "Hacendado"
    When I say I shop nowhere in particular
    And I ask for what to buy that week
    Then nothing on the list says where to buy it
