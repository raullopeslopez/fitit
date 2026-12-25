Feature: Authentication
  Only I can touch my workouts, so the API requires a login.

  Scenario: Reject requests without a token
    When I create a workout without logging in
    Then I am refused with 401

  Scenario: Log in and use the token
    Given an account "raul" with password "s3cretpass"
    When I log in as "raul" with password "s3cretpass"
    Then I receive an access token
    And I can create a workout with that token

  Scenario: Reject a wrong password
    Given an account "raul" with password "s3cretpass"
    When I log in as "raul" with password "wrong"
    Then I am refused with 401

  # La sesión dura siete días desde la última vez que la usas, no desde que
  # entraste: usando la app no vuelves a ver la pantalla de entrar.
  Scenario: Using the app keeps the session alive
    Given an account "raul" with password "s3cretpass"
    And a session opened 6 days ago as "raul"
    When I renew my session
    Then I receive an access token
    And that session is still open in 6 days
    And I can create a workout with that token

  Scenario: A session left unused for a week cannot be renewed
    Given an account "raul" with password "s3cretpass"
    And a session opened 8 days ago as "raul"
    When I renew my session
    Then I am refused with 401
