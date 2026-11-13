# One scenario per flow of UC-01, written from the flow's own scenario (D-1047).
# Every person, batch and station is invented; every number comes from the use case (D-1082).

Feature: Take a batch
  An annotator with no open annotation batch takes a batch that still holds
  sequences she has not answered, so that she answers them. An expert takes a
  review batch the same way. A take creates an assignment in the state Issued,
  which names the person twice: as the person who works the batch and as the
  person who issued it.

  @UC-01 @flow-main
  Scenario: An annotator takes the batch that PACHA recommends
    Given Nadia holds the annotator role and has no unfinished assignment
    And Nadia has answered more than 30 sequences with proposals at a median of 44 seconds
    And Nadia has answered more than 30 sequences without proposals at a median of 50 seconds
    And too few of Nadia's answers lie on Final fields to tell her day results from her night results
    And batch CAM26-0625-a71f has 24 sequences left for Nadia, none with proposals
    And batch CAM26-0518-3c9e has 88 sequences left for Nadia, all with proposals
    And both batches have the same priority
    And batch CAM26-0602-4b8d is held by three other annotators who answered it in full
    And the one open field of CAM26-0602-4b8d is a species that all three answered mountain tapir
    And that field went to the experts with the reason «Especie sensible» once two of the three agreed
    And the only fields left for Nadia in batch CAM26-0410-9d2c are restricted fields that the coordinators keep to themselves
    And batch CAM26-0420-5b1e is held by Wilma, Kurt and Iker, annotators at reliabilities of 0.66, 0.70 and 0.72
    And Wilma, Kurt and Iker all answered «Venado» on one field of CAM26-0420-5b1e
    And Bruno, an annotator, completed his assignment on batch CAM25-0915-77e0 and holds no unfinished assignment
    And the 50 sequences Bruno answered in CAM25-0915-77e0 are not complete, because other annotators' answers on them are still open
    When Nadia asks for the batches she can take
    Then PACHA shows CAM26-0625-a71f with 24 sequences left for her and about 20 minutes of work
    And PACHA shows CAM26-0518-3c9e with 88 sequences left for her and about 1 hour 5 minutes of work
    And PACHA does not show CAM26-0602-4b8d, because its open field needs no more annotators
    And PACHA does not show CAM26-0410-9d2c
    And PACHA recommends CAM26-0625-a71f because that batch should take her the least time
    When Nadia takes CAM26-0625-a71f
    Then PACHA issues an assignment of CAM26-0625-a71f in the state Issued
    And the assignment names Nadia as the annotator and as the issuer
    And the media of CAM26-0625-a71f arrive in Nadia's local store
    When Greta, a coordinator, empties «Papelera», which holds one photo of CAM26-0625-a71f that she sent there with her reason
    Then Nadia's computer drops that photo at its next update
    And the cloud store no longer holds that photo
    And the record of that medium stays, marked «borrado»
    And Nadia's assignment stays Issued with its other media
    When a week after Nadia's take, Greta discards Bruno's counts on CAM25-0915-77e0 and keeps his species answers
    And Bruno asks for the batches he can take
    Then PACHA shows Bruno CAM25-0915-77e0 with those 50 sequences left for their counts only
    And Bruno's species answers keep counting, and PACHA does not ask for them again
    And PACHA shows Bruno CAM26-0420-5b1e, whose three «Venado» answers give 2.46 points against the 2.94 an ordinary species needs
    And CAM26-0420-5b1e has one place left, because a fourth annotator at the default 1.39 points would bring the lead above 2.94

  @UC-01 @flow-V1
  Scenario: An expert takes a review batch that nobody holds
    Given Olga, an expert, holds no unfinished review assignment
    And a review batch that nobody holds has 62 doubtful fields that Olga has not answered
    And a second review batch is held by Hanna, an expert
    And the only doubtful field left for Olga in a third review batch is a restricted field that the coordinators keep to themselves
    And a fourth review batch, which Hanna alone holds and has answered in full, is off the offer because no field in it needs more people
    And on one field of the fourth review batch, Wilma and Kurt, annotators at reliabilities of 0.66 and 0.70, answered «Venado»
    And Hanna, at a reliability of 0.97, answered «Venado» on that field
    And Iker, an annotator at a reliability of 0.72, answered «Pudú» on that field
    And «Venado» leads on that field by 4.04 points
    When Olga asks for the review batches
    Then PACHA shows first the review batch that nobody holds, with how many answers each of its 62 fields still needs
    And PACHA then shows the review batch that Hanna holds, marked with Hanna's name
    And PACHA does not show the third review batch
    When Olga takes the review batch that nobody holds
    Then PACHA records her take in the cloud store and reads the store again a few seconds later
    And PACHA finds Olga's record among the first that the batch's limit allows
    And PACHA issues Olga a review assignment in the state Issued, naming her as the expert and as the issuer
    And the media of the sequences that hold the 62 fields arrive on Olga's computer
    When Greta, a coordinator, raises the target for an ordinary species from 95% to 98.5%, 4.18 points
    Then the field of the fourth review batch needs one more person
    And the fourth review batch returns to Olga's offer
    Given later, in the rainy season, Hanna is the only active expert
    And Hanna escalated to nobody the species of a dark clip from CAM03 where only a cat's tail shows
    And a review batch holds that field and 12 other doubtful fields that Hanna has not answered
    When Hanna asks for the review batches
    Then PACHA leaves the escalated field out of the review batches it offers Hanna
    And the escalated field waits on the coordinators' list «necesita otro experto o un especialista»
    And the review batch stays on Hanna's offer with its 12 other doubtful fields
    And the escalated field's answers and state do not change

  @UC-01 @flow-V2
  Scenario: An annotator looks at the offer and takes no batch
    Given Nadia holds the annotator role and has no unfinished assignment
    And PACHA offers Nadia batches she can take
    When Nadia looks at the batches on offer and leaves without taking one
    Then PACHA issues no assignment
    And nothing changes

  @UC-01 @flow-V3
  Scenario: An annotator filters the offer to day batches
    Given PACHA offers Nadia 12 batches
    And 7 of them are day batches and 5 are night batches
    And 9 of them carry proposals and 3 do not
    When Nadia asks for the day batches only
    Then PACHA shows the 7 day batches
    And PACHA shows how many batches match each choice: 7 day, 5 night, 9 with proposals and 3 without
    And PACHA recommends one of the 7 day batches by the three criteria of the main flow
    When Nadia asks for all the batches again
    Then PACHA shows the 12 batches
    And PACHA draws its recommendation again from all 12
    And PACHA records nothing

  @UC-01 @flow-E1
  Scenario: An annotator who holds an unfinished batch gets no second one
    Given Nadia holds batch CAM26-0518-3c9e, which she has not finished
    And Olga holds the expert and the annotator roles and an unfinished annotation batch
    When Nadia asks for a batch
    Then PACHA shows Nadia that CAM26-0518-3c9e is still open
    And PACHA gives Nadia no second batch
    When Olga asks for the review batches
    Then PACHA offers Olga the review batches, since the two kinds of assignment count apart

  @UC-01 @flow-E2
  Scenario: The batch has nothing left for the annotator when she takes it
    Given Nadia is choosing batch CAM26-0625-a71f
    And other people's answers meanwhile complete the last sequences of CAM26-0625-a71f
    And Nadia's computer already knows this
    When Nadia tries to take CAM26-0625-a71f
    Then PACHA says that nothing is left for her in that batch
    And PACHA shows her the batches again
    And PACHA issues no assignment
    Given Kurt's take of the last place in batch CAM26-0625-a71f reached the cloud store before Nadia takes the batch
    And Nadia's computer already knows this
    When Nadia tries to take CAM26-0625-a71f
    Then PACHA says that the batch already has the people its consensus rule needs
    And PACHA shows her the batches again
    And PACHA issues no assignment

  @UC-01 @flow-E3
  Scenario: No batch is left to take
    Given every batch is complete or already answered by Nadia
    And no review batch holds a doubtful field that Olga, an expert, has not answered and may answer
    When Nadia asks for batches
    Then PACHA says that no batch is left to take
    And PACHA issues no assignment
    When Olga asks for review batches
    Then PACHA says that no batch is left to take
    Given the only fields left for Nadia are restricted fields that the coordinators keep to themselves
    When Nadia asks for batches
    Then PACHA says that no batch is left to take
    And PACHA issues no assignment
    Given in the rainy season, Hanna is the only active expert
    And the one doubtful field left for Hanna is a species she escalated to nobody, which waits on the coordinators' list «necesita otro experto o un especialista»
    When Hanna asks for review batches
    Then PACHA says that no batch is left to take

  @UC-01 @flow-E4
  Scenario Outline: An annotator loses her role, or is set inactive, while she chooses a batch
    Given Nadia is choosing a batch
    And Greta, a coordinator, <change>, and that change reaches the cloud store before Nadia's request
    When Nadia tries to take a batch
    Then PACHA says she cannot take a batch
    And PACHA issues no assignment
    And Nadia's take stays in the history, marked not counted with its reason

    Examples:
      | change                         |
      | removes Nadia's annotator role |
      | sets Nadia inactive            |

  @UC-01 @flow-E5
  Scenario Outline: The local store lacks room for the batch's media
    Given the media of batch CAM26-0518-3c9e need 1.8 GB
    And Nadia's computer has <free> GB free
    When Nadia takes CAM26-0518-3c9e
    Then PACHA refuses the whole batch, since <reason>, and issues no assignment
    And PACHA says the batch needs 1.8 GB and <room> GB is free above the 2 GB that PACHA keeps free
    And PACHA tells Nadia that <advice>
    And PACHA <smaller>
    And PACHA shows her the batches again

    Examples:
      | free | room | reason                                                                                                   | advice                                                                    | smaller                                                       |
      | 1.1  | 0    | below 2 GB free her computer receives no media at all, so a smaller batch would not arrive either        | she must free room first, because below 2 GB free no media arrive         | offers her no smaller batch                                   |
      | 3.0  | 1.0  | 3.0 GB minus the 2 GB that PACHA keeps free leaves 1.0 GB, so the media would stop arriving 0.8 GB short | she can free room or take a smaller batch whose media take at most 1.0 GB | lets her take a smaller batch whose media take at most 1.0 GB |

  @UC-01 @flow-E6
  Scenario: The cloud store is unreachable when the annotator asks for a batch
    Given Nadia's internet connection is down
    When Nadia asks for a batch
    Then PACHA says that she can take a batch only while the cloud store answers
    And PACHA issues no assignment
    Given Nadia's connection is back
    When Nadia's connection drops just as she takes CAM26-0625-a71f, before her take leaves her computer
    Then PACHA says that she can take a batch only while the cloud store answers
    And PACHA records nothing

  @UC-01 @flow-E7
  Scenario: A coordinator cancels the batch while the annotator chooses it
    Given Nadia is choosing batch CAM26-0625-a71f
    And Greta, a coordinator, cancels CAM26-0625-a71f
    When Nadia tries to take CAM26-0625-a71f
    Then PACHA says the batch is no longer on offer because a coordinator cancelled it
    And PACHA shows Nadia the batches again
    And PACHA issues no assignment

  @UC-01 @flow-E8
  Scenario: Two annotators take the last place of a batch in the same second
    Given batch CAM26-0625-a71f has one place left
    When Nadia and Kurt, annotators, take CAM26-0625-a71f from their own computers within the same second
    And Nadia's take reaches the cloud store first
    Then PACHA issues Nadia the assignment
    And PACHA tells Kurt that another person's take reached the cloud store first and that the batch already has the people its consensus rule needs
    And PACHA issues Kurt nothing and sends no media to his computer
    When Kurt asks again for the batches he can take and takes CAM26-0518-3c9e
    Then PACHA issues Kurt an assignment of CAM26-0518-3c9e
    And Nadia's assignment and media do not change

  @UC-01 @flow-E9
  Scenario Outline: The connection drops after the take left the computer
    Given batch CAM26-0518-3c9e has a place left
    When Nadia takes CAM26-0518-3c9e
    And Nadia's connection drops two seconds later, before PACHA reads the cloud store again
    Then PACHA tells Nadia that it cannot yet tell whether her take counted
    And PACHA issues her nothing and sends her no media
    When the connection returns ten minutes later and PACHA reads the cloud store
    And the cloud store shows that <store_state>
    Then PACHA <outcome>
    And no answer, batch or other assignment changes

    Examples:
      | store_state                                                               | outcome                                                                                   |
      | her record is among the first that the batch's limit allows               | shows her assignment, Issued, and the batch's media start to arrive                       |
      | her record is not there                                                   | says that her take never reached the cloud store and shows her the batches again          |
      | Kurt's take of the batch's last place reached the cloud store before hers | tells her that another person's take reached the cloud store first and issues her nothing |
