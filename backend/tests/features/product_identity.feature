Feature: Which product a food is (identity, #409)
  A food is either generic (CIQUAL's raw chicken, my mother's piquillos) or a
  product: something sold under a brand or a barcode. A product's identity is
  its brand, its manufacturer, the supermarket that sells it, its variant, its
  state (raw, cooked or cold cut) and its barcode, and it is not an alias: an
  alias is another way to call a food, never another food
  (docs/identidad-producto.md).

  The app and the chat search with the same service and get the same answer.
  A barcode identifies; a name only resembles. So search says how each food
  matched, ambiguous lines come back with candidates instead of a silent pick,
  and two products are never merged into one because their names look alike.

  Background:
    Given my chat account is linked to my Fitit diary
    And the chat calls as client "claude"
    And reading is granted to client "claude"

  # --- Searching by what is written on the package ---------------------------------

  Scenario: Name and brand in one search find that product
    Given catalogue products "Queso fresco batido 0%" from "Hacendado" and from "Pastoret"
    When I search the app for "queso batido hacendado"
    Then the app finds only "Queso fresco batido 0%" from "Hacendado"

  Scenario: The supermarket finds its own brand
    Given catalogue products "Queso fresco batido 0%" from "Hacendado" and from "Pastoret"
    When I search the app for "queso fresco mercadona"
    Then the app finds only "Queso fresco batido 0%" from "Hacendado"

  Scenario: A product says which supermarket sells it, and how Fitit knows
    Given catalogue products "Queso fresco batido 0%" from "Hacendado" and from "Pastoret"
    When the chat searches foods for "queso fresco"
    Then the "Hacendado" one is sold at "Mercadona", known by its brand
    And the "Pastoret" one is sold at no supermarket in particular

  Scenario: A supermarket written on a product is found by it
    Given a food of mine "Yogur natural" from "Danone" sold at "Eroski"
    When I search the app for "yogur eroski"
    Then the app finds only "Yogur natural" from "Danone"
    And the app says "Yogur natural" is sold at "Eroski", as written

  Scenario: A plural finds the singular
    Given a food of mine "Yogur natural" from "Danone" sold at "Eroski"
    When I search the app for "yogures"
    Then the app finds only "Yogur natural" from "Danone"

  Scenario Outline: The barcode finds that product, however it is written
    Given a catalogue product "Yogur natural" from "Hacendado" with barcode "8480000123456"
    And a catalogue product "Yogur natural" from "Pastoret" with barcode "8410000999990"
    When the chat searches foods for "<written>"
    Then it finds only the "Hacendado" one, matched by its barcode

    Examples:
      | written        |
      | 8480000123456  |
      | 08480000123456 |

  Scenario: Search says how each food matched
    Given a catalogue food "Arroz" with 350 kcal per 100 g
    And a catalogue food "Arroz integral" with 360 kcal per 100 g
    When the chat searches foods for "arroz"
    Then "Arroz" matched by its name
    And "Arroz integral" matched only partly

  # --- Variants and duplicates -------------------------------------------------------

  Scenario: Two variants of one product are two products
    Given catalogue products "Yogur griego" from "Hacendado" in the variants "natural" and "con fresa", with the same figures
    When the chat searches foods for "yogur griego"
    Then it finds 2 foods, the variants "natural" and "con fresa"

  Scenario: The same product twice in the catalogue is still listed once
    Given the catalogue has "Yogur griego" from "Hacendado" twice, under two barcodes, with the same figures
    When the chat searches foods for "yogur griego"
    Then it finds 1 food, from "Hacendado"

  Scenario: The chat can create another variant of a product I have
    Given writing is granted to client "claude"
    And a food of mine "Yogur griego" from "Hacendado" in the variant "natural"
    When the chat creates "Yogur griego" from "Hacendado" in the variant "con fresa" with 110 kcal per 100 g from "product label", confirmed by me
    Then the chat gets the new food's id, not provisional

  Scenario: The same variant is not created twice
    Given writing is granted to client "claude"
    And a food of mine "Yogur griego" from "Hacendado" in the variant "natural"
    When the chat creates "Yogur griego" from "Hacendado" in the variant "natural" with 110 kcal per 100 g from "product label", confirmed by me
    Then the chat is told it already exists, with its food id

  # Decidido el 2026-12-08: la app, como el chat. Mismo nombre, marca, variante
  # y estado que otro tuyo es el mismo producto; se dice cuál es, con su id.
  Scenario: The app does not create the same product twice
    Given a food of mine "Yogur griego" from "Hacendado" in the variant "natural"
    When I create "Yogur griego" in the app from "Hacendado" in the variant "natural"
    Then the app says I already have "Yogur griego", with its id
    And I have 1 food called "Yogur griego"

  Scenario: The app creates another variant of a product I have
    Given a food of mine "Yogur griego" from "Hacendado" in the variant "natural"
    When I create "Yogur griego" in the app from "Hacendado" in the variant "con fresa"
    Then the app creates it
    And I have 2 foods called "Yogur griego"

  Scenario: A product in the shared catalogue can still be mine too
    Given a catalogue product "Yogur griego" from "Hacendado"
    When I create "Yogur griego" in the app from "Hacendado" in the variant "natural"
    Then the app creates it

  Scenario: A barcode with another padding is the same barcode
    Given a food "Yogur natural" with 61 kcal per 100 g and barcode "8480000123456"
    When I create "Otro yogur" in the app with barcode "08480000123456"
    Then the app says that barcode is already "Yogur natural"

  # --- Resolving a barcode -------------------------------------------------------------

  Scenario: A barcode I have resolves to my food, however it is written, without asking Open Food Facts
    Given a food "Yogur natural" with 61 kcal per 100 g and barcode "8480000123456"
    When the chat looks up barcode "08480000123456"
    Then the chat gets "Yogur natural" with its food id
    And the barcode was resolved from "mine"
    And Open Food Facts was not asked

  Scenario: A barcode in the catalogue resolves to it, and says so
    Given a catalogue product "Yogur natural" from "Hacendado" with barcode "8480000123456"
    When the chat looks up barcode "8480000123456"
    Then the chat gets "Yogur natural" with its food id
    And the barcode was resolved from "catalogue"

  Scenario: A barcode Fitit does not have says where it was resolved
    Given Open Food Facts knows "8480000123456" as "Yogur natural" by "Hacendado" with 61 kcal per 100 g
    When the chat looks up barcode "8480000123456"
    Then the barcode was resolved from "open_food_facts"

  Scenario: A barcode nobody knows says so
    Given Open Food Facts does not know "8480000999999"
    When the chat looks up barcode "8480000999999"
    Then the barcode was resolved from "unknown"

  Scenario: The app's scanner resolves the same way
    Given a food "Yogur natural" with 61 kcal per 100 g and barcode "8480000123456"
    When I scan "08480000123456" in the app
    Then the scanner gives "Yogur natural", resolved from "mine"

  # --- Fresh chicken is not a cold cut ---------------------------------------------------

  Scenario: Chicken is not logged as a cold cut, even the only one from my supermarket
    Given writing is granted to client "claude"
    And I shop at "Mercadona"
    And a catalogue food "Pollo, pechuga, sin piel, cruda" with 110 kcal per 100 g
    And a catalogue product "Fiambre de pechuga de pollo" from "Hacendado"
    When the chat logs 200 g of "pechuga de pollo"
    Then nothing is logged and "pechuga de pollo" comes back as ambiguous
    And its candidates are "Pollo, pechuga, sin piel, cruda" in state "raw" and "Fiambre de pechuga de pollo" in state "cold_cut"

  Scenario: My supermarket's chicken is not swapped for its cold cut
    Given writing is granted to client "claude"
    And a catalogue product "Fiambre de pechuga de pollo" from "Hacendado"
    When the chat logs 200 g of "pollo" of the brand "Mercadona"
    Then nothing is logged and "pollo" comes back as ambiguous
    And its candidates are "Fiambre de pechuga de pollo" in state "cold_cut"

  Scenario: Between my supermarket's fresh chicken and its cold cut, chicken is the fresh one
    Given writing is granted to client "claude"
    And I shop at "Mercadona"
    And a catalogue product "Pechuga de pollo troceada" from "Hacendado"
    And a catalogue product "Fiambre de pechuga de pollo" from "Hacendado"
    When the chat logs 200 g of "pechuga de pollo"
    Then the diary has 200 g of "Pechuga de pollo troceada"

  Scenario: Asking for the cold cut gets the cold cut
    Given writing is granted to client "claude"
    And I shop at "Mercadona"
    And a catalogue product "Pechuga de pollo troceada" from "Hacendado"
    And a catalogue product "Fiambre de pechuga de pollo" from "Hacendado"
    When the chat logs 100 g of "fiambre de pollo"
    Then the diary has 100 g of "Fiambre de pechuga de pollo"

  Scenario: A state written on a product counts even if its name does not say it
    Given writing is granted to client "claude"
    And a catalogue product "Pechuga de pavo 92%" from "Hacendado" in state "cold_cut"
    When the chat logs 100 g of "pechuga de pavo"
    Then nothing is logged and "pechuga de pavo" comes back as ambiguous

  # --- Saying the identity --------------------------------------------------------------

  Scenario: The app keeps what I say about a product's identity
    When I create "Pechuga de pavo" in the app from "Hacendado", made by "Embutidos Ejemplo", variant "finas lonchas", state "cold_cut"
    Then the app says "Pechuga de pavo" is a product made by "Embutidos Ejemplo", variant "finas lonchas", in state "cold_cut" as written

  Scenario: A habit still decides, whatever the brand tie-break
    Given writing is granted to client "claude"
    And a food of mine "Fiambre de pechuga de pollo" that I usually log as 60 g
    And a catalogue product "Pechuga de pollo troceada" from "Hacendado"
    When the chat logs 60 g of "pechuga de pollo"
    Then the diary has 60 g of "Fiambre de pechuga de pollo"
