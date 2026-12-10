Feature: Activity told to the chat (MCP)
  «Ayer hice 15 minutos de fuerza de pierna, 15 andando y 15 corriendo» is a real
  session, and the chat logs it as one: a workout of the day with blocks, no sets,
  reps or loads made up (docs/actividad.md). Fitit checks the contract, the day
  and who is writing; it never merges by resemblance, and never moves the plan's
  carbs for a session told after the fact.

  Background:
    Given my chat account is linked to my Fitit diary
    And the chat calls as client "claude"
    And reading is granted to client "claude"

  # --- Logging ----------------------------------------------------------------

  Scenario: A mixed session is logged in one call, as blocks and without sets
    Given writing is granted to client "claude"
    When the chat logs yesterday's session: 15 min of strength, 15 min walking at 5-5.5 km/h and 15 min running at 6.5-8.5 km/h
    Then the answer has one session for yesterday with 3 blocks, from the chat
    And its blocks are strength 15 min, walk 15 min at 5-5.5 km/h and run 15 min at 6.5-8.5 km/h
    And the session lasts 45 min in total
    And yesterday has one workout in the app, with no sets, named "Fuerza + andar + correr"
    And the log of changes has a creation for it

  Scenario: What nobody said stays unknown
    Given writing is granted to client "claude"
    When the chat logs today's session: about 20-30 min of cardio
    Then its only block lasts 20-30 min, estimated
    And its speed, distance, incline, intensity and step count are unknown

  Scenario: Repeating a call after a lost reply does not log twice
    Given writing is granted to client "claude"
    When the chat logs yesterday's session of 30 min walking with request id "act-1"
    And the chat logs yesterday's session of 30 min walking with request id "act-1"
    Then both answers are the same session
    And yesterday has 1 workout

  Scenario: The same request id with a different request is refused
    Given writing is granted to client "claude"
    When the chat logs yesterday's session of 30 min walking with request id "act-1"
    And the chat logs yesterday's session of 40 min walking with request id "act-1"
    Then the chat is told the request id was already used
    And yesterday has 1 workout

  Scenario: Reading does not let the chat log activity
    When the chat logs yesterday's session of 30 min walking
    Then the chat is told writing is not granted to client "claude"
    And yesterday has 0 workouts

  Scenario: A planned session is not a done one
    Given writing is granted to client "claude"
    When the chat logs tomorrow's session of 30 min walking
    Then the chat is told it can only log activity up to today
    And tomorrow has 0 workouts

  Scenario: A day too far back is refused
    Given writing is granted to client "claude"
    When the chat logs a session of 30 min walking 31 days ago
    Then the chat is told it can only log activity from 30 days ago

  Scenario: Several sessions go all or nothing
    Given writing is granted to client "claude"
    When the chat logs in one call a session yesterday and another tomorrow
    Then the chat is told it can only log activity up to today
    And yesterday has 0 workouts

  Scenario: A block with reps or kcal is refused, not trimmed
    Given writing is granted to client "claude"
    When the chat logs yesterday's session with a strength block of 10 reps
    Then the call is refused
    And yesterday has 0 workouts

  # --- A session that may already be there -------------------------------------

  Scenario: A day that already has a workout asks before logging another
    Given writing is granted to client "claude"
    And yesterday I logged a workout "Pierna" with 3 sets in the app
    When the chat logs yesterday's session of 30 min walking
    Then the chat is told yesterday already has "Pierna" with 3 sets, and how to go on
    And yesterday has 1 workout

  Scenario: Confirmed as a new session, it is logged beside the other
    Given writing is granted to client "claude"
    And yesterday I logged a workout "Pierna" with 3 sets in the app
    When the chat logs yesterday's session of 30 min walking as a new session
    Then yesterday has 2 workouts

  Scenario: Told it is the same session, the blocks join it and its sets stay
    Given writing is granted to client "claude"
    And yesterday I logged a workout "Pierna" with 3 sets in the app
    When the chat logs yesterday's session of 15 min of strength into "Pierna"
    Then yesterday has 1 workout
    And "Pierna" has 3 sets and 1 block

  Scenario: Blocks cannot join someone else's workout
    Given writing is granted to client "claude"
    And another user has a workout yesterday
    When the chat logs yesterday's session of 15 min of strength into the other user's workout
    Then the chat is told that workout was not found
    And the other user's workout has no blocks

  # --- Carbs --------------------------------------------------------------------

  Scenario: A session told to the chat does not move the plan's carbs
    Given writing is granted to client "claude"
    And today's lunch in the plan has no answer yet
    When the chat logs today's session: about 20-30 min of cardio
    Then today's plan is as it was

  # --- Correcting and taking back ------------------------------------------------

  Scenario: Correcting a session rewrites its blocks and keeps the before
    Given writing is granted to client "claude"
    And the chat logged yesterday's session of 30 min walking
    When the chat corrects that session to 20 min walking and 10 min running
    Then the session has blocks walk 20 min and run 10 min
    And the log of changes has a correction with 1 block before and 2 after

  Scenario: Taking back a session the chat logged removes it
    Given writing is granted to client "claude"
    And the chat logged yesterday's session of 30 min walking
    When the chat takes that session back
    Then yesterday has 0 workouts
    And the log of changes has a retirement for it

  Scenario: Taking back blocks never takes the sets
    Given writing is granted to client "claude"
    And yesterday I logged a workout "Pierna" with 3 sets in the app
    And the chat logged yesterday's session of 15 min of strength into "Pierna"
    When the chat takes "Pierna" back
    Then "Pierna" has 3 sets and 0 blocks

  Scenario: Someone else's workout cannot be corrected
    Given writing is granted to client "claude"
    And another user has a workout yesterday
    When the chat takes the other user's workout back
    Then the chat is told that workout was not found
    And the other user's workout is still there

  Scenario: Every activity tool says whether it reads or writes
    When the chat lists the tools
    Then log_activity is marked as writing and correct_activity as destructive
