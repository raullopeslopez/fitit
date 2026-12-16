Feature: What a discovery question costs the server
  Every call to the discovery engine leaves one log line with counts only: the
  surface it came from, the mode, how many candidates the engine looked at and how
  many it returned, the statements it sent to the database, the bytes of the
  answer and the milliseconds the engine took. No user, no food names, nothing
  the user typed. And the backend never reaches the web or a language model to
  answer it: looking outside, when allowed, is the chat's job (#424).

  What only the chat client sees (its tokens, its own searches) is not measured
  here. Contract: docs/benchmark-descubrimiento.md (#426).

  Background:
    Given my chat account is linked to my Fitit diary
    And reading is granted to client "claude"
    And the shared catalogue has 12 foods with 20 g of protein per 100 g

  Scenario: The chat's question leaves one line of counts
    When the chat asks for alternatives with at least 10 g of protein per 100 g, excluding "sardinas"
    Then one discovery line is logged for "mcp"
    And it says mode "hibrido" from "default", 12 candidates in the pool and 6 returned
    And it says the chat may not look outside, because "enough_internal"
    And it gives the database statements, the bytes of the answer and the milliseconds
    And it names no food, no user and nothing I typed

  Scenario: Several questions in one call are one line
    When the chat asks for hibrido and habitual alternatives in one call
    Then one discovery line is logged for "mcp"
    And it says modes "hibrido,habitual"

  Scenario Outline: The app's questions leave the same line, with the statements it really sent
    Given the statements sent to the database are counted
    When the app asks "<endpoint>"
    Then one discovery line is logged for "<surface>"
    And its statement count is the number really sent to the database
    And its byte count is the size of the answer

    Examples:
      | endpoint                     | surface           |
      | /foods/discover              | rest_discover     |
      | /foods/discover/batch        | rest_batch        |
      | /foods/discover/alternatives | rest_alternatives |

  Scenario Outline: No question makes the backend reach the web or a language model
    Given I have eaten "Proteico 00" this week
    And every call the backend makes outside Fitit is counted
    When the chat asks for <mode> alternatives with external "<external>"
    And the app asks for <mode> candidates and alternatives
    Then the backend made 0 calls outside Fitit

    Examples:
      | mode           | external  |
      | habitual       | if_needed |
      | hibrido        | if_needed |
      | descubrimiento | if_needed |
      | hibrido        | requested |
      | descubrimiento | requested |
      | hibrido        | never     |
