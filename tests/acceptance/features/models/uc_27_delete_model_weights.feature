# Written from the expanded use case UC-27, one scenario per flow, because the scenarios
# of the use cases are the acceptance tests (D-1047). Every person, station, card and
# model of the organisation is invented, and every number is the use case's own (D-1082).
Feature: Delete model weights
  An expert or the ML practitioner removes the weights of a Rejected or Superseded
  model, and the model's record stays. The weights are retired once the cloud store
  accepts the deletion and the stamps or a witness arrive. PACHA shows the space as freed
  only after a PACHA whose account may delete the file deletes it for good.

  Background:
    Given Nora is an identified expert
    And Bruno is an identified ML practitioner

  @UC-27 @flow-main
  Scenario: The expert retires the weights of a Rejected model
    Given the expert Elisa Montero rejected PACHA-Valle v4b after its only evaluation failed
    And Bruno uploaded the file of PACHA-Valle v4b, about 81 MB, to the organisation's cloud store
    And the cloud store is a folder of a personal Drive, so Nora's account may not delete that file
    When Nora selects PACHA-Valle v4b and asks to delete its weights
    Then PACHA shows that the model can no longer run
    And PACHA shows that its record, threshold and metrics stay
    And PACHA says that the deletion cannot be undone, because the weight file does not pass through «Papelera»
    When Nora confirms the deletion
    And the cloud store accepts the deletion
    And the stamps arrive for the deletion's file and for every file that reached the cloud store before it
    Then PACHA shows PACHA-Valle v4b with its record kept, its weights retired and its file waiting to be deleted for good
    And every other computer removes its copy at its next synchronisation
    And Nora's PACHA shows no space freed
    And the 81 MB show as freed only after Bruno's PACHA, or that of a coordinator with the right, deletes the file for good

  @UC-27 @flow-V1
  Scenario: The expert withdraws before the deletion
    Given PACHA-Valle v2 is Superseded since PACHA-Valle v3 became current
    And Bruno plans to run PACHA-Valle v2 once more on the 2024 cards of EST07 to compare the retraining rounds
    When Nora asks to delete the weights of PACHA-Valle v2
    Then PACHA shows that PACHA-Valle v2 could no longer run
    When Nora withdraws
    Then the weights of PACHA-Valle v2 stay

  @UC-27 @flow-V2
  Scenario: Later, a PACHA whose account may delete the file deletes it for good
    Given the cloud store is a folder of a personal Drive, where only the uploader of a file or a coordinator with that right may delete it
    And Bruno uploaded the file of PACHA-Valle v4b
    And on Monday Nora retired the weights of PACHA-Valle v4b, and her PACHA shows no space freed
    When on Wednesday Bruno opens PACHA
    Then his PACHA finds the retired weights whose file is still in the cloud store
    And his PACHA deletes the file for good, past the storage provider's trash
    And his PACHA shows the file gone and about 81 MB freed
    Given the cloud store is a shared drive, where Bruno holds the Contributor role
    And on Monday Nora retired the weights of PACHA-Valle v4b, which Bruno uploaded, and their file of about 81 MB is still in the cloud store
    When on Wednesday Bruno opens PACHA
    Then his PACHA does nothing, and the file of PACHA-Valle v4b stays in the cloud store
    And his PACHA shows no space freed

  @UC-27 @flow-E1
  Scenario: The model is Registered, Accepted or Current
    Given PACHA-Valle v5 is Registered and was never evaluated
    When Bruno asks to delete the weights of PACHA-Valle v5
    Then PACHA says that weights are deleted only from Rejected or Superseded models
    And PACHA adds that a Registered model never evaluated, run or accepted may be deleted whole instead
    And nothing is deleted, and PACHA-Valle v5 keeps its file
    And the use case fails

  @UC-27 @flow-E2
  Scenario: A run uses the model, running, queued, interrupted or out on an HPC, or a configured training run takes it as its base
    Given PACHA-Valle v3 is Superseded since PACHA-Valle v4 became current
    And before the switch Bruno started an inference run of PACHA-Valle v3 over card EST07_R2, which is still running
    When Nora asks to delete the weights of PACHA-Valle v3
    Then PACHA names that inference run
    And nothing is deleted
    And the use case fails

  @UC-27 @flow-E3
  Scenario: The weights are already gone, or a deletion of them is waiting
    Given PACHA-Valle v4a is Rejected, and Bruno deleted its weights on 18 October
    When Nora asks to delete the weights of PACHA-Valle v4a
    Then PACHA says that Bruno deleted them on 18 October
    And the use case fails
    Given no notary has answered since 09:00
    And at 09:40 Bruno asked to delete the weights of PACHA-Valle v4c, Rejected, and his deletion waits for its stamps
    When at 10:00 Nora asks to delete the same weights
    Then PACHA says that Bruno asked for their deletion at 09:40
    And PACHA records no second deletion, and the weights stay

  @UC-27 @flow-E4
  Scenario: The cloud store refuses the deletion on arrival
    Given PACHA-Valle v3 is Superseded
    And at 9:59 Bruno starts a run of PACHA-Valle v3 over card EST07_R2 on his laptop
    When at 10:00 Nora deletes the weights of PACHA-Valle v3 on her laptop, which has not yet received his run
    And her deletion reaches the cloud store after his run
    Then the cloud store refuses the deletion
    And PACHA tells Nora that a run of PACHA-Valle v3 started a minute earlier on another computer
    And the weights stay on every computer
    And the coordinator Carla Solís sees the refused deletion in the list of records not counted, marked with its reason
    When at 10:30 Carla counts the deletion after all, while Bruno's run still runs
    Then PACHA checks again for runs of the model and names Bruno's run
    And the weights stay
    And the use case fails

  @UC-27 @flow-E5
  Scenario: No notary answers, so the deletion cannot be final
    Given no notary answers from 09:00 to 21:00
    And at 10:01 Bruno starts a run of PACHA-Valle v3
    When at 10:02 Nora deletes the weights of PACHA-Valle v3, while her computer sees no run yet
    Then PACHA tells her that the deletion is waiting for stamps
    And the weights stay on every computer
    When at 21:00 the stamps show Bruno's run first
    Then the deletion is refused as on arrival, and the weights are still there
    And the use case fails
    Given PACHA-Valle v1 is Superseded, and no run of PACHA-Valle v1 exists on any computer
    And at 10:05 Nora deleted the weights of PACHA-Valle v1
    When at 11:00 Bruno tries to start a run of PACHA-Valle v1 over card EST07_R2
    Then PACHA refuses the run, says that the weights of PACHA-Valle v1 are waiting to be deleted, and records no run
    When at 21:00 the stamps arrive
    Then PACHA checks Nora's role, the state of PACHA-Valle v1, its runs and the species models that read its boxes
    And PACHA finds the deletion still allowed at its arrival
    And PACHA retires the weights of PACHA-Valle v1 and tells Nora

  @UC-27 @flow-E6
  Scenario: A current or accepted species model reads the boxes of this detector
    Given MegaDetector v6 is Superseded since MegaDetector v6 large became current
    And SpeciesNet v4, Accepted, still reads the boxes of MegaDetector v6
    When Nora asks to delete the weights of MegaDetector v6
    Then PACHA names SpeciesNet v4
    And nothing is deleted
    And the use case fails
