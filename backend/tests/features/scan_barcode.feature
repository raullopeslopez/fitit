Feature: Scan a barcode
  A barcode names a product better than any photo and better than any name I
  could type, and asking about one costs no key, no quota and no model. That is
  the whole point: the camera reading a label is the expensive door, so the
  scanner exists to leave it for what Open Food Facts cannot answer — own-brand
  with no entry, the bakery, loose weight.

  Scenario: A product I already have asks nobody
    Given I already have "Yogur natural" with the barcode "8410128750121"
    When I scan "8410128750121"
    Then it hands me back "Yogur natural" straight away
    And Open Food Facts is never asked

  Scenario: A product Open Food Facts knows becomes a proposal
    Given Open Food Facts knows "8410128750121" as "Yogur natural" of "Hacendado"
    When I scan "8410128750121"
    Then the form comes back holding "Yogur natural" of "Hacendado"
    And it proposes 61 kcal per 100 g
    And the catalogue still does not have "Yogur natural"

  Scenario: Figures per serving are refused rather than rescaled
    Given Open Food Facts has "8410128750121" with its figures per serving
    When I scan "8410128750121"
    Then nothing is proposed
    And it says the entry could not be used because "por ración"

  Scenario: An entry with no calories is not worth having
    Given Open Food Facts has "8410128750121" with no calories on it
    When I scan "8410128750121"
    Then nothing is proposed
    And it says the entry could not be used because "sin kcal"

  Scenario: A nutrient Open Food Facts does not carry stays unknown
    Given Open Food Facts knows "8410128750121" but carries no fibre for it
    When I scan "8410128750121"
    Then the proposed fibre is unknown, not zero
    And it proposes 61 kcal per 100 g

  Scenario: A code nobody knows leaves me typing, with the code kept
    Given Open Food Facts has never heard of "8410128750121"
    When I scan "8410128750121"
    Then nothing is proposed
    And it says the code is unknown
    And it gives me back the code so the food I type keeps it

  Scenario: With no signal the scan is not a dead end
    Given Open Food Facts cannot be reached
    When I scan "8410128750121"
    Then nothing is proposed
    And it says it could not ask

  Scenario: Something that is not a barcode is refused before anyone is asked
    When I scan "pollo"
    Then the app refuses it as malformed

  # El catálogo del súper (docs/catalogo-supermercado.md): un producto
  # importado de Open Food Facts ya está en la base, así que escanearlo es lo
  # mismo que escanear uno tuyo — nadie sale a la red.
  Scenario: A product in the shared catalogue asks nobody
    Given the catalogue has "Queso fresco batido 0%" with the barcode "8480000510716"
    When I scan "8480000510716"
    Then it hands me back "Queso fresco batido 0%" straight away
    And Open Food Facts is never asked

  Scenario: My own food wins over the catalogue's with the same code
    Given the catalogue has "Queso fresco batido 0%" with the barcode "8480000510716"
    And I already have "Mi queso batido" with the barcode "8480000510716"
    When I scan "8480000510716"
    Then it hands me back "Mi queso batido" straight away

  Scenario: Searching does not show the same product twice
    Given the catalogue has "Queso fresco batido 0%" with the barcode "8480000510716"
    And I already have "Queso fresco batido mío" with the barcode "8480000510716"
    When I search for "queso fresco batido"
    Then only one result carries the barcode "8480000510716"
    And that result is "Queso fresco batido mío"

  # El mismo producto en dos envases (brik y pack) son dos códigos, y los dos
  # tienen que poder escanearse; en la búsqueda, son uno.
  Scenario: The same catalogue product in two packs shows once in search
    Given the catalogue has "Leche entera" with the barcode "8480000101143"
    And the catalogue has "Leche entera" with the barcode "8480000101150"
    When I search for "leche entera"
    Then "Leche entera" appears once

  # 2026-12-06: el import de Open Food Facts trae el mismo producto con cifras
  # que sólo difieren en el redondeo (133 kcal de la etiqueta contra 132,69
  # recalculadas de una ración). En producción eran 237 grupos. Al buscar son
  # uno, y sale el más completo: menos cifras desconocidas y con su envase. Los
  # dos códigos siguen escaneándose. Recetas distintas con el mismo nombre (179
  # contra 134 kcal) no son el mismo producto y salen las dos.
  Scenario: The same catalogue product with rounding differences shows once, the most complete
    Given the catalogue has "Pollo al natural" with the barcode "0054005600260", 132.69 kcal, 30.77 g of protein and unknown carbs
    And the catalogue has "Pollo al natural" with the barcode "8480000706355", 133 kcal, 30 g of protein, 0 g of carbs and a package of 240 g
    When I search for "pollo al natural"
    Then "Pollo al natural" appears once
    And the "Pollo al natural" shown carries the barcode "8480000706355"

  Scenario: Two recipes with the same name are not the same product
    Given the catalogue has "Pollo con almendras" with the barcode "8480000045409", 179 kcal, 8.9 g of protein, 19 g of carbs and a package of 280 g
    And the catalogue has "Pollo con almendras" with the barcode "8480000046437", 134 kcal, 7.9 g of protein, 14 g of carbs and a package of 280 g
    When I search for "pollo con almendras"
    Then "Pollo con almendras" appears twice

  Scenario: The one hidden in search can still be scanned
    Given the catalogue has "Pollo al natural" with the barcode "0054005600260", 132.69 kcal, 30.77 g of protein and unknown carbs
    And the catalogue has "Pollo al natural" with the barcode "8480000706355", 133 kcal, 30 g of protein, 0 g of carbs and a package of 240 g
    When I scan "0054005600260"
    Then it hands me back "Pollo al natural" straight away

  # 2026-12-06: de dónde salen las cifras (`source_kind`). Desde la app sólo
  # caben dos respuestas: las puso Open Food Facts al escanear, o se leyeron de
  # la etiqueta. «La web de la marca» o «la del súper» las trae un chat, no un
  # formulario. Corregir las cifras a mano deja de ser cualquiera de las dos.
  Scenario: A product saved from its barcode says its figures are Open Food Facts'
    When I save "Yogur natural" with figures that came from "off"
    Then "Yogur natural" says its figures came from "off"

  Scenario: A food typed by hand says nothing about where its figures came from
    When I save "Yogur natural" with figures that came from nowhere in particular
    Then "Yogur natural" does not say where its figures came from

  Scenario: The app cannot claim a source only a chat has
    When I save "Yogur natural" with figures that came from "brand"
    Then the food is refused as invalid

  Scenario: Correcting the figures by hand forgets where they came from
    Given I saved "Yogur natural" with figures that came from "off"
    When I correct "Yogur natural" to 70 kcal per 100 g
    Then "Yogur natural" does not say where its figures came from

  Scenario: Saving the same figures again keeps where they came from
    Given I saved "Yogur natural" with figures that came from "off"
    When I correct "Yogur natural" to 61 kcal per 100 g
    Then "Yogur natural" says its figures came from "off"

  Scenario: Renaming a food keeps where its figures came from
    Given I saved "Yogur natural" with figures that came from "off"
    When I rename "Yogur natural" to "Yogur natural entero"
    Then "Yogur natural entero" says its figures came from "off"
