# Acceptance tests of UC-19, Escalate a sequence, written from the scenarios of
# the approved expanded use case, because those scenarios are the basis of the
# test cases (D-1047). People, stations, sequences and batches are invented, so
# the repository names no organisation or person (D-1082); every number and
# date is the use case's own.
Feature: Escalate a sequence
  An expert hands one or several doubtful fields that the expert cannot decide
  to another expert or to a named specialist. The expert may instead hand them
  back to the review queue, or to the coordinators' list when no other active
  expert can answer them. The expert's doubt goes into the field's
  conversation.

  @UC-19 @flow-main
  Scenario: Escalating a field to a named expert issues that expert an assignment of the field alone
    Given the experts "Greta" and "Henrik" are active
    And the species and the count of the guan in the sequence "ST07_R2-0133" are doubtful, both in the review batch of "Greta"
    And "Henrik" has not answered or flagged the species
    When "Greta" escalates the species to "Henrik" with the doubt "the tail is hidden"
    Then PACHA takes the species out of the review batch of "Greta"
    And PACHA issues "Henrik" an assignment of that field, in the state Issued
    And PACHA adds the doubt as a message of the field's conversation
    And PACHA shows the field in the work of "Henrik" before the other doubtful fields of "Henrik"
    And the count of the same sequence stays in the review batch of "Greta"
    And no other assignment changes

  @UC-19 @flow-V1
  Scenario: Escalating to nobody returns the field to the review queue while another active expert can answer it
    Given "Nadia" is a coordinator
    And the experts "Greta" and "Henrik" are active
    And the species of a small rodent from the station "ST09" is doubtful in the review batch of "Greta"
    And "Henrik" has not answered or flagged that field
    When "Greta" escalates the field to nobody, with the doubt "only the back shows"
    Then PACHA takes the field out of the review batch of "Greta"
    And PACHA returns the field to the review queue, where it waits for the next review batch of "Nadia"
    And no assignment is issued
    And the coordinators' list "necesita otro experto o un especialista" does not show the field

  @UC-19 @flow-V2
  Scenario: Escalating several fields at once leaves behind the field the named expert already answered
    Given the experts "Henrik" and "Greta" are active
    And three sequences in the review batch of "Henrik" show guans from the station "ST13" with the same doubt
    And "Greta" answered the third field as an annotator in an earlier batch
    When "Henrik" selects the three fields, names "Greta" and writes the doubt once
    Then PACHA names the third field, with the reason that "Greta" has already answered it
    And the third field stays in the review batch of "Henrik"
    And PACHA issues one assignment to "Greta" over the other two fields
    And PACHA adds the doubt as a new message of each of the two fields' conversations, after any flag's doubt already there
    And PACHA takes the two fields out of the review batch of "Henrik"

  @UC-19 @flow-V3
  Scenario: Withdrawing before escalating records nothing
    Given the guan field is doubtful in the review batch of the expert "Henrik"
    And "Wanda" is a specialist in birds
    When "Henrik" names "Wanda" and writes a doubt
    And "Henrik" withdraws the escalation before it is recorded
    Then nothing is recorded
    And the field stays in the review batch of "Henrik"

  @UC-19 @flow-V4
  Scenario: Escalating to nobody while no other active expert can answer lists the field for the coordinators
    Given "Nadia" holds only the coordinator role
    And "Nadia" has set the expert "Henrik" inactive, so "Greta" is the only active expert
    And the species of a small rodent from the station "ST09" is doubtful in the review batch of "Greta"
    When "Greta" escalates the field to nobody, with the doubt "only the back shows"
    Then PACHA takes the field out of the review batch of "Greta"
    And PACHA lists the field on the first screen of "Nadia" as "necesita otro experto o un especialista"
    And the field does not return to the review queue
    And no review batch of "Greta" offers the field again
    And no assignment is issued
    When "Nadia" sets "Henrik" active again in March
    Then PACHA takes the field off the list and returns it to the review queue
    And the next review batch of "Nadia" carries the field to "Henrik", never to "Greta"
    Given "Henrik" is active but answered the species of another small rodent from "ST09" as an annotator
    And that field is doubtful in the review batch of "Greta"
    When "Greta" escalates that field to nobody, with the doubt "only the back shows"
    Then PACHA lists that field on the first screen of "Nadia" as "necesita otro experto o un especialista"
    And that field does not return to the review queue
    And no assignment is issued
    Given "Wanda" is an invited specialist
    When "Nadia" names "Wanda" on a review batch that holds that field
    Then that review batch carries the field to "Wanda"

  @UC-19 @flow-E1
  Scenario: A person who cannot receive the field is refused, with the people who can
    Given "Nadia" is a coordinator who also holds the expert role
    And the experts "Henrik" and "Greta" and the specialist in birds "Wanda" are active
    And a doubtful guan field is in the review batch of "Henrik"
    And the restricted field "nido activo" is kept to coordinators and is doubtful in the review batch of "Nadia"
    When "Nadia" sets "Greta" inactive
    And a minute later "Henrik" escalates the guan field to "Greta"
    Then PACHA says that "Greta" can no longer receive it
    And PACHA shows that "Nadia" and "Wanda" can receive it
    When "Henrik" names "Wanda"
    Then PACHA issues "Wanda" an assignment of the field
    When "Nadia" escalates "nido activo" to "Wanda"
    Then PACHA says that "Wanda" may not see that field and that nobody else active can receive it by name
    And nothing of the field reaches "Wanda"
    And no assignment is issued for "nido activo"

  @UC-19 @flow-E2
  Scenario: When nobody can receive the field by name, nothing changes
    Given "Nadia" is the only active expert, and no specialist has been invited
    And a doubtful field is in the review batch of "Nadia"
    When "Nadia" asks to escalate the field
    Then PACHA says that nobody can receive it by name
    And PACHA says that "Nadia" may escalate it to nobody, which lists it on the coordinators' first screen as "necesita otro experto o un especialista", or answer it
    And the field stays in the review batch of "Nadia"
    And no assignment is issued

  @UC-19 @flow-E3
  Scenario: Handing a field back to its sender warns first, then closes the escalation's assignment
    Given the expert "Greta" escalated the species of the guan in the sequence "ST07_R2-0133" to the expert "Henrik", with a doubt
    And that species is the only field of the assignment that the escalation issued to "Henrik"
    When "Henrik" names "Greta" to hand the field to
    Then PACHA warns that the field would go back to the person who sent it
    And PACHA shows the field's history: the escalation of "Greta" with the doubt
    When "Henrik" confirms
    Then PACHA removes the field from the fields escalated to "Henrik"
    And PACHA closes as Complete the assignment that the escalation of "Greta" issued to "Henrik"
    And PACHA shows the field waiting in the work of "Greta", before the other doubtful fields of "Greta"

  @UC-19 @flow-E4
  Scenario: An expert who no longer holds the field cannot escalate it
    Given an hour ago "Nadia" replaced the expert "Greta" with the expert "Henrik" on the review batch "B25-1003-5b02"
    When "Greta" asks to escalate the 21st field of "B25-1003-5b02"
    Then PACHA says that the batch is now held by "Henrik"
    And the field stays in the review batch of "Henrik"
    And no assignment is issued

  @UC-19 @flow-E5
  Scenario: A specialist's time limit that runs out returns the field to the review queue
    Given the expert "Henrik" escalated a guan field to "Wanda", a specialist in birds, on 14 October at 10:00
    And the time limit of "Wanda" is 5 days
    When the 5 days run out at 10:00 on 19 October and "Wanda" has not answered
    Then PACHA returns the field to the review queue
    And PACHA closes the assignment of "Wanda" as Handed back, with the reason that the time ran out
    And PACHA tells "Wanda" and "Henrik"

  @UC-19 @flow-E6
  Scenario: A person who already answered the field cannot receive it
    Given "Nadia" is a coordinator who also holds the expert role
    And the expert "Henrik" answered the species of a deer from the station "ST16" as an annotator in the batch "B26-0625-a71f"
    And that field is doubtful in the review batch of the expert "Greta"
    When "Greta" names "Henrik" for that field
    Then PACHA says that "Henrik" has already answered it and cannot receive it
    When "Greta" names "Nadia"
    Then PACHA issues "Nadia" an assignment of the field

  @UC-19 @flow-E7
  Scenario: A field that stops being doubtful closes the specialist's assignment, and a later answer still counts as a vote
    Given the expert "Henrik" escalated a guan field to "Wanda", a specialist in birds
    And "Nadia" is a coordinator
    When "Nadia" discards the answers of the batch the doubt came from, before "Wanda" opens the field
    Then the field is no longer doubtful
    And PACHA closes the assignment of "Wanda" as Complete
    And PACHA tells "Wanda" and "Henrik"
    When the answer of "Wanda" arrives two days later from a laptop that was offline
    Then PACHA keeps the answer and counts it as one more vote
    Given "Henrik" escalated a second guan field to "Wanda", and that field became Final before "Wanda" answered
    And the expert "Greta" is active
    When the late answer of "Wanda", counted at an expert's weight, takes that field out of Final
    Then PACHA sends the field to the other experts
    And PACHA tells "Nadia" and the authors of the field's answers
    Given "Henrik" escalated a third guan field to "Wanda", that field became Final before "Wanda" answered, and no other expert is active
    When the late answer of "Wanda" takes that field out of Final
    Then PACHA lists the field on the coordinators' first screen as "necesita otro experto o un especialista"

  @UC-19 @flow-E8
  Scenario: A specialist who cannot judge the field gives it back, and it returns to the review queue at once
    Given the expert "Henrik" escalated the species of the guan in the sequence "ST07_R2-0133" to "Wanda", a specialist in birds
    And that species is the only field of the assignment of "Wanda"
    When "Wanda" gives the field back, with the reason "nothing that tells the two guans apart is visible"
    Then PACHA returns the field to the review queue at once, for the coordinators' next review batch
    And PACHA closes the assignment of "Wanda" as Handed back, with that reason
    And PACHA counts no vote of "Wanda" on the field
    And PACHA tells "Henrik"
    Given "Henrik" escalated two other guan fields to "Wanda" in one assignment
    When "Wanda" gives the first of them back, with her reason
    Then PACHA returns that field to the review queue
    And the assignment of "Wanda" stays open for the second field
    When "Wanda" answers the second field
    Then PACHA closes the assignment of "Wanda" as Complete, not as Handed back

  @UC-19 @flow-E9
  Scenario: Escalating without a connection to the cloud store saves nothing, the doubt included
    Given the species of the guan in the sequence "ST07_R2-0133" is doubtful in the review batch of the expert "Greta"
    And the laptop of "Greta" has no connection
    When "Greta" names "Henrik" for that field and writes a doubt
    Then PACHA says that escalating needs the cloud store
    And PACHA saves nothing
    And the doubt does not wait in the outbox
    And no assignment is issued to "Henrik"
    And the field stays in the review batch of "Greta"

  @UC-19 @flow-E10
  Scenario: A coordinator who replaces the named specialist closes that assignment as Reassigned and issues a new one
    Given the expert "Henrik" escalated a guan field to "Wanda", a specialist in birds whose time limit is 5 days
    And the expert "Greta" has not answered that field
    When two days later "Nadia", the coordinator, replaces "Wanda" on that assignment with "Greta"
    Then PACHA closes the assignment of "Wanda" as Reassigned
    And PACHA issues "Greta" a new assignment of the field, in the state Issued
    And PACHA tells "Wanda", "Greta" and "Henrik"
    Given "Henrik" escalated another guan field to "Wanda"
    When "Nadia" cancels the assignment of "Wanda" before "Wanda" answers
    Then PACHA closes the assignment of "Wanda" as Cancelled
    And PACHA returns the field to the review queue, for the coordinator's next review batch
    And no assignment of the field names "Greta"
    And PACHA tells "Wanda" and "Henrik"
