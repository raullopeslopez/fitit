Feature: Commercial formats: half a package, a can, one yogurt of the pack (#413)
  A product is sold in formats: a net quantity in grams or millilitres, sometimes
  a drained weight, sometimes several units. "Medio bote" of an identified
  package is a fraction of its weight, and the line says it came from the
  package (quantity source "package") and from which source. Net and drained are
  never mixed: the drained weight only counts when the food's figures are per
  drained product. When the formats differ, or nobody knows them, the line comes
  back pending with the formats to choose from instead of a guessed weight.
  Previewing writes nothing, and logging the previewed line logs the same.
  The formats belong to the food; my house measures are another thing.
  All data here is synthetic (docs/formatos-comerciales.md).

  Background:
    Given my chat account is linked to my Fitit diary
    And the chat calls as client "claude"
    And reading is granted to client "claude"
    And writing is granted to client "claude"

  # --- V11: medio envase identificado -------------------------------------------

  Scenario: Half an identified 360 g package is 180 g, from the package
    Given my food "Garbanzos cocidos" sold in a 360 g package according to "off"
    When the chat previews 0.5 "envase" of "Garbanzos cocidos"
    Then the preview line is 180 g from a 360 g package, net, from "off", not estimated
    And the preview wrote nothing
    When the chat logs the previewed line
    Then the last entry is 180 g with its quantity from the package, not estimated
    And the logged line is the previewed line
    And no measure of mine was kept for "Garbanzos cocidos"

  Scenario: A package nobody sourced gives a weight whose certainty is unknown
    Given my food "Garbanzos cocidos" with only its package of 360 g
    When the chat previews 0.5 "bote" of "Garbanzos cocidos"
    Then the preview line is 180 g from a 360 g package, net, from nobody, certainty unknown

  Scenario: Units of a pack are a share of the package
    Given my food "Yogur natural" sold in a pack of 4 units, 500 g, according to "label"
    When the chat previews 2 pieces of "Yogur natural"
    Then the preview line is 250 g from a 500 g package, net, from "label", not estimated

  # --- V12: neto frente a escurrido ---------------------------------------------

  Scenario Outline: Half a jar uses the weight the figures are per
    Given my food "Garbanzos cocidos" sold in a jar of 400 g, 240 g drained, with figures per <basis> product
    When the chat previews 0.5 "bote" of "Garbanzos cocidos"
    Then the preview line is <grams> g from a <per> g package, <basis>, from "label", not estimated

    Examples:
      | basis   | grams | per |
      | drained | 120   | 240 |
      | net     | 200   | 400 |

  Scenario: A drained weight with figures nobody said are per what is pending
    Given my food "Garbanzos cocidos" sold in a jar of 400 g, 240 g drained, with figures per unknown product
    When the chat previews 0.5 "bote" of "Garbanzos cocidos"
    Then "Garbanzos cocidos" comes back pending because "unknown_basis"
    And the preview wrote nothing

  Scenario: A can in millilitres is not turned into grams
    Given my food "Refresco de cola" sold in a 330 ml can according to "off"
    When the chat previews 1 "lata" of "Refresco de cola"
    Then "Refresco de cola" comes back pending because "volume"

  # --- V13: formatos distintos o desconocidos ------------------------------------

  Scenario: Two formats that weigh differently are pending with both, and choosing one logs it
    Given my food "Garbanzos cocidos" sold in packages of 360 g and 570 g
    When the chat previews 0.5 "bote" of "Garbanzos cocidos"
    Then "Garbanzos cocidos" comes back pending because "formats_differ" with packages of 360 g and 570 g
    When the chat logs 0.5 "bote" of "Garbanzos cocidos" in its 570 g package
    Then the last entry is 285 g with its quantity from the package, certainty unknown

  Scenario: A package nobody knows is pending, and the chat's estimate is not kept as a measure
    Given a food "Atún en aceite" with 190 kcal per 100 g
    When the chat logs 1 "lata" of "Atún en aceite", estimating 80 g each
    Then "Atún en aceite" comes back pending because "no_format"
    And nothing is logged
    And no measure of mine was kept for "Atún en aceite"

  Scenario: My own measure named like a package still counts when the food has no format
    Given a food "Atún en aceite" with 190 kcal per 100 g
    And the chat corrected my "lata" of "Atún en aceite" to 60 g
    When the chat previews 1 "lata" of "Atún en aceite"
    Then the preview has 60 g of "Atún en aceite", not estimated

  # --- Lo que ve el chat ------------------------------------------------------------

  Scenario: Searching shows the formats and what the figures are per
    Given my food "Garbanzos cocidos" sold in a jar of 400 g, 240 g drained, with figures per drained product
    When the chat searches foods for "garbanzos cocidos"
    Then the found "Garbanzos cocidos" is sold in a 400 g package, 240 g drained, figures per drained

  Scenario: A food the chat creates from the label keeps its drained weight and units
    When the chat creates "Sardinas en aceite" from the label, 120 g with 84 g drained in 3 units, figures per drained
    Then in the app "Sardinas en aceite" has a 120 g package, 84 g drained, 3 units, from "label", confirmed

  Scenario: Open Food Facts' quantity with a drained weight becomes the format
    Given Open Food Facts knows "8480000123456" as "Garbanzos cocidos" by "Súper Ficticio" with 120 kcal per 100 g
    And Open Food Facts says "8480000123456" comes in "400 g (peso escurrido 240 g)"
    When the chat creates "Garbanzos cocidos" with barcode "8480000123456"
    Then in the app "Garbanzos cocidos" has a 400 g package, 240 g drained, no units, from "off", not confirmed
