# Written from the expanded use case UC-24, one scenario per flow, because the scenarios
# of the use cases are the acceptance tests (D-1047). Every person, station, model and
# dataset version is invented, and every number is the use case's own (D-1082).
Feature: Review the evaluation
  An expert judges an evaluation of a model, above all on the stations the model never
  saw, and records whether it is worth accepting. The verdict carries her reasons, her
  signature and its date. The verdict changes no model's state: only Accept the model
  (UC-25) makes a model Accepted or Rejected.

  Background:
    Given Elisa Montero is an identified expert
    And the ML practitioner Bruno ran evaluation 12 of PACHA-Valle v4 on the dataset version valle-2026-v1 with designs A and B
    And PACHA-Valle v4 was made from PACHA-Valle v3, which trained on station ALT02

  @UC-24 @flow-main
  Scenario: The expert reviews an evaluation and records that it is worth accepting
    Given in valle-2026-v1 12 stations taught the model, and EST01, EST07, ALT03 and ALT04 checked it while it learned
    And the stations EST04, EST09 and ALT06 were never used by PACHA-Valle v4 or by any model it came from
    And evaluation 12 kept a prediction of the mountain tapir, a sensitive species, at ALT06, where no person had named it
    And PACHA-Valle v3 was the species model in use when evaluation 12 began
    When Elisa selects evaluation 12
    Then PACHA shows the 12 stations that taught the model as seen
    And PACHA shows EST01, EST07, ALT03 and ALT04 apart, as the stations that checked the model while it learned
    And PACHA shows EST04, EST09 and ALT06 as «Estaciones no vistas»
    And PACHA shows ALT02 apart, with PACHA-Valle v3 as the model that trained on it
    And at the unseen stations the mountain tapir's recall is 0.86, 60 of its 70 test tracks found
    And the mountain tapir's precision is 0.97, 60 of the 62 tracks the model called tapir
    And the accuracy is 0.95 at the seen stations and 0.78 at the unseen ones
    And the gap of 0.17 shows among the measures and decides nothing
    And station ALT06 counts as protected from then on, although PACHA-Valle v4 is not in use
    And the F1 test runs against PACHA-Valle v3 and judges only the mountain tapir, with 70 test tracks, and the Andean bear, with 58
    And PACHA lists apart as «muy pocos datos» the puma, with 16 test tracks, and every other category under 55
    And the categories listed as «muy pocos datos» do not block the recommended verdict
    And the tapir's F1 is 0.91 with PACHA-Valle v4 and 0.89 with v3, and its drop runs from −0.06 to 0.02, wholly under 0.05, so it passes
    And the Andean bear's F1 is 0.80 with v4 and 0.83 with v3, and its drop runs from −0.02 to 0.09, across 0.05, so it reads «sin evidencia suficiente»
    And the calibration error after scaling is 0.03, with a 95% range from 0.01 to 0.04, so it passes
    And the detector's recall does not judge this species model
    And PACHA recommends «No hay evidencia suficiente» and names the Andean bear's F1 drop
    When Elisa opens the puma's 270 test crops
    Then PACHA shows the crops from the predictions the evaluation keeps
    And most of the puma's errors are night photos taken for Leopardus
    When Elisa records «Vale la pena aceptarlo» with her reasons
    Then PACHA shows evaluation 12 reviewed, with her verdict, her name and its date
    And PACHA-Valle v4 keeps the state it had

  @UC-24 @flow-V1
  Scenario: The expert leaves the verdict for later
    When Elisa reads evaluation 12 and leaves without recording a verdict, to talk to the expert Nora first
    Then evaluation 12 stays unreviewed
    And evaluation 12 keeps waiting among the experts' pending work

  @UC-24 @flow-V2
  Scenario: The expert scores the evaluation again against today's answers
    Given after evaluation 12 was made the expert Nora corrected 9 of the 70 tapir test tracks of valle-2026-v1
    When Elisa opens evaluation 12
    Then PACHA says that 9 of its test tracks have a label that differs today from the one it was scored on
    When Elisa asks to score evaluation 12 again against today's answers
    Then PACHA scores it from the predictions it keeps, without running PACHA-Valle v4 again
    And the tapir's precision of 0.97 shows beside 0.95 against today's answers
    And the recommended verdict on today's answers, still «No hay evidencia suficiente», shows beside the original one
    And the original figures and the original recommended verdict stay as they were
    And evaluation 12 stays unreviewed until Elisa records her verdict

  @UC-24 @flow-E1
  Scenario: The evaluation failed or has not finished
    Given this morning Bruno started evaluation 15 of PACHA-Valle v3 with designs A and B and the two stress tests
    And evaluation 15 takes about 41 h 25 min on the GPU of Bruno's laptop
    When Elisa selects evaluation 15
    Then PACHA says that evaluation 15 is running, at 21%, with about 33 hours left
    And PACHA says that nothing is ready to review yet
    And the use case fails
    When a power cut stops evaluation 15 and Elisa selects it
    Then PACHA shows evaluation 15 Interrupted, with Bruno's name
    And Elisa gets no «Reintentar», since only Bruno retries it, on his laptop

  @UC-24 @flow-E2
  Scenario: Some categories have too few test tracks at the unseen stations for their figures to mean anything
    Given in evaluation 12 six categories have fewer than 30 test tracks at the three unseen stations
    And the puma is among the six, with 16 test tracks and 270 crops
    And the Andean guan has no test track at the unseen stations and 19 tracks in the five groups
    When Elisa reads evaluation 12
    Then each of the six categories carries the mark of too few to score on every figure, with its test tracks and crops
    And the Andean guan says «no se probó en un lugar nuevo» and shows its figure from the five groups, on 19 tracks
    And the six categories and the guan, seven in all, have fewer than the 55 test tracks the F1 test needs
    And PACHA lists those seven apart as «muy pocos datos»
    And the F1 test leaves those seven out and judges only the mountain tapir, with 70 test tracks, and the Andean bear, with 58
    And the marks keep those categories from automation, and none of them blocks the recommended verdict
    And their figures still show, each with its mark
    When Elisa records her verdict with her reasons
    Then PACHA shows evaluation 12 reviewed, with her verdict

  @UC-24 @flow-E3
  Scenario: Another expert reviewed the evaluation meanwhile
    Given the expert Nora opened evaluation 12 at 10:40
    When Elisa opens evaluation 12 at 10:52
    Then PACHA tells her «Nora la está revisando desde las 10:40»
    And PACHA blocks nothing, and Elisa reads the evaluation
    When Nora records «Vale la pena aceptarlo» at 11:01 and Elisa's verdict arrives at 11:03
    Then PACHA shows Nora's verdict, with her name and the time
    And Nora's verdict stays
    And Elisa's verdict stays in the history, marked not counted
    And no coordinator is offered Elisa's verdict, and no coordinator can count it later
    And the use case fails

  @UC-24 @flow-E4
  Scenario: The practitioner deleted the evaluation meanwhile
    Given Bruno started evaluation 18 on valle-2025-v2 when he meant valle-2026-v1
    When Elisa opens evaluation 18 at 10:55
    And Bruno deletes evaluation 18 at 11:00
    And Elisa's verdict arrives at 11:04
    Then PACHA tells her that Bruno deleted the evaluation at 11:00
    And her verdict stays only in the history, marked not counted, and no coordinator can count it
    And nothing else changes
    And the use case fails

  @UC-24 @flow-E5
  Scenario: No station of the evaluation counts as unseen, as for an imported model whose past is unknown
    Given Bruno imported the species model Valle-Socio v1 with the declaration «no se sabe»
    And Bruno ran evaluation 22 of Valle-Socio v1 on valle-2026-v1
    When Elisa reviews evaluation 22
    Then no station of valle-2026-v1 counts as unseen
    And PACHA shows every figure marked «puede haberla visto»
    And PACHA recommends «No hay evidencia suficiente», naming every target
    When Elisa records «Vale la pena aceptarlo» with her reasons
    Then PACHA shows evaluation 22 reviewed, with her verdict
    And Valle-Socio v1 keeps the state it had
