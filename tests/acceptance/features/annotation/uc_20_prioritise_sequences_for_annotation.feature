# Acceptance tests of UC-20, Prioritise sequences for annotation, written from
# the scenarios of the approved expanded use case, because those scenarios are
# the basis of the test cases (D-1047). People, stations, cards, batches and
# the organisation's own model are invented, so the repository names no
# organisation or person (D-1082); every number and rank is the use case's own.
Feature: Prioritise sequences for annotation
  The expert chooses what the annotators work on next, from a ranking of what
  the current species model would learn most from. PACHA proposes the set, and
  only the expert releases it.

  @UC-20 @flow-main
  Scenario: The expert releases a ranked set after dropping and adding sequences, and its ranks survive a newer model
    Given the organisation's current species model is "PACHA-Valle v3", already tested
    And the current detector is "MegaDetector v6 (MDV6-mit-yolov9-c)" with the default detection threshold of 0.2
    And the comparison model "SpeciesNet v4" names a different species from "PACHA-Valle v3" on 60 unannotated sequences of the survey "Monitoring 2025"
    And "Nadia" is a coordinator
    When the expert "Greta" asks for a prioritised set of 150 sequences from "Monitoring 2025"
    Then PACHA shows the unannotated sequences of "Monitoring 2025" ranked by how much "PACHA-Valle v3" would learn from them, each with its proposals, probability and rank
    And the 60 sequences come first and the rest follow, each group ordered by the confidence of "PACHA-Valle v3", lowest first
    And PACHA ranks by the proposals made with the usual settings and not by any annotator's second look
    And PACHA names "PACHA-Valle v3" without the mark "sin probar"
    And PACHA proposes the first 150
    When "Greta" drops the 5 sequences ranked 12, 40, 41, 88 and 133
    And "Greta" adds the 3 sequences ranked 160, 171 and 205 from beyond the cut
    And "Greta" releases the set of 148 on Monday
    Then PACHA keeps the set in the ranking's order, numbered 1 to 148
    And the sequence ranked 205 takes rank 148
    And PACHA keeps the set with the model "PACHA-Valle v3", the name of "Greta" and Monday's date
    And PACHA shows the set with its count of 148, ready for partition
    When a newer species model becomes current on Wednesday
    And "Nadia" cuts the set on Thursday, its first batch holding the sequences ranked 1 to 30
    Then the set still names "PACHA-Valle v3" and keeps its order
    And the first batch takes rank 1 as its priority

  @UC-20 @flow-V1
  Scenario: Ranking by a species the model does not know puts first the sequences of its nearest group
    Given the organisation's current species model is "PACHA-Valle v3", already tested, and it does not know the margay
    And 37 unannotated sequences of "Monitoring 2025" have "Leopardus", the margay's group, as their leading proposal
    When the expert "Greta" asks for a set of 200 sequences of "Monitoring 2025" ranked by the species of interest margay
    Then no sequence has "margay" as its leading proposal
    And PACHA ranks with the same usual settings as the main flow and leaves out the sequences that cannot be ranked
    And PACHA names "PACHA-Valle v3" without the mark "sin probar"
    And PACHA puts the 37 "Leopardus" sequences first, ordered by how much the current model would learn from them
    And PACHA fills the set with the rest in that order
    When "Greta" releases the set of 200
    Then PACHA keeps the set of 200 with its order
    Given the comparison model "SpeciesNet v4" names a different species from "PACHA-Valle v3" on some unannotated sequences of "Monitoring 2025"
    When the expert "Greta" asks for a set of 200 sequences of "Monitoring 2025" ranked by the model's uncertainty
    Then PACHA orders the sequences by the confidence of "PACHA-Valle v3" alone, lowest first
    And the sequences on which "SpeciesNet v4" disagrees do not come first as a group
    And PACHA ranks with the same usual settings as the main flow and names "PACHA-Valle v3" without the mark "sin probar"

  @UC-20 @flow-V2
  Scenario: Abandoning the set releases nothing
    Given most of the 200 sequences proposed from the station "ST09" come from one week in which a moving branch set the camera off
    When the expert "Greta" asks for a set of 200 sequences from "ST09"
    And "Greta" abandons the set
    Then PACHA releases nothing
    And none of the 200 sequences is in a set

  @UC-20 @flow-E1
  Scenario: Without a current species model PACHA ranks nothing
    Given no expert of the organisation has made a species model current
    When the expert "Henrik" asks for a prioritised set
    Then PACHA says that the ranking needs a current species model
    And PACHA says that the model may be an imported public model such as "SpeciesNet v4", marked "sin probar"
    And PACHA releases nothing

  @UC-20 @flow-E2
  Scenario: A scope whose sequences all have an answer has nothing to prioritise
    Given every one of the 702 sequences of the station "ST03" in the period of the card "ST03_R4", 12 May to 9 June 2026, already has an answer
    When the expert "Greta" asks for a prioritised set from "ST03" for that period
    Then PACHA says that there is nothing to prioritise
    And PACHA makes no set

  @UC-20 @flow-E3
  Scenario: Sequences still waiting for the current model's results are named and left out on request
    Given the run that PACHA started after the import of the card "ST09_R3" is still classifying it
    And the 210 sequences of "ST09_R3" carry no stored result of "PACHA-Valle v3" yet, and no batch holds them
    And in 40 sequences of the card "ST09_R2" the detector "MegaDetector v6" found nothing at 0.2
    When the expert "Greta" asks for a set from "Monitoring 2025"
    Then PACHA says that 210 sequences carry no stored result and names their deployment, at the station "ST09", and the card "ST09_R3"
    And PACHA does not count the 40 sequences of "ST09_R2" among them
    When "Greta" asks for the ranking over the sequences with proposals
    Then PACHA shows that ranking without the 210 sequences of "ST09_R3"
    And PACHA ranks the 40 sequences of "ST09_R2" with the others

  @UC-20 @flow-E4
  Scenario: Sequences held by an open batch or by another released set are shown, and the expert says which to keep
    Given 12 of the 100 sequences proposed from the station "ST09" are in the batch "B26-0625-a71f", which the annotator "Selma" holds
    And 6 others are in the set that the expert "Henrik" released on Friday, which no coordinator has cut yet
    And "Nadia" is a coordinator
    When the expert "Greta" asks for a set of 100 sequences from "ST09"
    Then PACHA shows the 12 sequences with the batch "B26-0625-a71f"
    And PACHA shows the 6 sequences with the set that "Henrik" released
    When "Greta" keeps 4 of the 12, drops the other 8 and keeps the 6
    Then PACHA shows the set at 92 sequences, the 4 and the 6 among them
    When "Greta" releases the set
    Then PACHA keeps the set of 92 with its order
    When "Nadia" cuts the set that "Henrik" released, before the set of 92
    Then the batches cut from the set that "Henrik" released hold the 6 sequences
    When "Nadia" cuts the set of 92 while "Selma" still holds "B26-0625-a71f"
    Then no batch cut from the set of 92 holds the 4 sequences that "B26-0625-a71f" holds
    And the 4 sequences keep no rank from the set of 92
    And no batch cut from the set of 92 holds the 6 sequences
    Given the expert "Henrik" released on Friday a set from the station "ST10", which no coordinator has cut yet
    And the expert "Greta" later released a set from "ST10" that keeps 6 sequences of the set that "Henrik" released
    When "Nadia" cuts the set of "ST10" that "Greta" released, before the set of "ST10" that "Henrik" released
    Then the batches cut from the set of "ST10" that "Greta" released hold the 6 sequences
    When "Nadia" cuts the set of "ST10" that "Henrik" released
    Then no batch cut from the set of "ST10" that "Henrik" released holds the 6 sequences

  @UC-20 @flow-E6
  Scenario: Sequences with an unverified medium, withdrawn, or only in the bin are left out and counted by reason
    Given "Nadia" is a coordinator
    And three sequences of the card "ST09_R1" have a photo whose check failed on import
    And one sequence of "ST09" was withdrawn from annotation after its only photo was lost
    And two sequences of "ST09" hold only photos that "Nadia" sent to the bin
    When the expert "Greta" asks for a set from the station "ST09"
    Then PACHA leaves the six sequences out of the ranking
    And PACHA counts them by reason: 3 unverified, 1 withdrawn and 2 in the bin
    When "Nadia" has the three repaired through Import media
    And "Greta" asks for the next ranking
    Then the three repaired sequences enter the ranking
    And the two sequences in the bin stay out of it
    When "Nadia" restores the photos of the two sequences from the bin
    And "Greta" asks for the next ranking
    Then the two restored sequences enter the ranking

  @UC-20 @flow-E7
  Scenario: A size of 0 is refused, and a size above the sequences ranked proposes them all
    Given the station "ST09" holds 312 unannotated sequences that PACHA can rank
    When the expert "Greta" asks for a set of 0 sequences from "ST09"
    Then PACHA refuses the size and asks for another
    When "Greta" asks for a set of 500 sequences from "ST09"
    Then PACHA proposes all 312 and says that they are 312

  @UC-20 @flow-E8
  Scenario: A set with every sequence dropped is not released
    Given PACHA proposes to the expert "Greta" a set of 20 sequences from the station "ST09"
    When "Greta" drops all 20
    And "Greta" releases the set
    Then PACHA says that a set needs at least one sequence
    And PACHA releases nothing
    When "Greta" adds 5 sequences of a tapir from beyond the cut and releases the set
    Then PACHA keeps the set of 5
