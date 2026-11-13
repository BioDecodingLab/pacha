# Acceptance tests of UC-18, Correct a final record, written from the scenarios
# of the approved expanded use case, because those scenarios are the basis of
# the test cases (D-1047). People, stations and sequence names are invented, so
# the repository names no organisation or person (D-1082); every number, point
# and time is the use case's own.
Feature: Correct a final record
  An expert disagrees with a field that the consensus rule made Final. When the
  rule is no longer met with the expert's answer counted, the field reopens
  until the rule is met again. The field's earlier observations stay untouched.

  Background:
    Given an expert's answer weighs 3.48 points
    And the consensus rule asks a lead of 2.94 points for a field of an ordinary species and 4.18 for a field of a sensitive species
    And the tapir and the Andean bear are sensitive species

  @UC-18 @flow-main
  Scenario: An expert's correction that breaks the rule reopens the field and sends it back to the review queue
    Given "Nadia", a coordinator who also holds the expert role, and the experts "Henrik" and "Greta" are active
    And the life stage of the tapir in the sequence "ST03_R1-0412" is Final as adult from four annotators' answers holding 5.55 points
    And the assignments of the four annotators are Complete
    When "Nadia" finds the sequence "ST03_R1-0412" by its name
    And "Nadia" answers calf for its life stage, with the reason "the coat still shows the stripes of a calf"
    Then PACHA shows the answer of "Nadia" saved
    And the four adult answers lead by 2.07 points, less than the 4.18 the rule asks
    And PACHA shows the life stage Open again
    And PACHA shows what the field still needs: one more expert answering adult, which would lead by 5.55 points, or both other experts answering calf, which would lead by 4.88
    And PACHA puts the life stage back in the review queue for "Henrik" and "Greta"
    And PACHA tells the four annotators and the coordinators that the life stage reopened
    And each annotator sees the reopened field and the annotator's own answer, and cannot change it
    And the four adult answers stay as they were

  @UC-18 @flow-V1
  Scenario: Two experts' corrections of the same field both stand as Current
    Given "Nadia", a coordinator who also holds the expert role, and the experts "Henrik" and "Greta" are active
    And the life stage of the tapir in the sequence "ST03_R1-0412" is Final on the computer of "Nadia" as adult from four annotators' answers holding 5.55 points
    And "Nadia" opens that life stage
    When "Henrik" corrects the same life stage to calf on another computer
    And the answer of "Henrik" reaches the computer of "Nadia"
    And "Nadia" saves calf
    Then PACHA does not refuse the answer of "Nadia", because the field was Final when "Nadia" opened it
    And PACHA shows the answer of "Henrik" beside the answer of "Nadia", both Current
    And calf leads adult by 1.41 points, 6.95 against 5.55, less than the 4.18 the rule asks
    And the life stage is Open again and back in the review queue, for "Greta"

  @UC-18 @flow-V2
  Scenario: Correcting one animal of several reopens only that animal's field
    Given a clip from the station "ST13" shows three Andean guans
    And the life stage of each guan is Final as adult from three annotators' answers holding 4.16 points
    When the expert "Henrik" corrects only the life stage of Animal 3 to juvenile
    Then adult leads by 0.68 points, under the 2.94 of an ordinary species
    And PACHA shows the life stage of Animal 3 Open again, the answer saved and the field back in the review queue
    And the life stages of Animals 1 and 2 stay Final

  @UC-18 @flow-V3
  Scenario: An expert who agrees adds a box and a comment, and the field stays Final
    Given the life stage of a white-tailed deer from the station "ST16" is Final as adult
    When the expert "Greta" answers adult, with a box on photo 2 and the comment "antlers fully grown"
    Then PACHA shows one more agreeing answer
    And the life stage stays Final
    And nothing enters the review queue

  @UC-18 @flow-V4
  Scenario: Correcting the species reopens it, suspends its dependent fields and asks only the individual again
    Given the experts "Henrik" and "Greta" are active
    And the species of the sequence "ST07_R1-0133" is Final as Andean bear from the answers of the annotators "Ivo" and "Oskar" and of the expert "Henrik", holding 6.25 points
    And its count is Final as 1, its individual as "Oso andino 2", and its sex and life stage are Final
    And "Oso andino 2" has four sightings
    And "Henrik" proposed the individual "Oso andino 6" months earlier from another sequence, its only sighting
    And puma is on the list of species identified individually
    And the station "ST07" is protected, shown at about 11 km in everything PACHA makes for the public
    When the expert "Greta" corrects the species of "ST07_R1-0133" from Andean bear to puma
    Then Andean bear leads by 2.77 points, under 4.18
    And PACHA shows the species Open again, the answer saved and the field back in the review queue
    And the count, the sex, the life stage and the individual no longer count as Final while the species is Open
    And "ST07" stays protected, shown at about 11 km
    And while the three Andean bear answers stay current, the species becomes Final only by the strict rule of a sensitive species
    When the other experts' answers meet that strict rule for puma
    Then the species is Final as puma
    And PACHA asks only the individual again, which waits in the review queue as an individual to confirm
    And the count, the sex and the life stage keep their answers and count as Final again, the count still 1
    And the answers on the individual stop counting and stay in the history
    And "Oso andino 2" has three sightings
    When "Greta" also corrects to puma the sequence from which "Oso andino 6" was proposed
    Then "Oso andino 6" is left with no sighting
    And an expert may delete "Oso andino 6", with a note that the species was corrected
    And "ST07" is still shown at about 11 km

  @UC-18 @flow-V5
  Scenario: A reopened restricted field is offered and told only to the people who may see it
    Given the coordinators made the field "Altura de la vegetación" restricted, opened it to experts and specialists, and kept one agreeing answer to make it Final
    And "Nadia", a coordinator who also holds the expert role, and the experts "Henrik" and "Greta" are active
    And "Selma" is an annotator
    And on the sequence "ST13_R1-0051" the field is Final as "Media" from the answer of "Henrik"
    When "Nadia" answers "Alta"
    Then each value holds one agreeing answer and neither holds more than the other
    And PACHA shows the field Open again
    And PACHA offers the field in the review queue to "Greta" and to no annotator
    And "Selma" still sees the field as hidden and is not told
    And PACHA tells "Henrik" and the coordinators that the field reopened
    When "Greta" answers "Alta"
    Then "Alta" holds two agreeing answers against one
    And the field is Final as "Alta"
    And every value stays in the folder shared with coordinators, experts and specialists

  @UC-18 @flow-V6
  Scenario: A correction that leaves the rule met keeps the field Final and asks another expert to see it
    Given "Nadia", a coordinator who also holds the expert role, and the experts "Henrik" and "Greta" are active
    And the life stage of a white-tailed deer from the station "ST16" is Final as adult from five annotators' answers holding 6.93 points
    When "Greta" answers juvenile, with a reason
    Then PACHA shows the answer saved and counted
    And adult still leads by 3.46 points, above the 2.94 the rule asks, with five people agreeing
    And the life stage stays Final as adult
    And PACHA puts the life stage in the review queue, still Final, with the reason that answers disagree, for "Henrik" or "Nadia"
    And no notice goes out
    And the five adult answers stay as they were

  @UC-18 @flow-V7
  Scenario: Correcting a deer to a person marks the photos not public and reopens the species
    Given "Nadia", a coordinator who also holds the expert role, and the experts "Henrik" and "Greta" are active
    And the species of the sequence "ST06_R1-0087" is Final as white-tailed deer from three annotators' answers holding 4.16 points
    And the sequence has three photos and one track, which shows a person crouching by the trail
    When "Henrik" answers person for that track, with no species, count, sex or life stage
    Then PACHA counts 1 person from the track
    And PACHA marks the three photos of the sequence not public at once
    And white-tailed deer leads by 0.68 points, under the 2.94 the rule asks
    And the species is Open again and back in the review queue for "Greta" and "Nadia"
    And the deer's count, sex and life stage no longer count as Final while the species is Open
    And PACHA tells the three annotators and the coordinators
    And no package for publication carries the three photos

  @UC-18 @flow-V8
  Scenario: A correction saved offline waits in the outbox and counts everywhere once it arrives
    Given "Nadia", a coordinator who also holds the expert role, and the experts "Henrik" and "Greta" are active
    And the photos of the sequence "ST16_R1-0230" are on the computer of "Greta", because another of its fields is in a review batch of "Greta"
    And its count is Final as 1 white-tailed deer from three annotators' answers holding 4.16 points
    And the sequence has 2 tracks
    And the computer of "Greta" is offline
    When "Greta" answers 2 for the count at 09:50
    Then PACHA shows the answer "por enviar"
    And on the copy of "Greta", PACHA shows the count Open, with 1 ahead by 0.68 points, under the 2.94 the rule asks
    And nothing enters the review queue and no notice goes out yet
    When the connection returns at 10:20 and the answer arrives while "Greta" still holds the expert role
    Then the answer passes the consistency rules and counts on every computer
    And the count is Open again and back in the review queue for "Henrik" and "Nadia"
    And PACHA tells the three annotators and the coordinators

  @UC-18 @flow-E1
  Scenario: A field that is not Final points the expert to the place where the answer belongs
    Given two answers disagree on the sex of a puma from the station "ST07", so the sex waits in the review queue
    And nobody has answered the puma's behaviour
    When the expert "Greta" asks to correct the sex
    Then PACHA says the answer belongs in a review batch
    And PACHA changes nothing
    When "Greta" asks to correct the behaviour
    Then PACHA says the answer belongs in Annotate sequence
    And PACHA changes nothing

  @UC-18 @flow-E2
  Scenario: The only active expert's correction waits on the coordinators' list instead of the review queue
    Given "Nadia", a coordinator who also holds the expert role, is the only active expert
    And the experts "Henrik" and "Greta" are inactive
    And the life stage of the tapir in the sequence "ST03_R1-0412" is Final as adult from four annotators' answers holding 5.55 points
    When "Nadia" corrects that life stage to calf
    Then PACHA saves the answer and says that no other expert can review the correction
    And PACHA shows the life stage Open, calf counted at 3.48 points beside adult at 5.55, with what the field still needs
    And the life stage does not enter the review queue
    And the life stage appears on the coordinators' first screen as "necesita otro experto o un especialista"
    And PACHA does not offer the life stage to "Nadia" again
    And PACHA tells the four annotators and the coordinators that the life stage reopened
    And the four adult answers stay as they were
    When "Greta" becomes active again
    Then the life stage enters the review queue for the review batches of "Greta"

  @UC-18 @flow-E3
  Scenario: A count of zero is refused, and a count above the tracks asks for a second look
    Given the count of a tapir from the station "ST03" is Final as 1 from four annotators' answers holding 5.55 points
    And the sequence has 1 track
    When the expert "Henrik" lowers the count to 0
    Then PACHA names the rule, an animal with a count of zero, and saves nothing
    When "Henrik" raises the count to 2, with the reason "a smaller tapir stands behind the adult"
    Then PACHA asks "Henrik" to look again
    When "Henrik" saves again
    Then PACHA keeps the count of 2
    And the four answers of 1 lead by 2.07 points, under the 4.18 that a tapir's count needs
    And PACHA shows the count Open again, the answer saved and the field back in the review queue

  @UC-18 @flow-E4
  Scenario: Media missing offline are named, and the correction waits until they arrive
    Given the computer of the expert "Greta" is offline
    And the photos of a sequence whose species is Final are not on that computer, since the sequence is in none of the batches of "Greta"
    When "Greta" asks to correct the species
    Then PACHA names the missing photos and changes nothing
    When the computer is back online and "Greta" opens the field again
    Then PACHA fetches the photos
    And "Greta" can correct the species

  @UC-18 @flow-E5
  Scenario: An expert's own earlier answer on the field is locked, and only a comment can be added
    Given the expert "Henrik" answered the sex of a puma from the station "ST07" as female in a review batch and then saw the earlier answers
    And the sex later became Final as female
    When "Henrik" opens the Final sex a month later to correct it to male
    Then PACHA says that the earlier answer of "Henrik" on the field is locked
    And PACHA offers to add a comment to that answer
    When "Henrik" writes the comment "photo 3 shows a male"
    Then PACHA saves the comment with the earlier answer and adds no answer
    And the sex stays Final as female

  @UC-18 @flow-E6
  Scenario: Only the expert role offers the correction, and an answer that arrives after the role was removed does not count
    Given the annotator "Ivo" has a batch with a sequence whose species is Final
    And "Nadia" is a coordinator
    And the expert "Greta" is offline on a bus
    When "Ivo" opens that sequence
    Then PACHA offers "Ivo" no correction
    When "Greta" corrects the Final species of a sequence from the station "ST16" at 09:50
    Then the answer waits in the outbox of "Greta"
    When "Nadia" removes the expert role of "Greta" at 10:00
    And the answer of "Greta" arrives at 10:20
    Then the answer stays in the history, not counted, with its reason
    And PACHA tells "Greta"
    And "Nadia" may count the answer
    And the species stays Final as it was

  @UC-18 @flow-E7
  Scenario: A photo that fails its fingerprint check twice blocks the correction until the file is repaired
    Given "Nadia" is a coordinator
    And photo 2 of a sequence from the station "ST07", whose species is Final, fails its fingerprint check
    When the expert "Greta" opens the Final species to correct it
    Then PACHA fetches photo 2 again, and it still fails
    And PACHA saves nothing
    And PACHA tells "Nadia" to restore the file from the verified backup
    And the species stays Final as it was until the file is repaired
