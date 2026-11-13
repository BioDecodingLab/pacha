Feature: UC-34 Trigger retraining
  An ML practitioner reads how often the current model's proposals were corrected and
  decides whether to ask for a retrain. A retraining request is recorded «Pendiente»,
  signed and addressed to the coordinators and the ML practitioners.
  Every person, station, model and figure is invented.

  Background:
    Given Nadia is an identified ML practitioner

  @UC-34 @flow-main
  Scenario: Corrections that reach a category's alert line make PACHA recommend a retrain, and the request is recorded
    Given PACHA-Sierra v3 is the current model
    And 640 sequences were answered with its proposals, with 71 corrections
    And the tapir scored a precision of 0.94 in the evaluation on which PACHA-Sierra v3 was accepted
    And the tapir got 50 suggestions in each of May, September and October, all at stations PACHA-Sierra v3 never saw
    And people corrected 3 tapir suggestions in May, 7 in September and 11 in October
    And 6 of the tapir's 11 corrections in October come from deployment LOM16_R2
    And three tapir tracks of October still wait for a Final answer
    And the puma was right on all 16 of its test tracks
    And the puma got 50 suggestions in October, with 1 correction
    And the Andean guan has no test animal
    And the coatí de montaña, which PACHA-Sierra v3 does not know, has 41 crops in Final answers
    And the organisation's minimum of crops is 150, the default
    When Nadia asks for the corrections since PACHA-Sierra v3 became current
    Then PACHA shows 640 sequences answered with its proposals and 71 corrections
    And the tapir has an expected correction rate of 6%
    And the tapir has correction rates of 6% in May, 14% in September and 22% in October
    And the tapir's alert line is 10 corrections in a month of 50 suggestions, which is 20%
    And PACHA shows the 50 suggestions of each month beside the line
    And the three tapir tracks that wait for a Final answer count neither as suggestions nor as corrections
    And PACHA lists the tapir under «Pasan la línea de alerta»
    And PACHA shows the banner «PACHA recomienda reentrenar: la tasa del tapir pasó su línea en octubre (22 % frente a 20 %)»
    And the puma has an expected rate of 19% and a line of 19 corrections in a month of 50 suggestions, which is 38%
    And the puma is not listed under «Pasan la línea de alerta»
    And the Andean guan is marked «sin comprobar» with the flat line of 15%
    And PACHA lists the coatí de montaña with 41 crops of the 150 it needs
    And each deployment shows by its code, such as LOM16_R2, with no position
    When Nadia triggers the retrain for Monitoreo 2026, with the species as the target field and her reasons
    Then PACHA shows the request recorded, «Pendiente», signed by Nadia
    And the request is addressed to the coordinators and the ML practitioners

  @UC-34 @flow-V1
  Scenario: The practitioner decides not to retrain yet, and nothing is recorded
    Given the Andean fox has an expected correction rate of 3%
    And the Andean fox has 5 corrections in its 73 suggestions of the month
    When Nadia asks for the corrections since the current model was set
    Then PACHA shows the Andean fox at 7%, under its alert line of 9 corrections, which is 12%
    When Nadia decides not to retrain yet
    Then nothing is recorded

  @UC-34 @flow-V2
  Scenario: The summary per deployment shows each group's corrections with no alert line and no recommendation
    Given the tapir has 11 corrections in October
    And deployment LOM16_R1 has 3 tapir corrections in 12 suggestions, and LOM16_R2 has 6 in 14
    And the other deployments have 2 tapir corrections in 24 suggestions
    When Nadia opens the summary per deployment
    Then PACHA shows each deployment by its code, with its corrections, its suggestions and its correction rate
    And PACHA shows no position, no alert line and no recommendation
    When Nadia triggers the retrain with LOM16_R1 and LOM16_R2 in its scope
    Then PACHA shows the request recorded, «Pendiente», signed by Nadia
    And the request is addressed to the coordinators and the ML practitioners

  @UC-34 @flow-V3
  Scenario: Withdrawing a pending request records the reason, the name and the date
    Given PACHA-Sierra v4, accepted on 30 October, already knows the margay
    And Nadia's request of 20 October for the margay is «Pendiente»
    And today is 3 November 2026
    When Nadia withdraws that request, giving that reason
    Then PACHA shows the request «Retirado», with her reason, her name and the date
    And the date of the withdrawal reads 3 November 2026

  @UC-34 @flow-E1
  Scenario: With no answers on the model's proposals PACHA shows no correction rate but still counts the crops of new species
    Given PACHA-Sierra v4 became current this morning, and nobody has answered with its proposals yet
    And the coatí de montaña, which PACHA-Sierra v4 does not know, has 41 crops in Final answers
    When Nadia asks for the corrections since PACHA-Sierra v4 became current
    Then PACHA says that nobody answered with the proposals of PACHA-Sierra v4
    And PACHA shows no correction rate
    And PACHA lists the coatí de montaña with 41 crops of the 150 it needs
    And PACHA recommends no retrain
    When Nadia decides not to retrain yet
    Then nothing is recorded

  @UC-34 @flow-E2
  Scenario: A new scope joins a pending request instead of creating a second one
    Given Nadia asked on 14 October for a retrain for Monitoreo 2026 · R2, once the tapir's corrections reached its line
    And that request of 14 October is still «Pendiente»
    And a request of 2 September for the Andean bear returned to «Pendiente» when the version that named it was deleted
    And on 31 October the margay, which PACHA-Sierra v3 does not know, reaches 150 crops in Final answers
    And today is 31 October 2026
    When Nadia triggers a retrain for the whole of Monitoreo 2026
    Then PACHA shows the two pending requests, of 14 October and of 2 September
    When Nadia picks the request of 14 October and adds the new scope to it, with the margay as her reason
    Then PACHA shows that request with both scopes, each addition with its date, her name and its reason
    And the addition of Monitoreo 2026 · R2 is dated 14 October, and the addition of the whole survey 31 October 2026
    And the request of 14 October stays «Pendiente»
    And PACHA records no new request, and the request of 2 September does not change

  @UC-34 @flow-E3
  Scenario: A change of current model while reading leaves the request on the summary that was read
    Given Nadia reads the summary of PACHA-Sierra v4
    And Olga, an expert, makes PACHA-Sierra v3 current again at 10:05
    When Nadia triggers the retrain
    Then PACHA shows that PACHA-Sierra v3 is current since 10:05, set by Olga
    When Nadia keeps the summary she read
    Then PACHA records the request on the summary of PACHA-Sierra v4
    And the request names PACHA-Sierra v4 and the change to PACHA-Sierra v3
    And PACHA shows the request recorded, «Pendiente», signed by Nadia
    And the request is addressed to the coordinators and the ML practitioners
