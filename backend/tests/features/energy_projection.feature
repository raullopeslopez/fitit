Feature: Decide dinner from today's activity in the app and chat
  Both clients read the same diary. The fixed target, habitual expenditure
  and closed balance keep their own meanings beside the conditional projection.

  Scenario: Preview dinner before deciding whether to log it
    Given the open food diary of the shared projection fixture
    When I read that date in the app, get_day and get_days
    Then all three return the fixture projection beside the original energy and target
    When I preview the fixture dinner in the app and chat
    Then both return the fixture dinner projection
    And reading my diary again returns the original entries, target and energy

  Scenario: Zero measured steps and a missing sync give different answers
    Given an open food day with a weighed profile and no step sync
    When I read that date in the app, get_day and get_days
    Then the missing steps leave the activity and projection unknown
    When the phone syncs zero steps and I read the day again
    Then the projection uses zero recorded activity

  Scenario: A treadmill walk already counted by the phone uses the weight on its date
    Given a day with 3000 steps, an overlapping walk and a later weighing
    When I read that date in the app, get_day and get_days
    Then both the weight and the net activity come from that day

  Scenario Outline: The civil clock changes but the food day closes at 04:00
    Given a complete diary on <date> when the Madrid clocks change
    When I read that date in the app, get_day and get_days at 03:59 the next day
    Then the food day is open with <hours> hours of civil rest and no accumulated total
    When I read that date in the app, get_day and get_days at 04:00 the next day
    Then the food day is closed and the accumulated expenditure matches the closed estimate

    Examples:
      | date       | hours |
      | 2026-03-29 | 23    |
      | 2026-10-25 | 25    |
