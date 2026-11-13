Feature: Partition sequences into batches
  A coordinator cuts sequences into batches: annotation batches of sequences,
  or review batches of the doubtful fields in the review queue. PACHA proposes
  the cut, and the coordinator accepts or adjusts it. Each scenario comes from
  one flow of the expanded use case UC-06. Every person, station, survey and
  code is invented; every number is the use case's own.

  Background:
    Given an organisation with the default consensus rule
    And coordinator "Alma" is identified

  @UC-06 @flow-main
  Scenario: The coordinator cuts sequences into annotation batches by card and by station
    Given card "KUY03_R1" of station "KUY03" has 300 sequences of the 2026 campaign, 40 of them held by an open batch
    And card "KUY03_R2" of station "KUY03" has 60 sequences of the 2026 campaign
    And 12 photos of card "KUY03_R1" are marked "hora no recuperable"
    And the field "Nido" is restricted and kept to the coordinators
    And the detector found two deer in a sequence of card "KUY03_R2", and the model proposed no species for one of them
    When Alma asks for a partition of station "KUY03" for 2026 by card, with 100 sequences per batch
    And Alma marks the species, the count, the behaviour, the sex and the life stage
    Then PACHA does not let Alma ask "Nido" in these batches and says why: it may go only into a batch of its own, offered only to coordinators
    And PACHA locks the whole station "KUY03" for Alma, whatever the period
    And PACHA makes the new batches of card "KUY03_R1" from the other 260 sequences, without the 40 of the open batch, and says so
    And PACHA proposes three batches of card "KUY03_R1" of consecutive days, of 100, 100 and 60 sequences
    And PACHA proposes one batch of card "KUY03_R2" of 60 sequences
    And the 12 photos marked "hora no recuperable" count as neither day nor night, and the night share of their batches leaves them out
    And in the confidence-band filter, the sequence with the two deer has a confidence of 0 and falls in "very unsure"
    And only sequences the model has not run on fall in "without a proposal"
    When Alma accepts the partition
    Then PACHA creates the four batches
    And the lock of Alma ends
    Given deployment "KUY05B", of camera B at station "KUY05", holds only card "KUY05_R2", of 60 sequences
    And every medium of 5 of those sequences is in "Papelera"
    And 3 count fields of card "KUY05_R2" have the answers of five annotators and are not Final
    When Alma asks for a partition of deployment "KUY05B" by card, with 100 sequences per batch, for the species and the count
    Then PACHA leaves out the 5 sequences whose every medium is in "Papelera" and counts them among those that stay out
    And PACHA proposes one batch of 55 sequences
    And the batch does not ask the 3 count fields, which wait in the review queue for the experts
    When Alma accepts the partition
    Then PACHA creates the batch of 55 sequences
    Given the organisation made the field "Lleva cría" depend on the sex
    And station "KUY06" has cameras A and B, and the sex and the species are not Final in its sequences
    When Alma asks for a partition of station "KUY06" by station and marks only "Lleva cría"
    Then each proposed batch also asks the sex and the species wherever they are not Final
    And PACHA cuts the sequences of cameras A and B of station "KUY06" together, in time order, so that each batch covers consecutive days

  @UC-06 @flow-V1
  Scenario: The coordinator merges two batches, overrides a difficulty and moves night sequences
    Given PACHA proposes four batches for station "KUY03": three of card "KUY03_R1", of 100, 100 and 60 sequences, and one of card "KUY03_R2", of 60
    When Alma merges the two batches of 60 into one of 120, since they ask the same fields and neither is blind
    And Alma overrides the difficulty of the batch with the most night media from medium to hard
    And Alma moves four night sequences of the first batch to the second
    Then PACHA warns that the two batches no longer cover separate days
    When Alma confirms the move
    Then PACHA shows the three batches with their counts
    And the batch with the most night media has the difficulty hard
    And the four night sequences moved from the first batch sit in the second
    When Alma accepts them
    Then PACHA creates the three batches

  @UC-06 @flow-V2
  Scenario: The coordinator deletes a batch that nobody holds and that has no answers
    Given Alma accepted yesterday a batch of 40 sequences of card "KUY04_R1"
    And nobody holds the batch, and it has no answers
    When Alma learns that the card was imported with the wrong time and deletes the batch
    Then PACHA shows the batch removed
    And its 40 sequences are free for a new partition
    When card "KUY04_R1" is imported again with the right time
    And Alma asks for a partition of card "KUY04_R1"
    Then PACHA proposes batches of its 40 sequences

  @UC-06 @flow-V3
  Scenario: The coordinator cuts a released prioritised set in rank order
    Given the experts released a prioritised set of 500 sequences, none of them in a batch yet
    When Alma asks for a partition of the set into batches of 100
    Then PACHA locks the whole set for Alma
    And the first batch holds the sequences ranked 1 to 100 and takes priority 1, the highest
    And the fifth batch holds those ranked 401 to 500 and takes priority 401, the lowest of the five
    When Alma accepts the partition
    Then PACHA recommends the first batch to the annotators before the others

  @UC-06 @flow-V4
  Scenario: The coordinator abandons a partition of the wrong year
    When Alma asks for batches of station "KUY08" for 2025
    And Alma sees in the proposal that 2026 was meant and abandons the partition
    Then no batch is created
    And the lock of Alma ends

  @UC-06 @flow-V5
  Scenario: The coordinator makes review batches from the review queue by species group, by reason, and for a field kept to coordinators
    Given 59 doubtful fields of the survey "Census 2025" wait outside any review batch
    And 9 of them are species fields on which two annotators agreed on the Andean bear, with the reason "Especie sensible"
    And 1 of them is the species of a mountain tapir sequence that four agreeing annotators made Final while the organisation had no active expert, with the reason "Especie sensible"
    And expert "Petra" is the only active expert, and 2 of the 59 are flags of Petra on small mammals
    Then PACHA reminds Alma, since more than 50 doubtful fields wait
    And the 2 flags of Petra wait on the coordinators' list "necesita otro experto o un especialista"
    When Alma asks for review batches of the survey by species group, of up to 30 doubtful fields, narrowed to the reason "Especie sensible"
    Then PACHA proposes one review batch of the 10 "Especie sensible" fields
    When Alma abandons that partition
    And Alma asks for review batches of the survey by species group, of up to 30 doubtful fields, with every reason
    Then PACHA locks the doubtful fields of the survey for Alma
    And PACHA leaves out the 2 flags of Petra and says why
    And PACHA proposes three review batches: birds, 24 fields; large mammals, 21 fields, the 10 "Especie sensible" among them; small mammals, 12 fields
    When Alma accepts the partition
    Then PACHA shows each review batch with its code, its species group, its doubtful fields by field and by reason, and the sequences they belong to
    And the three review batches are on the experts' offer
    And no answer changes
    And the species of the mountain tapir sequence stays Final until an expert answers it
    Given the field "Nido" is restricted and kept to the coordinators
    And the answers on the field "Nido" of a sequence of the survey disagree, so that field waits in the review queue
    When Alma asks again for review batches of the survey by species group, with every reason
    Then PACHA proposes one review batch that holds only that "Nido" field
    When Alma accepts the partition
    Then PACHA offers that review batch only to coordinators, and the experts' offer does not show it

  @UC-06 @flow-V6
  Scenario: The coordinator cancels a batch that an annotator holds and keeps its answers, or discards the answers of a batch that showed a faulty model's proposals
    Given batch "KUY26-0518-3c9e" has 88 sequences
    And annotator "Nora" holds the batch and has answered 31 of them
    When Alma cancels the batch, keeps its answers and gives the reason that it should have been cut by station, not by card
    Then PACHA tells Nora at once, with that reason
    And the assignment of Nora closes as Cancelled
    And PACHA keeps using the 31 answers of Nora
    And the sequences that the batch still held are free for a new partition
    And the batch is off the offer and marked Cancelled in the history
    Given batch "KUY26-0601-7d4e" showed the proposals of a faulty model
    And annotator "Tobias" holds the batch and has answered some of its sequences
    And one species field of the batch is Final only with the answers of Tobias
    When Alma cancels the batch, discards its answers and gives the reason that it showed the proposals of a faulty model
    Then PACHA tells Tobias at once, with that reason
    And the assignment of Tobias closes as Cancelled
    And the answers of Tobias stay in the history, not counted, with that reason
    And PACHA applies the consensus rule again without them, so the species field stops being Final and shows what it still needs
    And PACHA tells the other authors of that field and the coordinators
    When coordinator "Bruna" later counts the discarded answers
    Then the answers of Tobias count again, and PACHA applies the consensus rule again with them

  @UC-06 @flow-V7
  Scenario: The coordinator creates a blind batch to measure how people draw boxes
    Given the organisation has turned on the sex model
    And deployment "KUY09A", of camera A at station "KUY09", holds 28 sequences of card "KUY09_R1" in the first week of March
    When Alma asks for batches of deployment "KUY09A" for the first week of March and marks them blind
    Then PACHA locks the whole deployment "KUY09A" for Alma, whatever the period
    And PACHA proposes one batch of 28 sequences that carries no proposals
    When Alma accepts the partition
    Then the annotators of the batch see no proposal of any model: no box, track, species or sex
    And the annotators draw their own boxes
    And Measure inter-observer agreement takes its box score from batches like this one

  @UC-06 @flow-V8
  Scenario: The coordinator frees the unanswered sequences of a batch whose annotator went away
    Given annotator "Nora" holds batch "KUY26-0518-3c9e" and has answered 31 of its 88 sequences
    And the last answer of Nora is older than the days of the notice of a silent assignment
    When Alma frees the 57 sequences that nobody has answered in the batch, with the reason that Nora is away
    Then PACHA does not warn Alma first
    And the 57 sequences are free for a new partition
    And the batch goes on with its 31 sequences and stays open until each of them is complete
    And the assignment of Nora is Complete, and PACHA tells Nora
    And the history records which sequences were freed, when and why
    When Alma partitions the 57 sequences again the same day
    Then PACHA proposes batches of the 57 sequences

  @UC-06 @flow-V9
  Scenario: The coordinator splits a batch cut with the wrong size, takes sequences out of a batch, moves sequences into another, or deletes a batch and partitions again
    Given Alma accepted yesterday a batch of 80 sequences of card "KUY07A_R1"
    And nobody holds the batch, and it has no answers
    And nobody holds batch "KUY26-0601-9b2e", it has no answers, and it asks the same fields as the batch of 80 and is not blind either
    When Alma splits the batch into two batches of 40
    Then PACHA locks the sequences of the batch for Alma and keeps the batch off the offer while Alma works
    And PACHA shows the two batches of 40 as the change would leave them
    When Alma confirms the change
    Then the batch of 80 ends, as deleted
    And PACHA creates two new batches of 40 with new codes
    When Alma picks 20 sequences of the first new batch, takes them out and gives the reason
    And Alma confirms the change
    Then the first new batch keeps its code and holds 20 sequences
    And the history records which 20 sequences left, when and why
    And the 20 sequences are free for a new partition
    When Alma moves 10 sequences of the second new batch into batch "KUY26-0601-9b2e"
    Then PACHA locks the sequences of both batches for Alma and keeps both batches off the offer while Alma works
    When Alma confirms the change
    Then both batches keep their codes
    And the history records which 10 sequences moved, when and why
    Given Alma accepted yesterday a batch of 80 sequences of card "KUY07B_R1", which nobody holds and which has no answers
    When Alma deletes that batch
    Then PACHA shows the batch removed, and its 80 sequences are free for a new partition
    When Alma partitions the 80 sequences again into batches of 40
    Then PACHA proposes two batches of 40

  @UC-06 @flow-V10
  Scenario: The coordinator discards the answers of a complete batch
    Given annotators "Oscar", "Greta" and "Iker" answered the species and the count of the 70 sequences of the complete batch "KUY26-0516-c7d0"
    And those fields are Final
    When Alma discards the answers of the batch with the reason that the annotators used the box tool wrongly
    Then the answers stay in the history, not counted, with that reason
    And the 140 fields they had made Final have no counted answer left, so they are Unannotated again
    And the 70 sequences are free for a new partition
    And PACHA tells the three annotators
    And the batch stays complete in the history, with its answers discarded
    When Alma partitions the 70 sequences again
    Then PACHA proposes batches of the 70 sequences

  @UC-06 @flow-V11
  Scenario: PACHA reminds the coordinators of count fields reopened by a discard, and its shortcut meets the lock of another coordinator as a request does
    Given annotator "Iker" completed the assignment on the complete batch of card "KUY04_R1"
    When Alma discards the 300 count answers of Iker in the batch and keeps the species answers of Iker
    Then 120 count fields of card "KUY04_R1" stop being Final, on sequences that no open batch holds
    And the species answers of Iker still count
    And no species field changes
    And PACHA reminds Alma and the other coordinators the same day, since more than 50 fields wait
    And the reminder says that the 120 fields of card "KUY04_R1" reopened because answers were discarded
    Given the batch size Alma used last is 60
    When Alma uses the shortcut of the reminder
    Then the scope is the deployment that holds card "KUY04_R1", narrowed to the 120 sequences, with the count as the field to ask
    And PACHA checks the locks, finds none, and locks that deployment for Alma
    And PACHA proposes two batches that ask only the count
    When Alma accepts the partition
    Then PACHA creates the two batches
    Given annotator "Iker" also completed the assignment on the complete batch of card "KUY04_R3"
    And 120 count fields of card "KUY04_R3" are Final with the count answers of Iker, on sequences that no open batch holds
    And 8 of those fields keep the counted answers of five annotators once the answers of Iker are discarded
    When Alma discards the count answers of Iker in that batch and keeps the species answers of Iker
    Then the 120 count fields of card "KUY04_R3" stop being Final
    And the 8 count fields that five annotators answered wait in the review queue for the experts
    And PACHA reminds the coordinators that 112 count fields of card "KUY04_R3" reopened because answers were discarded
    Given coordinator "Bruna" locked the deployment that holds card "KUY04_R3" at 10:00, for every field
    When Alma uses the shortcut of the reminder about card "KUY04_R3"
    Then PACHA tells Alma that the deployment has been locked for Bruna since 10:00, with every field
    And PACHA locks nothing for Alma and creates no batch

  @UC-06 @flow-E1
  Scenario: A filter that leaves out every sequence creates nothing and locks nothing
    Given no sequence of station "KUY12" has a species identified individually
    And station "KUY12" holds 150 sequences
    When Alma asks for batches of station "KUY12", only of the species identified individually
    Then PACHA says that nothing can enter a batch, and that the filter leaves out all 150 sequences of station "KUY12"
    And PACHA locks nothing and keeps the choices of Alma
    When Alma removes that filter and asks again
    Then PACHA proposes batches of station "KUY12"

  @UC-06 @flow-E2
  Scenario: Sequences held by an open batch stay out of the new batches
    Given deployment "KUY03A", of camera A at station "KUY03", holds only card "KUY03_R1", of 300 sequences
    And the open batch "KUY26-0507-d41b", two thirds answered, holds 40 of them
    When Alma asks for batches of deployment "KUY03A"
    Then PACHA locks the whole deployment "KUY03A" for Alma
    And PACHA shows batch "KUY26-0507-d41b" with its progress
    And PACHA makes the new batches from the other 260 sequences
    When Alma goes on without the 40 sequences and accepts the partition
    Then the 40 sequences stay in batch "KUY26-0507-d41b", which frees each of them as it becomes complete

  @UC-06 @flow-E3
  Scenario: Another coordinator's lock narrows a request for a station, and a request for a released prioritised set waits
    Given coordinator "Bruna" started partitioning deployment "KUY07A", of camera A at station "KUY07", at 10:00, for every field
    When Alma asks for batches of the whole station "KUY07" a minute later
    Then PACHA tells Alma that "KUY07A" has been locked for Bruna since 10:00, with every field
    When Alma narrows the request to deployment "KUY07B", which nobody has locked
    Then PACHA proposes the batches of "KUY07B"
    When Alma accepts the partition
    Then PACHA creates the batches of "KUY07B"
    Given the experts released a prioritised set of 500 sequences that shares sequences with deployment "KUY07A"
    When Alma asks for a partition of that set while Bruna still holds "KUY07A"
    Then PACHA tells Alma that "KUY07A" has been locked for Bruna since 10:00, with every field
    And PACHA offers Alma no narrower scope, since a released prioritised set has no other level to narrow to
    When Bruna abandons the partition of "KUY07A"
    And Alma asks again for a partition of the set
    Then PACHA locks the whole set for Alma and proposes its batches

  @UC-06 @flow-E4
  Scenario: A batch size larger than the scope raises an alert
    Given deployment "KUY03B", of camera B at station "KUY03", holds only card "KUY03_R2", of 60 sequences
    When Alma asks for batches of deployment "KUY03B" with a batch size of 150
    Then PACHA says, in an alert, that the size must be a whole number from 1 to 60
    When Alma gives the batch size 60
    Then PACHA locks the whole deployment "KUY03B" for Alma
    And PACHA proposes one batch of 60 sequences

  @UC-06 @flow-E5
  Scenario: Sequences with a photo that failed its check stay out until repaired
    Given three sequences of card "KUY04_R2" of station "KUY04" have a photo whose check failed on import
    When Alma asks for batches of station "KUY04"
    Then PACHA lists the three sequences and leaves them out of the batches
    When Alma has two of them repaired through Import media
    And Alma marks lost the failed photo of the third sequence, a sequence of three photos whose photo has no copy left anywhere
    And Alma has the third sequence annotated from the other two photos, marked incomplete
    Then the three sequences enter the next partition of Alma

  @UC-06 @flow-E6
  Scenario: A lock that lapsed while the laptop slept creates no batch, whether or not another coordinator took the level since
    Given Alma has the proposal for station "KUY03" open
    And the laptop of Alma sleeps at 10:00, so the lock of Alma lapses at 10:10
    And coordinator "Bruna" locks station "KUY03" at 10:11 to cut card "KUY03_R2"
    When Alma accepts the proposal at 10:12
    Then PACHA creates no batch
    And PACHA says that Bruna has held "KUY03" since 10:11, the level both requests share
    When Bruna has finished and Alma asks again
    Then PACHA makes the new proposal from the sequences that no open batch holds now
    When Alma accepts it
    Then PACHA creates the batches
    Given the next day Alma has the proposal for station "KUY05" open
    And the laptop of Alma sleeps at 10:00, so the lock of Alma lapses at 10:10
    And nobody touches station "KUY05" between 10:10 and 10:12
    When Alma accepts the proposal at 10:12
    Then PACHA creates no batch
    And PACHA locks station "KUY05" for Alma again
    And PACHA shows the proposal again and says that nothing changed
    When Alma accepts it
    Then PACHA creates the batches of station "KUY05"
