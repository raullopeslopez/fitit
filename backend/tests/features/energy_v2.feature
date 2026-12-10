Feature: Energy V2 in the food day: the scenario and when a day closes (#449)
  Before dinner the balance is still unknown, and with reason. What the chat can
  say is the scenario: what I ate so far minus my usual expenditure, «if the day
  ended now and I spent what I usually spend». It is not a forecast, it never adds
  today's activity, and it is unknown, with its reason, when something is missing
  (docs/energia-v2.md §2). A past day closes for the balance by policy B: the plan
  with every meal said, or three meals without a plan, never a week answered «No»
  nor a meal of the plan answered «no sé» (§3). The chat and the app read the same.
  All data is made up: a test user of 80 kg.

  Background:
    Given my chat account is linked to my Fitit diary
    And the chat calls as client "claude"
    And reading is granted to client "claude"

  # --- The scenario (docs/energia-v2.md §6 fixtures) ------------------------------

  Scenario: Before dinner, the scenario says where I would be against my usual expenditure
    Given my kcal target is 2569
    And for the last 14 days I ate 2910 kcal a day in three meals, weighing a steady 80 kg
    And today I ate 1823 kcal over breakfast and lunch
    And the phone synced 3000 steps for today
    When the chat reads today's food day
    Then the scenario is -1090 kcal against a measured usual expenditure of 2910
    And 746 kcal are left of the target
    And the scenario does not add today's activity
    And the balance is unknown, because the day is not over and two meals may not be all
    And the usual expenditure comes with my 80 kg trend weight of yesterday
    And the energy method is "energy/2"
    And the app reads the same energy for today

  Scenario: Without a target the scenario is still there
    Given for the last 14 days I ate 2910 kcal a day in three meals, weighing a steady 80 kg
    And today I ate 1823 kcal over breakfast and lunch
    When the chat reads today's food day
    Then the scenario is -1090 kcal against a measured usual expenditure of 2910
    And nothing is said about what is left of the target
    And the app reads the same energy for today

  Scenario: A day with nothing logged has no scenario, and it is not zero eaten
    Given my profile is male, 180 cm, born in 1990
    And I weighed 80 kg yesterday
    When the chat reads today's food day
    Then the scenario is unknown because "no_entries"
    And the usual expenditure is still shown, from the formula
    And the app reads the same energy for today

  Scenario: An entry with unknown kcal makes the scenario unknown, not a floor
    Given my kcal target is 2569
    And my profile is male, 180 cm, born in 1990
    And I weighed 80 kg yesterday
    And today I ate 1823 kcal over breakfast and lunch
    And today I also ate something whose kcal nobody knows
    When the chat reads today's food day
    Then the scenario is unknown because "intake_has_unknown_kcal"
    And nothing is said about what is left of the target
    And the app reads the same energy for today

  Scenario: Without weighings or profile there is no usual expenditure to compare with
    Given today I ate 1823 kcal over breakfast and lunch
    When the chat reads today's food day
    Then the scenario is unknown because "reference_unknown"
    And the app reads the same energy for today

  Scenario: A past day has its scenario beside the balance, not instead of it
    Given my profile is male, 180 cm, born in 1990
    And I weighed 80 kg yesterday
    And the phone synced 8000 steps for yesterday
    And yesterday I ate 2500 kcal over breakfast, lunch and dinner
    When the chat reads yesterday's food day
    Then the balance is there, and the intake completeness is "inferred_from_meals"
    And the scenario of the closed day is what I ate minus my usual expenditure
    And the app reads the same energy for yesterday

  # --- When a past day closes for the balance (policy B) --------------------------

  Scenario: Two meals, with every meal of the plan said, close the day
    Given my profile is male, 180 cm, born in 1990
    And I weighed 80 kg yesterday
    And the phone synced 8000 steps for yesterday
    And yesterday I ate 1500 kcal over breakfast and lunch
    And yesterday's plan had breakfast and lunch, both said
    When the chat reads yesterday's food day
    Then the balance is there, and the intake completeness is "declared"
    And the app reads the same energy for yesterday

  Scenario: Four meals with a «no sé» in the plan do not close the day
    Given my profile is male, 180 cm, born in 1990
    And I weighed 80 kg yesterday
    And the phone synced 8000 steps for yesterday
    And yesterday I ate 2500 kcal over breakfast, lunch, snack and dinner
    And yesterday's plan had four meals, one answered «no sé»
    When the chat reads yesterday's food day
    Then the balance is unknown because "plan_meal_unknown", and the intake completeness is "unknown"
    And the app reads the same energy for yesterday

  Scenario: A week answered «No» never closes its days
    Given my profile is male, 180 cm, born in 1990
    And I weighed 80 kg yesterday
    And the phone synced 8000 steps for yesterday
    And yesterday I ate 2500 kcal over breakfast, lunch and dinner
    And the weekly review covering yesterday was answered «No»
    When the chat reads yesterday's food day
    Then the balance is unknown because "week_answered_no", and the intake completeness is "unknown"
    And the app reads the same energy for yesterday

  # --- What the chat is told ------------------------------------------------------

  Scenario: The chat is told the scenario is a condition, not a forecast
    When the chat connects
    Then Fitit tells it the scenario is not a forecast nor the balance
    And never to add today's activity to it nor to eat the activity back
    And to say why it is unknown, and where the usual expenditure comes from
