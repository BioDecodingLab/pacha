Feature: UC-47 Calibrate the consensus rule
  A coordinator updates the consensus rule with what the expert-confirmed fields teach:
  each person's reliability, box weight and behaviour-span weight, each model's precision,
  and an audit of the rule's results. Nothing changes until a coordinator accepts the calibration,
  and an accepted calibration judges every field again.
  Every person, organisation, station and figure named here is invented.

  @UC-47 @flow-main
  Scenario: A coordinator calibrates the consensus rule and accepts the new values
    Given the organisation «Fundación Páramo Vivo» uses calibration cal-3
    And Valeria Montes is a coordinator and an expert
    And experts have checked 25 answers of Martín, an annotator, on medium mammals: 9 of the 10 drawn at random were right, and 11 of the 15 that reached them by escalation
    And Martín worked 400 easy fields and 40 hard ones on medium mammals
    And the annotators' averages in the organisation are 0.81 on easy fields and 0.70 on hard ones
    And one wrong answer of Martín named a puma on a sequence Final as white-tailed deer
    And a blank of Martín, which names no group, stands on a sequence Final as white-tailed deer
    And on the life stage, 11 of the 18 answers of Martín drawn at random and 4 of the 8 escalated ones were right, over 149 easy fields and 15 hard ones
    And Felipe Guzmán, an annotator, agrees with the experts on 39 of 40 checked answers, while the other annotators agree on 70% to 85% of theirs
    And Beatriz Lozano, an expert, misses each side of a box by 3% of its size on average, and Lorena Castillo, an annotator, by 9%
    And the threshold in force for MegaDetector v6 is the default 0.2
    When Valeria Montes asks to calibrate the consensus rule on 19 October 2026
    Then PACHA keeps two scores for Martín on medium mammals and pulls each toward the annotators' average for its kind of field with the strength of 20 imaginary answers (K = 20)
    And Martín would count at 0.83 on medium mammals, the two scores mixed by 400 easy fields and 40 hard ones
    And the wrong answer naming a puma counts in the puma's group, never in the deer's
    And the blank counts in the deer's group
    And Martín would count at 0.71 on the life stage
    And PACHA flags Felipe Guzmán beside the number of Felipe Guzmán, since the share of Felipe Guzmán exceeds the other annotators' by more than chance explains at 5%
    And the flag weighs nothing in the vote
    And PACHA holds the miss of Beatriz Lozano at the experts' own 3.3%, so the boxes of Beatriz Lozano weigh 30 and those of Lorena Castillo weigh 11
    And PACHA measures the precision of MegaDetector v6 from its proposals at the threshold of 0.2, never from an annotator's second look at a lower threshold
    And that precision weighs no vote
    And the detector's «nothing found» vote on blanks stays 1.39 points
    And the audit names three fields above its line, among them EST04_R2-0107, Final as cervicabra, where MACE and the hierarchical Dawid–Skene model find white-tailed deer 81% and 77% likely, above the audit line of 70%
    And PACHA records the three fields so that they never reach the review batches of Valeria Montes
    And PACHA shows that one field would become Final and one would stop being Final
    And the count of EST13_R1-0022, Final at 1 with Martín, Alicia and Bruno S., annotators, would be only 92.5% sure once the late answer of 2 by Lorena Castillo counts
    When Valeria Montes accepts the new values
    Then PACHA saves calibration cal-4, signed by Valeria Montes, naming cal-3 and the version of the rule it was computed under
    And PACHA saves the flag of Felipe Guzmán in a separate signed record in the coordinators' folder, which no annotator's computer receives
    And PACHA judges every field again
    And the count of EST07_R1-0208 becomes Final, 99.0% sure
    And the count of EST13_R1-0022 goes back for more answers and shows what it still needs
    And the three fields above the audit's line go to Irene Vásquez and Beatriz Lozano, experts
    And PACHA tells Martín, Alicia, Bruno S., Lorena Castillo and every coordinator, so that they check their counts

  @UC-47 @flow-V1
  Scenario: The Clock starts the calibration on the schedule
    Given Valeria Montes, a coordinator, set the Clock to calibrate every Monday at 06:00
    And Teresa Ortega is the organisation's second coordinator
    And every coordinator's computer is off at 06:00 on Monday 19 October 2026
    When Valeria Montes turns on the laptop of Valeria Montes at 09:30, the first coordinator's computer to synchronise after 06:00
    Then the laptop of Valeria Montes computes the new values and the audit
    And PACHA tells every coordinator that a calibration awaits
    And nothing is saved
    And the notice reaches the laptop of Teresa Ortega with no values
    Given fifteen expert-confirmed fields arrive after 09:30
    When Valeria Montes asks to calibrate at 10:15
    Then PACHA computes the calibration again first, because fifteen expert-confirmed fields arrived since 09:30
    And PACHA then shows what it computed

  @UC-47 @flow-V2
  Scenario: The coordinator asks for the validation report before accepting
    Given Valeria Montes, a coordinator and an expert, reviews a calibration
    And experts checked 412 sequences at random
    And the organisation's three experts, Valeria Montes, Irene Vásquez and Beatriz Lozano, answered the same 100 sequences blind
    When Valeria Montes asks for the validation report
    Then PACHA replays the 412 sequences, deciding each field under the version of the rule now in force and only with what PACHA knew when that field became Final
    And the rule in use is right on 96.8% of the sequences, with a 95% interval from 95.1% to 98.5% from resampling the sequences
    And plain majority is right on 91.3%, MACE on 96.1% and the hierarchical Dawid–Skene model on 97.1%
    And the rule misses 3 animals where plain majority misses 11
    And the fields the rule declares 95% sure are right 96% of the time
    And month by month, the rule's accuracy goes from 96.1% in August to 97.4% in October
    And each expert agrees with the other two where those two agree: Valeria Montes on 92 of 93, Irene Vásquez on 92 of 94 and Beatriz Lozano on 92 of 97
    And of the 412 sequences, 268 hold an animal by the experts' answers
    And at its threshold in force, 0.2, the detector found nothing in 2 of the 181 by day and in 4 of the 87 at night
    And the detector's fixed vote stays at 1.39 points
    And the report says that 6 more fields would have gone to the experts had the strict rule of a sensitive species applied whenever any current answer names one
    And PACHA marks the report as resting on fewer than the 1,000 sequences that validating the rule needs
    And Valeria Montes returns to the choice to accept the new values

  @UC-47 @flow-V3
  Scenario: The coordinator keeps the values in use
    Given the values in use are calibration cal-3 of 1 October 2026
    And Bruno S., an annotator, would fall on medium mammals from 0.78 to 0.69 on only 27 checked answers: 11 of the 19 drawn at random were right and 3 of the 8 escalated ones
    And Bruno S. worked 149 easy fields and 18 hard ones
    And PACHA pulls the two scores of Bruno S. toward the annotators' averages of 0.81 and 0.70 with the strength of 20 answers (K = 20), and they mix to 0.69
    And the audit names three fields above its line
    And the calibration flags Felipe Guzmán, an annotator
    When Valeria Montes, a coordinator, declines the new values
    Then no calibration is saved
    And cal-3 stays in use
    And the three fields named by the audit go to the review queue through a signed record of the audit that every computer receives
    And Felipe Guzmán stays flagged for the coordinators in a signed record in the coordinators' folder

  @UC-47 @flow-V4
  Scenario: The coordinator sets when the Clock calibrates
    Given the Clock is off, as it is by default
    When Valeria Montes, a coordinator, turns on the Clock and sets it to calibrate every Monday at 06:00
    Then PACHA shows the schedule in force, signed by Valeria Montes
    And what the Clock computes waits until a coordinator accepts it

  @UC-47 @flow-V5
  Scenario: The coordinator returns to an earlier calibration
    Given calibration cal-4, accepted on 19 October 2026, lowered Lorena Castillo, an annotator, on birds from 0.80 to 0.74
    And cal-3 of 1 October holds the earlier values
    When Valeria Montes, a coordinator, asks on 26 October to return to cal-3
    Then PACHA warns before it acts
    And the warning says that Lorena Castillo would go back to 0.80 on birds, and names the other people whose reliabilities, box weights and behaviour-span weights change
    And the warning says that one field would stop being Final, the count of EST07_R1-0208, which with the numbers of cal-3 would need one more answer, and that no field would become Final
    And the confirming button sits away from where the main button usually is
    When Valeria Montes confirms
    Then PACHA saves cal-5, a new record with the values of cal-3, signed by Valeria Montes
    And cal-4 stays in the history unchanged
    And PACHA judges every field again and sends the count of EST07_R1-0208 back for more answers
    And PACHA tells the annotators who counted EST07_R1-0208 and every coordinator, so that they check their counts
    And the field shows that it needs one more answer
    And every answer already on the field still counts
    And nothing goes to the review queue, since the return carries no audit

  @UC-47 @flow-V6
  Scenario: The coordinator sets how experts check the same sequences
    Given Valeria Montes is a coordinator and an expert
    When Valeria Montes keeps the defaults: all active experts check the same 100 sequences at the start, once 100 Final sequences exist, and whenever an expert joins or leaves
    Then PACHA says that 100 sequences measure an experts' error near 5% to within about 4 points, while about 460 would give 2
    And PACHA shows the setting in force, signed by Valeria Montes
    Given Valeria Montes opened as coordinator the answers of a Final field in each of 12 sequences
    When Beatriz Lozano joins as an expert
    Then PACHA draws 100 sequences at random, leaving out the 12 with a Final field whose answers Valeria Montes opened as coordinator
    And PACHA places their Final fields in a review batch for each of the organisation's three experts, Valeria Montes, Irene Vásquez and Beatriz Lozano, with the reason «Comprobación al azar»
    And no expert sees the others' answers
    And the validation report compares each expert with the answer of the other two, beside the rule's accuracy
    And the 100 sequences count among the random checks, each annotator's answer on them once

  @UC-47 @flow-E1
  Scenario: No expert has confirmed an answer yet
    Given no expert has confirmed an answer of the organisation yet
    When Valeria Montes, a coordinator, asks to calibrate on 12 January 2026, at the start of «Muestreo 2026»
    Then PACHA says that the calibration has nothing to learn
    And PACHA keeps the values in use
    And from the first confirmed answer, each number starts to move toward its person's record

  @UC-47 @flow-E2
  Scenario: Another coordinator's calibration replaced the same one first
    Given Valeria Montes opened at 10:43 a calibration that replaces cal-3
    And Teresa Ortega, the organisation's second coordinator, saves calibration cal-4 on the laptop of Teresa Ortega at 10:46, also replacing cal-3
    And the computer of Valeria Montes has not received cal-4
    When Valeria Montes accepts the opened values at 10:50
    And both calibrations reach the cloud, cal-4 first
    Then cal-4 counts
    And the calibration of Valeria Montes stays in the history marked not counted
    And PACHA tells Valeria Montes and shows cal-4, whose values Valeria Montes reviews again
    And the computer of Valeria Montes judges every field again under cal-4
    And the count of EST09_R1-0311, which the calibration of Valeria Montes had sent back for more answers, is Final again
    And PACHA tells Samuel, an annotator whom that calibration had told to check a count, that the calibration did not count
    And the two disagreements of its audit stay in the review queue

  @UC-47 @flow-E3
  Scenario: The consensus rule changes while the coordinator reviews the calibration
    Given Valeria Montes, a coordinator, reviews a calibration computed under version 7 of the rule
    When Teresa Ortega saves at 10:50 version 8 of the rule, which sends a field to the experts after six answers instead of five
    Then PACHA says that Teresa Ortega changed the rule at 10:50
    And PACHA computes again under version 8 the people's numbers, the fields that would become or stop being Final, and the audit
    And PACHA shows the result before Valeria Montes accepts

  @UC-47 @flow-E4
  Scenario: A learned value falls outside its role's range
    Given other experts, answering the same fields blind, have checked 400 answers of Irene Vásquez, an expert, and all 400 were right
    When Valeria Montes, a coordinator, asks to calibrate
    Then the number of Irene Vásquez would reach 0.999
    And PACHA holds it at 0.995, the highest value for an expert
    And PACHA marks it «en el tope» in the table
    And the range stays 0.51 to 0.99 for an annotator and 0.51 to 0.995 for an expert or a specialist

  @UC-47 @flow-E5
  Scenario: Answers arrived or changed since the values were computed
    Given the Clock computed a calibration at 06:00 on Monday 12 October 2026 on the laptop of Valeria Montes, the first coordinator's computer to synchronise after 06:00
    And by 09:30 fifteen expert-confirmed fields have arrived, an expert has corrected one Final field (UC-18), and annotators have sent 40 answers on fields not yet Final
    When Valeria Montes asks to calibrate at 09:30
    Then PACHA computes again the values, the fields that would become or stop being Final, and the audit, and shows them
    And PACHA says that since 06:00 fifteen expert-confirmed fields arrived, one changed and 40 other answers arrived
    When 3 more answers arrive at 09:40, before Valeria Montes accepts
    Then PACHA computes everything again and says so before Valeria Montes can accept

  @UC-47 @flow-E6
  Scenario: Another coordinator's calibration reaches the computer during the review
    Given Valeria Montes opens at 10:43 a calibration that replaces cal-3
    And Teresa Ortega saves at 10:46 calibration cal-4, which also replaces cal-3
    When cal-4 reaches the computer of Valeria Montes at 10:48, before Valeria Montes accepts
    Then PACHA shows cal-4, saved by Teresa Ortega at 10:46
    And PACHA asks Valeria Montes to review the values again
    And nothing of Valeria Montes is saved

  @UC-47 @flow-E7
  Scenario: A new version of the rule reaches the cloud before the calibration
    Given Teresa Ortega saves version 8 of the rule at 10:49, and the cloud stamps it at 10:50:05
    And Valeria Montes accepts at 10:50 a calibration computed under version 7, before version 8 reaches the laptop of Valeria Montes
    When the cloud stamps the calibration of Valeria Montes at 10:50:20
    Then the calibration of Valeria Montes stays in the history marked not counted
    And PACHA tells Valeria Montes that Teresa Ortega changed the rule at 10:49
    And PACHA judges every field again under version 8 and cal-3
    And PACHA computes the values, the fields that would become or stop being Final and the audit again under version 8, for Valeria Montes to review
