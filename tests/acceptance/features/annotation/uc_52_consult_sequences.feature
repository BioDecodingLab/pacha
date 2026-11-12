Feature: UC-52 Consult sequences
  A coordinator lists, filters and opens the sequences, what each import created and the review queue,
  and sees all that PACHA knows of a sequence. Consulting records nothing, except answers that the
  coordinator shows on purpose, which take their field or their sequence out of the coordinator's own work.
  Every person, station, card, batch and figure named here is invented.

  @UC-52 @flow-main
  Scenario: A coordinator lists the sequences of a station and opens one
    Given Valeria Montes is a coordinator who holds no expert role
    And 41 sequences of station EST03 in «Muestreo 2026» have the model confidence «Muy insegura», 12 of them in an open batch and 3 with doubtful fields in the review queue
    And sequence EST03_R1-0415 has three photos, its species Open with the disagreeing answers of Lorena Castillo and Martín, annotators, and sits in the open batch EST26-0518-3c9e
    When Valeria Montes asks for the sequences of station EST03 in «Muestreo 2026» whose model confidence is «Muy insegura»
    Then PACHA shows that 41 sequences match, that 12 of them sit in an open batch and that 3 have doubtful fields in the review queue
    And PACHA lists the 41 sequences in the camera's order
    When Valeria Montes opens EST03_R1-0415
    Then PACHA shows its three photos with the detector's boxes and the model's proposals
    And PACHA shows the species Open with the answers of Lorena Castillo and Martín, which disagree
    And PACHA shows the open batch EST26-0518-3c9e that holds the sequence
    And PACHA shows the sequence's history, from the camera to the last answer
    Given in a second case Valeria Montes also holds the expert role
    When Valeria Montes opens EST03_R1-0415
    Then PACHA shows that the species has two answers, but neither who gave them nor what they are
    When Valeria Montes shows the answers on purpose after a warning
    Then the species leaves the review work of Valeria Montes
    Given in a third case Valeria Montes holds no expert role and holds batch EST26-0518-3c9e as an annotator, with EST03_R1-0415 still to answer
    When Valeria Montes opens EST03_R1-0415
    Then PACHA shows only that the species has two answers that disagree
    And PACHA shows neither who gave them, nor their doubts, nor the conversation, until Valeria Montes answers the sequence or shows them on purpose

  @UC-52 @flow-V1
  Scenario: A coordinator asks for what each import created
    Given «Muestreo 2026» has 11 cards imported
    And card EST09_R1 gave 212 sequences, 7 of them with a medium unverified
    When Valeria Montes, a coordinator, asks for the imports of «Muestreo 2026»
    Then PACHA lists the 11 cards, each with its period, who imported it, when and on which computer, the sequences it gave, how many have a medium unverified, and whether the model has run on it
    And card EST09_R1 shows 212 sequences, 7 of them with a medium unverified
    When Valeria Montes opens the sequences of card EST09_R1
    Then the list shows the 212 sequences

  @UC-52 @flow-V2
  Scenario: A coordinator asks for the review queue
    Given Valeria Montes is a coordinator who holds no expert role
    And 25 doubtful fields of «Muestreo 2026» have answers that disagree, all 25 waiting outside an open review batch
    When Valeria Montes asks for the review queue of «Muestreo 2026», for answers that disagree
    Then PACHA shows the 25 doubtful fields, one per line, each with its sequence, its field, its reason and whether an open review batch holds it
    And all 25 show that they wait outside an open review batch
    And no field can be answered from the review queue
    When Valeria Montes opens the species of EST03_R1-0415
    Then PACHA shows the two answers that disagree and who gave them

  @UC-52 @flow-V3
  Scenario: A coordinator partitions what the list shows
    Given Valeria Montes, a coordinator, has narrowed the list to the sequences of station EST07 whose model confidence is «Muy insegura», filtered also by who answered
    When Valeria Montes asks to partition the sequences listed
    Then PACHA opens a partition with EST07 as the scope and the band of confidence as a filter
    And PACHA says that it cannot carry the filter by who answered
    And only the sequences that no open annotation batch holds enter the partition (UC-06)

  @UC-52 @flow-V4
  Scenario: A coordinator sorts the list
    Given the list shows 41 sequences
    And the model is 0.18 sure of an Andean bear in a night sequence of EST03, the lowest confidence of the list
    When Valeria Montes, a coordinator, sorts the 41 sequences by the model's confidence, lowest first
    Then the first sequence of the list is the night sequence of EST03 with 0.18

  @UC-52 @flow-V5
  Scenario: A coordinator moves to the next sequence
    Given Valeria Montes, a coordinator, reads sequence 5 of a list of 41
    When Valeria Montes asks for the next sequence
    Then PACHA shows the sixth sequence of the list without going back to the list

  @UC-52 @flow-V6
  Scenario: From a sequence, a coordinator opens a batch that holds it
    Given the open batch EST26-0518-3c9e holds sequence EST03_R1-0415
    When Valeria Montes, a coordinator, opens the batch EST26-0518-3c9e from sequence EST03_R1-0415
    Then PACHA shows the batch in the list of batches, with its progress and who holds it
    And the list of batches is where Valeria Montes could free the sequences that nobody has answered (UC-06 V8)

  @UC-52 @flow-V7
  Scenario: From a sequence, a coordinator reads the conversation of a doubt
    Given Valeria Montes is a coordinator who holds no expert role
    And Bruno S., an annotator, flagged the count in sequence EST03_R1-0398, writing that two animals could not be told from one coming back
    And Irene Vásquez, an expert, replied to the doubt
    When Valeria Montes opens the doubt on the count in sequence EST03_R1-0398
    Then PACHA shows the doubt that Bruno S. wrote with the flag, then the reply of Irene Vásquez, oldest first
    And each message shows its author, role and date, the field it concerns and the moment it points to

  @UC-52 @flow-V8
  Scenario: A coordinator reads one person's answers, one by one
    Given Valeria Montes is a coordinator who holds no expert role
    And Valeria Montes is cancelling the assignment of Lorena Castillo on batch EST25-1002-7f3a (UC-07 V2)
    And the answer of Lorena Castillo differs from the others' leading answer in 6 sequences
    When Valeria Montes opens the answers of Lorena Castillo one by one, before choosing to keep or discard them
    Then PACHA shows first the 6 sequences in which the answer of Lorena Castillo differs from the others' leading answer
    And each shows the answer of Lorena Castillo beside the leading answer and the Final value
    When Valeria Montes has read the answers
    Then Valeria Montes returns to the choice to keep or discard the answers

  @UC-52 @flow-V9
  Scenario: The sequence carries no proposal
    Given card EST11_R1 was imported before PACHA ran the model after each import
    And nobody has run the model on its sequences since
    When Valeria Montes, a coordinator, opens a sequence of card EST11_R1
    Then PACHA shows its photos and fields
    And PACHA says that the sequence has no proposals and that an ML practitioner or a coordinator runs the model (UC-33)
    And PACHA says that, if the sequence enters a batch first, the annotator's computer prepares its proposals during the annotation

  @UC-52 @flow-E1
  Scenario: Nothing matches what the coordinator asked for
    Given station EST13 has no night sequence that is easy
    And 23 night sequences of EST13 would match without the filter by difficulty
    When Valeria Montes, a coordinator, asks for the night sequences of station EST13 that are easy
    Then PACHA says that nothing matches
    And PACHA says that the filter by difficulty leaves out the most sequences, and that 23 would match without it
    And PACHA keeps the choices of Valeria Montes
    When Valeria Montes removes the filter by difficulty
    Then PACHA lists the 23 sequences

  @UC-52 @flow-E2
  Scenario: A medium of the sequence fails its check and is neither in «Papelera» nor erased
    Given the second photo of a sequence of card EST09_R1 failed its check on import
    And the cloud store's copy of the photo fails the check too
    When Valeria Montes, a coordinator, opens the sequence
    Then PACHA fetches the photo again from the cloud store, and the photo fails again
    And PACHA shows the rest of the sequence and names the photo that fails
    And PACHA says that the sequence enters no batch until the photo is restored from the verified backup, in Import media (UC-14 V5)
    Given in a second case the second photo of the sequence is in «Papelera»
    When Valeria Montes opens the sequence
    Then PACHA shows the photo to Valeria Montes, marked as waiting in «Papelera»
    And PACHA fetches nothing again

  @UC-52 @flow-E3
  Scenario: The cloud store is unreachable and the sequence's media are not on this computer
    Given a card of station EST13 was imported on another computer
    And the computer of Valeria Montes, a coordinator, holds none of the photos of its sequences
    And the field station has no internet
    When Valeria Montes opens a sequence of that card
    Then PACHA shows the sequence's fields, answers and history as of the last synchronisation
    And PACHA says that the photos cannot be fetched until the cloud store answers
