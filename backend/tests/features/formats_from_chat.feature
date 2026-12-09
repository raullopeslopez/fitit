Feature: The chat enriches the formats of a food I already have (#417)
  A food of mine may have no format ("bolitas de pollo" with packages: []), so
  "un tercio de bolsa" comes back pending. The chat finds the format on the label
  or the product page, shows it to me and, with my OK, saves it with correct_food
  on the same food: never a second food. Formats are added, updated by id,
  removed by id or replaced only when said so; leaving them out changes nothing.
  A format-only change does not touch the figures, does not review a provisional
  food and redoes no entry. The declared weight of one unit is kept apart from
  the average the package gives. All data here is synthetic
  (docs/formatos-comerciales.md §8).

  Background:
    Given my chat account is linked to my Fitit diary
    And the chat calls as client "claude"
    And reading is granted to client "claude"
    And writing is granted to client "claude"

  # --- Enriquecer un alimento sin formato ----------------------------------------

  Scenario: A 360 g bag of 12 units is saved on the food I have, figures untouched
    Given my food "Bolitas de pollo" with no format
    When the chat adds to "Bolitas de pollo" a 360 g "bolsa" of 12 units from "label", confirmed, read on "etiqueta de la bolsa"
    Then the correction shows no format before and a 360 g format of 12 units after
    And "Bolitas de pollo" keeps its id and its figures
    And "Bolitas de pollo" has 1 format
    When the chat searches for "Bolitas de pollo"
    Then the found format is 360 g, 12 units, from "label", confirmed, read on "etiqueta de la bolsa"
    And the found format averages 30 g a unit and declares none
    When the chat previews 0.5 "bolsa" of "Bolitas de pollo"
    Then the preview line is 180 g from a 360 g package, net, from "label", not estimated
    When the chat previews 2 pieces of "Bolitas de pollo"
    Then the preview line is 60 g from a 360 g package, net, from "label", not estimated
    When the chat logs the previewed line
    Then the logged line is the previewed line

  Scenario: A declared unit weight wins over the average and says so
    Given my food "Bolitas de pollo" with no format
    When the chat adds to "Bolitas de pollo" a 360 g "bolsa" of 12 units of 28 g each from "label"
    And the chat previews 2 pieces of "Bolitas de pollo"
    Then the preview line is 56 g by a declared unit of 28 g

  Scenario: A format-only change does not review a provisional food nor redo its entries
    Given my provisional food "Bolitas de pollo" logged once as 100 g
    When the chat adds to "Bolitas de pollo" a 360 g "bolsa" of 12 units from "label"
    Then no entry was redone
    And "Bolitas de pollo" is still provisional
    And the entry of "Bolitas de pollo" still has its figures

  Scenario: What I logged with a reviewed food keeps its figures
    Given my food "Bolitas de pollo" with no format, logged once as 100 g
    When the chat adds to "Bolitas de pollo" a 360 g "bolsa" of 12 units from "label"
    Then no entry was redone
    And the entry of "Bolitas de pollo" still has its figures

  # --- Añadir, actualizar, quitar, sustituir ---------------------------------------

  Scenario: Updating one format keeps the others
    Given my food "Garbanzos cocidos" sold in packages of 360 g and 720 g
    When the chat updates the 360 g format of "Garbanzos cocidos" to 3 units
    Then "Garbanzos cocidos" has formats of 360 g with 3 units and 720 g
    And the format ids of "Garbanzos cocidos" did not change

  Scenario: Leaving the formats out changes none of them
    Given my food "Garbanzos cocidos" sold in packages of 360 g and 720 g
    When the chat corrects the name of "Garbanzos cocidos" to "Garbanzos cocidos lavados"
    Then "Garbanzos cocidos lavados" has formats of 360 g and 720 g

  Scenario: A format is removed only by its id
    Given my food "Garbanzos cocidos" sold in packages of 360 g and 720 g
    When the chat removes the 720 g format of "Garbanzos cocidos"
    Then "Garbanzos cocidos" has formats of 360 g

  Scenario: Replacing the formats is said explicitly
    Given my food "Garbanzos cocidos" sold in packages of 360 g and 720 g
    When the chat replaces the formats of "Garbanzos cocidos" with a 500 g one from "brand"
    Then "Garbanzos cocidos" has formats of 500 g

  Scenario: Adding a format it already has updates it instead of doubling it
    Given my food "Bolitas de pollo" with no format
    When the chat adds to "Bolitas de pollo" a 360 g "bolsa" of 12 units from "label"
    And the chat adds to "Bolitas de pollo" a 360 g "bolsa" of 12 units from "label", confirmed, read on "etiqueta"
    Then "Bolitas de pollo" has 1 format
    And the only format of "Bolitas de pollo" is confirmed

  Scenario: Repeating the same request changes nothing more
    Given my food "Bolitas de pollo" with no format
    When the chat sends twice the same request adding a 360 g "bolsa" to "Bolitas de pollo"
    Then "Bolitas de pollo" has 1 format
    And "Bolitas de pollo" has 1 change in its history

  Scenario: A legacy package is kept when a format is added
    Given my food "Garbanzos cocidos" with only its package of 400 g
    When the chat adds to "Garbanzos cocidos" a 200 g "bolsa" of 2 units from "label"
    Then "Garbanzos cocidos" has formats of 400 g and 200 g with 2 units

  # --- Trazabilidad ------------------------------------------------------------------

  Scenario: The change is in the food's history, from the chat
    Given my food "Bolitas de pollo" with no format
    When the chat adds to "Bolitas de pollo" a 360 g "bolsa" of 12 units from "label"
    Then the last change of "Bolitas de pollo" is a chat correction of its formats

  # --- Lo que se rechaza -------------------------------------------------------------

  Scenario: The shared catalogue keeps its formats
    Given a catalogue food "Garbanzo cocido" with 164 kcal per 100 g
    When the chat adds to catalogue "Garbanzo cocido" a 400 g "bote" from "label"
    Then the call is refused mentioning "shared catalogue"

  Scenario Outline: An inconsistent format change is refused and writes nothing
    Given my food "Garbanzos cocidos" sold in packages of 360 g and 720 g
    When the chat sends to "Garbanzos cocidos" the format change <change>
    Then the call is refused mentioning "<why>"
    And "Garbanzos cocidos" has formats of 360 g and 720 g

    Examples:
      | change                                                                   | why                    |
      | {"packages": [{"net_quantity": 200, "net_unit": "g", "drained_grams": 300, "source": "label"}]} | drained weight         |
      | {"packages": [{"net_quantity": 200, "net_unit": "g"}]}                    | source                 |
      | {"packages": [{"net_quantity": 360, "net_unit": "g", "units": 12, "unit_grams": 40, "source": "label"}]} | units                  |
      | {"packages": [{"id": 999999, "units": 3}]}                                | not a format           |
      | {"remove_package_ids": [999999]}                                          | not a format           |
      | {"package_basis": "drained"}                                              | drained weight         |
      | {"replace_packages": true}                                                | replace_packages       |
      | {"packages": [{"id": 0, "units": 3}], "remove_package_ids": [0]} | not both               |

  Scenario: Two formats it could mean are a question, not a choice
    Given my food "Garbanzos cocidos" sold in a 360 g "bote" and a 360 g "tarro"
    When the chat adds to "Garbanzos cocidos" a 360 g "bolsa" of 2 units from "label"
    Then the call is refused mentioning "id"
