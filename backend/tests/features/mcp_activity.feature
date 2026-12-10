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

  # --- Reading ------------------------------------------------------------------

  Scenario: A mixed session reads back as one session of 45 minutes
    Given writing is granted to client "claude"
    And the chat logged yesterday's mixed session
    When the chat reads yesterday's activity
    Then yesterday has 1 session lasting 45 min, timed by its blocks
    And its blocks keep their speeds: walk 5-5.5 km/h and run 6.5-8.5 km/h

  Scenario: Blocks joined to a workout with sets count once, by the blocks
    Given writing is granted to client "claude"
    And yesterday I logged a workout "Pierna" with 3 sets 20 minutes apart in the app
    And the chat logged yesterday's session of 15 min of strength into "Pierna"
    When the chat reads yesterday's activity
    Then yesterday has 1 session lasting 15 min, timed by its blocks
    And that session has 3 sets
    And yesterday's activity adds up to 15 min

  Scenario: A workout with only sets is timed by its sets
    Given yesterday I logged a workout "Pierna" with 3 sets 20 minutes apart in the app
    When the chat reads yesterday's activity
    Then yesterday has 1 session lasting 40 min, timed by its sets

  Scenario: Synced steps come with the day, as the phone counted them
    Given the phone synced 8000 steps for yesterday
    When the chat reads yesterday's activity
    Then yesterday's steps are 8000, synced

  Scenario: A day with nothing recorded is unknown, not a rest day
    When the chat reads yesterday's activity
    Then yesterday's steps are unknown
    And yesterday has no sessions recorded, which does not mean rest
    And yesterday's activity adds up to nothing known

  Scenario: Today is still going
    Given the phone synced 3000 steps for today
    When the chat reads today's activity
    Then today is marked as not finished
    And today's steps are 3000, still counting

  Scenario: A range reads oldest first, and is limited
    Given the phone synced 8000 steps for yesterday
    When the chat reads the activity of the last 3 days
    Then it gets 3 days, oldest first, ending today
    When the chat reads the activity of the last 40 days
    Then the chat is told it can read at most 31 days at once

  Scenario: Reading activity needs only reading, and writes nothing
    Given another user has a workout yesterday
    When the chat reads yesterday's activity
    Then yesterday has no sessions recorded, which does not mean rest
    And nothing was written for the chat

  Scenario: Reading activity is marked read-only
    When the chat lists the tools
    Then get_activity is marked read-only

  # --- Energy balance in the food day ---------------------------------------------

  Scenario: Over the target with the expenditure unknown
    Given my kcal target is 2200
    And yesterday I ate 2500 kcal over breakfast, lunch and dinner
    When the chat reads yesterday's food day
    Then the energy says 300 kcal over the target
    And the balance is unknown, because the expenditure is unknown
    And my kcal target is still 2200

  Scenario: With profile, weight and steps, the balance is estimated
    Given my kcal target is 2200
    And my profile is male, 180 cm, born in 1990
    And I weighed 80 kg yesterday
    And the phone synced 8000 steps for yesterday
    And yesterday I ate 2500 kcal over breakfast, lunch and dinner
    When the chat reads yesterday's food day
    Then the expenditure is my sedentary basal plus 320 kcal of steps, as a basal estimate
    And the balance is what I ate minus that expenditure
    And the energy says 300 kcal over the target

  Scenario: A day still going has no balance
    Given my profile is male, 180 cm, born in 1990
    And I weighed 80 kg yesterday
    And the phone synced 3000 steps for today
    When the chat reads today's food day
    Then the balance is unknown, because the day is not over

  Scenario: A day with two meals logged has no balance
    Given my profile is male, 180 cm, born in 1990
    And I weighed 80 kg yesterday
    And the phone synced 8000 steps for yesterday
    And yesterday I ate 1500 kcal over breakfast and lunch
    When the chat reads yesterday's food day
    Then the balance is unknown, because the intake may be incomplete

  Scenario: Several days carry the same energy as one
    Given my profile is male, 180 cm, born in 1990
    And I weighed 80 kg yesterday
    And the phone synced 8000 steps for yesterday
    And yesterday I ate 2500 kcal over breakfast, lunch and dinner
    When the chat reads yesterday's food day
    And the chat reads the food days from yesterday to today
    Then yesterday's energy is the same in both
    And the app reads the same energy for yesterday

  # --- The epic's acceptance case, end to end (#433) -----------------------------

  Scenario: Strength, walking and running on the treadmill, told once, retried, never counted twice
    Given writing is granted to client "claude"
    And my profile is male, 180 cm, born in 1990
    And I weighed 80 kg yesterday
    And the phone synced 8000 steps for yesterday
    And yesterday I ate 2500 kcal over breakfast, lunch and dinner
    When the chat logs yesterday's mixed session on the treadmill with request id "acc-1"
    And the chat logs yesterday's mixed session on the treadmill with request id "acc-1"
    Then both answers are the same session
    And yesterday has 1 workout
    When the chat reads yesterday's food day
    Then the activity is 380-500 kcal: steps, strength and only what running adds over its steps
    And the balance is what I ate minus that expenditure
