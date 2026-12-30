Feature: Dictating a session
  Whisper writes down what I say and nothing else happens here: what it means is
  read on the phone, the same way as what I type, and nothing is stored.

  Scenario: What I said comes back as text
    Given it hears "Remo T cuatro de diez con cincuenta y cinco"
    When I dictate
    Then the text is "Remo T cuatro de diez con cincuenta y cinco"

  Scenario: Nothing was heard
    Given it hears nothing
    When I dictate
    Then it says "unreadable"

  Scenario: The service is down, which is not the same as not understanding me
    Given the hearing service is down
    When I dictate
    Then it says "busy"

  Scenario: The free quota is spent
    Given the hearing quota for the day is spent
    When I dictate
    Then it says "quota"

  Scenario: With no key there is no dictation
    Given dictation is not set up
    When I dictate
    Then it answers 503

  Scenario: A note that is too long is not sent anywhere
    Given it hears "algo"
    When I dictate a note of 3 MB
    Then it answers 413
