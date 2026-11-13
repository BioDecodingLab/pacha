Feature: UC-32 Run the evaluation
  An ML practitioner scores a model on the seen and the unseen stations of a dataset version.
  Only the held-back stations that neither the model nor any model in its chain of bases
  learned from count as unseen. The finished evaluation then waits for an expert's review.
  Every person, station, dataset version, PACHA-Sierra model and figure is invented.
  MegaDetector v6 is a public detector and keeps its real name.

  Background:
    Given Nadia is an identified ML practitioner

  @UC-32 @flow-main
  Scenario: An evaluation at the default level lists the stations by their part in the split and records the models in use
    Given PACHA-Sierra v3 is a species model whose weights remain, made by run 12
    And sierra-2026-v1 holds back the stations LOM04, LOM09, CER02 and CER06
    And its stations of group 2 are LOM01, LOM07, CER03 and CER04, and it has 12 training stations
    And neither PACHA-Sierra v3 nor any model in its chain of bases learned from LOM04, LOM09 or CER06
    And PACHA-Sierra v3 trained on CER02
    And PACHA-Sierra v2 is the species model in use and has no evaluation on sierra-2026-v1
    And MegaDetector v6 is the detector in use
    When Nadia selects PACHA-Sierra v3 and sierra-2026-v1
    Then the form shows about 41 h 25 min on the GPU of her laptop for all three levels
    And the form shows 23 h 40 min for designs A and B alone
    When Nadia keeps the default level of design A, design B and the two stress tests and starts the evaluation
    Then PACHA shows evaluation 15 recorded with the model, the dataset version and the designs chosen
    And PACHA lists LOM04, LOM09 and CER06 as the only unseen stations
    And PACHA lists CER02 apart, as held back by the version but a training station of PACHA-Sierra v3
    And PACHA lists LOM01, LOM07, CER03 and CER04 apart, as the stations of group 2 of the version
    And PACHA lists the version's 12 training stations
    And PACHA says that the evaluation trains seven models itself for design B and the stress tests, with the settings of run 12
    And PACHA shows about 41 h 25 min for the level chosen
    And PACHA records PACHA-Sierra v2 as the model in use for the same job
    And PACHA records MegaDetector v6 as the detector in use, whose boxes PACHA-Sierra v3 is scored on
    And PACHA offers to evaluate PACHA-Sierra v2 on sierra-2026-v1 too
    When evaluation 15 finishes
    Then evaluation 15 waits for an expert's review

  @UC-32 @flow-V1
  Scenario: Deleting an evaluation started by mistake cancels it first and then removes it
    Given Nadia started evaluation 18 on sierra-2025-v2 when she meant sierra-2026-v1
    And twenty minutes later evaluation 18 still scores design A and has finished no training run
    And nobody has reviewed evaluation 18
    When Nadia deletes evaluation 18
    Then PACHA first cancels evaluation 18, with no hours of finished runs to warn about
    And PACHA shows evaluation 18 removed

  @UC-32 @flow-V2
  Scenario: Cancelling a running evaluation warns of the finished runs it throws away and discards it whole
    Given evaluation 15 of PACHA-Sierra v3 has run for eight hours
    And evaluation 15 trained the first of its seven models in 5 h 55 min and trains the second
    When Nadia cancels evaluation 15
    Then PACHA warns that cancelling throws away about 5 h 55 min of finished runs
    When Nadia confirms
    Then PACHA shows evaluation 15 cancelled and discarded whole, with the models it was training
    And evaluating PACHA-Sierra v3 again needs a new evaluation

  @UC-32 @flow-V3
  Scenario: An evaluation through a job kit runs on an HPC, and its figures come back checked
    Given Nadia has no GPU free for evaluation 16 of PACHA-Sierra v4 on sierra-2026-v2
    And Nadia's storage account can open neither the coordinators' folder nor the third folder
    When Nadia asks for a job kit for the HPC «Nimbo»
    Then PACHA shows evaluation 16 recorded and signed by Nadia, with its identifier, the model, the dataset version and the designs chosen
    And PACHA shows the kit, a script for the HPC's job queue
    And the kit guides the one-time sign-in of her storage account, the first time on that HPC
    When the figures of evaluation 16 arrive in its folder after a transfer cut short, and one checksum fails
    Then PACHA refuses the figures
    And evaluation 16 stays out on the HPC «Nimbo», with the reason shown
    When Nadia runs the kit again
    And the figures and the predictions behind them arrive in the folder of evaluation 16 two days later, with its identifier and their checksums
    And the script's line arrives with them, saying that it deleted its copies of the media and of the models from the HPC
    Then PACHA matches the figures to evaluation 16 and checks their checksums
    And evaluation 16 waits for an expert's review

  @UC-32 @flow-V4
  Scenario: Categories of the version that the model does not name read «no la nombra» and count as missed
    Given sierra-2026-v2 has 12 categories and adds the coatí de montaña, the margay and the tayra
    And PACHA-Sierra v3 names 9 of those 12 categories
    And PACHA-Sierra v2 is the model in use for the same job and has no evaluation on sierra-2026-v2
    And the held-back stations of sierra-2026-v2 hold 1,120 test tracks
    When Nadia selects PACHA-Sierra v3 and sierra-2026-v2 and starts the evaluation
    Then PACHA scores PACHA-Sierra v3 on the 9 categories it shares with the version
    And PACHA scores PACHA-Sierra v3 on the 1,120 test tracks
    And PACHA shows the coatí de montaña, the margay and the tayra with «no la nombra»
    And their animals count as missed in the overall figures
    And PACHA records PACHA-Sierra v2 as the model in use for the same job
    And PACHA offers to evaluate PACHA-Sierra v2 on sierra-2026-v2 too, though the version adds categories that PACHA-Sierra v2 does not name
    When Nadia accepts the offer and starts the evaluation of PACHA-Sierra v2 on sierra-2026-v2
    Then PACHA scores PACHA-Sierra v2 on the same 1,120 test tracks as PACHA-Sierra v3

  @UC-32 @flow-V5
  Scenario: With no model in use the F1 target does not judge, and declining the model in use leaves it without enough evidence
    Given no species model is in use
    And PACHA-Sierra v2 has no evaluation on sierra-2026-v1
    When Nadia evaluates PACHA-Sierra v1, the organisation's first species model, on sierra-2026-v1
    Then PACHA records evaluation 20
    And PACHA records that the target on F1 against the model in use does not judge evaluation 20
    And the verdict of evaluation 20 rests on the other targets
    When PACHA-Sierra v2 later becomes the species model in use
    And Nadia evaluates PACHA-Sierra v3 on sierra-2026-v1 and declines to evaluate PACHA-Sierra v2 there
    Then PACHA records the target on F1 of that evaluation as «sin evidencia suficiente»
    And its verdict reads at best «No hay evidencia suficiente» until PACHA-Sierra v2 is evaluated on sierra-2026-v1
    And PACHA-Sierra v2 stays recorded as the model in use

  @UC-32 @flow-E1
  Scenario: A model that shares no category with the version cannot be evaluated on it
    Given the categories of sierra-2026-v2 are Andean species
    And sierra-2026-v2 has 12 categories, among them the margay and the tayra
    And an imported species model names only African savanna species, such as the impala and the warthog
    When Nadia selects sierra-2026-v2 and that imported model
    Then PACHA says that the model shares no category with the version
    And PACHA shows the categories of sierra-2026-v2
    And the list shows its 12 categories, the margay and the tayra among them

  @UC-32 @flow-E2
  Scenario: An evaluation waits in the queue behind the run that holds the hardware
    Given training run 21 holds the GPU of Nadia's laptop
    When Nadia starts evaluation 19 of PACHA-Sierra v4
    Then PACHA says that run 21 holds the GPU and that evaluation 19 waits in the queue behind it
    And PACHA shows evaluation 19 recorded and queued
    When run 21 ends while PACHA is open
    Then evaluation 19 starts by itself

  @UC-32 @flow-E3
  Scenario: An evaluation that fails in a way that cannot continue is recorded failed with its reason
    Given evaluation 14 scores the held-back stations on Nadia's laptop
    When the laptop runs out of its own memory, not the graphics card's memory
    Then PACHA records evaluation 14 as failed with that reason
    And Follow background work shows evaluation 14 failed
    And Report on evaluations shows why evaluation 14 failed

  @UC-32 @flow-E4
  Scenario: A version that holds back no station gives figures from its training stations only
    Given piloto-2023-v1 holds back no station and holds four stations in one locality and one survey
    And Nadia trained a model on piloto-2023-v1
    When Nadia selects that model and piloto-2023-v1
    Then PACHA warns that the evaluation has no test at a new place, since its figures come only from stations the version uses for training
    And PACHA warns that a model trained on this version can never be accepted
    And PACHA offers neither design A nor design B, and no stress test runs
    When Nadia confirms
    Then the evaluation gives only the figures on the four stations, each marked as coming from training stations

  @UC-32 @flow-E5
  Scenario: Media missing from the laptop while the cloud store is unreachable stop the evaluation from starting
    Given the connection of the organisation's office is down
    And 412 photos of the held-back station CER06 are not on Nadia's laptop
    And 96 photos of LOM01, a station that the models of design B train on, are not on her laptop
    When Nadia chooses all three levels and starts the evaluation
    Then PACHA names the 412 photos of CER06 and the 96 photos of LOM01
    And nothing starts
    When the connection returns, and the next synchronisation brings those photos to her laptop
    Then the laptop holds the 412 photos of CER06 and the 96 photos of LOM01
    When Nadia starts the evaluation with all three levels again
    Then PACHA shows the evaluation recorded with design A, design B and the two stress tests

  @UC-32 @flow-E6
  Scenario: A model that already has an evaluation on the version shows it before a new one starts
    Given PACHA-Sierra v4 has evaluation 12 on sierra-2026-v1, which ran designs A and B
    And evaluation 12 carries the verdict «Vale la pena aceptarlo»
    When Nadia starts another evaluation of PACHA-Sierra v4 on sierra-2026-v1
    Then PACHA shows evaluation 12 and its verdict
    And the verdict reads «Vale la pena aceptarlo»
    When Nadia confirms a new evaluation with the two stress tests too
    Then PACHA shows the new evaluation recorded

  @UC-32 @flow-E7
  Scenario: Held-back stations that the model or its chain of bases learned from are named and not counted as unseen
    Given sierra-2026-v1 holds back LOM04, LOM09, CER02 and CER06
    And PACHA-Sierra v2 trained on sierra-2025-v2, where CER02 was a training station
    And PACHA-Sierra v3 was made on sierra-2025-v2, where CER02 and LOM01 were training stations
    And run 18 fine-tuned PACHA-Sierra v4 from PACHA-Sierra v3 and never touched CER02
    And PACHA-Sierra v5, the species model in use, trained on sierra-2026-v1, so all four held-back stations are unseen for it
    When Nadia selects PACHA-Sierra v2 and sierra-2026-v1
    Then PACHA names CER02, with PACHA-Sierra v2 as the model that trained on it
    When Nadia accepts a figure on LOM04, LOM09 and CER06, the stations unseen for PACHA-Sierra v2
    Then PACHA shows the evaluation recorded with LOM04, LOM09 and CER06 as its unseen stations
    And the target on F1 compares PACHA-Sierra v5 with PACHA-Sierra v2 on the tracks of LOM04, LOM09 and CER06 alone
    And PACHA names CER02 as left out of that comparison
    When Nadia selects PACHA-Sierra v4 and sierra-2026-v1
    Then PACHA names CER02, with PACHA-Sierra v3 as the model of the chain that trained on it
    And in the figures of design B and the stress tests, PACHA shows LOM01 apart, as a station that PACHA-Sierra v3 trained on

  @UC-32 @flow-E9
  Scenario: A medium that no longer matches its fingerprint stops the evaluation until a coordinator restores it
    Given a photo of the held-back station CER02 that sierra-2026-v1 lists no longer matches its fingerprint in the cloud store
    And nobody erased that photo
    When Nadia selects sierra-2026-v1
    Then PACHA names the photo and says that it stays unverified until a coordinator restores it from the verified backup
    And nothing starts
    When Beatriz, a coordinator, restores the photo from the verified backup
    Then Nadia can start the evaluation

  @UC-32 @flow-E11
  Scenario: An evaluation that an expert reviewed meanwhile is never deleted
    Given Nadia started evaluation 13 by mistake
    And Irene, an expert, records her verdict on evaluation 13 on her own computer
    And Irene's verdict reads «No vale la pena», recorded at 15:12
    When Nadia deletes evaluation 13, and Irene's verdict arrives first
    Then PACHA keeps evaluation 13
    And PACHA shows the verdict, given by Irene, and the time she recorded it
    And the verdict reads «No vale la pena», given by Irene at 15:12

  @UC-32 @flow-E12
  Scenario: An evaluation stopped by a power cut waits Interrupted and continues where it stopped
    Given evaluation 15 has scored 2,100 of the 4,634 test crops of design A
    And PACHA-Sierra v2 is recorded as the model in use
    When a power cut stops evaluation 15 at 14:20
    And the laptop starts again
    Then PACHA shows evaluation 15 Interrupted, with the reason and «Reintentar»
    When Irene, an expert, makes PACHA-Sierra v5 the current species model at 15:00
    Then PACHA-Sierra v5 is the species model in use
    When Nadia retries evaluation 15
    Then evaluation 15 continues from the next crop
    And nothing is recorded again, and PACHA-Sierra v2 stays recorded as the model in use
    Given evaluation 17 takes 77 hours and has finished four of its seven training runs
    When a power cut stops evaluation 17 at hour 50, during its fifth training run
    And the laptop starts again
    Then PACHA shows evaluation 17 Interrupted, with the reason and «Reintentar»
    When Nadia retries evaluation 17
    Then evaluation 17 keeps its four finished training runs
    And the fifth training run continues from its last checkpoint with the same settings
    And nothing is recorded again

  @UC-32 @flow-E13
  Scenario: A training of the evaluation that runs out of the graphics card's memory trains again with a smaller batch
    Given evaluation 15 has run for eight hours and trains the second of its seven models with a batch of 32
    And PACHA-Sierra v2 is recorded as the model in use
    When the 8 GB of Nadia's GPU run out
    Then PACHA does not train that model again with a batch of 32
    And PACHA names the model and proposes a batch of 16 at once
    When Irene, an expert, makes PACHA-Sierra v5 the current species model
    Then PACHA-Sierra v5 is the species model in use
    When Nadia accepts the batch of 16
    Then the evaluation trains that model again with a batch of 16 and keeps the model already trained
    And the evaluation records the batch of 16 with its figures
    And PACHA-Sierra v2 stays recorded as the model in use

  @UC-32 @flow-E14
  Scenario: An imported model declared «no se sabe» has no unseen station and no test at a new place
    Given Nadia imported the species model Aliado-Sierra v1 with the declaration «no se sabe»
    And sierra-2026-v1 holds back LOM04, LOM09, CER02 and CER06
    When Nadia selects Aliado-Sierra v1 and sierra-2026-v1
    Then PACHA says that LOM04, LOM09, CER02 and CER06 all read «puede haberla visto»
    And PACHA says that the evaluation has no test at a new place for this model
    And PACHA says that its verdict will read «No hay evidencia suficiente»
    When Nadia confirms
    Then PACHA records evaluation 22, and its figures show every station as «puede haberla visto»
    And the import declaration of Aliado-Sierra v1 does not change

  @UC-32 @flow-E15
  Scenario: A version with an erased medium can no longer be evaluated
    Given Beatriz, a coordinator, emptied «Papelera» on a legal request
    And a photo of LOM09 that shows a person and that sierra-2026-v1 lists was erased, and its record is marked «borrado»
    When Nadia selects sierra-2026-v1
    Then PACHA names that photo and says that the version can no longer be evaluated
    And nothing starts
    And the record stays «borrado», and PACHA offers no restore
