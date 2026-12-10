Feature: Strength sets told to the chat (MCP, #441)
  «Hoy he hecho press banca: 60x10, 70x8, 80x6» are real sets: the chat logs them
  as sets of the app, with their exercise, load and reps, so they count in history,
  records and progress like the ones tapped on the phone. Fitit resolves the
  exercise against the user's own, never merges by resemblance, and keeps the
  session's time as it was: chat sets carry no moment worth timing.

  Background:
    Given my chat account is linked to my Fitit diary
    And the chat calls as client "claude"
    And reading is granted to client "claude"

  # --- Logging ----------------------------------------------------------------------

  Scenario: Sets with different loads join a session already in the app
    Given writing is granted to client "claude"
    And yesterday I logged a workout "Torso" with 8 sets of "Press banca" 5 minutes apart in the app
    When the chat adds to "Torso" 8 sets of "press banca" at 60, 60, 65, 65, 70, 70, 75 and 80 kg for 10, 10, 8, 8, 6, 6, 4 and 3 reps
    Then the answer says 8 sets were added and "Torso" has 16
    And "Torso" has 16 sets of "Press banca", the last 8 from the chat with those loads and reps
    And there is still one exercise called "Press banca"
    And "Torso" still lasts 35 min, timed by its sets
    And yesterday has 1 workout
    And the log of changes has the 8 added sets of "Torso"

  Scenario: Sets for a day with no workout make a new session
    Given writing is granted to client "claude"
    When the chat logs yesterday 3 sets of "Sentadilla" at 100 kg for 5 reps
    Then yesterday has one workout from the chat named "Sentadilla" with 3 sets
    And yesterday's session has no known duration

  Scenario: A day that already has a workout asks before making another
    Given writing is granted to client "claude"
    And yesterday I logged a workout "Pierna" with 3 sets in the app
    When the chat logs yesterday 3 sets of "Sentadilla" at 100 kg for 5 reps
    Then the chat is told yesterday already has "Pierna" with 3 sets, and how to go on
    And yesterday has 1 workout

  Scenario: Pounds are stored as kilos
    Given writing is granted to client "claude"
    When the chat logs yesterday 1 set of "Curl de bíceps" at 25 lb for 12 reps
    Then that set weighs 11.34 kg

  Scenario: A set with no load said carries no weight
    Given writing is granted to client "claude"
    When the chat logs yesterday 1 set of "Dominadas" with no load for 8 reps
    Then that set has 8 reps and no weight

  Scenario: A load without its unit is refused, not guessed
    Given writing is granted to client "claude"
    When the chat logs yesterday 1 set of "Sentadilla" at 100 with no unit for 5 reps
    Then the call is refused
    And yesterday has 0 workouts

  Scenario: Repeating a call after a lost reply does not add twice
    Given writing is granted to client "claude"
    And yesterday I logged a workout "Pierna" with 3 sets in the app
    When the chat adds to "Pierna" 2 sets of "Sentadilla" with request id "sets-1"
    And the chat adds to "Pierna" 2 sets of "Sentadilla" with request id "sets-1"
    Then both answers are the same
    And "Pierna" has 5 sets and 0 blocks

  Scenario: A call goes all or nothing
    Given writing is granted to client "claude"
    And yesterday I logged a workout "Pierna" with 3 sets in the app
    When the chat adds to "Pierna" sets of "Sentadilla" and of a cardio exercise "Cinta"
    Then the chat is told "Cinta" is not a strength exercise
    And "Pierna" has 3 sets and 0 blocks

  Scenario: Reading does not let the chat log sets
    When the chat logs yesterday 3 sets of "Sentadilla" at 100 kg for 5 reps
    Then the chat is told writing is not granted to client "claude"
    And yesterday has 0 workouts

  Scenario: Another user's workout is not found
    Given writing is granted to client "claude"
    And another user has a workout yesterday
    When the chat adds 1 set of "Sentadilla" to the other user's workout
    Then the chat is told that workout was not found
    And the other user's workout has no sets

  # --- Which exercise ---------------------------------------------------------------

  Scenario: A name that is close to several exercises is asked, not guessed
    Given writing is granted to client "claude"
    And I have the exercises "Press banca" and "Press banca inclinado"
    When the chat logs yesterday 1 set of "press de banca" at 60 kg for 10 reps
    Then the chat is told "press de banca" is unclear between "Press banca" and "Press banca inclinado", with their ids
    And yesterday has 0 workouts
    And there are 2 exercises

  Scenario: The chat picks the exercise by its id after asking
    Given writing is granted to client "claude"
    And I have the exercises "Press banca" and "Press banca inclinado"
    When the chat logs yesterday 1 set of the exercise "Press banca inclinado" by its id
    Then yesterday's set is of "Press banca inclinado"
    And there are 2 exercises

  Scenario: A new exercise is created only when the user said it is new
    Given writing is granted to client "claude"
    And I have the exercises "Press banca" and "Press banca inclinado"
    When the chat logs yesterday 1 set of the new exercise "Press banca agarre cerrado"
    Then yesterday's set is of "Press banca agarre cerrado"
    And there are 3 exercises

  Scenario: An exercise nobody has anything like is created
    Given writing is granted to client "claude"
    When the chat logs yesterday 3 sets of "Hip thrust" at 80 kg for 10 reps
    Then yesterday's set is of "Hip thrust"
    And there are 1 exercises

  # --- Reading ----------------------------------------------------------------------

  Scenario: The chat reads the sets of each session
    Given writing is granted to client "claude"
    And yesterday I logged a workout "Torso" with 8 sets of "Press banca" 5 minutes apart in the app
    And the chat added to "Torso" 2 sets of "Remo con barra" at 50 and 55 kg for 10 and 8 reps
    When the chat reads yesterday's activity with its sets
    Then that session lists 10 sets, the last two of "Remo con barra" at 50 and 55 kg from the chat
    And the first 8 sets are from the app

  Scenario: Without asking for them, the session only counts its sets
    Given yesterday I logged a workout "Pierna" with 3 sets in the app
    When the chat reads yesterday's activity
    Then that session has 3 sets and no set list

  # --- Correcting -------------------------------------------------------------------

  Scenario: The chat corrects a set it added
    Given writing is granted to client "claude"
    And the chat added to "Torso" 2 sets of "Remo con barra" at 50 and 55 kg for 10 and 8 reps
    When the chat corrects the second added set to 60 kg for 6 reps
    Then that set has 6 reps and weighs 60 kg
    And the log of changes has a set correction with its before and after

  Scenario: The chat removes a set it added
    Given writing is granted to client "claude"
    And the chat added to "Torso" 2 sets of "Remo con barra" at 50 and 55 kg for 10 and 8 reps
    When the chat removes the second added set
    Then "Torso" has 9 sets and 0 blocks

  Scenario: A set logged in the app is not the chat's to correct
    Given writing is granted to client "claude"
    And yesterday I logged a workout "Pierna" with 3 sets in the app
    When the chat corrects the first set of "Pierna" to 60 kg for 6 reps
    Then the chat is told that set was not logged by the chat
    And the first set of "Pierna" is as it was

  Scenario: The tools say what they do
    When the chat lists the tools
    Then log_sets is marked as writing and correct_sets as destructive
    And report_feedback accepts the activity tools
