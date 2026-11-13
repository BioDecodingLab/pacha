Feature: UC-33 Run inference
  An ML practitioner or a coordinator runs a model where no automatic run does: another
  Accepted model, a Superseded one whose weights remain, sequences that people already
  completed, old cards under a new current model, or a run sent to an HPC.
  Every sequence the run covers gets the model's proposals, each with its probability.
  Every person, station, card and figure is invented.

  Background:
    Given Beatriz is an identified coordinator
    And Nadia is an identified ML practitioner

  @UC-33 @flow-main
  Scenario: A new current detector over an old card turns a Final blank with a new box into a disputed blank, and a new species model opens none
    Given MegaDetector v6 large became the current detector this morning, replacing MegaDetector v6 (MDV6-mit-yolov9-c)
    And Olga, an expert, set the detection threshold of MegaDetector v6 large at 0.25
    And PACHA-Sierra v3 is the current species program and SpeciesNet v4 is the comparison model
    And card LOM03_R1 was imported in June under MegaDetector v6 (MDV6-mit-yolov9-c) and has 400 sequences
    And Beatriz sent the 3 photos of sequence LOM03_R1-0400 to «Papelera» last week
    And PACHA measured 1 second per sequence on the processor of Beatriz's laptop
    And the organisation's time limit is 8 hours, the default
    And sequence LOM03_R1-0287 is Final as blank
    And sequence LOM03_R1-0301 is Final as blank too
    And MegaDetector v6 (MDV6-mit-yolov9-c) drew a box at 0.74 in sequence LOM03_R1-0150 on import
    And the species field of LOM03_R1-0150 is Open, with no answer yet
    When Beatriz selects card LOM03_R1
    Then PACHA shows the run it would make with MegaDetector v6 large, PACHA-Sierra v3 and SpeciesNet v4
    And PACHA-Sierra v3 names the animals in the boxes of MegaDetector v6 large
    And the run covers 399 of the 400 sequences and leaves out sequence LOM03_R1-0400
    And PACHA shows that the run would take about 7 minutes on the processor of her laptop, with no warning
    When Beatriz starts the run
    Then PACHA shows run inf-35 recorded and running
    And the proposals of MegaDetector v6 (MDV6-mit-yolov9-c) stay in the history
    And the box at 0.74 that it drew in sequence LOM03_R1-0150 stays in the history
    And the proposals of SpeciesNet v4 carry no vote
    When SpeciesNet v4 proposes Puma concolor at 0.93 in sequence LOM03_R1-0150 during run inf-35
    Then the species field of LOM03_R1-0150 gains no points for Puma concolor
    When run inf-35 draws a box on an animal at 0.61 in sequence LOM03_R1-0287
    Then sequence LOM03_R1-0287 goes to the experts as a disputed blank
    And sequence LOM03_R1-0287 stays Final as blank until an expert answers differently
    When run inf-35 draws a box on an animal at 0.22 in sequence LOM03_R1-0301, below the threshold of 0.25
    Then sequence LOM03_R1-0301 stays Final as blank and does not go to the experts
    Given PACHA-Sierra v4, a new species model, becomes the current species program
    And sequence LOM03_R1-0112 is Final as blank, and MegaDetector v6 large drew no box in it
    When Beatriz runs PACHA-Sierra v4 over card LOM03_R1
    Then the run checks again only the sequences of card LOM03_R1 that already have boxes
    And sequence LOM03_R1-0287 gets a proposal of PACHA-Sierra v4 for its box at 0.61
    And sequence LOM03_R1-0112 gets no proposal of PACHA-Sierra v4
    And the run opens no disputed blank
    And sequence LOM03_R1-0112 stays Final as blank

  @UC-33 @flow-V1
  Scenario: An Accepted model, or a Superseded one whose weights remain, takes the place of the current species program
    Given people completed the sequences of card LOM09_R2 on the boxes of MegaDetector v6 (MDV6-mit-yolov9-c) and the proposals of PACHA-Sierra v3
    And MegaDetector v6 (MDV6-mit-yolov9-c) is still the current detector
    And SpeciesNet v4 is Accepted and never runs by itself on complete sequences
    And PACHA-Sierra v2 is Superseded, and its weights remain
    When Nadia selects card LOM09_R2 and names SpeciesNet v4
    Then PACHA shows the run it would make with SpeciesNet v4 in the place of PACHA-Sierra v3
    And SpeciesNet v4 names the animals in the boxes of the current detector
    When Nadia starts the run
    Then PACHA shows run inf-37 recorded and running over card LOM09_R2, with SpeciesNet v4 and its estimated end
    When Nadia selects the 2024 cards of station LOM07 and names PACHA-Sierra v2, to compare the retraining rounds
    Then PACHA shows the run it would make with PACHA-Sierra v2 in the place of PACHA-Sierra v3
    And PACHA-Sierra v2 names the animals in the boxes of the current detector
    When Nadia starts the run
    Then PACHA shows the run recorded and running over the 2024 cards of LOM07, with PACHA-Sierra v2 and its estimated end

  @UC-33 @flow-V2
  Scenario: Several batches get one run each, the first running and the others waiting in the queue
    Given three batches were cut from card LOM16_R3
    When Beatriz selects the three batches
    Then PACHA shows three runs, one per batch, started together
    And PACHA shows an estimate of about 1 h 50 min for all three on her laptop
    When Beatriz starts them
    Then the first run runs and the other two wait in the queue after it

  @UC-33 @flow-V3
  Scenario: A cancelled run fails with the reason «cancelada» and writes no proposals
    Given run inf-38 has run for three minutes over card LOM03_R2
    And run inf-38 has classified 180 sequences of card LOM03_R2 so far
    When Beatriz cancels run inf-38
    Then PACHA shows run inf-38 failed, with the reason «cancelada»
    And run inf-38 wrote no proposals
    And none of those 180 sequences carries a proposal of run inf-38

  @UC-33 @flow-V5
  Scenario: Withdrawing before the start records no run
    When Beatriz selects the whole 2025 survey
    Then PACHA shows that the run would take about 31 hours on her laptop
    When Beatriz withdraws
    Then PACHA records no run

  @UC-33 @flow-V6
  Scenario: A run through a job kit comes back from the HPC, and the computer that signed it writes the proposals
    Given Nadia's storage account sees only the shared folder and opens neither the coordinators' folder nor the third folder
    And 40 photos of the 2025 survey are in «Papelera»
    When Nadia asks for a job kit for the HPC «Nimbo» for the 2025 survey
    Then PACHA checks the account and shows run inf-34 recorded and signed by Nadia
    And PACHA shows the kit, a SLURM .sbatch script that reads the media of the shared folder and skips the 40 photos in «Papelera»
    When Nadia copies the kit to the HPC «Nimbo» and runs it there for the first time
    Then the kit guides one sign-in of Nadia's storage account, which stays on «Nimbo»
    When the results arrive in the folder of run inf-34 two days later
    And Nadia's laptop, the computer that signed run inf-34, synchronises next
    Then the laptop matches the results to run inf-34 by its identifier and checks their checksums
    And the laptop writes and signs the proposals as records, the boxes joined into tracks and every proposal with its probability
    Given a partner's species model Ladera-Sierra 1.2 is registered «solo para uso local», under the licence CC BY-NC 4.0
    When Nadia asks for a job kit for the HPC «Nimbo» to run Ladera-Sierra 1.2
    Then PACHA refuses the kit
    And PACHA shows the licence of Ladera-Sierra 1.2, CC BY-NC 4.0
    When Beatriz grants Nadia the expert role a month later
    Then PACHA first cancels the sign-in that Nadia's account left on «Nimbo»
    And only then does PACHA share the third folder with Nadia

  @UC-33 @flow-V7
  Scenario: A run cancelled while out on the HPC refuses the results that arrive later
    Given run inf-39, over the cards of station LOM13, is out on the HPC «Nimbo»
    And the HPC's job queue has not started run inf-39 after a week
    When Nadia cancels run inf-39
    Then PACHA shows run inf-39 failed, with the reason «cancelada»
    When the HPC job runs two days later and its results reach the folder of the run
    Then PACHA refuses the results and writes no proposals

  @UC-33 @flow-E1
  Scenario: A run that would pass the time limit warns, and a coordinator is pointed to a practitioner for a kit
    Given Beatriz's laptop has no GPU
    And the organisation's time limit is 8 hours, the default
    And Beatriz's account opens the coordinators' folder
    When Beatriz selects the cards of station LOM13
    Then PACHA warns that the run would take about 9 hours on the processor, more than the time limit of 8 hours
    And PACHA offers no job kit
    And PACHA says that a practitioner whose account sees the shared folder only, such as Nadia, can make one
    When Beatriz starts the run on her laptop
    Then PACHA shows the run recorded

  @UC-33 @flow-E2
  Scenario: A run that does not fit the free room is split into parts that wait for space
    Given the run over the cards of station LOM16 needs 48 GB of media
    And Beatriz's laptop has 20 GB free
    When Beatriz selects the cards of station LOM16
    Then PACHA says that the run needs 48 GB and the laptop has 20 GB free, so a third fits at a time
    When Beatriz splits the run into three parts, by card, and starts them
    Then PACHA shows three runs, the first running and the other two waiting after it, marked «esperando espacio»

  @UC-33 @flow-E3
  Scenario: A run that fails after starting is recorded failed, and the sequences stay as they were
    Given run inf-36 runs over the 2025 survey on Nadia's laptop
    And sequence LOM07_R1-0233 of the survey carries the proposal of PACHA-Sierra v3, Puma concolor at 0.91
    And run inf-36 runs PACHA-Sierra v4 and has already classified sequence LOM07_R1-0233
    When the laptop runs out of memory on a long clip
    Then PACHA records run inf-36 failed with that reason
    And the sequences of the 2025 survey stay as they were
    And sequence LOM07_R1-0233 carries only the proposal of PACHA-Sierra v3, Puma concolor at 0.91
    And Report on inference runs shows why run inf-36 failed

  @UC-33 @flow-E4
  Scenario: Sequences that already carry the usual result of a model keep it, and the run skips them for that model
    Given card LOM03_R1 has 400 sequences
    And Nadia ran PACHA-Sierra v3 last week with the usual settings on 120 of them
    And the proposals of that run on the 120 sequences date from 5 November 2026
    When Beatriz selects card LOM03_R1
    Then PACHA shows those 120 sequences with the date of their proposals
    And those 120 sequences keep their proposals
    And the run gives PACHA-Sierra v3 only the other 280 sequences

  @UC-33 @flow-E5
  Scenario: Media missing from the computer while the cloud store is unreachable stop the run
    Given Nadia's laptop holds none of the media of batch LOM26-0625-a71f
    And batch LOM26-0625-a71f holds 900 media
    And the connection of the organisation's office is down
    When Nadia selects batch LOM26-0625-a71f
    Then PACHA names the 900 missing media
    And no run starts
    When the connection returns, and the next synchronisation brings the 900 media to her laptop
    Then the laptop holds the 900 media of batch LOM26-0625-a71f
    When Nadia starts the run over batch LOM26-0625-a71f
    Then PACHA shows the run recorded and running over batch LOM26-0625-a71f

  @UC-33 @flow-E6
  Scenario: Proposals over sequences that people already answered serve the comparison and stay hidden from their annotators
    Given Sara and Hugo, annotators, answered 50 sequences of card LOM09_R2 on the boxes of MegaDetector v6 (MDV6-mit-yolov9-c) and the proposals of PACHA-Sierra v3
    And PACHA-Sierra v4 is an Accepted model that never ran on card LOM09_R2
    And sequence LOM09_R2-0031 is Open, and its species field holds Sara's answer Tremarctos ornatus with 1.39 points
    And sequence LOM09_R2-0012 is one of the 50, and its species field is Final as Puma concolor
    And Leopardus pardinoides is a sensitive species
    When Nadia names PACHA-Sierra v4 and runs it over card LOM09_R2
    Then PACHA shows those 50 sequences
    And PACHA writes their proposals to compare PACHA-Sierra v4 with the people's answers
    And PACHA never shows those proposals to Sara or Hugo
    When PACHA-Sierra v4 proposes Mazama rufina at 0.88 on sequence LOM09_R2-0031
    Then the field keeps Sara's 1.39 points and gains none for Mazama rufina
    When PACHA-Sierra v4 proposes Leopardus pardinoides at 0.71 on sequence LOM09_R2-0040
    Then station LOM09 becomes protected from that moment, though nobody sees the proposal
    When PACHA-Sierra v4 proposes Eira barbara at 0.83 on sequence LOM09_R2-0012
    Then the species field of LOM09_R2-0012 stays Final as Puma concolor
    And the run changes no field of those 50 sequences and reopens none that is Final

  @UC-33 @flow-E7
  Scenario: A selection whose every medium is unreadable leaves nothing to classify
    Given every photo of card LOM13_R1 failed its check on import
    When Beatriz selects card LOM13_R1
    Then PACHA says that there is nothing to classify
    And PACHA records no run

  @UC-33 @flow-E8
  Scenario: A run waits in the queue behind the training that holds the processor
    Given training run 19 holds the processor of Nadia's laptop until tonight
    When Nadia asks for a run over card LOM07_R2
    Then PACHA says that training run 19 holds the processor and that the new run will wait in the queue
    When Nadia starts the run
    Then PACHA shows the new run recorded and waiting in the queue behind training run 19
    When training run 19 ends
    Then the new run starts

  @UC-33 @flow-E9
  Scenario: A selection whose every sequence already carries the usual result of every model leaves nothing to classify
    Given MegaDetector v6 (MDV6-mit-yolov9-c) is the current detector and PACHA-Sierra v3 the current species program
    And both models ran on every sequence of card LOM12_R1 on 14 October with the usual settings
    When Beatriz selects card LOM12_R1
    Then PACHA shows that the proposals were made on 14 October
    And PACHA says that nothing is left to classify

  @UC-33 @flow-E10
  Scenario: A run stopped by a power cut waits Interrupted and continues from the next sequence
    Given run inf-35 over card LOM03_R1 has finished 260 of the card's 400 sequences
    When a power cut stops run inf-35 at 10:43
    And the laptop starts again
    Then PACHA shows run inf-35 Interrupted, with the reason and «Reintentar»
    When Beatriz retries run inf-35
    Then run inf-35 continues from sequence 261

  @UC-33 @flow-E11
  Scenario: An account that opens a restricted folder gets no job kit and no sign-in line
    Given Beatriz's account opens the coordinators' folder
    And Olga is an expert who also holds the ML practitioner role, and her account opens the third folder
    When Beatriz asks for a job kit to run PACHA-Sierra v3 over card LOM03_R1 on the HPC «Nimbo»
    Then PACHA refuses before it shows the kit or the sign-in line
    And PACHA says that a practitioner whose account sees only the shared folder, such as Nadia, can make the kit
    And PACHA makes no kit
    When Olga asks for a job kit
    Then PACHA refuses the kit to Olga the same way

  @UC-33 @flow-E12
  Scenario: Weights deleted before the start leave no run recorded
    Given PACHA-Sierra v4b is a Superseded model whose weights remain
    And Beatriz selected card LOM03_R1 to run PACHA-Sierra v4b over it
    And Olga, an expert, deleted the weights of PACHA-Sierra v4b for the organisation at 10:05
    When Beatriz starts the run at 10:07
    Then PACHA reads the model's state in the cloud store
    And PACHA says that Olga deleted its weights at 10:05
    And PACHA records no run

  @UC-33 @flow-E13
  Scenario: Results from the HPC that fail their checksums are refused whole
    Given run inf-34 for the 2025 survey was signed on Nadia's laptop and sent to the HPC «Nimbo» through a job kit
    When the results of run inf-34 reach the folder of the run, and 3 of their 120 files fail their checksums
    Then Nadia's laptop refuses the results and writes no proposals
    And Report on inference runs shows run inf-34 failed, with the reason that its results failed their checksums
    And Nadia can ask for a new kit for the 2025 survey
