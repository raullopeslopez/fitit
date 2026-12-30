Feature: Logging a session after it happened
  Most sessions are thought up in the gym and written down later, all at once:
  five exercises typed or dictated in four minutes. Those minutes time the
  writing, not the training, so a set logged that way says so and never
  measures the session. If I want the length on record, I say it.

  Scenario: Five exercises written in four minutes are not a four-minute session
    Given a workout today
    And 5 sets written down over the last 4 minutes
    Then the workout has no length

  Scenario: Sets logged live still measure, whatever was written afterwards
    Given a workout today
    And a set logged live 50 minutes ago
    And a set logged live 20 minutes ago
    And a set written down 1 minutes ago
    Then the workout took 30 minutes

  Scenario: A written set says it carries no moment
    Given a workout today
    And a set written down 1 minutes ago
    And a set logged live 1 minutes ago
    Then the first set is not timed and the second is

  Scenario: The length I say is the length
    Given a workout today
    And a set logged live 50 minutes ago
    And a set logged live 20 minutes ago
    When I say it took 45 minutes
    Then the workout took 45 minutes
    And that length is mine
    And the day feed says it took 45 minutes
    And the activity of the day says 45 minutes, stated

  Scenario: Taking back what I said brings the measure back
    Given a workout today
    And a set logged live 50 minutes ago
    And a set logged live 20 minutes ago
    When I say it took 45 minutes
    And I take the length back
    Then the workout took 30 minutes
    And that length is measured

  Scenario: Saying the length does not touch the name
    Given a workout today called "Espalda"
    When I say it took 45 minutes
    Then it is still called "Espalda"

  Scenario: A length of nothing is refused
    Given a workout today
    When I say it took 0 minutes
    Then it is refused

  Scenario: The session was yesterday
    Given a workout today
    And a set written down 1 minutes ago
    When I move it to 1 days ago
    Then it belongs to 1 days ago, with its set
    And today has no workouts

  Scenario: Moving it does not take the other session of the day with it
    Given a workout today
    And another workout today
    When I move it to 1 days ago
    Then today still has the other one

  Scenario: A workout that is gone cannot be moved
    Given a workout that does not exist
    When I move it to 1 days ago
    Then it is not found

  Scenario: Opening the screen and logging nothing leaves nothing behind
    Given a workout today
    When I leave it empty
    Then today has no workouts

  Scenario: Leaving never deletes a session with sets
    Given a workout today
    And a set written down 1 minutes ago
    When I leave it empty
    Then it belongs to 0 days ago, with its set

  Scenario: Leaving never deletes a walk the chat logged
    Given a workout today that only has a block of cardio
    When I leave it empty
    Then today still has it

  # The chat writes blocks, not sets. Without them the app listed those sessions
  # as if nothing had been done (#526).
  Scenario: What the chat wrote travels with the workout
    Given a workout from 2 days ago
    And the chat wrote a 45 minute run of 5 km in it
    When I look at my training days
    Then that workout shows one 45 minute run of 5 km
    And opening it shows the same
