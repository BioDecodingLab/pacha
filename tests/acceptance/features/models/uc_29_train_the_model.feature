# Written from the expanded use case UC-29, one scenario per flow, because the scenarios
# of the use cases are the acceptance tests (D-1047). Every person, station, card, model
# and dataset version is invented, and every number is the use case's own (D-1082).
Feature: Train the model
  The ML practitioner configures and starts a training run over a dataset version, and
  the run continues unattended. The run validates on the stations of group 2, stops
  early after epochs without a new lowest validation loss, and registers the model of its
  best epoch. A run stopped by something nobody chose waits Interrupted with its last good
  checkpoint until she retries it or ends it.

  Background:
    Given Bruno is an identified ML practitioner
    And in the dataset version valle-2026-v1 the 12 stations of groups 3 to 5 train, and the 4 stations of group 2 validate
    And valle-2026-v1 holds back EST04, EST09, ALT02 and ALT06 for the test

  @UC-29 @flow-main
  Scenario: The practitioner fine-tunes a model and the run stops early at its best epoch
    Given PACHA-Valle v3 was made on valle-2025-v2, where ALT02 was a training station
    And all 9 categories of valle-2026-v1 have 150 crops or more
    When Bruno configures run 20 on valle-2026-v1 to learn the species, fine-tuning PACHA-Valle v3 at an input size of 640 pixels
    And Bruno sets «Épocas» at 50, «Parar tras … épocas sin mejora» at 10 and a top learning rate of 0.0003
    Then the model's size is that of PACHA-Valle v3, since the run fine-tunes it
    And the learning rate climbs through 0.0001, 0.0002 and 0.0003 over the first three epochs, then falls along a half cosine toward near zero at epoch 50
    And PACHA shows the check: 9 of 9 categories have 150 crops or more
    And the check shows that the 12 stations of groups 3 to 5 train and the 4 of group 2 validate each epoch
    And the check shows that EST04, EST09, ALT02 and ALT06 stay for the test
    And PACHA warns that ALT02 will not be unseen for the model of run 20, and that EST04, EST09 and ALT06 will be
    When Bruno starts run 20
    Then PACHA shows run 20 Running, with about 11 h 25 min for all 50 epochs at 13.7 minutes each
    When the validation loss on group 2 is lowest at epoch 12 and never improves again
    Then the learning rate falls below half its top, 0.00015, at epoch 27, and the count of epochs without improvement starts there
    And the count reaches 10 after epoch 36, and the run stops at about 8 h 13 min
    And the run keeps the weights of epoch 12 and registers its model
    And Read the training results says «Paró en la época 36: mejor época 12; 10 épocas sin mejorar desde la 27»
    When Bruno configures the same run on valle-2025-v2 instead
    Then the check warns «Pava andina (138) y Conejo andino (130): menos de 150 recortes»
    And the check still lets the run start
    Given the version of the 2023 pilot survey, with stations EST01 to EST04, holds back no station
    And run 18 is the last Finished run with validation that learned the species from PACHA-Valle v3, and its best epoch was 12
    When Bruno configures the same run on the version of the 2023 pilot survey
    Then PACHA says that the version has no test at a new place and that its model can never be accepted
    And the check shows 12 epochs, from run 18, in place of «Épocas»
    And PACHA lets Bruno start the run
    When the run trains
    Then its warm-up and its half cosine end at epoch 12
    And the run registers the model of epoch 12 and records that no validation chose it and no validation metrics

  @UC-29 @flow-V1
  Scenario: The practitioner deletes a run that failed without producing a model
    Given run 15 stopped at epoch 3 when the GPU ran out of memory and was ended Failed without producing a model
    When a week later Bruno shows the failed runs, which the list hides
    And Bruno deletes run 15
    Then PACHA shows run 15 removed

  @UC-29 @flow-V2
  Scenario: The practitioner deletes a model that will never be evaluated, run or accepted
    Given run 19 learned with a learning rate of 0.001 and lost to run 18
    And no evaluation, inference run or acceptance used the model of run 19, and no training run took it or takes it as its base
    And evaluation 14 used the model of run 18
    When Bruno deletes the model of run 19
    Then PACHA shows the model removed
    And run 19 stays Finished, with its figures
    When Bruno tries to delete the model of run 18
    Then PACHA keeps it and says that evaluation 14 used it
    Given the model of run 19 is registered, and run 21 fine-tuned it
    When Bruno tries to delete the model of run 19
    Then PACHA keeps it and names run 21

  @UC-29 @flow-V3
  Scenario: The practitioner cancels the training while it runs
    Given run 19 is Running at epoch 9 of 30
    When Bruno cancels run 19 to free the GPU for something more urgent
    Then PACHA shows run 19 Failed, with the reason «cancelada», marked cancelled
    And PACHA keeps its checkpoint of epoch 9 for the seven days run 19 stays listed
    And within those seven days «Retomar desde el punto de control» may start a new run from it
    And after those seven days PACHA deletes the checkpoint
    And run 19 is not discarded whole

  @UC-29 @flow-V4
  Scenario: The practitioner continues a stopped run as a new run from its checkpoint
    Given four days ago Bruno cancelled run 16 at epoch 12
    And the checkpoint of epoch 12 of run 16 is still on his workstation
    And run 16 trained at an input size of 640 pixels
    When Bruno opens run 16 and asks to continue from its checkpoint, «Retomar desde el punto de control»
    Then PACHA shows run 20 configured from that checkpoint with the settings of run 16, recording that it continues run 16
    And PACHA shows the check of the dataset version
    And Bruno may lower the batch size of run 20
    And Bruno may not change its input size of 640 pixels, which the checkpoint of run 16 fixes
    When Bruno starts run 20
    Then run 20 keeps the best weights and the best validation loss of run 16
    And run 20 starts its warm-up, its schedule and its count of epochs without improvement over
    And the «Épocas» of run 20 count from its own first epoch, so its schedule ends at its own last epoch
    And run 16 stays Failed, «cancelada»

  @UC-29 @flow-V5
  Scenario: The practitioner queues several runs with different settings
    When Bruno configures three runs on valle-2026-v1 with the learning rates 0.0003, 0.0001 and 0.001, the other settings equal
    Then PACHA shows the check of the version for each run and about 21 hours for the three on the GPU
    When Bruno starts them together
    Then PACHA shows run 19 Running, and runs 20 and 21 queued behind it
    When that night a crash of the graphics card's driver leaves run 19 Interrupted at epoch 7
    Then run 20 starts by itself
    When the next morning Bruno retries run 19
    Then run 19 queues behind run 21
    When the next week Bruno queues the same settings at two input sizes, 640 and 1,280 pixels
    Then each run makes a model of its own, with its own row in the comparison of models
    # An animal 200 pixels wide in a photo 4,000 pixels wide becomes about 32 pixels at
    # 640 and about 64 at 1,280, for about four times the time.
    And PACHA shows the check of each run and the estimated duration of all

  @UC-29 @flow-V6
  Scenario: The practitioner trains on a high-performance computer through a job kit
    Given Bruno's storage account opens neither the coordinators' folder nor the third folder
    When Bruno configures a run of 60 epochs on valle-2026-v1 and asks for a job kit for a university's HPC instead of his laptop
    Then PACHA checks that his storage account opens neither the coordinators' folder nor the third folder
    And PACHA records run 20 Running, signed by Bruno, with valle-2026-v1 and the settings
    And PACHA gives him the script for the HPC's job queue, an .sbatch file
    When Bruno pastes the one sign-in line of his storage account the first time, and queues the script
    And two days later the folder of run 20 holds the model, the progress record of each epoch and the metrics per category
    And the folder holds the best epoch, and where and why the run stopped
    And the folder also holds the script's record that it deleted its copy of the photos from the HPC
    Then PACHA matches the identifier and the checksums
    And PACHA shows run 20 Finished, with its model Registered, its metrics, where it stopped, and Bruno as the person who trained it
    Given Carla Solís is a coordinator who is also an ML practitioner
    When Carla asks for the job kit
    Then PACHA refuses the kit, saying that her account opens the coordinators' folder
    Given Lab-Valle 1.2 is registered «solo para uso local»
    When Bruno asks for a job kit for a run that starts from Lab-Valle 1.2
    Then PACHA refuses the kit and shows the licence of Lab-Valle 1.2

  @UC-29 @flow-V7
  Scenario: The practitioner runs an experiment series
    When Bruno asks for a series on valle-2026-v1 of four runs on 25%, 50%, 75% and 100% of its training tracks
    And the series adds four runs on 3, 6, 9 and 12 of its 12 training stations, those of groups 3 to 5, added in a recorded random order
    Then PACHA shows the runs of the series, with the check of the version and the estimated duration of all
    And the 4 stations of group 2 validate every run, and EST04, EST09, ALT02 and ALT06 stay untouched
    And each run records the version's fingerprint, the rule that drew its tracks, its seed and its exact list of tracks
    When Bruno starts the series
    Then its runs wait for the GPU one behind another
    # The run with all the tracks makes the full model, whose evaluation (UC-32) scores
    # 78% on the held-back stations, as in the example of UC-08.
    And the run with all the tracks makes the full model

  @UC-29 @flow-V8
  Scenario: The practitioner ends an Interrupted run instead of retrying it
    Given a crash of the graphics card's driver during epoch 10 left run 19 Interrupted, its checkpoint of epoch 9 good
    When Bruno ends run 19 instead of retrying it, since he needs the GPU for an evaluation
    Then PACHA shows run 19 Failed, «cancelada», marked cancelled
    And PACHA keeps the checkpoint of epoch 9 for the seven days run 19 stays listed
    And within those seven days «Retomar desde el punto de control» may start a new run from it
    And after those seven days PACHA deletes the checkpoint

  @UC-29 @flow-V9
  Scenario: The practitioner withdraws a configured or queued run
    Given Bruno cancelled run 16 nine days ago
    And two days after the cancellation Bruno configured run 20 from its checkpoint, queued behind run 19
    And run 20 holds the checkpoint and run 16
    When Bruno withdraws run 20 before it starts
    Then PACHA removes run 20
    And PACHA releases the checkpoint of run 16, whose seven days count from now
    And PACHA deletes the checkpoint seven days later unless another run takes it
    And run 16 stays Failed, «cancelada», and can now be deleted

  @UC-29 @flow-E1
  Scenario: The configuration is invalid: the base model is a detector and the run learns a species model, the base model has an architecture PACHA does not ship, a setting is out of range, or a run continued from a checkpoint changes a setting the checkpoint fixes
    When Bruno configures a run on valle-2026-v1 that learns the species from MegaDetector v6, with a learning rate of 3
    Then PACHA shows both as invalid: MegaDetector v6 is a detector that names no species, and the learning rate is out of range
    When Bruno configures the run again, from PACHA-Valle v3 and with a learning rate of 0.0003
    Then PACHA shows the check of the dataset version
    When Bruno chooses lab_valle_1.2.onnx, the classifier a university lab shared, as the base model
    Then PACHA refuses it, saying that a run starts from a model only if PACHA ships its architecture
    When Bruno continues run 16, trained at an input size of 640 pixels, at 1,280 pixels instead
    Then PACHA refuses it, naming the input size as a setting the checkpoint fixes

  @UC-29 @flow-E2
  Scenario: The hardware is busy with another heavy task: a training run, an evaluation or an inference run
    Given run 19 holds the GPU of the workstation, at epoch 9 of 30, ending about 16:10
    When Bruno starts run 20
    Then PACHA says that run 19 holds the GPU and offers to queue run 20 behind it
    When Bruno queues run 20
    Then PACHA shows run 20 queued behind run 19, not Running
    When run 19 ends at about 16:10
    Then run 20 starts by itself and shows Running
    Given evaluation 14 holds the GPU of the workstation, and run 20 is configured but not started
    When Bruno starts run 20
    Then PACHA names evaluation 14 and offers the same queue

  @UC-29 @flow-E3
  Scenario: The run stops after starting, by something nobody chose
    Given run 19 trains on Bruno's workstation
    When the graphics card's driver crashes during epoch 10, and the checkpoint of epoch 9 is good
    Then PACHA shows run 19 Interrupted, with the reason and its checkpoint of epoch 9
    And on Bruno's laptop run 19 shows Interrupted with «se reintenta en la estación de trabajo» and no «Reintentar»
    When Bruno retries run 19 on the workstation
    Then run 19 continues from the checkpoint of epoch 9, with the same settings
    And only epoch 10 is trained again
    Given run 19 trains on Bruno's workstation in epoch 1, with no checkpoint yet
    When the graphics card's driver crashes during epoch 1
    Then PACHA shows run 19 Interrupted, with the reason and no checkpoint
    When Bruno retries run 19 on the workstation
    Then run 19 starts again from epoch 1
    Given run 19 waits Interrupted after a crash during epoch 10, with its checkpoint of epoch 9 good
    And since the crash an anonymisation touched media of the version
    When Bruno retries run 19 on the workstation
    Then PACHA says that an anonymisation touched media of the version since the crash
    And run 19 starts again from epoch 1
    Given run 19 trains on Bruno's workstation in epoch 10, with its checkpoint of epoch 9
    When the graphics card's driver crashes during epoch 10, and the checkpoint of epoch 9 is damaged
    Then run 19 ends Failed, with no «Reintentar»
    And its reason is readable in Read the training results

  @UC-29 @flow-E4
  Scenario: This computer has no GPU, so the run would take days
    Given the organisation's laptop has no GPU
    When Bruno configures run 19 of 30 epochs on that laptop
    Then PACHA warns that 30 epochs would take about 4 days on its processor, against about 7 hours on a GPU
    When Bruno confirms
    Then PACHA shows the check of the dataset version

  @UC-29 @flow-E5
  Scenario: Media of the dataset version are not on this computer and the cloud store is unreachable
    Given the organisation's connection is down
    And 312 photos of valle-2026-v1, from cards EST12_R2 and ALT05_R1, are not on Bruno's computer
    When Bruno configures a run on valle-2026-v1
    Then PACHA names the 312 missing photos and says that they arrive at the next synchronisation
    And nothing starts
    And the use case fails
    When the photos have arrived in the afternoon
    Then Bruno can start the run

  @UC-29 @flow-E6
  Scenario: The local store lacks room for the media and the checkpoint
    Given run 19 would need 9.4 GB for photos of valle-2026-v1 still to receive and 0.6 GB for its checkpoint
    And Bruno's laptop has 3.1 GB free
    When Bruno configures run 19
    Then PACHA says that the run needs 10.0 GB, 9.4 GB for the media still to receive and 0.6 GB for its checkpoint, and that 3.1 GB are free
    And PACHA says that the checkpoint is the single rolling file that holds the last epoch's state, the best weights so far and the count of epochs without improvement
    And nothing starts
    And the use case fails

  @UC-29 @flow-E11
  Scenario: Some media the run reads, those of groups 2 to 5, are missing from the cloud store or no longer match their fingerprints, or a coordinator marked them lost
    Given two photos of card ALT07_R2, which valle-2026-v1 lists for training, were deleted from the cloud store by mistake
    When Bruno configures a run on valle-2026-v1
    Then PACHA names the two photos and says that they wait for a coordinator to restore them from the backup
    And nothing starts
    And the use case fails
    When the coordinator Carla Solís restores them that afternoon
    Then Bruno can start the run
    Given the two photos of card ALT07_R2 are missing from the cloud store
    And Carla marked one of them lost, since the backup held no copy either
    When Bruno configures a run on valle-2026-v1
    Then PACHA names that photo apart and says that no run can train valle-2026-v1 again

  @UC-29 @flow-E15
  Scenario: The run cannot be deleted: it is not Failed, or a later run continued from its checkpoint, or a configured or queued run is to continue from it
    Given Bruno cancelled run 16 at epoch 12
    And run 20 continued from the checkpoint of run 16
    When Bruno tries to delete run 16
    Then PACHA says that run 20 rests on it, and keeps it
    And the use case fails

  @UC-29 @flow-E18
  Scenario: The run left no checkpoint this computer can read: it was cancelled more than seven days ago, so its checkpoint was deleted, it trained on another computer or on an HPC, or its checkpoint is damaged
    Given Bruno cancelled run 13 ten days ago at epoch 9
    And the checkpoint of run 13 was deleted after the seven days the run stayed listed
    When Bruno names run 13 to continue it from its checkpoint
    Then PACHA says why no run can continue from it
    And the use case fails

  @UC-29 @flow-E19
  Scenario: The run crashes for the third time in a row, with no epoch completed between the crashes
    Given run 19 trains with a batch of 32 on a graphics card of 8 GB
    And run 19 stopped during epoch 10 when the driver crashed, and Bruno retried it from its checkpoint of epoch 9
    When run 19 crashes twice more during epoch 10, each time when the driver fails, and each retry continues it from the checkpoint of epoch 9
    Then after the third crash in a row PACHA says that the crash keeps repeating
    And PACHA names the driver, and a batch of 32 that strains the card's 8 GB, as likely causes
    And PACHA offers to continue it as a new run with other settings or to end it Failed
    When Bruno continues it as run 20 with a batch of 16
    Then run 19 ends Failed, continued by run 20
    Given run 19 crashed twice during epoch 10, and Bruno retried it each time from its checkpoint of epoch 9
    When epoch 10 completes after the second retry
    And the driver crashes during a later epoch
    Then the count of crashes in a row starts again, and that crash counts as the first
    And PACHA shows run 19 Interrupted, without saying that the crash keeps repeating
    Given run 19 waits Interrupted after its third crash in a row during epoch 10, with its checkpoint of epoch 9
    When Bruno ends run 19
    Then run 19 is Failed, «cancelada», keeping its checkpoint of epoch 9 for seven days

  @UC-29 @flow-E20
  Scenario: The graphics card runs out of memory
    Given run 21 trains with a batch of 32 on a graphics card of 8 GB
    When run 21 reaches epoch 3 and the 8 GB of the card run out
    Then PACHA does not retry run 21 with a batch of 32
    And PACHA shows run 21 Interrupted, with the reason and its checkpoint of epoch 2, and with no «Reintentar»
    And PACHA proposes a new run from that checkpoint with a batch of 16
    When Bruno accepts
    Then run 22 continues run 21 with a batch of 16
    And run 21 ends Failed, continued by run 22
    Given run 21 trains from the beginning with a batch of 32 on a graphics card of 8 GB, with no checkpoint yet
    When the 8 GB of the card run out during epoch 1
    Then run 21 ends Failed
    And PACHA shows the check for a new run from the beginning with the settings of run 21 and a batch of 16

  @UC-29 @flow-E21
  Scenario: Some media the run reads, those of groups 2 to 5, were erased by a coordinator, their records marked «borrado», or moved into the coordinators' folder under «retener»
    Given two photos of card EST06_R1, which valle-2025-v3 lists for training, showed a visitor's face
    And at his request under the country's data-protection law the coordinator Carla Solís sent them to «Papelera»
    And PACHA emptied «Papelera» at once, after naming valle-2025-v3 as a version that could no longer be trained again
    And the records of the two photos stay, marked «borrado»
    When Bruno configures a run on valle-2025-v3
    Then PACHA names the two photos, marked «borrado»
    And PACHA says that no run can train this version again, and proposes no restore
    And nothing starts, and no run is recorded
    And valle-2025-v3 and the runs already trained on it stay as they were
    And the use case fails
    Given Carla marked a third photo of the card «retener», because the law required keeping it
    When Bruno configures a run on valle-2025-v3
    Then PACHA names that photo too, marked «retener», and proposes no restore

  @UC-29 @flow-E22
  Scenario: The job on the HPC fails, or ends without writing the model
    Given Bruno sent run 23 on valle-2026-v1 to a university's HPC through a job kit
    When the HPC kills the job at its time limit of 48 hours, at epoch 31
    Then nothing arrives in the folder of run 23
    And PACHA still shows run 23 Running, out on the HPC
    When three days later Bruno cancels run 23
    Then PACHA shows run 23 Failed, «cancelada»
    And PACHA keeps no checkpoint of run 23 on this computer
    When a week later a model with the identifier of run 23 arrives from a second job he had forgotten
    Then PACHA refuses the model, and run 23 stays Failed
    And the use case fails
    Given run 23 is Running, out on the HPC, and Bruno has not cancelled it
    When the worker fails on a damaged photo, and the script writes its failure record into the folder of run 23
    Then PACHA shows run 23 Failed with that reason, readable in Read the training results

  @UC-29 @flow-E23
  Scenario: A coordinator empties «Papelera» of media the run reads while the run is queued, Running or Interrupted, or the bin empties itself after its 30 days
    Given run 24 trains on valle-2025-v3 on Bruno's workstation, at epoch 14 of 40
    And «Papelera» holds two photos of card EST06_R1 that valle-2025-v3 lists for training
    When the coordinator Carla Solís empties «Papelera»
    And at the workstation's next update the two photos leave it
    Then PACHA stops run 24 and shows it Failed, naming the two photos marked «borrado»
    And PACHA deletes the checkpoint of run 24
    And Bruno finds run 24 Failed with that reason in Read the training results
    And valle-2025-v3 and the runs already Finished on it stay as they were
    And the use case fails
    Given «Papelera» holds the two photos of card EST06_R1, not yet emptied
    And run 24 is not yet configured
    When Bruno configures run 24 on valle-2025-v3
    Then the check of the dataset version names the two photos
