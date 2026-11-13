# One scenario per flow of UC-16, written from the flow's own scenario (D-1047).
# Every person, batch, sequence and station is invented; every number comes from the use case (D-1082).

Feature: Review sequence
  An expert or a specialist answers the doubtful fields of her review batch,
  a field escalated to her by name, and any other field of the sequence. She
  answers blind: the model's proposals, the earlier answers and the
  conversation stay hidden until she answers. Her answer counts at an expert's
  weight and is locked once she has seen the earlier answers.

  @UC-16 @flow-main
  Scenario: An expert answers a flagged field blind and then sees the earlier answers
    Given Greta, an expert, holds a review batch of 62 doubtful fields
    And the 13th field is the species of a night sequence from CAM03, which Nadia, an annotator, flagged with the doubt «tigrillo or margay, the tail looks long»
    And Oskar V., an annotator, answered tigrillo on that field
    And the model proposed tigrillo at 54%, with the detector's default threshold of 0.2
    When Greta asks for the next doubtful field that she has not answered
    Then PACHA shows the 13th field with its photos, its deployment and the detector's box around the cat
    And PACHA shows why the field is there: a flag, set by Nadia
    And PACHA shows that 2 more agreeing answers would make the field Final: an expert's or a specialist's and an annotator's, or two from experts or specialists
    And PACHA does not name the value those answers would agree on
    And the doubt, the earlier answers, the model's proposal with its probability and the conversation stay hidden
    When Greta answers margay
    Then PACHA shows Nadia's doubt, Oskar V.'s tigrillo, the model's proposal of tigrillo at 54% and the conversation
    And the model's proposal is no vote
    And margay has Greta's 3.48 points against Oskar V.'s 1.39 for tigrillo
    And Nadia's flagged answer, unknown, is not a vote
    And Greta's answer is locked
    And the field, a sensitive species, needs a second expert or a specialist who answers margay, or two annotators who agree with Greta
    And the field stays in the review queue, not Final
    And Nadia's and Oskar V.'s answers stay as they were

  @UC-16 @flow-V1
  Scenario: An expert fixes the detector's box before she answers
    Given Olga, an expert, reviews the species of a sequence from station CAM16 whose answers disagree
    And Nadia, an annotator, answered pudú and Oskar V., an annotator, answered white-tailed deer
    And on photo 3 the detector's box leaves out the deer's head
    When Olga switches to editing mode and moves the box's edge to take the head in
    And Olga answers little red brocket, count 1, with the comment «small and reddish all over»
    Then PACHA shows Olga's answer with her box
    And PACHA then shows Nadia's pudú and Oskar V.'s white-tailed deer with their boxes as they were

  @UC-16 @flow-V2
  Scenario: Two experts cannot name the animal, and the field becomes Final as unknown
    Given Hanna, an expert, opens a doubtful field of review batch CAM13-0921-3c7a
    And the field is the species of two foggy night photos from CAM13, which Nadia flagged
    When Hanna raises the brightness and zooms in
    And Hanna answers unknown with the comment «only a shadow is seen»
    Then PACHA counts Hanna's unknown as a vote for unknown
    And PACHA shows Hanna the earlier answers
    And Hanna's unknown is locked
    And the field stays Open for another expert or for escalation
    When Olga, an expert, answers unknown too
    Then the field becomes Final as unknown

  @UC-16 @flow-V3
  Scenario: An expert can name only the genus
    Given the coordinator asks for the species of small cats
    And Olga, an expert, sees a small spotted cat at night at station CAM07
    When Olga answers the genus Leopardus, since she cannot tell a tigrillo from a margay
    Then PACHA counts Olga's answer at the genus and at every rank above it
    And the field stays Open for another expert or a specialist
    And PACHA shows Olga the earlier answers

  @UC-16 @flow-V4
  Scenario: A sequence holds two flagged fields of several animals
    Given a 15-second clip from station CAM13 shows three Andean guans
    And the species of Animal 1, flagged by Iker, and the species of Animal 3, flagged by Wilma, wait for Hanna, an expert
    When Hanna opens the sequence
    Then PACHA lists both fields, each with why it is there and who flagged it
    When Hanna answers Andean guan for each field
    Then PACHA shows Hanna the earlier answers of both fields and their states

  @UC-16 @flow-V5
  Scenario: An expert sets a field aside
    Given Greta, an expert, has moved a box on the 13th field of her review batch of 62 and chosen margay
    When Greta sets the field aside and asks for the next
    Then PACHA keeps Greta's box and her choice on her computer, unsaved
    And PACHA shows the 14th field
    And the 13th field comes back as the last of the 62, as Greta left it, and still blind

  @UC-16 @flow-V6
  Scenario: An expert ends a review batch that has nothing left for her
    Given Olga, an expert, holds review batch CAM25-1003-5b02 of 62 doubtful fields
    And Olga has answered 58 of the first 61 fields and escalated the other 3
    When Olga answers the 62nd doubtful field
    Then PACHA shows 59 fields answered and 3 escalated
    And PACHA asks whether Olga ends the batch
    When Olga ends the batch
    Then Olga's review assignment is Complete
    And the batch's photos and clips leave Olga's computer
    And the cloud store keeps them

  @UC-16 @flow-V7
  Scenario: An expert works the blank sweep of her review batch
    Given Olga, an expert, reaches the blank sweep of her review batch
    And the first blank is disputed: Wilma, an annotator, answered blank
    And the detector, at its default threshold of 0.2, proposed an animal at 41 per cent at the left edge of photo 1
    And the next blank was drawn for the audit
    When Olga asks for the next blank that she has not answered
    Then PACHA shows the overridden proposal before Olga answers
    And the earlier answers stay hidden
    When Olga finds with the magnifier the head of a little red brocket and answers it
    Then PACHA shows the earlier answers
    And Wilma's blank stays as it was
    When Olga answers blank on the next blank
    Then PACHA shows the earlier answers of that blank only after Olga's answer

  @UC-16 @flow-V8
  Scenario: An expert answers person for a track the detector proposed
    Given a doubtful field from station CAM07 shows a person walking past the camera in three photos
    And the detector proposed the person as the track Person 1
    When Greta, an expert, answers person for that track
    Then PACHA counts 1 person from the track
    And PACHA marks the three photos not public
    And PACHA shows Greta the earlier answers

  @UC-16 @flow-V9
  Scenario: A specialist answers a field escalated to her by name
    Given Freya is a specialist in birds
    And Hanna, an expert, escalated a guan's species from station CAM13 to Freya, with a note and a time limit
    And Greta, a coordinator and an expert, named Freya on a review batch with a time limit
    And Greta, as an expert, answered sickle-winged guan on the guan's species, and Iker, an annotator, answered Andean guan
    And the guan is not on the organisation's sensitive list
    When Freya opens PACHA
    Then PACHA shows Freya only the escalated field and the review batch, each with its time limit
    And PACHA shows station CAM13, its date, time and height in a band of 500 m, but not the locality's name
    And Hanna's note and the earlier answers stay hidden
    When Freya answers sickle-winged guan
    Then PACHA shows Freya Hanna's note and the earlier answers
    And Freya's answer counts as an expert's
    And sickle-winged guan has 6.95 points against Iker's Andean guan at 1.39
    And the lead of 5.57 is above the 2.94 the rule asks, with four agreeing people, each expert counting as two
    And the field becomes Final

  @UC-16 @flow-V10
  Scenario: An expert's answer on another field reopens a Final field
    Given white-tailed deer is not on the organisation's sensitive list
    And Nadia, Oskar V. and Wilma, annotators, made the life stage of a sequence from station CAM16 Final as adult
    And Olga is another active expert
    When Hanna, an expert, answers the sequence's species: white-tailed deer
    And Hanna also answers the life stage, blind: juvenile
    Then PACHA counts again with Hanna's answer
    And adult leads by 0.68 points, 4.16 against 3.48, less than the 2.94 the rule asks
    And the life stage returns to Open
    And the life stage goes to the other experts, Olga among them
    And PACHA tells Nadia, Oskar V., Wilma and the coordinators
    And the life stage shows what it still needs
    And the three annotators' answers stay as they were and still count

  @UC-16 @flow-V11
  Scenario: An expert moves to the next doubtful field without answering
    Given Greta, an expert, looks at the 13th doubtful field of her review batch
    When Greta moves to the 14th field without answering the 13th
    Then PACHA shows the 14th field
    And the 13th field keeps waiting for Greta's answer
    When Greta comes back to the 13th field
    Then the 13th field is still blind and unanswered

  @UC-16 @flow-V12
  Scenario: An expert wants to change her answer after she sees the earlier answers
    Given Greta, an expert, answered margay on a field that is not Final
    And PACHA now shows Nadia's doubt «tigrillo or margay, the tail looks long» and Oskar V.'s tigrillo with his comment
    When Greta asks to change her answer to tigrillo
    Then PACHA says that her answer is locked now that she has seen the earlier answers
    And PACHA offers to add a comment or to escalate the field to another expert or a specialist
    When Greta adds the comment «perhaps tigrillo after all»
    Then Greta's answer stays margay with her comment

  @UC-16 @flow-V13
  Scenario: An expert escalates a field instead of answering it
    Given Olga, an expert, cannot tell an Andean guan from a sickle-winged guan in a clip from station CAM07, where a branch hides the bird's head
    When Olga escalates the field to Freya, a specialist in birds, with the doubt «the head is hidden by a branch»
    Then PACHA shows the field gone from Olga's review batch and counted among those she escalated
    And the field waits first in Freya's work
    Given in the rainy season, Hanna is the only active expert
    When Hanna escalates to nobody the species of a dark clip from CAM03 where only a cat's tail is seen
    Then PACHA lists that field for the coordinators as «necesita otro experto o un especialista»
    And the field does not return to Hanna's review batches

  @UC-16 @flow-V14
  Scenario Outline: A change of the consensus rule leaves nothing for the expert to answer
    Given Olga, an expert, has two doubtful fields left in her review batch
    And Olga's review batch <third_field>
    When Greta, a coordinator, changes the consensus rule and both fields become Final
    Then Olga's review assignment <assignment>
    And every answer Olga gave stays recorded and counts

    Examples:
      | third_field                                                                                                                                     | assignment                                                                                     |
      | holds no other field                                                                                                                            | is Complete, and PACHA tells Olga that nothing was left for her to answer                      |
      | also holds the species of a sequence from CAM07 that four annotators made Final as Andean bear, a sensitive species, while no expert was active | stays open, and that field stays in her batch, still Final, with the reason «Especie sensible» |

  @UC-16 @flow-E1
  Scenario Outline: A photo of the sequence fails to open
    Given Olga, an expert, has moved a box on photo 1 of a sequence from CAM07
    When photo 2 does not open for Olga, even after PACHA fetches it again from the cloud store
    Then PACHA sets the sequence aside with Olga's box kept on her computer
    And PACHA tells Greta, the coordinator, to restore the file from the verified backup
    And PACHA shows Olga the next doubtful field
    And the sequence no longer counts among those left for Olga
    When <restore>
    Then <outcome>

    Examples:
      | restore                                                   | outcome                                                                                                         |
      | Greta restores photo 2 while Olga's batch is open         | the sequence comes back at the end of Olga's batch with her box                                                 |
      | Greta does not restore photo 2 before Olga ends her batch | Olga ends her batch without the sequence, and once repaired the sequence goes to the next expert who reviews it |

  @UC-16 @flow-E2
  Scenario: The flagged answer is the expert's own
    Given Hanna, with her annotator role, flagged the life stage of a deer in batch CAM26-0625-a71f
    And that field reaches the review batch Hanna now holds as an expert
    And in the rainy season Hanna is the only active expert
    When Hanna asks for the next doubtful field
    Then PACHA says another expert must review the life stage
    And PACHA leaves the life stage out of the fields left for Hanna and shows the next one
    And the life stage waits, and the coordinators' list shows it as «necesita otro experto o un especialista»

  @UC-16 @flow-E3
  Scenario: The session stops before the expert saves her answer
    Given Hanna, an expert, has chosen margay for the species of a night sequence from CAM03
    When Hanna's laptop battery dies before she saves
    And Hanna opens PACHA again
    Then that field opens first, with margay chosen and a line saying her work was recovered
    And nothing counts as Hanna's answer until she saves it
    And the earlier answers stay hidden until she saves it

  @UC-16 @flow-E4
  Scenario: The media are not on the computer and the cloud store is unreachable
    Given Olga, an expert, works at a field station
    And the photos of 4 doubtful fields of her review batch have not reached her computer
    And the photos of review batch CAM13-0812-c4d1, which Olga also holds, are on her laptop
    When the connection drops
    Then PACHA gives Olga the next field whose photos are on her computer, naming no files
    And Olga's answers wait «por enviar», and the top bar shows how long she has been offline
    When Olga has been offline for an hour
    Then a line under the photos reminds her once that her answers count only when they arrive
    And the line reminds her that a change to her review batch meanwhile can leave them uncounted
    When no field with its photos is left for Olga
    Then PACHA says that 4 fields wait for their photos
    And PACHA offers to continue in review batch CAM13-0812-c4d1
    When Olga chooses CAM13-0812-c4d1
    And the connection returns
    Then Olga's answers go out in one send
    And the photos of the 4 fields arrive

  @UC-16 @flow-E5
  Scenario: The expert's answer breaks a consistency rule
    Given a sequence has 1 track
    When Hanna, an expert, answers little red brocket and lowers the count to 0
    Then PACHA names the rule «an animal with a count of zero» and saves nothing
    When Hanna raises the count to 2
    Then PACHA asks Hanna to look again
    When Hanna saves again
    Then PACHA keeps the count of 2

  @UC-16 @flow-E6
  Scenario: The field becomes Final while the expert reviews it
    Given Olga and Hanna, experts, hold review batch CAM16-1010-8d14
    And its 20th field is the species of a sequence from CAM16, which is not on the organisation's sensitive list
    And Nadia and Wilma, annotators, answered little red brocket, 2.77 points
    And Oskar V., an annotator, answered white-tailed deer, 1.39 points
    And Greta is another active expert who never opened the field's answers as coordinator
    And Olga looks at the 20th field
    When Hanna's answer of little red brocket arrives
    Then little red brocket leads by 4.86 points, 6.25 against 1.39, above the 2.94 the rule asks
    And the field becomes Final
    When Olga answers white-tailed deer
    Then PACHA says the field had become Final
    And PACHA saves and counts Olga's answer and counts again
    And little red brocket leads by 1.39, 6.25 against 4.86, below 2.94, so the field returns to Open
    And PACHA shows Olga the earlier answers, and her answer is locked
    And the field goes to the other experts, Greta among them
    And PACHA tells Hanna, Nadia, Wilma, Oskar V. and the coordinators
    And Hanna's answer stays as it was and still counts

  @UC-16 @flow-E7
  Scenario: The expert loses her role while her answers wait in the outbox
    Given Olga, an expert, is on a bus without signal
    And Olga answers two fields at 09:50, which wait in her outbox
    And Olga's earlier answers reached the cloud store before 10:00
    When at 10:00 Greta, a coordinator, cancels Olga's review assignment and then removes her expert role
    And Olga's connection returns at 10:20
    Then PACHA first tells Olga that her review assignment is closed, cancelled by Greta
    And PACHA then tells Olga that she no longer holds the expert role
    And Olga's two answers arrive after the change and stay in the history, not counted
    And PACHA tells Olga why, and Greta may count them
    And PACHA saves nothing more as Olga's
    And the answers that reached the cloud store before 10:00 still count

  @UC-16 @flow-E8
  Scenario: The review assignment is closed, or an escalated field goes back to the queue, while she works
    Given Olga, an expert, has not answered in review batch CAM25-0930-e61b for 14 days
    And Greta, a coordinator, replaces Olga with Hanna and keeps Olga's 20 answers
    And Hanna escalated a guan's species to Freya, a specialist in birds, with a time limit of 5 days
    When Olga opens PACHA with the 21st field open
    Then PACHA tells Olga at once that her review assignment is closed as Reassigned
    And Olga's 20 answers count
    And Olga's work on the open field is lost
    And the batch's photos and clips leave Olga's computer
    When the time limit of the guan's species passes while Freya works on it
    Then PACHA tells Freya that the field went back to the review queue because its time limit passed
    And PACHA names no review assignment closed
    And PACHA saves nothing more of the field
    And PACHA removes the field's clip from Freya's computer

  @UC-16 @flow-E9
  Scenario: A coordinator who is also an expert has shown the field's answers
    Given Greta is a coordinator and an expert
    And Olga and Hanna are active experts
    When Greta consults a night sequence from CAM03
    Then PACHA hides the answers on its species from Greta, since she is also an expert
    When Greta shows the answers after PACHA warns her that the field will leave her review work
    Then that field is no longer among those left for Greta in her review batch
    And Olga answers that field in her own review
    When Olga's answer reopens a Final field from CAM16 whose answers Greta had opened as coordinator
    Then PACHA sends that field to Hanna and never to Greta
    Given in a test set-up Greta is the only active expert
    When Greta shows the answers on the species of a sequence from CAM07 after the warning
    Then PACHA offers Greta that field in her review batch marked not blind
    When Greta answers ocelot
    Then Greta's answer shows marked not blind
    And PACHA shows the earlier answers
    And the calibration does not learn from Greta's answer

  @UC-16 @flow-E10
  Scenario: A photo of the sequence is in «Papelera»
    Given Greta, a coordinator, sent photo 3 of a sequence from CAM07 to «Papelera» because it shows a ranger's face
    When Olga, an expert, opens that sequence in her review batch
    Then Olga sees a mark in place of photo 3, never the photo
    And PACHA fetches nothing again and asks for no restore from the backup
    And PACHA sets the sequence aside in repair, with Olga's work kept
    And PACHA tells Greta and shows Olga the next doubtful field
    When Greta chooses, while Olga's batch is open, to have the sequence answered from its two remaining photos, marked incomplete
    Then the sequence comes back at the end of Olga's batch with her work
    And Olga's answer carries the mark incomplete
    And photo 3 stays in «Papelera», hidden from Olga
