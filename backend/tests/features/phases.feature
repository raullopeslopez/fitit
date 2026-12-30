Feature: Phases with a name, a start and a history
  The point of the app is to know myself well enough to change phase: lose five
  kilos now, then a bulk. A phase is what my goal was, from the day it started
  to the day the next one did. Changing phase never rewrites the days already
  lived, and the phases before can be put side by side with their own figures:
  facts, no verdict.

  Scenario: A new account has no phase yet
    When I ask for my phases
    Then I have no current phase
    And I have no previous phases

  Scenario: Choosing a phase starts it today
    When I start a "cut" phase
    Then my current phase is "cut" since today
    And my goal is "cut"

  Scenario: A phase can start on a day already gone
    When I start a "cut" phase 11 days ago
    Then my current phase is "cut" since 11 days ago
    And it has lasted 12 days

  Scenario: Starting a phase closes the one before
    Given I started a "maintain" phase 30 days ago
    When I start a "cut" phase 10 days ago
    Then my current phase is "cut" since 10 days ago
    And my previous phases are "maintain"
    And the "maintain" phase ended 11 days ago

  Scenario: Changing my mind the same day does not leave a phase of no days
    Given I started a "maintain" phase 30 days ago
    And I started a "cut" phase today
    When I start a "gain" phase
    Then my current phase is "gain" since today
    And my previous phases are "maintain"

  Scenario: Changing my goal in the profile is changing phase
    Given I started a "maintain" phase 30 days ago
    When I set my goal to "cut" in the profile
    Then my current phase is "cut" since today
    And my previous phases are "maintain"

  Scenario: Sending the same goal again does not start another phase
    Given I started a "cut" phase 5 days ago
    When I set my goal to "cut" in the profile
    Then my current phase is "cut" since 5 days ago
    And I have no previous phases

  Scenario: Changing phase does not rewrite today's frozen target
    Given my daily target is 2200 kcal
    And I started a "cut" phase 5 days ago
    And today's diary has been read
    When I start a "gain" phase
    Then what today's diary says I was aiming for has not moved

  Scenario: A phase cannot start in the future
    When I try to start a "cut" phase 3 days from now
    Then the phase is refused

  Scenario: A phase cannot start before the current one did
    Given I started a "maintain" phase 10 days ago
    When I try to start a "cut" phase 20 days ago
    Then the phase is refused

  Scenario: A phase in figures
    Given I started a "cut" phase 9 days ago
    And I weighed 83.0 kg 9 days ago
    And I weighed 82.6 kg 5 days ago
    And I weighed 81.6 kg 1 days ago
    And I ate a whole day of 2100 kcal 3 days ago
    And I ate a whole day of 2400 kcal 2 days ago
    And I trained 2 days ago
    When I ask for my phases
    Then the current phase went from 83.0 to 81.6 kg
    And the current phase changed -0.4 kg
    And the current phase averaged 2250 kcal a day over 2 whole days
    And the current phase has 1 sessions

  Scenario: The change is from average to average, never between two loose weigh-ins
    Given I started a "cut" phase 9 days ago
    And I weighed 83.0 kg 9 days ago
    And I weighed 82.4 kg 1 days ago
    When I ask for my phases
    Then the current phase change in weight is unknown

  Scenario: A day with a single shake logged is not a day of eating 106 kcal
    Given I started a "cut" phase 9 days ago
    And I ate a whole day of 2400 kcal 3 days ago
    And I ate 106 kcal 2 days ago
    When I ask for my phases
    Then the current phase averaged 2400 kcal a day over 1 whole days

  Scenario: A session told to the chat counts, even without sets
    Given I started a "cut" phase 9 days ago
    And I told the chat I ran 2 days ago
    When I ask for my phases
    Then the current phase has 1 sessions

  Scenario: Without two weigh-ins the change is unknown, not zero
    Given I started a "cut" phase 9 days ago
    And I weighed 83.0 kg 4 days ago
    When I ask for my phases
    Then the current phase change in weight is unknown

  Scenario: A phase with nothing eaten has no average, not zero
    Given I started a "cut" phase 9 days ago
    When I ask for my phases
    Then the current phase average is unknown

  Scenario: What I eat on the days I train, next to the days I don't
    Given I started a "cut" phase 9 days ago
    And I ate a whole day of 2610 kcal 3 days ago
    And I trained 3 days ago
    And I ate a whole day of 2010 kcal 2 days ago
    And I ate a whole day of 2190 kcal 1 days ago
    When I ask for my phases
    Then the current phase averaged 2610 kcal on training days
    And the current phase averaged 2100 kcal on rest days

  Scenario: The phases before keep their own figures
    Given I started a "gain" phase 20 days ago
    And I weighed 80.0 kg 20 days ago
    And I weighed 81.0 kg 16 days ago
    And I weighed 82.0 kg 12 days ago
    And I started a "cut" phase 10 days ago
    And I weighed 80.0 kg 5 days ago
    And I weighed 79.0 kg 1 days ago
    When I ask for my phases
    Then the current phase changed -0.6 kg
    And the "gain" phase changed +0.5 kg
