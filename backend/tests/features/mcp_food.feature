Feature: Food from any AI chat (MCP)
  A chat connected to /mcp reads my food day, finds my foods, logs what I tell
  it, adds a food I lack (provisional, with its source) and takes back what it
  logged. The model understands and decides; Fitit
  matches, weighs and keeps its rules (docs/mcp-diseno.md). When Fitit cannot
  do what was asked, the chat leaves a note so the app can get better.

  A chat is one client (the token's client_id) acting for one linked account.
  It needs a grant for that very client: "read" to read the diary and leave
  notes, "write" to also log and undo what it logged. The grant is the consent
  the server can check: an authorization given in Neon for an older text does
  not show in the token, so a client without a grant sees nothing.

  Background:
    Given my chat account is linked to my Fitit diary
    And the chat calls as client "claude"
    And reading is granted to client "claude"

  # --- Reading ---------------------------------------------------------------

  Scenario: The day comes with every entry and what it adds up to
    Given a food "Leche" with 49 kcal and 3.3 g of protein per 100 g
    And I logged 200 g of "Leche" for breakfast today in the app
    When the chat reads today
    Then it gets 1 entry: 200 g of "Leche" for breakfast, 98 kcal, with its id
    And the day totals 98 kcal and 6.6 g of protein, status "complete"

  Scenario: A day with something unmeasured does not pretend to know the total
    Given a food "Piquillos de mi madre" with no kcal on record
    And I logged 150 g of "Piquillos de mi madre" today in the app
    When the chat reads today
    Then the day's kcal is unknown, not zero, status "incomplete"

  Scenario: Reading the diary freezes nothing
    Given my kcal target is 2000 and today's target has not been frozen yet
    When the chat reads today
    Then the day's target is 2000 kcal
    And no daily target has been stored

  Scenario Outline: A client without a grant sees nothing, even if it was authorized before
    Given a food "Leche" with 49 kcal per 100 g
    When the chat <does> as client "old-chat"
    Then the chat is told reading is not granted to client "old-chat"

    Examples:
      | does                       |
      | reads today                |
      | searches foods for "leche" |
      | reports a gap              |

  Scenario: A past day can be read by its date
    Given a food "Leche" with 49 kcal per 100 g
    And I logged 100 g of "Leche" on 2026-11-30 in the app
    When the chat reads 2026-11-30
    Then the day totals 49 kcal

  Scenario: Searching ranks like the app: best match first, mine ahead at an equal match
    Given a food of mine "Yogur natural" with 60 kcal per 100 g
    And a catalogue food "Yogur natural" with 61 kcal per 100 g
    And a catalogue food "Yogur natural azucarado" with 90 kcal per 100 g
    When the chat searches foods for "yogur natural"
    Then the first result is "Yogur natural", marked as mine
    And every result says its id and its kcal per 100 g

  Scenario: Every tool says whether it reads or writes
    When the chat lists the tools
    Then get_day, get_days, search_foods and preview_food are marked read-only
    And log_food, edit_entry, create_food, correct_food, log_weight and report_feedback are marked as writing, undo_entries as destructive

  # --- Writing is granted per client -----------------------------------------

  Scenario: Reading does not let the chat write
    Given a food "Leche" with 49 kcal per 100 g
    When the chat logs 200 g of "Leche"
    Then the chat is told writing is not granted to client "claude"
    And nothing is logged

  Scenario: A grant for one client does not let another write
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    When the chat logs 200 g of "Leche" as client "other-chat"
    Then the chat is told writing is not granted to client "other-chat"
    And nothing is logged

  Scenario: Revoking the grant stops the very next write
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And the grant to client "claude" is revoked
    When the chat logs 200 g of "Leche"
    Then nothing is logged

  # --- Logging ---------------------------------------------------------------

  Scenario: What the chat logs lands in the diary with Fitit's numbers
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    When the chat logs 200 g of "Leche" for breakfast
    Then the diary has 200 g of "Leche" for breakfast today, 98 kcal, logged from the chat
    And the chat gets that entry's id back

  Scenario: A name is matched the way voice matches it, habits first
    Given writing is granted to client "claude"
    And foods "Leche entera" and "Leche desnatada", and I usually log 250 g of "Leche desnatada"
    When the chat logs "leche" with no amount
    Then the diary has 250 g of "Leche desnatada"

  Scenario: Each resolved item is logged; what Fitit cannot resolve comes back unlogged
    Given writing is granted to client "claude"
    And foods "Leche", "Pan blanco" and "Pan integral", none of them logged before
    When the chat logs 200 g of "Leche", 60 g of "pan" and 1 "aguacate"
    Then the diary has only the "Leche"
    And "pan" comes back as ambiguous with "Pan blanco" and "Pan integral" as candidates
    And "aguacate" comes back as missing
    And the chat can log "pan" in a new call by the id of the candidate it picks

  Scenario: A food without an amount and without a habit is not guessed
    Given writing is granted to client "claude"
    And a food "Leche" never logged before
    When the chat logs "leche" with no amount
    Then nothing is logged and "leche" comes back asking for an amount

  Scenario: A food asked for by id comes back by its name
    Given writing is granted to client "claude"
    And a food "Leche" never logged before
    When the chat logs "Leche" by its id with no amount
    Then nothing is logged and "Leche" comes back asking for an amount

  Scenario: Pieces of a food without a weight per piece are not guessed, and Fitit notes it
    Given writing is granted to client "claude"
    And a food "Aguacate" with 160 kcal per 100 g
    When the chat logs 0.5 pieces of "Aguacate"
    Then nothing is logged and "Aguacate" comes back asking for an amount
    And a signal on log_food is kept saying "Aguacate" has no weight per piece
    And the signal does not keep the amount

  Scenario: No amount at all is for the chat to ask, not a shortfall of Fitit
    Given writing is granted to client "claude"
    And a food "Leche" never logged before
    When the chat logs "leche" with no amount
    Then no note is kept

  Scenario: The chat cannot create foods
    Given writing is granted to client "claude"
    When the chat logs 100 g of "Salsa de la abuela" that is not among my foods
    Then nothing is logged and no food is created

  Scenario: Repeating a call after a lost reply does not log twice
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And the chat logged 200 g of "Leche" with request id "r-1"
    When the chat logs 200 g of "Leche" with request id "r-1" again
    Then the diary has 200 g of "Leche" once
    And the chat gets the same entry id as the first time

  Scenario: The same request id with a different request is refused
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And the chat logged 200 g of "Leche" with request id "r-1"
    When the chat logs 300 g of "Leche" with request id "r-1"
    Then the chat is told request id "r-1" was already used for another request
    And the diary has 200 g of "Leche" once

  Scenario: A meal of the plan answered from the chat
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And today's breakfast in the plan has no answer yet
    When the chat logs 200 g of "Leche" for breakfast
    Then today's breakfast in the plan is answered with that entry

  # --- Undo ------------------------------------------------------------------

  Scenario: The chat takes back what it logged, and the plan with it
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And today's breakfast in the plan has no answer yet
    And the chat logged 200 g of "Leche" for breakfast
    When the chat undoes that entry
    Then the diary no longer has it
    And today's breakfast in the plan has no answer again

  Scenario: Undoing twice after a lost reply gives the same answer
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And the chat logged 200 g of "Leche"
    And the chat undid that entry with request id "u-1"
    When the chat undoes that entry with request id "u-1" again
    Then the chat gets the same answer as the first time

  Scenario: Two undos of the same meal leave the plan unanswered
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And today's breakfast in the plan has no answer yet
    And the chat logged 200 g of "Leche" for breakfast
    And the chat logged 100 g of "Leche" for breakfast
    When the chat undoes each of them with its own request id
    Then today's breakfast in the plan has no answer again

  Scenario Outline: The chat only undoes what this same client logged
    Given writing is granted to clients "claude" and "other-chat"
    And a food "Leche" with 49 kcal per 100 g
    And <who> logged 200 g of "Leche"
    When the chat tries to undo that entry
    Then the chat is told it can only undo what it logged
    And the entry is still in the diary

    Examples:
      | who                      |
      | I in the app             |
      | client "other-chat"      |

  # --- Feedback --------------------------------------------------------------

  Scenario Outline: The chat leaves a note when Fitit falls short
    When the chat reports a <kind> on <tool> wanting "<intent>" with the example "<example>"
    Then a new <kind> is kept with that example, the tool and the client it came from

    Examples:
      | kind | tool     | intent              | example                           |
      | gap  | log_food | log half an avocado | medio aguacate: no hay fracciones |
      | idea | get_day  | see protein per meal| get_day could total each meal     |

  Scenario: A read-only grant can still leave notes
    When the chat reports a gap on log_food wanting "log a meal" with the example "writing is off"
    Then a new gap is kept

  Scenario: A note longer than allowed is refused, not cut
    When the chat reports a gap with an example of 301 characters
    Then the chat is told the example is too long
    And no note is kept

  Scenario: The same shortfall again counts as one incident
    Given the chat reported a gap on log_food wanting "log half an avocado"
    When the chat reports a gap on log_food wanting "Log half an avocado " again
    Then there is 1 gap about it, seen 2 times

  Scenario: Fitit notes on its own what it could not resolve, without amounts
    Given writing is granted to client "claude"
    When the chat logs 150 g of "aguacate" that is not among my foods
    Then a signal on log_food is kept saying "aguacate" was missing
    And the signal does not keep the amount

  Scenario: A retried call that misses again is the same incident
    Given writing is granted to client "claude"
    When the chat logs 150 g of "aguacate" twice with different request ids
    Then there is 1 signal about "aguacate", seen 2 times

  Scenario: Evaluated notes are dropped after 90 days
    Given a gap rejected 91 days ago and a gap still new from 200 days ago
    When the chat reports any note
    Then the rejected gap is gone and the new one is kept

  # --- Daily use: I tell the chat what I ate, it says what it will log ----------
  # docs/mcp-diseno.md §8. The chat announces before it writes, with Fitit's own
  # numbers: what it says and what lands in the diary cannot differ.

  Scenario: On connecting, the chat learns how to work with Fitit
    When the chat connects
    Then Fitit tells it to announce what it will log before logging
    And to keep its replies short enough to be heard

  Scenario: A preview says what would be logged, with Fitit's numbers, and writes nothing
    Given my kcal target is 2000 and today's target has not been frozen yet
    And a food "Leche" with 49 kcal per 100 g
    When the chat previews 200 g of "Leche" for breakfast
    Then the preview has 200 g of "Leche" for breakfast, 98 kcal, with its food id
    And with it today would total 98 kcal, 1902 kcal left
    And nothing is logged

  Scenario: After logging, the chat hears how the day stands
    Given writing is granted to client "claude"
    And my kcal target is 2000 and today's target has not been frozen yet
    And a food "Leche" with 49 kcal per 100 g
    When the chat logs 200 g of "Leche" for breakfast
    Then the chat is told today totals 98 kcal, 1902 kcal left

  Scenario: A meal told later lands on its own day
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    When the chat logs 200 g of "Leche" for dinner 1 day ago
    Then the diary has 200 g of "Leche" for dinner 1 day ago

  Scenario Outline: The chat cannot log a day that has not come, or one too far back
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    When the chat logs 200 g of "Leche" for dinner <days> day ago
    Then the chat is told it can only log from 7 days ago to today
    And nothing is logged

    Examples:
      | days |
      | -1   |
      | 8    |

  # --- Brands: Mercadona first, any brand when I say it -------------------------

  Scenario: The brand I say picks that product
    Given writing is granted to client "claude"
    And catalogue foods "Queso fresco batido 0%" from "Hacendado" and from "Pastoret"
    When the chat logs 250 g of "queso fresco batido" of the brand "Pastoret"
    Then the diary has 250 g of the "Pastoret" one

  Scenario: A supermarket stands for its own brand
    Given writing is granted to client "claude"
    And catalogue foods "Queso fresco batido 0%" from "Hacendado" and from "Pastoret"
    When the chat logs 250 g of "queso fresco batido" of the brand "Mercadona"
    Then the diary has 250 g of the "Hacendado" one

  # «Lidl» es la cadena y también lo que hay escrito en el alimento: vale por las dos.
  Scenario: A supermarket written as the food's own brand is found by it
    Given writing is granted to client "claude"
    And catalogue foods "Leche sin lactosa" from "Lidl" and from "Pastoret"
    When the chat logs 250 g of "leche sin lactosa" of the brand "Lidl"
    Then the diary has 250 g of the "Lidl" one

  # Sin cadena de fábrica: desempata donde compras (docs/super-cercanos.md).
  Scenario: Without a brand and without shops, the chat asks which one
    Given writing is granted to client "claude"
    And catalogue foods "Queso fresco batido 0%" from "Hacendado" and from "Pastoret"
    When the chat logs 250 g of "queso fresco batido"
    Then nothing is logged and "queso fresco batido" comes back as ambiguous

  Scenario: Between two of my shops, the main one breaks the tie
    Given writing is granted to client "claude"
    And I shop at "Lidl, Mercadona"
    And catalogue foods "Queso fresco batido 0%" from "Hacendado" and from "Milbona"
    When the chat logs 250 g of "queso fresco batido"
    Then the diary has 250 g of the "Milbona" one

  Scenario: Without a brand, my supermarket breaks the tie
    Given writing is granted to client "claude"
    And I shop at "Mercadona"
    And catalogue foods "Queso fresco batido 0%" from "Hacendado" and from "Pastoret"
    When the chat logs 250 g of "queso fresco batido"
    Then the diary has 250 g of the "Hacendado" one

  Scenario: A brand not on record is not swapped for another
    Given writing is granted to client "claude"
    And catalogue foods "Queso fresco batido 0%" from "Hacendado" and from "Pastoret"
    When the chat logs 250 g of "queso fresco batido" of the brand "Danone"
    Then nothing is logged and "queso fresco batido" comes back as missing
    And its candidates say their brands "Hacendado" and "Pastoret"

  # --- Estimated amounts: marked, not asked --------------------------------------
  # docs/mcp-diseno.md §8. When I don't say how much and Fitit has no usual amount,
  # the chat estimates a portion and logs it marked as an estimate, without a turn
  # to ask. The diary says so, like a meal out (the app shows "~150 g · estimado").

  Scenario: On connecting, the chat learns to estimate without asking and say so
    When the chat connects
    Then Fitit tells it to mark an amount it estimated and not to ask for it

  Scenario: An amount the chat estimated is logged marked as an estimate
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    When the chat logs an estimated 300 g of "Lentejas"
    Then the diary has 300 g of "Lentejas" marked as estimated
    And reading today, that entry says it is estimated and logged from the chat
    And the chat can undo it

  Scenario: The preview carries the estimate it will log
    Given a food "Lentejas" with 116 kcal per 100 g
    When the chat previews an estimated 300 g of "Lentejas"
    Then the preview line for "Lentejas" says it is estimated

  Scenario: An amount I said is not an estimate
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    When the chat logs 300 g of "Lentejas"
    Then reading today, that entry is not estimated

  Scenario: There is no estimate without an amount
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    When the chat logs "Lentejas" marked estimated with no amount
    Then the chat is told an estimate needs grams or pieces
    And nothing is logged

  # --- Correcting an entry -----------------------------------------------------
  # docs/mcp-diseno.md §8. "The lentils were 200 g, not 300", "that was dinner,
  # yesterday": the chat corrects the entry instead of undoing and logging again.
  # Any entry of my diary, also what I logged in the app; the reply says what it
  # was before, so a wrong correction is corrected back. Like "Corregir" in the
  # app, a new amount rescales what was frozen and never re-reads the food.

  Scenario: On connecting, the chat learns to correct rather than undo and log again
    When the chat connects
    Then Fitit tells it to correct an entry with edit_entry

  Scenario: A corrected amount rescales the entry and is no longer an estimate
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged an estimated 300 g of "Lentejas"
    When the chat corrects that entry to 200 g
    Then the diary has 200 g of "Lentejas" at 232 kcal, not estimated
    And the chat is told it was 300 g before
    And the chat is told today totals 232 kcal

  Scenario: An entry I logged in the app can be corrected from the chat
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And I logged 200 g of "Leche" today in the app
    When the chat corrects that entry to 250 g
    Then the diary has 250 g of "Leche" at 122.5 kcal, not estimated
    And the chat is told it was 200 g before

  Scenario: A new amount does not re-read a food corrected since
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And I logged 200 g of "Leche" today in the app
    And "Leche" is corrected in the app to 60 kcal per 100 g
    When the chat corrects that entry to 100 g
    Then the diary has 100 g of "Leche" at 49 kcal, not estimated

  Scenario: An amount in pieces is weighed by the food's weight per piece
    Given writing is granted to client "claude"
    And a food "Huevo" with 143 kcal per 100 g and a piece of 60 g
    And I logged 60 g of "Huevo" today in the app
    When the chat corrects that entry to 2 pieces
    Then the diary has 120 g of "Huevo" at 171.6 kcal, not estimated

  Scenario: Pieces of a food without a weight per piece are not guessed
    Given writing is granted to client "claude"
    And a food "Aguacate" with 160 kcal per 100 g
    And I logged 100 g of "Aguacate" today in the app
    When the chat corrects that entry to 0.5 pieces
    Then the chat is told "Aguacate" has no weight per piece
    And the diary still has 100 g of "Aguacate"

  # #475: «eran dos cucharadas, no una» se corrige en cucharadas, no en gramos.
  Scenario: A count of the entry's own measure keeps the measure
    Given writing is granted to client "claude"
    And a food "Aceite de oliva" with 900 kcal per 100 g
    And I logged 1 "cda" of "Aceite de oliva" today in the app
    When the chat corrects that entry to 2 of its measure
    Then the diary has 27.3 g of "Aceite de oliva" at 245.7 kcal, not estimated
    And the chat is told the entry is 2 "cda" and was 1 "cda" before

  Scenario: A size weighs the entry's measure just this once
    Given writing is granted to client "claude"
    And a food "Harina" with 350 kcal per 100 g
    And I logged 2 "cda" of "Harina" today in the app
    When the chat corrects that entry to the "large" size
    Then the diary has 37.5 g of "Harina" at 131.25 kcal, not estimated
    And the chat is told the entry is 2 "cda", large

  Scenario: An entry weighed in grams has no measure to count
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And I logged 200 g of "Leche" today in the app
    When the chat corrects that entry to 2 of its measure
    Then the chat is told the entry has no measure to count
    And the diary still has 200 g of "Leche"

  Scenario: Grams and a count of the measure at once are refused
    Given writing is granted to client "claude"
    And a food "Harina" with 350 kcal per 100 g
    And I logged 2 "cda" of "Harina" today in the app
    When the chat corrects that entry to 40 g and 3 of its measure at once
    Then the chat is told to give one amount
    And the diary still has 30 g of "Harina"

  Scenario: An entry moves to another meal and another day
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And the chat logged 200 g of "Leche" for breakfast
    When the chat moves that entry to dinner 1 day ago
    Then the diary has 200 g of "Leche" for dinner 1 day ago
    And the chat can undo it

  Scenario: An entry can be taken out of its meal
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And the chat logged 200 g of "Leche" for breakfast
    When the chat takes that entry out of its meal
    Then the diary has 200 g of "Leche" in no meal
    And the chat is told it was for breakfast before

  Scenario: A meal and no meal at once is refused
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And the chat logged 200 g of "Leche" for breakfast
    When the chat moves that entry to dinner and out of its meal at once
    Then the chat is told to give a meal or no meal, not both

  Scenario Outline: Only the last week is corrected from the chat
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And I logged 200 g of "Leche" <when> in the app
    When the chat <does>
    Then the chat is told it can only correct from 7 days ago to today
    And the diary still has 200 g of "Leche"

    Examples:
      | when         | does                                     |
      | today        | moves that entry to dinner 8 days ago    |
      | 8 days ago   | corrects that entry to 250 g             |

  Scenario: Correcting twice after a lost reply gives the same answer
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And I logged 200 g of "Leche" today in the app
    And the chat corrected that entry to 250 g with request id "e-1"
    When the chat corrects that entry to 250 g with request id "e-1" again
    Then the chat gets the same answer as the first time

  Scenario: A correction that changes nothing is refused
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And I logged 200 g of "Leche" today in the app
    When the chat corrects that entry with nothing to change
    Then the chat is told there is nothing to change

  Scenario: An entry that is not in my diary cannot be corrected
    Given writing is granted to client "claude"
    When the chat corrects entry 999999 to 250 g
    Then the chat is told entry 999999 is not in this diary

  Scenario: Reading does not let the chat correct
    Given a food "Leche" with 49 kcal per 100 g
    And I logged 200 g of "Leche" today in the app
    When the chat corrects that entry to 250 g
    Then the chat is told writing is not granted to client "claude"
    And the diary still has 200 g of "Leche"

  # --- House measures: nobody weighs ---------------------------------------------
  # Decidido el 2026-12-05. Por voz se dicen cosas que se cuentan: «dos
  # cucharadas», «un plato», «medio plato». Las de cocina tienen su tamaño
  # estándar. Una que Fitit no conoce la estima el chat la primera vez y queda
  # como medida tuya de ese alimento: la segunda vale lo mismo, porque lo que
  # hace fiable el registro es que no cambie, no que sea exacto.

  Scenario: On connecting, the chat learns to speak in house measures, not to weigh
    When the chat connects
    Then Fitit tells it to log house measures with measure and never to ask the user to weigh or take photos

  Scenario: A kitchen measure is weighed by its standard size
    Given writing is granted to client "claude"
    And a food "Harina de trigo" with 350 kcal per 100 g
    When the chat logs 2 "cucharada" of "Harina de trigo"
    Then the last entry is 30 g of "Harina de trigo", not estimated

  # Decidido el 2026-12-08: con densidad documentada, 15 ml × 0,91 g/ml.
  Scenario: A kitchen measure of oil is weighed by the oil's density
    Given writing is granted to client "claude"
    And a food "Aceite de oliva" with 900 kcal per 100 g
    When the chat logs 2 "cucharada" of "Aceite de oliva"
    Then the last entry is 27.3 g of "Aceite de oliva", not estimated

  Scenario: The first plate is estimated and kept as my measure
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    When the chat logs 1 "plato" of "Lentejas", estimating 300 g each
    Then the last entry is 300 g of "Lentejas", estimated
    And the chat is told "plato" of "Lentejas" was kept as 300 g
    And in the app "Lentejas" has my portion "plato" of 300 g

  # Rediscutido el 2026-12-08 (#411): la segunda pesa lo mismo, pero sigue siendo
  # una estimación. Reutilizar una cifra que nadie midió no la hace cierta; la
  # hace cierta pesarla o confirmarla.
  Scenario: The next plate weighs the same, and is still an estimate
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged 1 "plato" of "Lentejas", estimating 300 g each
    When the chat logs 1 "plato" of "Lentejas", estimating 350 g each
    Then the last entry is 300 g of "Lentejas", estimated

  Scenario: Half a plate is half my measure, still an estimate
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged 1 "plato" of "Lentejas", estimating 300 g each
    When the chat logs 0.5 "plato" of "Lentejas"
    Then the last entry is 150 g of "Lentejas", estimated

  # Guardar la ración en la app es una corrección explícita (#410), no una vez
  # distinta: ésa se apunta en gramos y no toca la medida (más abajo).
  Scenario: Weighing my plate once in the app fixes the measure for good
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged 1 "plato" of "Lentejas", estimating 300 g each
    And I set my portion "plato" of "Lentejas" to 260 g in the app
    When the chat logs 1 "plato" of "Lentejas"
    Then the last entry is 260 g of "Lentejas", not estimated

  Scenario: A measure Fitit does not know is not guessed
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    When the chat logs 1 "plato" of "Lentejas"
    Then nothing is logged
    And the chat is told to estimate one "plato" of "Lentejas"

  Scenario: A preview with a new measure says it would keep it, and keeps nothing
    Given a food "Lentejas" with 116 kcal per 100 g
    When the chat previews 1 "plato" of "Lentejas", estimating 300 g each
    Then the preview has an estimated 300 g of "Lentejas" that would keep "plato"
    And in the app "Lentejas" has no portion "plato"

  # --- Correcting my house measures (#410) -------------------------------------------
  # Decidido el 2026-12-08. Una medida aprendida sólo cambia por una acción
  # explícita: «mi cuenco es de 350 g» la corrige con correct_measure. Una vez
  # distinta («hoy el cuenco iba más lleno, unos 300 g») es una excepción de esa
  # ingesta: se apunta en gramos y la medida no se toca. Ninguna de las dos
  # cosas mueve lo ya apuntado: `log_entries` congela.

  Scenario: A kept measure weighs the preview and the log alike
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged 1 "cuenco" of "Lentejas", estimating 250 g each
    When the chat previews 1 "cuenco" of "Lentejas"
    Then the preview has 250 g of "Lentejas", still estimated
    When the chat logs 1 "cuenco" of "Lentejas"
    Then the last entry is 250 g of "Lentejas", estimated

  Scenario: On connecting, the chat learns to tell a correction from a one-off
    When the chat connects
    Then Fitit tells it to correct a usual measure with correct_measure and to log a one-off in grams

  Scenario: Correcting my cuenco makes later previews weigh the new one
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged 1 "cuenco" of "Lentejas", estimating 250 g each
    When the chat corrects my "cuenco" of "Lentejas" to 350 g
    Then the chat is told my "cuenco" of "Lentejas" went from 250 g to 350 g
    And in the app "Lentejas" has my portion "cuenco" of 350 g
    When the chat previews 1 "cuenco" of "Lentejas"
    Then the preview has 350 g of "Lentejas", not estimated
    And the diary still has 250 g of "Lentejas"

  Scenario: A one-off 300 g leaves my usual cuenco as it was
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged 1 "cuenco" of "Lentejas", estimating 250 g each
    When the chat logs 300 g of "Lentejas"
    And the chat logs 1 "cuenco" of "Lentejas", estimating 300 g each
    Then the last entry is 250 g of "Lentejas", estimated
    And in the app "Lentejas" has my portion "cuenco" of 250 g

  Scenario: Forgetting my measure makes Fitit ask for it again
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged 1 "cuenco" of "Lentejas", estimating 250 g each
    When the chat forgets my "cuenco" of "Lentejas"
    Then the chat is told my "cuenco" of "Lentejas" was 250 g and now has no weight
    And in the app "Lentejas" has no portion "cuenco"
    And the diary still has 250 g of "Lentejas"
    When the chat previews 1 "cuenco" of "Lentejas" without an estimate
    Then the chat is told to estimate one "cuenco" of "Lentejas"

  Scenario: Forgetting my measure falls back to the food's own one
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g and a portion "cuenco" of 200 g
    And the chat corrected my "cuenco" of "Lentejas" to 350 g
    When the chat forgets my "cuenco" of "Lentejas"
    Then the chat is told "cuenco" of "Lentejas" now weighs the food's own 200 g
    When the chat previews 1 "cuenco" of "Lentejas"
    Then the preview has 200 g of "Lentejas", not estimated

  Scenario: Repeating a correction writes it once
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    When the chat corrects my "cuenco" of "Lentejas" to 350 g twice with the same request_id
    And the chat corrects my "cuenco" of "Lentejas" to 350 g
    Then "Lentejas" has 1 portion "cuenco" of mine, of 350 g

  Scenario: Forgetting a measure I do not have changes nothing
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    When the chat forgets my "cuenco" of "Lentejas"
    Then the chat is told my "cuenco" of "Lentejas" was not kept and has no weight

  Scenario: A kitchen measure has its standard size, not mine
    Given writing is granted to client "claude"
    And a food "Aceite de oliva" with 900 kcal per 100 g
    When the chat corrects my "cucharada" of "Aceite de oliva" to 20 g
    Then the chat is told "cucharada" has a standard size

  Scenario: My measure on a catalogue food is mine alone
    Given writing is granted to client "claude"
    And a catalogue food "Arroz cocido" with 130 kcal per 100 g
    And someone else keeps a "cuenco" of "Arroz cocido" of 500 g
    When the chat corrects my "cuenco" of "Arroz cocido" to 180 g
    And the chat previews 1 "cuenco" of "Arroz cocido"
    Then the preview has 180 g of "Arroz cocido", not estimated
    And someone else's "cuenco" of "Arroz cocido" still weighs 500 g

  Scenario: Someone else's measure is not mine to forget
    Given writing is granted to client "claude"
    And a catalogue food "Arroz cocido" with 130 kcal per 100 g
    And someone else keeps a "cuenco" of "Arroz cocido" of 500 g
    When the chat forgets my "cuenco" of "Arroz cocido"
    Then the chat is told my "cuenco" of "Arroz cocido" was not kept and has no weight
    And someone else's "cuenco" of "Arroz cocido" still weighs 500 g

  Scenario: Correcting a measure needs writing
    Given a food "Lentejas" with 116 kcal per 100 g
    When the chat corrects my "cuenco" of "Lentejas" to 350 g
    Then the chat is told writing is not granted to client "claude"
    And in the app "Lentejas" has no portion "cuenco"

  Scenario: A preview with a kept measure writes nothing
    Given a food "Lentejas" with 116 kcal per 100 g
    And I set my portion "cuenco" of "Lentejas" to 250 g in the app
    When the chat previews 1 "cuenco" of "Lentejas", estimating 400 g each
    Then the preview has 250 g of "Lentejas", not estimated
    And in the app "Lentejas" has my portion "cuenco" of 250 g
    And nothing is logged

  # Decidido el 2026-12-08: la medida tuya manda, pero lo que el chat mandó y no
  # se usó se dice; si no, el chat cree que apuntó 400 g y no lo sabe nadie.
  Scenario: A measure_grams that my kept measure overrides is said to be ignored
    Given a food "Lentejas" with 116 kcal per 100 g
    And I set my portion "cuenco" of "Lentejas" to 250 g in the app
    When the chat previews 1 "cuenco" of "Lentejas", estimating 400 g each
    Then the preview line says 400 g for one "cuenco" was ignored for my 250 g

  Scenario: The log line says it too
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And I set my portion "cuenco" of "Lentejas" to 250 g in the app
    When the chat logs 1 "cuenco" of "Lentejas", estimating 400 g each
    Then the last entry is 250 g of "Lentejas", not estimated
    And the logged line says 400 g for one "cuenco" was ignored for my 250 g

  Scenario: A measure_grams equal to my kept measure says nothing
    Given a food "Lentejas" with 116 kcal per 100 g
    And I set my portion "cuenco" of "Lentejas" to 250 g in the app
    When the chat previews 1 "cuenco" of "Lentejas", estimating 250 g each
    Then the preview line ignored nothing
  # --- Where an amount comes from (#411) ------------------------------------------
  # Cada entrada dice de dónde salió su cantidad (`quantity_source`: declared,
  # estimated, portion, standard, usual) y si es una estimación
  # (`quantity_estimated`: true, false o null = no se sabe). Una medida tuya
  # recuerda si la estimó el chat o la dijiste tú, y sigue siendo estimación
  # hasta que la confirmas o la recalibras. La incertidumbre de la cantidad no
  # toca los nutrientes: lo que no se midió sigue siendo null (docs/cantidades.md).

  Scenario: Each entry says where its amount came from
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And a food "Aceite de oliva" with 900 kcal per 100 g
    And a food "Pan" with 250 kcal per 100 g
    When the chat logs these in one call:
      | item                                  |
      | 300 g of "Pan"                        |
      | an estimated 80 g of "Pan"            |
      | 2 "cucharada" of "Aceite de oliva"    |
      | 1 "plato" of "Lentejas", 300 g each   |
    Then reading today, the entries' amounts come from:
      | food            | grams | source    | estimated |
      | Pan             | 300   | declared  | false     |
      | Pan             | 80    | estimated | true      |
      | Aceite de oliva | 27.3  | standard  | false     |
      | Lentejas        | 300   | portion   | true      |

  Scenario: Reusing a measure the chat estimated keeps it an estimate, in preview and log
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged 1 "plato" of "Lentejas", estimating 300 g each
    When the chat previews 1 "plato" of "Lentejas"
    Then the preview line for "Lentejas" is 300 g from my measure, estimated
    And there is 1 entry in the diary
    When the chat logs 1 "plato" of "Lentejas"
    Then the last entry is 300 g of "Lentejas" from my measure, estimated
    And reading today, the last entry says it is estimated

  Scenario: The chat sees which of my measures are still estimates
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged 1 "plato" of "Lentejas", estimating 300 g each
    When the chat searches foods for "Lentejas"
    Then the found "Lentejas" has my measure "plato" of 300 g, estimated

  Scenario: Correcting one entry does not confirm the measure it came from
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged 1 "plato" of "Lentejas", estimating 300 g each
    When the chat corrects that entry to 250 g
    Then the diary has 250 g of "Lentejas" at 290 kcal, not estimated
    And that entry's amount was declared
    When the chat logs 1 "plato" of "Lentejas"
    Then the last entry is 300 g of "Lentejas" from my measure, estimated

  Scenario: Setting my measure in the app confirms it, and later plates are not estimates
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged 1 "plato" of "Lentejas", estimating 300 g each
    And I set my portion "plato" of "Lentejas" to 300 g in the app
    When the chat logs 1 "plato" of "Lentejas"
    Then the last entry is 300 g of "Lentejas" from my measure, not estimated
    And the first entry is still estimated

  Scenario: Logging in the app with a measure the chat estimated keeps it an estimate
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged 1 "plato" of "Lentejas", estimating 300 g each
    When I log 1 of my portion "plato" of "Lentejas" in the app
    Then the app says that entry is 300 g from my measure, estimated

  Scenario: A measure of unknown origin stays unknown, never certain
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And "Lentejas" has my portion "plato" of 280 g from before anyone recorded its origin
    When the chat logs 1 "plato" of "Lentejas"
    Then the last entry is 280 g of "Lentejas" from my measure, of unknown certainty

  Scenario: My usual amount is an estimate if every time it was an estimate
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And the chat logged an estimated 300 g of "Lentejas"
    When the chat logs "Lentejas" with no amount
    Then the last entry is 300 g of "Lentejas" from my usual amount, estimated

  Scenario: My usual amount is not an estimate once I said it
    Given writing is granted to client "claude"
    And a food "Lentejas" with 116 kcal per 100 g
    And I logged 300 g of "Lentejas" today in the app
    When the chat logs "Lentejas" with no amount
    Then the last entry is 300 g of "Lentejas" from my usual amount, not estimated

  Scenario: An estimated amount of an unmeasured food is still unknown, not zero
    Given writing is granted to client "claude"
    And a food "Piquillos de mi madre" with no kcal on record
    When the chat logs 1 "plato" of "Piquillos de mi madre", estimating 150 g each
    Then the last entry is 150 g of "Piquillos de mi madre", estimated
    And that entry has no kcal on record, not zero

  # --- The same as yesterday -------------------------------------------------------
  # «Lo mismo que ayer en la cena»: el chat lee ese día y apunta lo mismo por id.
  # No hace falta otra herramienta, sólo que cada entrada diga de qué alimento es.

  Scenario: On connecting, the chat learns to repeat a meal from another day
    When the chat connects
    Then Fitit tells it to repeat a meal by reading that day and logging the same food ids

  Scenario: Yesterday's breakfast is logged again by its food ids
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And I logged 200 g of "Leche" for breakfast 1 day ago in the app
    When the chat reads yesterday and logs its breakfast again today
    Then today's breakfast has 200 g of "Leche" at 98 kcal, logged from the chat
    And yesterday's breakfast still has 200 g of "Leche"

  # --- My weight, said in a sentence ------------------------------------------------
  # Decidido el 2026-12-05. Lo que hace fiable un registro a ojo es la tendencia del
  # peso, y pesarse sólo sirve si apuntarlo no cuesta: «hoy 98,6». Es la misma
  # pesada que la app (una por día; la segunda la corrige) y la respuesta trae la
  # tendencia, no el número suelto.

  Scenario: On connecting, the chat learns to log my weight when I say it
    When the chat connects
    Then Fitit tells it to log the user's weight with log_weight and answer with the trend

  Scenario: My weight said to the chat is the app's weigh-in, with the trend
    Given writing is granted to client "claude"
    And I weighed 99.4 kg 3 days ago in the app
    When the chat logs my weight as 98.6 kg
    Then the app has a weigh-in of 98.6 kg today
    And the chat is told the trend is 99 kg over 2 weigh-ins

  Scenario: Saying it twice the same day corrects it
    Given writing is granted to client "claude"
    And the chat logged my weight as 98.6 kg
    When the chat logs my weight as 98.2 kg
    Then the app has a weigh-in of 98.2 kg today and no other

  Scenario: A weight from a past day lands on that day
    Given writing is granted to client "claude"
    When the chat logs my weight as 98.6 kg 2 days ago
    Then the app has a weigh-in of 98.6 kg 2 days ago

  Scenario: A weight no body has is refused
    Given writing is granted to client "claude"
    When the chat logs my weight as 9.86 kg
    Then the chat is told the weight is not believable
    And the app has no weigh-ins

  Scenario: Reading does not let the chat log my weight
    When the chat logs my weight as 98.6 kg
    Then the chat is told writing is not granted to client "claude"
    And the app has no weigh-ins

  # --- New foods from the chat -----------------------------------------------------
  # docs/mcp-diseno.md §8. A food Fitit does not have is looked up by the chat
  # (the label, the brand's or the supermarket's website) and created with the
  # source of its figures. It is provisional: it can be logged at once, and it
  # stays marked until I review it in the app. Fitit checks the figures add up;
  # it never makes them up, and neither may the chat.

  Scenario: On connecting, the chat learns to create a missing food from a source
    When the chat connects
    Then Fitit tells it to create a missing food with create_food and its source

  # Decidido el 2026-12-05: la revisión en la app no la hacía nadie. El chat
  # enseña las cifras y su fuente y espera tu «vale»; confirmado ahí, el alimento
  # entra revisado y congela como cualquier otro. Sin ese «vale» (no hubo a quién
  # preguntar) sigue entrando provisional.
  Scenario: On connecting, the chat learns to ask before creating a food
    When the chat connects
    Then Fitit tells it to show the figures and their source and wait for the user's OK before create_food

  Scenario: A food I confirmed in the chat is created reviewed
    Given writing is granted to client "claude"
    When the chat creates "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label", confirmed by me
    Then the chat gets the new food's id, not provisional
    And in the app "Queso batido" no longer needs review
    And in the app "Queso batido" says it came from "the label"

  Scenario: A food I confirmed in the chat freezes like any other
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label", confirmed by me
    And the chat logged 200 g of the new food today
    When I correct the kcal to 60 of "Queso batido" in the app
    Then the app is told no entries were redone
    And the diary has "Queso batido" at 92 kcal today

  Scenario: A missing food is created provisional, with its source, and logged at once
    Given writing is granted to client "claude"
    When the chat creates "Queso batido" by "Hacendado" with 46 kcal, 8 g protein, 0.2 g fat and 3.4 g carbs per 100 g from "https://tienda.mercadona.es/product/queso-batido"
    Then the chat gets the new food's id, marked provisional
    And in the app "Queso batido" is mine, needs review and says it came from "https://tienda.mercadona.es/product/queso-batido"
    When the chat logs 250 g of the new food by its id
    Then the diary has 250 g of the new food "Queso batido" at 115 kcal

  Scenario: A provisional food is found as provisional
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    When the chat searches foods for "queso batido"
    Then the first result is "Queso batido", marked as mine and provisional

  Scenario: A weight per piece lets it be logged in pieces
    Given writing is granted to client "claude"
    When the chat creates "Croissant" with 406 kcal per 100 g and a piece of 60 g from "the label"
    And the chat logs 2 pieces of the new food by its id
    Then the diary has 120 g of the new food "Croissant" at 487.2 kcal

  Scenario: A nutrient the source does not give stays unknown
    Given writing is granted to client "claude"
    When the chat creates "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    Then in the app "Queso batido" has 46 kcal and unknown protein, fat and carbs

  Scenario: Figures that do not add up are refused
    Given writing is granted to client "claude"
    When the chat creates "Queso batido" by "Hacendado" with 460 kcal, 8 g protein, 0.2 g fat and 3.4 g carbs per 100 g from "the label"
    Then the chat is told the kcal do not match the macros
    And no food has been created

  Scenario: A food I already have is not created again
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    When the chat creates "queso  batido" by "HACENDADO" with 46 kcal per 100 g from "the label"
    Then the chat is told it already exists, with its food id
    And there is 1 food "Queso batido"

  Scenario: Creating twice after a lost reply gives the same answer and one food
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label" with request id "f-1"
    When the chat creates "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label" with request id "f-1" again
    Then the chat gets the same answer as the first time
    And there is 1 food "Queso batido"

  Scenario: Reading does not let the chat create foods
    When the chat creates "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    Then the chat is told writing is not granted to client "claude"
    And no food has been created

  Scenario Outline: Reviewing it in the app takes the mark off
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    When I <review> "Queso batido" in the app
    Then in the app "Queso batido" no longer needs review
    And the chat finds "Queso batido" no longer provisional

    Examples:
      | review                    |
      | confirm                   |
      | correct the kcal to 48 of |

  Scenario: The day in the app says which foods are provisional
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    And the chat logged 200 g of the new food today
    When I read today in the app
    Then the day marks "Queso batido" as provisional

  Scenario: Once reviewed, the day no longer marks it
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    And the chat logged 200 g of the new food today
    And I confirm "Queso batido" in the app
    When I read today in the app
    Then the day marks no food as provisional

  # Un provisional nunca tuvo una cifra cierta: es el caso «mal tecleado» de
  # `recompute`, en todos sus días a la vez (CLAUDE.md, `log_entries` congela).
  Scenario: Correcting a provisional food redoes every entry logged with it
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    And the chat logged 200 g of the new food today
    And the chat logged 100 g of the new food 3 days ago
    When I correct the kcal to 60 of "Queso batido" in the app
    Then the app is told 2 entries were redone
    And the diary has "Queso batido" at 120 kcal today and 60 kcal 3 days ago

  Scenario: Once reviewed, correcting it again leaves the diary frozen
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    And the chat logged 200 g of the new food today
    And I confirm "Queso batido" in the app
    When I correct the kcal to 60 of "Queso batido" in the app
    Then the app is told no entries were redone
    And the diary has "Queso batido" at 92 kcal today

  Scenario: Correcting a provisional food leaves other foods' entries alone
    Given writing is granted to client "claude"
    And a food "Leche" with 49 kcal per 100 g
    And I logged 100 g of "Leche" 1 days ago in the app
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    And the chat logged 200 g of the new food today
    When I correct the kcal to 60 of "Queso batido" in the app
    Then the app is told 1 entries were redone
    And the diary has "Leche" at 49 kcal 1 days ago

  Scenario: A food I create in the app is not provisional
    Given a food "Leche" with 49 kcal per 100 g
    When the chat searches foods for "leche"
    Then the first result is "Leche", marked as mine and not provisional

  # --- Barcode: the product's own figures, not the chat's ---------------------
  # Decidido el 2026-12-06: valen más las cifras del producto que las que el
  # chat encuentra por la web. El código de barras identifica el producto; las
  # cifras salen de Open Food Facts, como al escanearlo en la app, y el chat no
  # elige ninguna. Es dato identificado: entra revisado sin pedir el «vale»
  # (CLAUDE.md, la misma excepción que el escáner). Donde OFF no llega, la
  # etiqueta del envase, y para leerla el chat sí puede pedir una foto.

  Scenario: On connecting, the chat learns which sources come first
    When the chat connects
    Then Fitit tells it to try the barcode with find_barcode before any other source
    And Fitit tells it it may ask for a photo of the label when the barcode does not resolve
    And Fitit tells it never to take figures from calorie-counting sites

  Scenario: A barcode I already have gives that food, without asking Open Food Facts
    Given a food "Yogur natural" with 61 kcal per 100 g and barcode "8480000123456"
    When the chat looks up barcode "8480000123456"
    Then the chat gets "Yogur natural" with its food id
    And Open Food Facts was not asked

  Scenario: A barcode Fitit does not have comes from Open Food Facts, and writes nothing
    Given Open Food Facts knows "8480000123456" as "Yogur natural" by "Hacendado" with 61 kcal per 100 g
    When the chat looks up barcode "8480000123456"
    Then the chat gets Open Food Facts' "Yogur natural" by "Hacendado" with 61 kcal per 100 g, without a food id
    And no food has been created

  Scenario: A barcode Open Food Facts does not know says so
    Given Open Food Facts does not know "8480000999999"
    When the chat looks up barcode "8480000999999"
    Then the chat is told Open Food Facts does not have it

  Scenario: What is not a barcode is refused
    When the chat looks up barcode "yogur"
    Then the chat is told that is not a barcode

  Scenario: A food created by its barcode takes Open Food Facts' figures and is reviewed
    Given writing is granted to client "claude"
    And Open Food Facts knows "8480000123456" as "Yogur natural" by "Hacendado" with 61 kcal per 100 g
    When the chat creates "Yogur natural" with barcode "8480000123456"
    Then the chat gets the new food's id, not provisional
    And in the app "Yogur natural" has 61 kcal, brand "Hacendado" and barcode "8480000123456"
    And in the app "Yogur natural" says it came from "Open Food Facts, EAN 8480000123456"
    And in the app "Yogur natural" came from a source of kind "off"

  Scenario: With a barcode Open Food Facts knows, the chat's own figures are refused
    Given writing is granted to client "claude"
    And Open Food Facts knows "8480000123456" as "Yogur natural" by "Hacendado" with 61 kcal per 100 g
    When the chat creates "Yogur natural" with barcode "8480000123456" and 80 kcal per 100 g from "https://tienda.mercadona.es/product/yogur"
    Then the chat is told the figures come from Open Food Facts
    And no food has been created

  Scenario: A barcode Open Food Facts does not know is created from the label, and keeps its barcode
    Given writing is granted to client "claude"
    And Open Food Facts does not know "8480000999999"
    When the chat creates "Pan de pueblo" with barcode "8480000999999" and 250 kcal per 100 g from "product label", confirmed by me
    Then the chat gets the new food's id, not provisional
    And in the app "Pan de pueblo" has 250 kcal and barcode "8480000999999"

  Scenario: A barcode Open Food Facts does not know, without figures, is sent to the label
    Given writing is granted to client "claude"
    And Open Food Facts does not know "8480000999999"
    When the chat creates "Pan de pueblo" with barcode "8480000999999"
    Then the chat is told to read the label
    And no food has been created

  Scenario: A barcode I already have is not created again
    Given writing is granted to client "claude"
    And a food "Yogur natural" with 61 kcal per 100 g and barcode "8480000123456"
    When the chat creates "Yogur" with barcode "8480000123456"
    Then the chat is told it already exists, with its food id
    And Open Food Facts was not asked

  Scenario: Without a barcode, the chat still needs figures and their source
    Given writing is granted to client "claude"
    When the chat creates "Pan de pueblo" with no figures
    Then the chat is told to give the kcal and their source, or the barcode
    And no food has been created

  # --- What kind of source: the product, or something about it --------------
  # Decidido el 2026-12-06 (paso 3): además de la URL se guarda qué clase de
  # fuente es —Open Food Facts por el código, la etiqueta, la web de la marca o
  # la del súper— para que la app pueda distinguir lo que viene del producto. Un
  # agregador de calorías no es ninguna de ellas, y se rechaza.

  Scenario: On connecting, the chat learns to say what kind of source it read
    When the chat connects
    Then Fitit tells it to give the kind of source with create_food

  Scenario Outline: A food from the label or a website keeps what kind of source it was
    Given writing is granted to client "claude"
    When the chat creates "Pan de pueblo" with 250 kcal per 100 g from "<source>" of kind "<kind>"
    Then in the app "Pan de pueblo" came from a source of kind "<kind>"

    Examples:
      | source                                         | kind        |
      | product label                                  | label       |
      | https://www.hacendado.es/pan-de-pueblo         | brand       |
      | https://tienda.mercadona.es/product/pan-pueblo | supermarket |

  Scenario: Figures without the kind of source are refused
    Given writing is granted to client "claude"
    When the chat creates "Pan de pueblo" with 250 kcal per 100 g from "product label" without its kind
    Then the chat is told to say what kind of source it is
    And no food has been created

  Scenario Outline: A calorie-counting site is not a source
    Given writing is granted to client "claude"
    When the chat creates "Pan de pueblo" with 250 kcal per 100 g from "<source>" of kind "brand"
    Then the chat is told calorie-counting sites are not a source
    And no food has been created

    Examples:
      | source                                                  |
      | https://www.fatsecret.es/calorías-nutrición/genérico/pan |
      | https://www.myfitnesspal.com/food/calories/pan-12345     |

  Scenario: A food I create in the app says nothing about its kind of source
    Given a food "Leche" with 49 kcal per 100 g
    Then in the app "Leche" came from no kind of source

  # --- Searching by brand, and a week in one call --------------------------------
  # Decidido el 2026-12-06. «¿Qué tengo de Hacendado?», «¿cómo voy esta semana?»:
  # dos lecturas que antes costaban una búsqueda a ciegas o siete get_day. La marca
  # se entiende como al apuntar («de Mercadona» es Hacendado) y filtra, no ordena:
  # una marca que no está no se cambia por otra. Con sólo la marca se puede buscar
  # (lista lo de esa marca, lo tuyo primero); sin texto ni marca no hay búsqueda.
  # get_days lee como get_day, día a día —un total desconocido sigue sin ser cero—,
  # hasta 31 días por llamada y nunca un día que no ha llegado. Fuera de eso se
  # rechaza entero en vez de recortarlo: un mes a medias pasaría por el mes.

  Scenario: On connecting, the chat learns to filter by brand and to read several days at once
    When the chat connects
    Then Fitit tells it to filter search_foods by brand and to read a week with get_days

  Scenario: A search with a brand keeps only that brand, and says it
    Given catalogue foods "Queso fresco batido 0%" from "Hacendado" and from "Pastoret"
    When the chat searches foods for "queso fresco" of the brand "Pastoret"
    Then it finds 1 food, from "Pastoret"

  Scenario: A supermarket stands for its own brand when searching too
    Given catalogue foods "Queso fresco batido 0%" from "Hacendado" and from "Pastoret"
    When the chat searches foods for "queso fresco" of the brand "Mercadona"
    Then it finds 1 food, from "Hacendado"

  Scenario: Searching by a supermarket finds the foods that carry its name as brand
    Given catalogue foods "Leche sin lactosa" from "Lidl" and from "Milbona"
    When the chat searches foods of the brand "Lidl"
    Then it finds 2 foods

  Scenario: A brand alone lists that brand's foods
    Given catalogue foods "Queso fresco batido 0%" from "Hacendado" and from "Pastoret"
    And a catalogue food "Leche semidesnatada" from "Hacendado"
    When the chat searches foods of the brand "Mercadona"
    Then it finds 2 foods, from "Hacendado"

  Scenario: A brand not on record finds nothing, not another brand
    Given catalogue foods "Queso fresco batido 0%" from "Hacendado" and from "Pastoret"
    When the chat searches foods for "queso fresco" of the brand "Danone"
    Then it finds 0 foods

  Scenario: A search needs a text or a brand
    When the chat searches foods with neither text nor brand
    Then the chat is told to give a text or a brand

  Scenario: Several days come in one call, each with its entries and totals
    Given a food "Leche" with 49 kcal per 100 g
    And a food "Piquillos de mi madre" with no kcal on record
    And I logged 100 g of "Leche" 2 days ago in the app
    And I logged 150 g of "Piquillos de mi madre" 1 days ago in the app
    And I logged 200 g of "Leche" today in the app
    When the chat reads from 2 days ago to today
    Then it gets 3 days, oldest first
    And the day 2 days ago totals 49 kcal, status "complete"
    And the day 1 days ago has unknown kcal, not zero, status "incomplete"
    And the day 0 days ago totals 98 kcal, status "complete"

  Scenario: Without an end, the range runs to today
    When the chat reads from 6 days ago
    Then it gets 7 days, oldest first

  Scenario: A month fits in one call
    When the chat reads from 30 days ago to today
    Then it gets 31 days, oldest first

  Scenario Outline: A range Fitit cannot read is refused, not cut
    When the chat reads from <from> days ago to <to> days ago
    Then the chat is told "<why>"

    Examples:
      | from | to | why                       |
      | 31   | 0  | at most 31 days           |
      | 1    | -1 | has not come yet          |
      | 1    | 2  | must not be after to_day  |

  # --- The package: how much one comes in, for the shopping list --------------
  # Decidido el 2026-12-06: la lista de la compra cuenta en envases y necesita
  # saber cuántos gramos trae uno (`package_grams`). Con código de barras lo dice
  # Open Food Facts en `quantity` («500 g», «1 kg», «4 x 125 g»), y se toma sólo
  # si son gramos sin duda: «1 L» o «330 ml» no se convierten (haría falta una
  # densidad) y lo que no se entiende se queda en nada. Sin código, o si OFF no
  # lo dice en gramos, vale el que trae el chat («una lata», «el paquete de
  # 500 g»). Si los dos lo dicen gana OFF, por lo mismo que sus cifras: es dato
  # identificado, y el chat lo ve en la respuesta.

  Scenario Outline: A barcode Open Food Facts knows keeps its package, when it is in grams
    Given writing is granted to client "claude"
    And Open Food Facts knows "8480000123456" as "Yogur natural" by "Hacendado" with 61 kcal per 100 g
    And Open Food Facts says "8480000123456" comes in "<quantity>"
    When the chat creates "Yogur natural" with barcode "8480000123456"
    Then the chat is told the package is <package>
    And in the app "Yogur natural" is sold in packages of <package>

    Examples:
      | quantity          | package |
      | 500 g             | 500 g   |
      | 4 x 125 g         | 500 g   |
      | 1 kg              | 1000 g  |
      | 1 L               | unknown |
      | FALTA INFORMACIÓN | unknown |

  Scenario: The chat gives the package of a food it creates from the label
    Given writing is granted to client "claude"
    When the chat creates "Atún en aceite" with 190 kcal per 100 g from "product label", in packages of 80 g
    Then the chat is told the package is 80 g
    And in the app "Atún en aceite" is sold in packages of 80 g

  Scenario: Open Food Facts' package wins over the chat's
    Given writing is granted to client "claude"
    And Open Food Facts knows "8480000123456" as "Yogur natural" by "Hacendado" with 61 kcal per 100 g
    And Open Food Facts says "8480000123456" comes in "500 g"
    When the chat creates "Yogur natural" with barcode "8480000123456", in packages of 125 g
    Then the chat is told the package is 500 g
    And in the app "Yogur natural" is sold in packages of 500 g

  Scenario: When Open Food Facts does not say the package in grams, the chat's counts
    Given writing is granted to client "claude"
    And Open Food Facts knows "8480000123456" as "Leche entera" by "Hacendado" with 65 kcal per 100 g
    And Open Food Facts says "8480000123456" comes in "1 L"
    When the chat creates "Leche entera" with barcode "8480000123456", in packages of 1030 g
    Then in the app "Leche entera" is sold in packages of 1030 g

  Scenario: A package of nothing is refused
    Given writing is granted to client "claude"
    When the chat creates "Atún en aceite" with 190 kcal per 100 g from "product label", in packages of 0 g
    Then no food has been created

  # --- Correcting one of my foods from the chat ----------------------------------
  # Decidido el 2026-12-06: cuando digo que las cifras de un alimento están mal,
  # el chat lo corrige por la misma puerta que «Corregir» en la app
  # (`PATCH /foods/{id}`), en vez de dar de alta otro igual. Las reglas no
  # cambian: sólo lo mío, nunca el catálogo; un provisional rehace todas sus
  # entradas y uno revisado deja el diario congelado; cifras nuevas, con su
  # fuente y la misma comprobación que al darlo de alta. Antes enseña lo viejo →
  # lo nuevo con su fuente y espera mi «vale».

  Scenario: On connecting, the chat learns to correct a food instead of creating another
    When the chat connects
    Then Fitit tells it to show the old and new figures and their source and wait for the user's OK before correct_food

  Scenario: Correcting a provisional food from the chat redoes every entry logged with it
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label"
    And the chat logged 200 g of the new food today
    And the chat logged 100 g of the new food 3 days ago
    When the chat corrects the new food to 60 kcal per 100 g from "product label"
    Then the chat is told the kcal went from 46 to 60 and 2 entries were redone
    And the diary has "Queso batido" at 120 kcal today and 60 kcal 3 days ago
    And in the app "Queso batido" no longer needs review
    And in the app "Queso batido" says it came from "product label"

  Scenario: Correcting a reviewed food from the chat leaves the diary frozen
    Given writing is granted to client "claude"
    And the chat created "Queso batido" by "Hacendado" with 46 kcal per 100 g from "the label", confirmed by me
    And the chat logged 200 g of the new food today
    When the chat corrects the new food to 60 kcal per 100 g from "product label"
    Then the chat is told the kcal went from 46 to 60 and no entries were redone
    And the diary has "Queso batido" at 92 kcal today
    And there is 1 food "Queso batido"

  Scenario: Fixing only the name needs no source
    Given writing is granted to client "claude"
    And a food "Queso batdo" with 46 kcal per 100 g
    When the chat renames "Queso batdo" to "Queso batido"
    Then in the app "Queso batido" has 46 kcal
    And there is 0 food "Queso batdo"

  Scenario: The shared catalogue cannot be corrected from the chat
    Given writing is granted to client "claude"
    And a catalogue food "Lentejas cocidas" with 116 kcal per 100 g
    When the chat corrects "Lentejas cocidas" to 120 kcal per 100 g from "product label"
    Then the chat is told only the user's own foods can be corrected
    And the catalogue food "Lentejas cocidas" still has 116 kcal

  Scenario: Correcting figures that do not add up is refused
    Given writing is granted to client "claude"
    And a food "Queso batido" with 46 kcal per 100 g
    When the chat corrects "Queso batido" to 460 kcal, 8 g protein, 0.2 g fat and 3.4 g carbs per 100 g from "product label"
    Then the chat is told the kcal do not match the macros
    And in the app "Queso batido" has 46 kcal

  Scenario: New figures without their source are refused
    Given writing is granted to client "claude"
    And a food "Queso batido" with 46 kcal per 100 g
    When the chat corrects "Queso batido" to 60 kcal per 100 g without a source
    Then the chat is told to give the source of the new figures
    And in the app "Queso batido" has 46 kcal

  Scenario: A calorie-counting site is not a source for a correction either
    Given writing is granted to client "claude"
    And a food "Queso batido" with 46 kcal per 100 g
    When the chat corrects "Queso batido" to 60 kcal per 100 g from "https://www.myfitnesspal.com/food/calories/queso-123"
    Then the chat is told calorie-counting sites are not a source
    And in the app "Queso batido" has 46 kcal

  Scenario: A barcode another of my foods already has is refused
    Given writing is granted to client "claude"
    And a food "Yogur natural" with 61 kcal per 100 g and barcode "8480000123456"
    And a food "Yogur griego" with 120 kcal per 100 g
    When the chat gives "Yogur griego" the barcode "8480000123456"
    Then the chat is told the barcode is already "Yogur natural", with its food id
    And in the app "Yogur griego" has no barcode

  Scenario: Correcting twice after a lost reply gives the same answer
    Given writing is granted to client "claude"
    And a food "Queso batido" with 46 kcal per 100 g
    And the chat corrected "Queso batido" to 60 kcal per 100 g from "product label" with request id "c-1"
    When the chat corrects "Queso batido" to 60 kcal per 100 g from "product label" with request id "c-1" again
    Then the chat gets the same answer as the first time

  Scenario: Reading does not let the chat correct foods
    Given a food "Queso batido" with 46 kcal per 100 g
    When the chat corrects "Queso batido" to 60 kcal per 100 g from "product label"
    Then the chat is told writing is not granted to client "claude"
    And in the app "Queso batido" has 46 kcal

  # --- Cooking and added fat (#414, docs/cocina.md) ---------------------------------
  # El chat interpreta la técnica y los ingredientes; Fitit calcula y valida. Un
  # volumen sólo pasa a gramos con una densidad documentada. El aceite de la
  # sartén no se da por absorbido entero, un frito que ya trae su grasa no suma
  # otra, y crudo/cocinado no se convierte con factores de cocción. El aceite es
  # el sintético de #415 (V27–V30): 0,91 g/ml.

  Scenario: Ten millilitres of oil weigh 9.1 g at its documented density
    Given writing is granted to client "claude"
    And my olive oil "Aceite de oliva virgen extra"
    When the chat logs 10 ml of "Aceite de oliva virgen extra"
    Then the last entry is 9.1 g of "Aceite de oliva virgen extra", from 10 ml, declared
    And the chat is told 10 ml became 9.1 g at 0.91 g/ml, with the density's source

  Scenario: A volume with no documented density is not taken as water
    Given writing is granted to client "claude"
    And a food "Leche entera" with 64 kcal per 100 g
    When the chat logs 200 ml of "Leche entera"
    Then nothing is logged
    And the chat is told Fitit has no documented density for "Leche entera"

  Scenario: Previewing oil writes nothing
    Given my olive oil "Aceite de oliva virgen extra"
    And a food "Pechuga de pollo troceada" with 110 kcal per 100 g
    When the chat previews 150 g of "Pechuga de pollo troceada" cooked in 10 ml of "Aceite de oliva virgen extra"
    Then the preview has an oil line of 9.1 g of "Aceite de oliva virgen extra", estimated
    And Fitit wrote nothing

  Scenario: My spray calibration weighs six pulsaciones
    Given writing is granted to client "claude"
    And my olive oil "Aceite de oliva virgen extra"
    When the chat corrects my "pulsación" of "Aceite de oliva virgen extra" to 0.25 g
    And the chat logs 6 "pulsaciones" of "Aceite de oliva virgen extra"
    Then the last entry is 1.5 g of "Aceite de oliva virgen extra", not estimated

  Scenario: A calibration set in the app weighs the chat's pulsaciones too
    Given writing is granted to client "claude"
    And my olive oil "Aceite de oliva virgen extra"
    And I set my portion "pulsación" of "Aceite de oliva virgen extra" to 0.25 g in the app
    When the chat logs 6 "pulsaciones" of "Aceite de oliva virgen extra"
    Then the last entry is 1.5 g of "Aceite de oliva virgen extra", not estimated

  Scenario: Correcting the calibration weighs the next pulsaciones, not the logged ones
    Given writing is granted to client "claude"
    And my olive oil "Aceite de oliva virgen extra"
    And the chat corrected my "pulsación" of "Aceite de oliva virgen extra" to 0.25 g
    And the chat logged 6 "pulsaciones" of "Aceite de oliva virgen extra"
    When the chat corrects my "pulsación" of "Aceite de oliva virgen extra" to 0.3 g
    And the chat previews 6 "pulsaciones" of "Aceite de oliva virgen extra"
    Then the preview has 1.8 g of "Aceite de oliva virgen extra", not estimated
    And the diary still has 1.5 g of "Aceite de oliva virgen extra"

  Scenario: Without a calibration, pulsaciones are not guessed
    Given writing is granted to client "claude"
    And my olive oil "Aceite de oliva virgen extra"
    When the chat logs 6 "pulsaciones" of "Aceite de oliva virgen extra"
    Then nothing is logged
    And the chat is told to estimate one "pulsaciones" of "Aceite de oliva virgen extra"

  Scenario: A calibration the chat estimated stays an estimate
    Given writing is granted to client "claude"
    And my olive oil "Aceite de oliva virgen extra"
    When the chat logs 6 "pulsación" of "Aceite de oliva virgen extra", estimating 0.2 g each
    Then the last entry is 1.2 g of "Aceite de oliva virgen extra", estimated

  Scenario: Oil to cook a fried food that already has its frying fat is not counted twice
    Given writing is granted to client "claude"
    And my olive oil "Aceite de oliva virgen extra"
    And a food "Patatas fritas" with 312 kcal per 100 g
    When the chat logs 150 g of "Patatas fritas" cooked in 10 ml of "Aceite de oliva virgen extra"
    Then the diary still has 150 g of "Patatas fritas"
    And the chat is told the frying fat of "Patatas fritas" is already in its figures

  Scenario: Extra oil on a fried food is logged and says it goes on top
    Given writing is granted to client "claude"
    And my olive oil "Aceite de oliva virgen extra"
    And a food "Patatas fritas" with 312 kcal per 100 g
    When the chat logs 150 g of "Patatas fritas" with 5 ml of "Aceite de oliva virgen extra" as extra
    Then the last entry is 4.55 g of "Aceite de oliva virgen extra", from 5 ml, declared
    And the oil line says it is extra on top of the frying fat of "Patatas fritas"

  Scenario: Oil in the pan is an estimate, not all absorbed
    Given writing is granted to client "claude"
    And my olive oil "Aceite de oliva virgen extra"
    And a food "Pechuga de pollo troceada" with 110 kcal per 100 g
    When the chat logs 150 g of "Pechuga de pollo troceada" cooked in 10 ml of "Aceite de oliva virgen extra"
    Then the last entry is 9.1 g of "Aceite de oliva virgen extra", estimated
    And the oil line says Fitit does not assume it was all absorbed

  Scenario: Oil for two servings puts half in mine
    Given writing is granted to client "claude"
    And my olive oil "Aceite de oliva virgen extra"
    When the chat logs 10 ml of "Aceite de oliva virgen extra" split between 2 servings
    Then the last entry is 4.55 g of "Aceite de oliva virgen extra", from 5 ml, declared
    And the chat is told 9.1 g were split between 2 servings and 1 was eaten

  Scenario: Cooked grams of a raw profile are not logged
    Given writing is granted to client "claude"
    And a catalogue food "Pollo, pechuga, sin piel, cruda" with 112 kcal per 100 g
    When the chat logs 150 g of "Pollo, pechuga, sin piel, cruda" weighed cooked
    Then nothing is logged
    And the chat is told Fitit does not convert with cooking factors

  Scenario: Cooked grams of a food whose state Fitit does not know are pending
    Given writing is granted to client "claude"
    And a food "Pechuga de pollo troceada" with 110 kcal per 100 g
    When the chat logs 150 g of "Pechuga de pollo troceada" weighed cooked
    Then the last entry is 150 g of "Pechuga de pollo troceada", weighed cooked
    And the line's raw or cooked check is pending

  Scenario: Grams of a raw profile without saying how they were weighed are pending
    Given writing is granted to client "claude"
    And a catalogue food "Pollo, pechuga, sin piel, cruda" with 112 kcal per 100 g
    When the chat logs 150 g of "Pollo, pechuga, sin piel, cruda" without saying how it was weighed
    Then the line's raw or cooked check is pending

  Scenario: On connecting, the chat learns how Fitit counts cooking fat
    When the chat connects
    Then Fitit tells it not to add oil to a fried food and to declare cooking fat with fat_for
