Feature: The exercises I do, with what I did last time
  The training screen opens on my own exercises, the ones I do most first, each
  with its last sets under the name. One answer carries all of it, so the phone
  can keep it and the screen still opens in a basement with no signal.

  Scenario: What I do most comes first
    Given I trained "Remo T" 9, 6 and 3 days ago
    And I trained "Dominadas" 3 days ago
    When I ask for my exercises
    Then they come as "Remo T", "Dominadas"

  Scenario: Sessions count, not sets
    Given I trained "Remo T" 6 and 3 days ago
    And I trained "Dominadas" 3 days ago with 6 sets
    When I ask for my exercises
    Then they come as "Remo T", "Dominadas"

  Scenario: On a tie, the most recent
    Given I trained "Remo T" 6 days ago
    And I trained "Dominadas" 3 days ago
    When I ask for my exercises
    Then they come as "Dominadas", "Remo T"

  Scenario: A habit from last year does not beat this month's
    Given I trained "Prensa" 200, 190, 180 and 170 days ago
    And I trained "Remo T" 3 days ago
    When I ask for my exercises
    Then they come as "Remo T", "Prensa"

  Scenario: Each one brings its last sets, in order
    Given I trained "Remo T" 6 days ago with 40 x 15, 40 x 15
    And I trained "Remo T" 3 days ago with 55 x 10, 55 x 9
    When I ask for my exercises
    Then "Remo T" last went 55 x 10, 55 x 9, 3 days ago

  Scenario: And the bar a set has to clear to be a record
    Given I trained "Remo T" 6 days ago with 60 x 5, 40 x 15
    And I trained "Remo T" 3 days ago with 55 x 10
    When I ask for my exercises
    Then the marks of "Remo T" are 60 at 5, 55 at 10, 40 at 15

  Scenario: The session I am in is not its own last time
    Given I trained "Remo T" 3 days ago with 40 x 15
    And I am training "Remo T" now with 55 x 10
    When I ask for my exercises from the session I am in
    Then "Remo T" last went 40 x 15, 3 days ago

  Scenario: One I created and never logged comes last, with nothing
    Given an exercise "Hip thrust" with no sets
    And I trained "Remo T" 3 days ago
    When I ask for my exercises
    Then they come as "Remo T", "Hip thrust"
    And "Hip thrust" has no last time

  Scenario: Cardio brings its minutes and its distance
    Given I did 25 minutes and 3 km of "Cinta" 3 days ago
    When I ask for my exercises
    Then "Cinta" last went 25 minutes and 3 km
