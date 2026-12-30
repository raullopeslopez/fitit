Feature: How am I doing, at a glance
  Resumen opens on the average of my weight and what I did in the last four
  weeks. One request brings it all. Today never counts, a day half logged is not
  a day of eating little, and what nobody measured is unknown, never zero.

  Scenario: The average of my weight, and how far it is from the first one
    Given a "cut" phase that started 60 days ago
    And I weighed 101.0, 100.0 and 99.0 kg 50, 40 and 1 days ago
    And I weighed 98.0 kg 0 days ago
    When I open the summary
    Then my average weight is 98.5 kg over 2 weigh-ins
    And it is 2.0 kg less than 40 days ago
    And the weigh-in of 1 days ago has no average of its own

  Scenario: Starting a phase, the average I bring is where it starts
    Given I weighed 80.0, 81.0 and 82.0 kg 9, 5 and 2 days ago
    And a "gain" phase that started 0 days ago
    When I open the summary
    Then my average weight is 81.0 kg over 3 weigh-ins
    And there is no change in weight yet
    And the period has 0 days and nothing in it

  Scenario: One weigh-in is not an average
    Given a "cut" phase that started 60 days ago
    And I weighed 98.0 kg 3 days ago
    When I open the summary
    Then my average weight is unknown
    And my last weigh-in was 98.0 kg

  Scenario: The last four weeks, up to yesterday
    Given a "cut" phase that started 90 days ago
    And I ate a whole day of 2400 kcal 1 days ago
    And I ate a whole day of 2700 kcal 10 days ago
    And I ate a whole day of 3000 kcal 0 days ago
    And I ate a whole day of 3000 kcal 29 days ago
    And only a snack of 100 kcal 3 days ago
    And I ran 0, 2, 28 and 40 days ago
    And I walked 9000, 6000 and 8000 steps 0, 1 and 20 days ago
    And I walked 5000 steps 30 days ago
    When I open the summary
    Then the period has 28 days
    And I averaged 2550 kcal over 2 whole days
    And I trained 2 times, and 1 the four weeks before
    And I averaged 7000 steps, and 5000 the four weeks before
    And the weeks averaged unknown, unknown, 2700 and 2400 kcal
    And the weeks had 1, 0, 0 and 1 sessions

  Scenario: A young phase counts from its first day, and has no before
    Given a "cut" phase that started 10 days ago
    And I ran 12 and 3 days ago
    When I open the summary
    Then the period has 10 days
    And I trained 1 times, with no four weeks before

  Scenario: Without a phase there is still a summary
    When I open the summary
    Then I have no phase in the summary
    And my average weight is unknown
    And the period has 28 days
