Feature: Report on inference runs
  An ML practitioner or a coordinator lists the inference runs and their outcomes, on the screen "Informe de ejecuciones del modelo" (UC-40, D-834).
  The list records nothing; Run inference records a retry with "Reintentar" (UC-33 E10).
  Every person, place, station and card name below is invented, as is the organisation's model "PACHA-Sierra v4".
  "MegaDetector v6" and "SpeciesNet v4" are public models and keep their names; the figures are those of the use case.

  @UC-40 @flow-main
  Scenario: The list shows every run that covered the survey, with what it covered, its models, its counts and its state
    Given Celia, a coordinator, works on her laptop, and Teo, an ML practitioner, works on his laptop
    And PACHA ran the model after the import of card RIO11_R3 of "Monitoreo 2026" on 14 September 2026
    And that run wrote proposals for 200 sequences in about 9 minutes and could not read 3 media
    And Teo tested "MegaDetector v6" on the organisation's photos before 20 October 2026
    And "PACHA-Sierra v4" is the organisation's own model
    And Celia chose deployment RIO03 of "Monitoreo 2026" and started run inf-38 over it on 20 October 2026
    And run inf-38 used "MegaDetector v6" for the boxes at the detector's threshold of 0.2
    And run inf-38 used "SpeciesNet v4" for the species, with "PACHA-Sierra v4" beside it as the comparison model
    And run inf-38 wrote proposals for 1,150 sequences and found no unreadable media
    And an annotator's computer had computed 40 of those sequences first
    And Teo tested "SpeciesNet v4" only after run inf-38
    And Teo started run inf-39 over card RIO14_R1 of "Monitoreo 2026", which waits behind training run 21
    And a power cut stopped run inf-40, over card RIO12_R2 on Celia's laptop, after 260 of its 400 sequences
    And run inf-41, over card RIO03_R2 of "Monitoreo 2026", failed with the reason cancelled, since Celia cancelled it three minutes after it started
    When Celia opens "Informe de ejecuciones del modelo" and asks for the runs over "Monitoreo 2026"
    Then PACHA lists every run that covered sequences of "Monitoreo 2026", whatever scope it was started with
    And the run after the import is named by its card RIO11_R3, shows PACHA as the one that started it, 200 sequences in about 9 minutes and 3 unreadable media
    And run inf-38 names deployment RIO03 and shows Celia as the one that started it on 20 October 2026
    And run inf-38 shows "MegaDetector v6" at the threshold of 0.2, "SpeciesNet v4", and "PACHA-Sierra v4" as the comparison model
    And run inf-38 shows 1,150 sequences with proposals and 40 of them counted apart
    And "MegaDetector v6" and "PACHA-Sierra v4" show no mark, and "SpeciesNet v4" shows "sin probar"
    And run inf-39 shows "En cola" behind training run 21 and no duration yet
    And run inf-40 shows "Interrumpida" with "Reintentar" on Celia's laptop
    And PACHA hides run inf-41 and every other failed run until Celia asks for them
    And PACHA records nothing
    When Teo opens the same list on his laptop
    Then the row of run inf-40 names Celia's laptop in place of "Reintentar"
    And "SpeciesNet v4" still shows "sin probar" on run inf-38
    When Celia presses "Reintentar" on run inf-40
    Then Run inference continues run inf-40 from sequence 261

  @UC-40 @flow-V1
  Scenario: Asking for the failed runs adds them, each with why it failed
    Given run inf-36, over the 2025 survey, failed on 12 October 2026 when Teo's laptop ran out of memory on a long clip
    And Celia, a coordinator, cancelled run inf-41, over card RIO03_R2, in October 2026, three minutes after it started
    And run inf-38, made on 20 October 2026 over deployment RIO03, did not fail
    When Teo, an ML practitioner, asks for the runs made in October 2026
    And Teo asks for the failed runs too
    Then PACHA adds run inf-36, marked failed because Teo's laptop ran out of memory on a long clip
    And PACHA adds run inf-41, marked failed with the reason cancelled
    And run inf-38 and the other runs that did not fail stay listed as they were
    And PACHA records nothing

  @UC-40 @flow-E1
  Scenario: No run, failed or not, matches what was asked for
    Given "PACHA-Sierra v4" did not exist in September
    When Teo, an ML practitioner, asks for the runs with "PACHA-Sierra v4" in September
    Then PACHA shows an empty list

  @UC-40 @flow-E2
  Scenario: Only hidden failed runs match, so the list says how many and offers them
    Given run inf-36 failed on 12 October 2026, when Teo's laptop ran out of memory on a long clip
    And no other run was made on 12 October 2026
    When Teo, an ML practitioner, asks for the runs made on 12 October 2026
    Then PACHA shows an empty list
    And PACHA says that 1 failed run matches and is hidden
    And PACHA offers to show it
