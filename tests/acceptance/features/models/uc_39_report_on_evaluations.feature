Feature: Report on evaluations
  An expert or an ML practitioner lists the evaluations and their verdicts (UC-39).
  The list records nothing and stays on screen, because it carries people's names (D-857).
  Every person, place, station and version name below is invented, as are the organisation's models "PACHA-Sierra v3" and "PACHA-Sierra v4".
  "SpeciesNet v4" is a public model and keeps its name; the figures are those of the use case.

  @UC-39 @flow-main
  Scenario: The list shows each evaluation with where it runs, its state, its tests, its figures and its verdicts
    Given Teo, an ML practitioner, and Irene, an expert, each work on a computer of their own
    And "PACHA-Sierra v3", the base model of "PACHA-Sierra v4", trained on station LOM02
    And "sierra-2026-v1" trains on 12 stations, validates on the 4 stations of group 2 and holds back RIO04, RIO09, LOM02 and LOM06
    And evaluation 12 of "PACHA-Sierra v4" on "sierra-2026-v1" ran design A and design B on Teo's computer and finished on 14 October 2026
    And evaluation 12 scored an accuracy of 0.95 at the 12 training stations, 0.91 at the 4 validation stations and 0.78 at RIO04, RIO09 and LOM06
    And PACHA recommends "No hay evidencia suficiente" for evaluation 12, and Irene recorded "Vale la pena aceptarlo"
    And evaluation 17 of "PACHA-Sierra v4" ran on "sierra-2026-v2", which extends "sierra-2026-v1" with the held-back station RIO16
    And evaluation 17 scored 0.80 at the 4 old held-back stations and 0.79 at all 5
    And evaluation 10 of "PACHA-Sierra v4" ran on the version of the 2023 pilot survey, saved without a fair split
    And a power cut stopped evaluation 9 of "PACHA-Sierra v4" on Teo's computer on 20 October 2026
    And evaluation 19 of "PACHA-Sierra v4" waits behind training run 19, which holds the GPU of Teo's computer until about 16:10
    And evaluation 16 of "PACHA-Sierra v4" went out to an HPC through a job kit on 28 October 2026 and waits for its results
    And evaluation 14 of "PACHA-Sierra v4" failed on 22 October 2026
    When Teo asks for the evaluations of "PACHA-Sierra v4"
    Then PACHA lists evaluations 12, 17, 10, 9, 19 and 16, and hides evaluation 14
    And evaluation 12 shows its model, "sierra-2026-v1", 14 October 2026, Teo's computer and the state finished
    And evaluation 12 says that design A and design B ran and that the two stress tests did not
    And evaluation 12 shows an accuracy of 0.95 at the stations that trained the model and 0.91 at the validation stations of group 2, shown apart
    And evaluation 12 shows an accuracy of 0.78 at RIO04, RIO09 and LOM06, the only stations the model never saw, since "PACHA-Sierra v3" trained on LOM02
    And evaluation 12 shows the recommended verdict "No hay evidencia suficiente" and Irene's verdict "Vale la pena aceptarlo"
    And evaluation 17 shows a core score of 0.80 at the 4 old held-back stations and an extended score of 0.79 at all 5, RIO16 included
    And evaluation 10 says that it has no test at a new place
    And evaluation 9 shows the state "Interrumpida" with "Reintentar"
    And evaluation 19 shows "En cola" behind training run 19
    And evaluation 16 shows that it went out to an HPC through a job kit on 28 October 2026, waiting for its results
    And evaluations 19 and 16 show no figures
    When Irene asks for the evaluations of "PACHA-Sierra v4" on her own computer
    Then Irene sees the same rows, with evaluation 12 run on Teo's computer
    And evaluation 9 shows Irene no "Reintentar"
    And PACHA records nothing, and no evaluation changes

  @UC-39 @flow-V1
  Scenario: Opening an evaluation shows every measure by kind of station and lists sparse categories apart
    Given evaluation 12 of "PACHA-Sierra v4" on "sierra-2026-v1" ran design A and design B and not the two stress tests
    And neither "PACHA-Sierra v4" nor its base model "PACHA-Sierra v3" trained on RIO04, RIO09 or LOM06
    And the F1 test needs 55 test tracks by default
    And the held-back stations hold 16 test tracks of the puma, 70 of the tapir and 58 of the Andean bear
    And Irene, an expert, recorded "Vale la pena aceptarlo" for evaluation 12, and PACHA recommends "No hay evidencia suficiente"
    When Teo, an ML practitioner, opens evaluation 12 from the list
    Then PACHA shows its fourteen headline measures at the stations the model trained on
    And PACHA shows them at the 4 validation stations of group 2, shown apart
    And PACHA shows them at RIO04, RIO09 and LOM06, the stations the model never saw
    And PACHA shows design B beside them and names the two stress tests as not run
    And PACHA lists the puma apart as "muy pocos datos", with its recall of 0.44 at the unseen stations
    And the puma does not block the recommended verdict
    And the F1 test judges only the tapir and the Andean bear
    And nothing is recorded
    When Irene opens evaluation 12 from the list
    Then Irene sees her verdict "Vale la pena aceptarlo" already recorded beside PACHA's "No hay evidencia suficiente"

  @UC-39 @flow-V2
  Scenario: The practitioner retries an interrupted evaluation on the computer that ran it
    Given a power cut stopped evaluation 9 on Teo's computer after it scored photo 2,140
    And Teo, an ML practitioner, sees evaluation 9 "Interrumpida" with "Reintentar" in the list on his own computer
    And Irene, an expert, sees evaluation 9 "Interrumpida" with no "Reintentar" in the list on her own computer
    When Teo presses "Reintentar" on evaluation 9
    Then Run the evaluation continues evaluation 9 from the last photo scored, photo 2,140
    And evaluation 9 shows running with its progress
    And the list itself records nothing
    And Irene's computer still shows evaluation 9 "Interrumpida" with no "Reintentar"
    When the new state of evaluation 9 reaches Irene's computer
    Then Irene's computer shows evaluation 9 running

  @UC-39 @flow-V3
  Scenario: Asking for the failed evaluations too adds them with their reason and no figures
    Given evaluation 12 of "PACHA-Sierra v4" on "sierra-2026-v1" ran on Teo's computer and finished on 14 October 2026
    And evaluation 14 of "PACHA-Sierra v4" failed on 22 October 2026, when Teo's laptop ran out of its own memory while it scored the held-back stations
    When Teo, an ML practitioner, asks for the evaluations of "PACHA-Sierra v4" with the failed ones too
    Then PACHA still shows evaluation 12 and adds evaluation 14
    And evaluation 14 shows why it failed, that Teo's laptop ran out of its own memory, and no figures
    And PACHA records nothing, and no evaluation changes

  @UC-39 @flow-E1
  Scenario: No evaluation matches the filter asked for
    Given evaluation 11 is the only evaluation of "SpeciesNet v4"
    And Nuria, an expert, reviewed evaluation 11 on 2 October 2026
    When Irene, an expert, asks for the evaluations of "SpeciesNet v4" not yet reviewed
    Then PACHA shows an empty list

  @UC-39 @flow-E2
  Scenario: An evaluation deleted meanwhile is reported and leaves the list
    Given Teo, an ML practitioner, started evaluation 18 on "sierra-2025-v2" when he meant "sierra-2026-v1"
    And Irene, an expert, sees evaluation 18 in her list of evaluations not yet reviewed
    When Teo deletes evaluation 18 at 11:00
    And Irene opens evaluation 18 from her list at 11:02
    Then PACHA says that Teo deleted evaluation 18 at 11:00
    And PACHA shows the list again without evaluation 18
    And nothing else changes
