Feature: Hand back a batch
  A person returns a batch that the person cannot finish. What the person
  recorded stays, and the batch goes back on offer. Each scenario comes from
  one flow of the expanded use case UC-05. Every person, station and code is
  invented; every number is the use case's own.

  Background:
    Given an organisation with the default consensus rule
    And coordinator "Alma" is identified

  @UC-05 @flow-main
  Scenario: The annotator hands back a batch for lack of time
    Given annotator "Nora" holds batch "KUY26-0518-3c9e"
    And nobody else has answered the batch
    And Nora has 31 answers in the batch, sequence 21 open, and sequences 7 and 12 set aside
    When Nora asks to hand back the batch
    Then PACHA shows that the 31 answers stay and count
    And PACHA shows that the work on sequence 21 and on sequences 7 and 12 will not count
    And PACHA warns that answers still waiting in the outbox of another computer of Nora will not count
    And PACHA shows the reasons Nora may give: no time, too hard, a problem with the media, PACHA too slow on the computer, leaving the project, or another reason with a note
    When Nora gives the reason "no time" and confirms
    Then the assignment of Nora closes as Handed back, with that reason
    And PACHA tells nobody
    And the batch is back on offer, since every sequence has fewer people than its consensus rule needs
    And the media of the batch leave the computer of Nora
    And the 31 answers of Nora do not change

  @UC-05 @flow-V1
  Scenario: A hand-back without a connection records nothing
    Given annotator "Nora" holds batch "KUY26-0518-3c9e"
    And on Friday Nora is at a field station with no internet
    When Nora asks to hand back the batch
    Then PACHA shows what the hand-back keeps and loses
    When Nora gives the reason "no time" and confirms
    Then PACHA says that a hand-back needs a connection
    And no hand-back is recorded, and the batch stays with Nora
    When Nora is back online on Monday and hands the batch back
    Then the assignment of Nora closes as Handed back

  @UC-05 @flow-V2
  Scenario: An expert hands back a review batch, and the other active expert sees it
    Given expert "Petra" took a review batch of 62 doubtful fields
    And expert "Selma" is active
    And Petra has answered 20 of the fields
    When Petra hands the batch back with the reason "no time"
    Then the 20 answers of Petra count at an expert's weight
    And the batch is on the experts' offer, since the 42 fields Petra never answered still have fewer people than the consensus rule needs
    And Selma sees the batch on the experts' offer
    And PACHA tells Alma and every other coordinator the batch and the reason of Petra
    When Selma, a month later, hands back another review batch with the reason "a problem with the media" and the note "two of its clips do not play"
    Then PACHA tells the coordinators the reason and the note of Selma
    And that review batch stays on the experts' offer, because only an annotation batch leaves the offer after a hand-back for a media problem

  @UC-05 @flow-V3
  Scenario: The annotator withdraws the hand-back to finish the open sequence first
    Given annotator "Nora" holds batch "KUY26-0518-3c9e" with sequence 21 open
    When Nora asks to hand back the batch
    Then PACHA warns that the work on sequence 21 will not count
    When Nora withdraws the hand-back
    Then nothing changes: the assignment stays open, the batch stays with Nora, and no hand-back is recorded
    When Nora answers sequence 21 and hands the batch back afterwards
    Then the assignment of Nora closes as Handed back
    Given expert "Petra" holds a review batch with one field open
    When Petra asks to hand back the review batch
    Then PACHA warns about the field that Petra has open
    When Petra withdraws the hand-back
    Then nothing changes: the assignment of Petra stays open, and the review batch stays with Petra
    When Petra answers that field in Review sequence
    Then the answer of Petra to that field is recorded, and the review batch stays with Petra

  @UC-05 @flow-V4
  Scenario: The time limit of a specialist passes and PACHA hands the review batch back
    Given Alma named specialist "Ilse", a specialist in birds, on the birds review batch, with 14 days
    And the batch holds 24 doubtful fields
    And Ilse answered 5 of them and then travelled
    And on the trip Ilse answered 2 more offline on the laptop and left a third open
    When the 14 days pass
    Then PACHA hands the batch back for Ilse with the reason that the time ran out, and gives no warning first
    And Ilse loses the work on the open field
    And the assignment of Ilse closes as Handed back
    And the 5 answers of Ilse count at an expert's weight
    And the batch is on the experts' offer, since the 19 fields without a counted answer of Ilse still have fewer people than the consensus rule needs
    And PACHA tells Ilse and the coordinators, Alma among them
    When the laptop of Ilse comes back online
    Then the 2 later answers arrive after the hand-back and stay in the history, not counted
    And Alma may count them

  @UC-05 @flow-V5
  Scenario: A media problem holds an annotation batch off the offer, and a second too-hard hand-back alerts the coordinators
    Given annotator "Greta" holds batch "KUY26-0712-c4b2"
    When Greta hands the batch back with the reason "a problem with the media" and the note "the photos of a whole card show the wrong time"
    Then PACHA tells the coordinators at once which batch, who handed it back, the reason and the note
    And the batch leaves the annotators' offer until a coordinator releases it
    Given annotator "Oscar" already handed back batch "KUY26-0625-a71f" as too hard, and that first hand-back told nobody
    And annotator "Iker" holds batch "KUY26-0625-a71f"
    When Iker, a week later, hands the batch back as too hard
    Then PACHA tells the coordinators at once
    And batch "KUY26-0625-a71f" stays on offer
    And Alma may give the batch to an expert who also holds the annotator role

  @UC-05 @flow-E1
  Scenario: A Complete assignment cannot be handed back, so the coordinator discards its counts
    Given annotator "Iker" completed the assignment on batch "KUY25-0915-77e0" yesterday
    And the sequences of the batch still wait for other people's answers
    When Iker asks to hand the assignment back
    Then PACHA says that the assignment is Complete and does not hand it back
    And the assignment stays Complete, and every answer of Iker keeps counting
    When Alma selects the Complete assignment of Iker and asks to discard its answers
    Then the summary shows that Iker answered 50 sequences
    And the species answers of Iker match the others' leading answer in 90% of them, while the others match each other in 92%
    And the counts of Iker match in 58%, while the others match each other in 92%
    And PACHA suggests keeping the species answers of Iker and discarding the counts
    When Alma discards the counts of Iker, with her reason, and keeps the species answers
    Then the species answers of Iker stay and count
    And a count that was Final only with the answer of Iker stops being Final
    And the batch still holds those sequences and asks their counts again
    When Alma gives Iker a new assignment on the same batch
    Then PACHA issues the new assignment, Issued, to Iker

  @UC-05 @flow-E2
  Scenario: A hand-back of an assignment that already closed changes nothing
    Given annotator "Oscar" held batch "KUY25-0918-3a6e"
    And two weeks ago Alma replaced Oscar with annotator "Greta"
    When Oscar comes back after a month and asks to hand back the batch
    Then PACHA says that the assignment of Oscar is already closed as Reassigned, and nothing changes
    Given annotator "Tobias" holds batch "KUY26-0625-a71f"
    And the cancellation of the assignment of Tobias by Alma reached the cloud store at 10:01
    When Tobias confirms the hand-back of the batch at 10:02
    Then PACHA says that the assignment of Tobias closed as Cancelled at 10:01
    And the hand-back stays in the history, not counted, with its reason
    And the coordinators get no hand-back notice
    And the offer of the batch does not change
    Given PACHA handed back the birds review batch of specialist "Ilse" at the time limit
    When Ilse asks the next day to hand back the batch
    Then PACHA says that the assignment of Ilse is already closed as Handed back, because the time ran out, and nothing changes

  @UC-05 @flow-E3
  Scenario: Another reason without a note does not hand the batch back
    Given annotator "Nora" holds batch "KUY26-0518-3c9e"
    When Nora asks to hand back the batch, chooses another reason and writes no note
    Then PACHA says that another reason needs its note and does not hand the batch back
    When Nora writes the note "my computer is being repaired" and confirms
    Then the assignment of Nora closes as Handed back with that reason and note
