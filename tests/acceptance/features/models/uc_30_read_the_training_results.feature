Feature: UC-30 Read the training results
  An ML practitioner reads what a training run produced, or why it failed.
  Reading records nothing. «Reintentar», «Retomar desde el punto de control» and the
  ways out after repeated crashes continue in Train the model (UC-29), which records them.
  Every person, station, model and figure is invented.

  Background:
    Given Nadia is an identified ML practitioner

  @UC-30 @flow-main
  Scenario: A Finished run shows its settings, split, curves, stop reason, model and figure for a new place
    Given run 18 is Finished and fine-tuned PACHA-Sierra v3 on sierra-2026-v1 to learn the species
    And run 18 used a model size of about 25 million numbers and an input size of 640 pixels
    And run 18 had «Épocas» at 30 and a top learning rate of 0.0003
    And sierra-2026-v1 has 12 training stations
    And its stations of group 2 are LOM01, LOM07, CER03 and CER04
    And its held-back stations are LOM04, LOM09, CER02 and CER06
    And PACHA-Sierra v3 trained on CER02
    And neither PACHA-Sierra v3 nor any model in its chain of bases learned from LOM04, LOM09 or CER06
    And the validation loss of run 18 was lowest at epoch 12
    And the count of epochs without improvement started at epoch 17 and reached 10 after epoch 26
    And run 18 kept the weights of epoch 12 as PACHA-Sierra v4
    And run 18 lasted 6 h 03 min and trained 26 epochs at 13.7 minutes each
    And evaluation 12, the latest finished evaluation of PACHA-Sierra v4, scored a macro F1 of 0.81 at LOM04, LOM09 and CER06
    And evaluation 10, an earlier finished evaluation of PACHA-Sierra v4, scored a macro F1 of 0.78
    When Nadia selects run 18 from the list of runs
    Then PACHA shows the model size, the input size, the state Finished and the dataset version sierra-2026-v1
    And the split names the 12 training stations, the 4 stations of group 2 and the 4 held-back stations
    And the split marks CER02 as not unseen
    And the split marks none of LOM04, LOM09 and CER06 as not unseen
    And PACHA shows the training and validation loss per epoch
    And the learning rate reads 0.0001, 0.0002 and 0.0003 over the 3 epochs of warm-up
    And the learning rate reads about 0.00015 near epoch 17 and about 0.00002 at epoch 26
    And the validation metrics per epoch mark epoch 12 as the best epoch
    And PACHA says «Paró en la época 26: mejor época 12; 10 épocas sin mejorar desde la 17»
    And PACHA shows the model PACHA-Sierra v4 with a validation macro F1 of 0.89
    And the validation F1 reads 0.95 for the tapir and 0.91 for the Andean bear
    And PACHA shows a duration of 6 h 03 min and a compute time of 5 h 56 min
    And PACHA shows the macro F1 of 0.81 as the figure for a new place and names evaluation 12 as its source
    And PACHA records nothing, and run 18 does not change
    Given run 26 is Finished and fine-tuned PACHA-Sierra v3 on sierra-2026-v1 to learn the species, with «Épocas» at 30
    And the validation loss of run 26 kept improving until epoch 24
    And run 26 kept the weights of epoch 24 as PACHA-Sierra v5
    And no evaluation has used PACHA-Sierra v5 yet
    When Nadia selects run 26 from the list of runs
    Then PACHA says that run 26 trained all its 30 «Épocas»
    And PACHA gives the best epoch, 24, and the 6 epochs without improvement that run 26 counted, short of the 10 that stop a run
    And in place of the figure for a new place, PACHA says that no evaluation has used PACHA-Sierra v5 yet
    And PACHA records nothing, and run 26 does not change

  @UC-30 @flow-V1
  Scenario: A run on a version that holds back no station shows how many epochs it trained and why
    Given a version of the 2023 pilot survey holds back no station
    And that version covers the 4 stations LOM01 to LOM04 with 97 tracks
    And run 21 fine-tuned PACHA-Sierra v3 on that version to learn the species and is Finished
    And run 18 is the last run with validation that learned the species from PACHA-Sierra v3, and it chose epoch 12
    And run 13, an earlier run with validation that learned the species from PACHA-Sierra v3, chose epoch 17
    When Nadia opens run 21
    Then the split names the 4 stations that train and no held-back station
    And PACHA shows the training loss and the learning rate per epoch, the model that run 21 made and the compute time
    And PACHA shows that run 21 trained 12 epochs, the number that run 18 chose
    And PACHA says that no validation chose that number
    And PACHA shows no validation stations, no validation figures, no best epoch and no figure for a new place
    And PACHA records nothing, and runs 18 and 21 do not change
    Given run 27 fine-tuned PACHA-Sierra v2 on that version to learn the species and is Finished
    And no run with validation learned the species from PACHA-Sierra v2
    And PACHA ships a default of 30 epochs with the architecture of PACHA-Sierra v2
    When Nadia opens run 27
    Then PACHA shows that run 27 trained 30 epochs
    And PACHA names as the source of that number the default that PACHA ships with the architecture of PACHA-Sierra v2
    And PACHA says that no validation chose that number
    And PACHA records nothing, and run 27 does not change

  @UC-30 @flow-V2
  Scenario: A run on an HPC shows its last progress record, then its full results once the model arrives
    Given the compute nodes of the HPC «Nimbo» reach the internet
    And Nadia sent run 24 to the HPC «Nimbo» through a job kit yesterday at 18:00, with «Épocas» at 60
    And the kit's script wrote a progress record at 09:40 to the folder of run 24
    And that record says epoch 31 of 60 and a validation macro F1 of 0.86
    And an earlier progress record of 09:05 says epoch 29 of 60 and a validation macro F1 of 0.85
    When Nadia opens run 24 on her laptop today at 10:00
    Then PACHA shows run 24 Running on the HPC «Nimbo»
    And PACHA shows epoch 31 of 60 and a validation macro F1 of 0.86, as of the progress record of 09:40
    When the model arrives in the folder of run 24 two days later, with what the script wrote beside it
    Then PACHA shows run 24 Finished
    And PACHA shows the losses, the learning rate and the validation metrics per epoch
    And PACHA shows the best epoch, where the run stopped and why, the model and the compute time
    And reading records nothing
    Given the compute nodes of the HPC «Cúmulo» do not reach the internet
    And Nadia sent run 28 to the HPC «Cúmulo» through a job kit yesterday at 18:00
    And no progress record has reached the folder of run 28
    When Nadia opens run 28 on her laptop today at 10:00
    Then PACHA shows run 28 Running on the HPC «Cúmulo»
    And PACHA says that no progress record has reached it since the kit left
    And PACHA adds no warning that it has had no news of run 28
    And reading records nothing

  @UC-30 @flow-V3
  Scenario: A run that continues another run from its checkpoint counts its epochs from its own start
    Given Nadia cancelled run 16 at epoch 12 four days ago
    And the validation loss of run 16 was lowest at epoch 10
    And run 20 started from the checkpoint of run 16, with «Épocas» at 30
    And run 20 is Finished, and its validation loss was lowest at its own epoch 22, below the lowest of run 16
    When Nadia opens run 20
    Then PACHA names run 16 and its checkpoint of epoch 12 as what run 20 continues
    And PACHA draws the losses, the learning rate and the metrics from epoch 1 to epoch 30 of run 20
    And PACHA marks epoch 22 of run 20 as the best epoch
    When Nadia shows the Failed runs and opens run 16
    Then PACHA shows run 16 Failed, «cancelada»
    And PACHA names run 20 as the run that continued it
    And PACHA records nothing, and runs 16 and 20 do not change
    Given Nadia cancelled run 17 at epoch 12, and the validation loss of run 17 was lowest at epoch 10
    And run 29 started from the checkpoint of run 17, with «Épocas» at 30
    And run 29 is Finished, and no epoch of run 29 beat the lowest validation loss of run 17
    When Nadia opens run 29
    Then PACHA marks epoch 10 of run 17 as the best epoch
    And PACHA names run 17 as the source of the weights in run 29's model
    And PACHA records nothing, and runs 17 and 29 do not change

  @UC-30 @flow-V4
  Scenario: A Failed run shows why it failed, and a cancelled run says where its checkpoint stays and until when
    Given the runs on Nadia's workstation are run 18, Finished, run 19, Running, and runs 14 and 15, Failed
    And run 15 stopped at epoch 3 when the graphics card ran out of memory and ended Failed without a model
    And run 14 was cancelled on 31 October 2026 at epoch 7, and its checkpoint is on the workstation
    When Nadia opens the list of runs on the workstation
    Then the list shows runs 18 and 19 and hides runs 14 and 15
    When Nadia asks to see the Failed runs
    Then the list adds runs 14 and 15
    When Nadia opens run 15
    Then PACHA shows that the graphics card ran out of memory
    When Nadia opens run 14 on the workstation
    Then PACHA shows «cancelada»
    And PACHA shows that the checkpoint of epoch 7 stays on the workstation until 7 November 2026
    And PACHA shows «Retomar desde el punto de control»
    When Nadia opens run 14 on her laptop
    Then PACHA names the workstation as the computer that holds the checkpoint, until 7 November 2026
    And PACHA shows no «Retomar desde el punto de control»
    And PACHA records nothing, and runs 14 and 15 do not change
    Given Nadia configured run 25 from the checkpoint of run 14 in Train the model without starting it
    When Nadia opens run 14 on the workstation
    Then PACHA names run 25 as the run that holds the checkpoint of epoch 7
    And PACHA shows no date for the checkpoint, since the seven days count from when run 25 starts or is withdrawn
    And reading run 14 records nothing

  @UC-30 @flow-E1
  Scenario: A Running run shows its last progress record and says when no news has come for longer than an epoch
    Given run 19 is Running on Nadia's workstation at about 13.7 minutes an epoch
    And the last progress record of run 19 that reached her laptop was written at 11:20
    And that record says epoch 9 of 30, a validation macro F1 of 0.87 so far and an end about 16:10
    And an earlier progress record of 11:06 says epoch 8 of 30 and a validation macro F1 of 0.86
    When Nadia opens run 19 on her laptop at 11:30
    Then PACHA shows that run 19 is on the workstation
    And PACHA shows epoch 9 of 30, a validation macro F1 of 0.87 and an end about 16:10, as of 11:20
    And PACHA adds no warning of no news, since less than one epoch of 13.7 minutes has passed since 11:20
    When no newer progress record has arrived by 11:50
    Then PACHA adds that it has had no news of run 19 since 11:20
    And run 19 still shows Running
    And the laptop records nothing

  @UC-30 @flow-E2
  Scenario: An Interrupted run offers its acts only on the computer that holds its checkpoint
    Given run 19 stopped during epoch 10 when the graphics card's driver crashed on Nadia's workstation
    And the last good checkpoint of run 19 is from epoch 9
    And run 19 trains with a batch of 32 on the workstation's graphics card of 8 GB
    And run 23 stopped at epoch 3 when the card's 8 GB ran out with a batch of 32, and its checkpoint is from epoch 2
    When Nadia opens run 19 on her laptop
    Then PACHA shows run 19 Interrupted on the workstation, with the reason and its checkpoint of epoch 9
    And PACHA shows «se reintenta en la estación de trabajo» and no «Reintentar»
    When Nadia opens run 19 on the workstation
    Then PACHA shows the reason, the checkpoint of epoch 9, «Reintentar» and «Retomar desde el punto de control»
    When run 19 has crashed three times in a row during epoch 10
    And Nadia opens run 19 on the workstation
    Then PACHA names as likely causes the driver and a batch of 32 that strains the card's 8 GB
    And PACHA offers to continue the run as a new run with other settings or to end it Failed
    When Nadia opens run 23 on the workstation
    Then PACHA shows run 23 Interrupted, with that reason and its checkpoint of epoch 2
    And PACHA shows no «Reintentar» and shows the new run with a batch of 16 that Train the model proposes
    And reading records nothing, and runs 19 and 23 keep their states

  @UC-30 @flow-E3
  Scenario: A queued run names the run that holds the hardware and when it should start
    Given run 19 holds the GPU of Nadia's workstation at epoch 9 of 30 and should end about 16:10
    And run 20 waits on the workstation behind run 19, with no other run ahead of it in the queue
    And run 22 waits on the workstation behind run 20
    When Nadia opens run 20 on the workstation
    Then PACHA shows that run 20 waits on the workstation and that run 19 holds its GPU
    And PACHA shows that no run is ahead of run 20 in the queue
    And PACHA does not show run 22 among the runs ahead of run 20
    And PACHA shows that run 20 should start about 16:10, when run 19 ends, while PACHA is open on the workstation
    And PACHA records nothing, and runs 19 and 20 keep their places
