Feature: Assign batch
  A coordinator gives batches to people, chooses each person from what PACHA
  shows, and never names more people than the consensus rule needs. Each
  scenario comes from one flow of the expanded use case UC-07. Every person,
  station and code is invented; every number is the use case's own, except
  the refused value 30.5 of V7 and the rates 58% and 92% of V1, taken from V5.

  Background:
    Given an organisation with the default consensus rule
    And coordinator "Alma" is identified

  @UC-07 @flow-main
  Scenario: The coordinator names two annotators on a batch that nobody holds
    Given nobody holds batch "KUY26-0625-a71f"
    And none of its sequences has an answer yet
    When Alma selects the batch
    Then PACHA counts each sequence as an ordinary species, which needs three annotators by default
    And PACHA shows that the batch still needs 72 answers and that its consensus rule allows three more people
    And PACHA shows, for each annotator, the roles and the open load
    And PACHA proposes no distribution
    When Alma names annotators "Wanda" and "Iker"
    Then PACHA shows that each of them is told at once and that a batch someone holds can no longer be split or changed
    When Alma confirms
    Then PACHA issues the two assignments, Issued, and tells Wanda and Iker
    And the media of the batch start arriving on the computers of Wanda and Iker
    And the batch stays on the annotators' offer, since two people are fewer than its consensus rule needs

  @UC-07 @flow-V1
  Scenario: The coordinator replaces a silent annotator and keeps or discards the answers field by field, as PACHA suggests
    Given annotator "Oscar" holds batch "KUY25-0918-3a6e" and has not answered since 28 September
    And PACHA has told the coordinators that the assignment of Oscar has had no answer
    When Alma selects the assignment of Oscar to replace Oscar with annotator "Greta", with the reason that Oscar does not answer
    Then PACHA shows when Oscar last answered
    And the summary shows that, on every field, the answers of Oscar match the others' leading answer about as often as the others match each other
    And PACHA suggests keeping every field
    When Alma keeps every field and confirms
    Then the assignment of Oscar closes as Reassigned
    And Greta receives a new assignment, Issued
    And PACHA tells Oscar and Greta
    And the answers of Oscar stay and count
    And the media of the batch leave the computer of Oscar and start arriving on the computer of Greta
    And Greta answers every field still open of every sequence of the batch that is not complete, where Greta has no counted answer
    And no field stops being Final, so PACHA tells nobody else
    Given annotator "Wanda" holds batch "KUY25-0919-2b8d" and has not answered since 28 September
    And on that batch the counts of Wanda match the others' leading answer in 58%, while the others match each other in 92%
    And a test at 5% finds the counts of Wanda lower than the others' figure by more than chance explains
    And on every other field the answers of Wanda match the others' leading answer about as often as the others match each other
    And one count of the batch is Final only with the answer of Wanda
    When Alma selects the assignment of Wanda to replace Wanda with annotator "Nora", with the reason that Wanda does not answer
    Then the summary shows the counts of Wanda at 58% beside the others' 92%
    And PACHA suggests discarding only the counts of Wanda and keeping her other fields
    When Alma discards the counts of Wanda, keeps her other fields and confirms
    Then the assignment of Wanda closes as Reassigned, and Nora receives a new assignment, Issued
    And the counts of Wanda stay in the history, not counted, with the reason of Alma
    And PACHA tells Wanda and applies the consensus rule again without her counts
    And the other answers of Wanda stay and count
    And the count that was Final only with the answer of Wanda stops being Final and shows what it still needs
    And PACHA tells the other authors of that count and the coordinators

  @UC-07 @flow-V2
  Scenario: The coordinator cancels the assignment of an annotator who stopped volunteering
    Given batch "KUY25-1002-7f3a" has 40 sequences
    And annotators "Tobias", "Wanda" and "Iker" hold the batch
    And Tobias stopped volunteering without handing the batch back, after answering 30 of the 40 sequences
    When Alma cancels the assignment of Tobias with that reason
    Then the summary shows that, on every field, the answers of Tobias match the others' leading answer as often as the others match each other
    And PACHA suggests keeping every field
    When Alma keeps every field and confirms
    Then PACHA tells Tobias at once, with the reason
    And the assignment of Tobias closes as Cancelled
    And the media of the batch leave the computer of Tobias
    And the 30 answers of Tobias count
    And no field stops being Final, so PACHA tells nobody else
    And the batch goes on with Wanda and Iker and is on the annotators' offer, since the other 10 sequences can have only two people of the three its consensus rule needs

  @UC-07 @flow-V3
  Scenario: The coordinator gives a review batch of sensitive species to experts
    Given the review batch of large mammals holds 21 doubtful fields, each with the reason "Especie sensible"
    And on 13 of the fields two annotators named the Andean bear and nobody named another species
    And on the other 8 fields two annotators named the mountain tapir and two others the white-tailed deer
    When Alma selects the review batch
    Then PACHA shows that 13 of the fields need one agreeing expert
    And PACHA shows that the other 8 need two agreeing experts, since one expert agreeing on the tapir brings its lead only to 3.48 points, short of the 4.18 a sensitive species needs
    And the batch takes two people at most
    When Alma names expert "Petra"
    Then PACHA warns, without blocking, that Petra alone cannot make those 8 fields Final
    When Alma also names expert "Selma"
    Then the warning goes
    When Alma confirms
    Then PACHA issues the two assignments, Issued, and tells Petra and Selma
    And Petra and Selma hold the batch in their own work
    And the batch leaves the experts' offer, since it has the two people it needs
    And no answer already given changes, and no field becomes Final by the assignment
    When Petra and Selma give different species on one tapir field, so that the field needs a third expert
    Then the batch returns to the experts' offer for that field
    When Petra and Selma give the same species on another tapir field, and that field still needs a third person
    Then the batch is on the experts' offer for that field too
    Given a second organisation, "Upland Trust", has a review batch of large mammals with the same 21 doubtful fields
    And at Upland Trust, expert "Petra" is the only active expert and no specialist has access
    When a coordinator of Upland Trust names Petra on the review batch
    Then PACHA warns, without blocking, that Petra alone cannot make the 8 tapir fields Final
    And the warning adds that the 8 tapir fields would wait on the coordinators' list "necesita otro experto o un especialista"
    When the coordinator confirms
    And Petra answers the 8 tapir fields
    Then the 8 tapir fields join the coordinators' list "necesita otro experto o un especialista"
    And the batch does not return to the experts' offer for those 8 fields

  @UC-07 @flow-V4
  Scenario: The coordinator leaves without naming anyone
    Given every annotator already holds as much as each can
    When Alma selects two batches
    And Alma leaves without naming anyone
    Then no assignment is issued, replaced or cancelled
    And no answer is discarded and no setting changes

  @UC-07 @flow-V5
  Scenario: The coordinator discards only the counts of a Complete assignment, and the annotator answers them again
    Given annotator "Iker" completed the assignment on batch "KUY25-0915-77e0"
    And the sequences of the batch still wait for other people's answers
    And Alma learns that Iker counted from the wrong photos
    When Alma selects the Complete assignment of Iker and asks to discard its answers
    Then the summary shows that Iker answered 50 sequences
    And the species answers of Iker match the others' leading answer in 90% of them, while the others match each other in 92%
    And the counts of Iker match in 58%, while the others match each other in 92%
    And PACHA suggests keeping the species answers of Iker and discarding the counts
    When Alma discards the counts across all 50 sequences of the assignment, with that reason, and keeps the species answers
    Then the counts of Iker stay in the history, not counted, and PACHA tells Iker
    And a count that was Final only with the answer of Iker stops being Final
    And PACHA tells the other authors of that count and the coordinators, and the count shows what it still needs
    And the species answers of Iker stay and count, and no other person's answer changes
    And the assignment of Iker stays Complete in the history
    And the batch still holds those sequences, asks their counts again and is on offer again
    When Alma explains the count to Iker and gives Iker a new assignment on the same batch
    Then PACHA issues the new assignment, Issued, to Iker
    When Iker answers the counts again in the new assignment
    Then the new counts of Iker count, and the discarded counts stay in the history, not counted

  @UC-07 @flow-V6
  Scenario: PACHA tells the coordinators of an assignment without an answer for 14 days, counted from its issue when its person never answered
    Given annotator "Oscar" holds batch "KUY25-0918-3a6e"
    And Oscar has not answered since 28 September
    And annotator "Tobias" holds batch "KUY25-0920-5b7c" through an assignment issued on 28 September
    And Tobias has never answered in that assignment
    When 12 October comes, 14 days later
    Then PACHA tells the coordinators of both assignments
    And PACHA marks batch "KUY25-0918-3a6e" in the list with the name of Oscar and the date of the last answer of Oscar
    And PACHA marks batch "KUY25-0920-5b7c" in the list with the name of Tobias and the day the assignment was issued, 28 September
    And nothing happens by itself
    When Alma replaces Oscar with annotator "Greta" two days later, on 14 October
    Then the assignment of Oscar closes as Reassigned, and Greta receives a new assignment, Issued

  @UC-07 @flow-V7
  Scenario: The coordinator lengthens the days of the notice for the rainy season, and PACHA refuses a value that is not a whole number of at least 1
    Given the days of the notice are 14, the value at the start
    When Alma changes the days of the notice in the settings of the organisation to 30
    Then PACHA records the setting, signed by Alma
    And PACHA tells the coordinators only after 30 days without an answer
    And PACHA warns a coordinator who replaces a person only when that person answered within the last 30 days
    When Alma types each of the following values as the days of the notice:
      | value | why PACHA refuses it |
      | 0     | below 1              |
      | 30.5  | not a whole number   |
    Then PACHA refuses each value, keeps 30 and records nothing

  @UC-07 @flow-V8
  Scenario: PACHA tells the coordinators of a batch whose three annotators disagreed, or agreed on a blank
    Given annotators "Greta", "Oscar" and "Tobias" hold batch "KUY26-0518-3c9e"
    And they have answered every sequence they can
    And on three sequences of station "KUY07" they named three different species, so the consensus rule needs more people on those fields
    Then PACHA tells Alma and marks the batch in the list with its 3 fields open
    And PACHA changes nothing by itself, and the batch is on the annotators' offer
    When Alma names annotator "Wanda" for the batch and confirms
    Then PACHA issues an assignment, Issued, to Wanda
    Given annotators "Greta", "Oscar" and "Tobias" also hold batch "KUY26-0519-6e2a" and have answered every sequence they can
    And every field of that batch is Final except at a fourth sequence of station "KUY07", where all three agreed on a blank
    Then PACHA tells Alma and marks batch "KUY26-0519-6e2a" in the list with 1 field open
    And the field of the blank stays open, since a blank needs four annotators whether the answers agree or not

  @UC-07 @flow-V9
  Scenario: The coordinator releases a batch held off the offer after a media problem, and the next annotator answers it
    Given annotator "Greta" handed back batch "KUY26-0518-3c9e" because the photos of a whole card show the wrong time
    When Alma sees the batch marked in the list with the name of Greta and the note
    And Alma has the time of the card corrected and releases the batch
    Then PACHA shows the batch released
    And the batch is on offer again
    When annotator "Nora" takes the batch from the offer
    Then Nora holds the batch
    When Nora answers the sequences of the batch
    Then the answers of Nora count on the batch

  @UC-07 @flow-E1
  Scenario: Nobody can be assigned in an organisation without annotators
    Given a new organisation where nobody holds the annotator role yet
    When Alma selects a batch of that organisation
    Then PACHA says that nobody can be assigned

  @UC-07 @flow-E2
  Scenario: PACHA refuses a specialist whose access ended and an expert who may not see a restricted field, which then takes a batch of its own for the coordinators
    Given the access of specialist "Ilse" ended yesterday
    When Alma names Ilse on the birds review batch
    Then PACHA says that Ilse cannot take the batch, and why
    When Alma names expert "Petra" instead
    Then PACHA accepts Petra
    Given Alma holds the coordinator and the expert roles
    And a review batch asks "nido activo", a restricted field kept to the coordinators
    When Alma names Petra on that review batch
    Then PACHA refuses Petra and names the field "nido activo"
    And nothing of the field reaches Petra, and no assignment is issued to Petra
    When Alma partitions "nido activo" into a batch of its own, for the coordinators
    Then PACHA creates that batch, which only the coordinators are offered
    And nothing of "nido activo" reaches Petra

  @UC-07 @flow-E3
  Scenario: A person named already holds the batch
    Given annotator "Wanda" holds batch "KUY25-1002-7f3a"
    When Alma names Wanda on the batch
    Then PACHA says that Wanda already holds it
    When Alma names annotator "Greta" instead and confirms
    Then PACHA issues an assignment, Issued, to Greta

  @UC-07 @flow-E4
  Scenario: A review batch whose fields became Final holds nothing to review
    Given expert "Selma" answered the last doubtful fields of the review batch of small mammals
    And those fields became Final
    When Alma selects the review batch of small mammals
    Then PACHA says that the batch holds nothing left to review
    And Alma is back at the selection of a review batch

  @UC-07 @flow-E5
  Scenario: A batch that another coordinator is changing leaves the distribution
    Given coordinator "Bruna" started changing batch "KUY25-1002-c4d2" at 10:05
    When Alma selects the batch
    Then PACHA leaves the batch out of the distribution
    And PACHA says that Bruna has been changing it since 10:05

  @UC-07 @flow-E6
  Scenario: A person with nothing left to answer receives no assignment
    Given annotator "Greta" has a counted answer on every field still open of every sequence of batch "KUY25-1002-9b10" that is not complete
    When Alma names Greta on the batch
    Then PACHA says that Greta has already answered everything left in the batch
    And PACHA issues no assignment for Greta

  @UC-07 @flow-E7
  Scenario: PACHA refuses a third annotator beyond what the consensus rule needs, and the batch returns to the offer when the rule needs more people
    Given annotator "Oscar" holds batch "KUY25-1009-5e27"
    When Alma names annotators "Wanda", "Iker" and "Greta" on the batch
    Then PACHA refuses Greta and says why: with Wanda and Iker the batch has as many people as its consensus rule needs if everyone agrees
    When Alma confirms Wanda and Iker
    Then PACHA issues the two assignments, Issued
    And the batch leaves the annotators' offer
    When Oscar, Wanda and Iker name three different species on one sequence, so the consensus rule needs more people on that field
    Then the batch returns to the annotators' offer

  @UC-07 @flow-E8
  Scenario: The computer of an annotator lacks room for the media of the batch, and the coordinator waits until the annotator frees room
    Given annotator "Iker" has 1.1 GB free, none of it above the 2 GB that PACHA keeps free
    And batch "KUY26-0625-a71f" holds 24 sequences whose media need 1.8 GB
    When Alma names Iker on the batch
    Then PACHA warns Alma, without blocking, that Iker has 0 GB for the media
    When Alma confirms
    Then the computer of Iker refuses the media
    And the computer of Iker tells Iker that 24 sequences wait, that they need 1.8 GB and that 0 GB is free above the 2 GB floor
    And PACHA tells the coordinators at once, with the name of Iker, the batch and the same figures
    And the assignment of Iker stays Issued and holds the batch
    When Alma waits instead of replacing Iker
    Then PACHA replaces nobody by itself, and Iker still holds the batch
    When Iker frees 3.5 GB, which leaves 2.6 GB above the floor
    Then the media of the 24 sequences arrive
    When Iker answers the 24 sequences
    Then the 24 answers of Iker are recorded on the batch

  @UC-07 @flow-E9
  Scenario: The days of the notice refuse a value below 1
    Given the days of the notice are 14
    When Alma types 0 as the days of the notice in the settings of the organisation
    Then PACHA refuses the value and says that the days of the notice must be a whole number of at least 1
    And PACHA keeps 14 and records nothing
    When Alma types 30 instead
    Then PACHA records the setting 30, signed by Alma
