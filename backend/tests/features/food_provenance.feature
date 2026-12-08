Feature: Where a food's figures come from, and how a food is corrected (#412)
  Every food says where its figures per 100 g come from (`provenance`): the
  kind of source, a reference someone can check, whether they are per 100 g or
  per 100 ml, whether a person reviewed them and when. The app and the chat read
  the same answer. Only a published composition table (CIQUAL) is official:
  Open Food Facts, a label, a website, the user's typing and a chat never are.
  A row written before any of this existed says nothing, and reads as unknown.

  Correcting a food is explicit and goes through one domain function for the
  app and the chat: the figures must be possible, an unknown nutrient stays
  unknown, a correction never makes a duplicate of another of my products,
  and it applies to what I log next, not to what is already in the diary
  (except a provisional food, CLAUDE.md). Every creation, correction and
  confirmation leaves a change in the food's history: when, from where, what
  changed and from which source. The shared catalogue cannot be corrected, and
  my foods and their history are mine alone (docs/trazabilidad-catalogo.md).

  Background:
    Given my chat account is linked to my Fitit diary
    And the chat calls as client "claude"
    And reading is granted to client "claude"

  # --- Reading where the figures come from -------------------------------------------

  Scenario: A CIQUAL food is official, per 100 g, and says its code
    Given a CIQUAL food "Lentejas cocidas" with code "20503" and 116 kcal per 100 g
    When I read "Lentejas cocidas" in the app
    Then its figures come from "ciqual", referenced as "CIQUAL 20503", per "100g"
    And its review state is "catalogue" and it is official
    When the chat searches foods for "lentejas"
    Then the chat finds "Lentejas cocidas" from "ciqual", review "catalogue", official

  Scenario: An Open Food Facts catalogue product is not official
    Given a catalogue product "Yogur natural" from "Hacendado" with barcode "8480000123456"
    When I read "Yogur natural" in the app
    Then its figures come from "open_food_facts", referenced as "Open Food Facts, EAN 8480000123456", per "unknown"
    And its review state is "catalogue" and it is not official

  Scenario: A food the chat created from the label with my OK is verified by me, not official
    Given writing is granted to client "claude"
    When the chat creates "Queso batido" with 46 kcal per 100 g from "product label" of kind "label"
    And I read "Queso batido" in the app
    Then its figures come from "label", referenced as "product label", per "unknown"
    And its review state is "verified" by "user" today and it is not official
    When the chat searches foods for "queso batido"
    Then the chat finds "Queso batido" from "label", review "verified", not official

  Scenario: A provisional food says so, with no review date
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    When I read "Queso batido" in the app
    Then its review state is "provisional" with no date and it is not official

  Scenario: A drink created by its barcode says its figures are per 100 ml, identified by the barcode
    Given writing is granted to client "claude"
    And Open Food Facts knows "8480000654321" as the drink "Bebida de avena" by "Hacendado" with 42 kcal per 100 ml
    When the chat creates "Bebida de avena" with barcode "8480000654321"
    And I read "Bebida de avena" in the app
    Then its figures come from "open_food_facts", referenced as "Open Food Facts, EAN 8480000654321", per "100ml"
    And its review state is "verified" by "barcode" today and it is not official

  Scenario: A food I type in the app is mine, verified by me
    Given a food "Pan de pueblo" with 250 kcal per 100 g
    When I read "Pan de pueblo" in the app
    Then its figures come from "user", referenced as "nothing", per "unknown"
    And its review state is "verified" by "user" today and it is not official

  Scenario: A food stored before provenance existed reads as unknown, never as verified
    Given a food of mine "Croquetas" stored before provenance existed, from a chat with source "https://example.test/croquetas"
    When I read "Croquetas" in the app
    Then its figures come from "unknown", referenced as "https://example.test/croquetas", per "unknown"
    And its review state is "unverified" with no date and it is not official

  Scenario: The Open Food Facts proposal for a barcode says where it comes from
    Given Open Food Facts knows "8480000123456" as "Yogur natural" by "Hacendado" with 61 kcal per 100 g
    When the chat looks up barcode "8480000123456"
    Then the proposal comes from "open_food_facts", referenced as "Open Food Facts, EAN 8480000123456", per "100g", not official
    When I scan "8480000123456" in the app, which asks Open Food Facts
    Then the app's proposal comes from "open_food_facts", per "100g", not official

  Scenario: The preview says where each line's figures come from
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    When the chat previews 200 g of "Queso batido"
    Then the preview line for "Queso batido" comes from "label", review "provisional", not official

  # --- Correcting: coherent, explicit, without duplicates ------------------------------

  Scenario: The chat corrects a food's identity through the same door as the app
    Given writing is granted to client "claude"
    And a food of mine "Pechuga de pollo" from "Granja Ficticia" in the variant "entera"
    When the chat corrects "Pechuga de pollo" to the variant "en lonchas", state "cold_cut", made by "Industrias Ficticias", sold at "Súper Ficticio"
    Then the app says "Pechuga de pollo" is a product made by "Industrias Ficticias", variant "en lonchas", in state "cold_cut" as written
    And the app says "Pechuga de pollo" is sold at "Súper Ficticio", as written in the food

  Scenario: Correcting a food into another product I already have is refused, in the app and in the chat
    Given writing is granted to client "claude"
    And a food of mine "Yogur natural" from "Granja Ficticia" in the variant "natural"
    And a food of mine "Yogur" from "Granja Ficticia" in the variant "natural"
    When I rename "Yogur" to "Yogur natural" in the app
    Then the app says that product is already "Yogur natural"
    When the chat renames "Yogur" to "Yogur natural" expecting a refusal
    Then the chat is told "Yogur natural" already exists, with its food id

  Scenario: Another variant of the same name and brand is not a duplicate
    Given a food of mine "Yogur natural" from "Granja Ficticia" in the variant "natural"
    And a food of mine "Yogur" from "Granja Ficticia" in the variant "con fresa"
    When I rename "Yogur" to "Yogur natural" in the app
    Then the app accepts the correction

  Scenario: Figures that cannot fit in 100 g are refused, in the app and in the chat
    Given writing is granted to client "claude"
    And a food "Garbanzos cocidos" with 120 kcal per 100 g
    When I create "Garbanzos imposibles" in the app with 60 g protein, 30 g fat and 40 g carbs per 100 g
    Then the app refuses figures that add up to more than 100 g
    When I correct "Garbanzos cocidos" in the app to 60 g protein, 30 g fat and 40 g carbs per 100 g
    Then the app refuses figures that add up to more than 100 g
    And in the app "Garbanzos cocidos" has 120 kcal
    When the chat corrects "Garbanzos cocidos" to 650 kcal, 60 g protein, 30 g fat and 40 g carbs per 100 g from "product label"
    Then the chat is told the figures add up to more than 100 g

  Scenario: Correcting some figures keeps an unknown nutrient unknown
    Given a food "Garbanzos cocidos" with 120 kcal per 100 g
    When I correct "Garbanzos cocidos" in the app to 7 g protein, 2 g fat and 16 g carbs per 100 g
    Then in the app "Garbanzos cocidos" has no fibre figure, not zero

  Scenario: The app keeps figures that do not add up when I save them, and says so
    When I create "Bizcocho" in the app with 460 kcal, 8 g protein, 0.2 g fat and 3.4 g carbs per 100 g
    Then the app accepts it, saying 460 kcal do not match the macros

  Scenario: A correction applies to what I log next, not to what is logged
    Given a food "Pollo fresco" with 110 kcal per 100 g
    And I logged 200 g of "Pollo fresco" in the app
    When I set the kcal of "Pollo fresco" to 120 in the app
    And I log 200 g of "Pollo fresco" in the app again
    Then the diary has "Pollo fresco" at 220 kcal and at 240 kcal

  # Decidido por el usuario el 2026-12-08 (deshace una parte de #412): teclear
  # encima de las cifras olvida la clase de fuente, pero la nota se queda como
  # estaba. Las cifras son tuyas: la nota no las firma, ni como oficial ni como
  # verificada por la fuente.
  Scenario: Typing over the figures keeps the source note, without crediting it with my numbers
    Given writing is granted to client "claude"
    When the chat creates "Queso batido" with 46 kcal per 100 g from "product label" of kind "label"
    And I set the kcal of "Queso batido" to 60 in the app
    And I read "Queso batido" in the app
    Then its figures come from "user", referenced as "nothing", per "unknown"
    And its review state is "verified" by "user" today and it is not official
    And its source note is still "product label", with no kind of source
    When the chat searches foods for "queso batido"
    Then the chat finds "Queso batido" from "user", review "verified", not official

  # --- Auditable, protected, isolated --------------------------------------------------

  Scenario: Every change to a food leaves a trace: when, from where, what and from which source
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    When I confirm "Queso batido" in the app
    And the chat corrects "Queso batido" to 60 kcal per 100 g from "product label"
    And I set the kcal of "Queso batido" to 62 in the app
    Then the history of "Queso batido" has 4 changes
    And change 1 is a "create" from the "chat" with kcal from none to 46
    And change 2 is a "confirm" from the "app" that took it out of review
    And change 3 is a "correct" from the "chat" with kcal from 46 to 60, source "product label"
    And change 4 is a "correct" from the "app" with kcal from 60 to 62, source "product label"

  Scenario: The shared catalogue has no history to show and cannot be corrected in the app
    Given a CIQUAL food "Lentejas cocidas" with code "20503" and 116 kcal per 100 g
    When I set the kcal of "Lentejas cocidas" to 120 in the app expecting a refusal
    Then the app refuses to correct the shared catalogue
    And the history of "Lentejas cocidas" has 0 changes
