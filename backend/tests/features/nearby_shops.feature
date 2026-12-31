Feature: Las tiendas cercanas
  Desde Dónde compras se buscan los sitios que hay cerca (docs/super-cercanos.md).
  Se elige cadena, no tienda: de cada una sale sólo la más próxima.

  Scenario: Each chain comes once, with its nearest shop, nearest first
    Given these shops around me:
      | name                 | brand     | wikidata | metres |
      | Mercadona Centro     | Mercadona | Q377705  | 900    |
      | Mercadona Norte      | Mercadona | Q377705  | 400    |
      | Lidl                 | Lidl      | Q151954  | 700    |
      | Mercado de abastos   |           |          | 200    |
    When I look for shops nearby
    Then the shops nearby are "Mercado de abastos, Mercadona, Lidl"
    And "Mercadona" is about 400 metres away

  Scenario: The formats of one chain are the same place to shop
    Given these shops around me:
      | name             | brand            | wikidata | metres |
      | Dia              | Dia              | Q925132  | 800    |
      | DIA Market       | Dia Market       |          | 300    |
      | Dia%             | Dia%             | Q999     | 400    |
      | Carrefour City   | Carrefour City   | Q2940187 | 500    |
      | Carrefour        | Carrefour        | Q217599  | 1200   |
      | Migros           | Migros           | Q680727  | 600    |
      | Migros Partner   | Migros Partner   |          | 200    |
    When I look for shops nearby
    Then the shops nearby are "Migros, Dia, Carrefour"

  Scenario: Two shops without a chain are never merged by the start of their name
    Given these shops around me:
      | name             | brand | wikidata | metres |
      | Mercado          |       |          | 300    |
      | Mercado Central  |       |          | 500    |
      |                  |       |          | 100    |
    When I look for shops nearby
    Then the shops nearby are "Mercado, Mercado Central"

  Scenario: With few shops close by it looks further on its own
    Given these shops around me:
      | name      | brand     | wikidata | metres |
      | Lidl      | Lidl      | Q151954  | 700    |
      | Aldi      | Aldi      | Q125054  | 4000   |
      | Consum    | Consum    | Q8350308 | 4500   |
      | Eroski    | Eroski    | Q1361349 | 12000  |
    When I look for shops nearby
    Then the shops nearby are "Lidl, Aldi, Consum"

  Scenario: In a city centre the small shops do not push the chains out
    Given 14 small shops closer than these:
      | name      | brand     | wikidata | metres |
      | Mercadona | Mercadona | Q377705  | 900    |
      | Lidl      | Lidl      | Q151954  | 1000   |
    When I look for shops nearby
    Then there are 12 shops nearby, and "Mercadona, Lidl" are among them

  Scenario: My own shop is there however many are closer
    Given 14 small shops closer than these:
      | name            | brand | wikidata | metres |
      | La Huerta       |       |          | 1200   |
    And I shop at "La Huerta"
    When I look for shops nearby
    Then there are 12 shops nearby, and "La Huerta" are among them

  Scenario: Nothing around is an answer, not an error
    Given there are no shops around me
    When I look for shops nearby
    Then there are no shops nearby

  Scenario: Where I am leaves the server rounded, and is asked for once per area
    Given these shops around me:
      | name | brand | wikidata | metres |
      | Lidl | Lidl  | Q151954  | 300    |
      | Aldi | Aldi  | Q125054  | 400    |
      | Dia  | Dia   | Q925132  | 500    |
    When I look for shops nearby
    And I look for shops nearby
    Then the map service was asked once, with my place rounded

  Scenario: The map service is down
    Given the map service does not answer
    When I look for shops nearby
    Then the search is refused with 503

  Scenario: A place that does not exist is refused
    When I look for shops at 95.0, 3.0
    Then the search is refused with 422

  Scenario: Looking around does not choose anything
    Given these shops around me:
      | name | brand | wikidata | metres |
      | Lidl | Lidl  | Q151954  | 300    |
    When I look for shops nearby
    Then I still have no shops of my own
