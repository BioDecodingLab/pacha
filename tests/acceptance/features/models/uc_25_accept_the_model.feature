# Written from the expanded use case UC-25, one scenario per flow, because the scenarios
# of the use cases are the acceptance tests (D-1047). Every person, station, model and
# dataset version is invented, and every number is the use case's own (D-1082), except in
# the second case of the main flow: the use case gives it no figures, so it takes the
# invented PACHA-Valle v5 and evaluation 17, the threshold of 0.55 of the first case and
# the 73 tracks of E5 with their low end of 0.950.
Feature: Accept the model
  An expert accepts a model that passed her review and fixes its confidence threshold,
  or rejects it. The coordinator sets the targets the model is judged on. An Accepted
  model records its version, each category's threshold, the evaluation it rests on with
  its metrics, the categories it automates, the targets in force and the expert who
  accepted it.

  Background:
    Given Elisa Montero is an identified expert
    And in the dataset version valle-2026-v1 the validation stations of group 2 are EST01, EST07, ALT03 and ALT04
    And the test stations of group 1 are EST04, EST09, ALT02 and ALT06

  @UC-25 @flow-main
  Scenario: The expert accepts a model with the recommended thresholds
    Given PACHA-Valle v4 is Registered, with evaluation 12 on valle-2026-v1
    And Elisa reviewed evaluation 12 as worth accepting
    And PACHA-Valle v3 was the species model in use when evaluation 12 began
    And none of the test tracks of evaluation 12 has a label that differs today
    When Elisa selects PACHA-Valle v4 with evaluation 12
    Then PACHA shows that it fitted the calibration and picked each threshold on EST01, EST07, ALT03 and ALT04
    And PACHA recommends 0.55 for the mountain tapir
    And a test track whose crops average 0.71 for the tapir, its highest, counts as called tapir at 0.55
    And at the test stations 0.55 gives the tapir a precision of 0.97, 60 of the 62 tracks called tapir
    And 0.55 gives the tapir a recall of 0.86, 60 of its 70 test tracks
    And PACHA judges the F1 drop against PACHA-Valle v3 for the tapir, with 70 test tracks, and the Andean bear, with 58
    And the tapir's F1 is 0.91 with v4 and 0.89 with v3, and its drop runs from −0.06 to 0.02, wholly under 0.05, so it passes
    And the Andean bear's F1 is 0.80 with v4 and 0.83 with v3, and its drop runs from −0.02 to 0.09, across 0.05, so it reads «sin evidencia suficiente»
    And the other seven categories, such as the puma with 16 test tracks, have fewer than 55 and are listed apart as «muy pocos datos»
    And their F1 does not change the recommended verdict
    And the calibration error is 0.03, with a range from 0.01 to 0.04, so it passes
    And PACHA recommends «No hay evidencia suficiente», naming the Andean bear's F1 drop
    And PACHA says that none of the evaluation's test tracks differs today
    And the tapir's precision is not proven, since 60 right of 62 give a low end of 0.89, under 0.95
    And PACHA says that proving it needs about 73 tracks called tapir, all of them right
    And the tapir stays a suggestion for annotators, as every category of this evaluation does
    When Elisa keeps the recommended thresholds and accepts the model
    Then PACHA shows PACHA-Valle v4 Accepted, with its thresholds, its metrics, no category automated and her name
    And the figures of evaluation 12 and its recommended verdict do not change
    When an expert makes PACHA-Valle v4 current
    Then a tapir proposal at 0.92 shows to annotators, and one at 0.40 does not
    Given PACHA-Valle v5 is Registered, with evaluation 17 on valle-2026-v1 reviewed as worth accepting
    And PACHA-Valle v4 was the species model in use when evaluation 17 began
    And in evaluation 17 PACHA picked 0.55 for the tapir on the validation stations
    And at the test stations 0.55 gives 73 tracks called tapir, all of them right, a low end of 0.950
    When Elisa selects PACHA-Valle v5 with evaluation 17
    Then PACHA says that the tapir's precision is proven at 0.55
    When Elisa moves the tapir's threshold to 0.60 and accepts the model
    Then PACHA shows PACHA-Valle v5 Accepted, with 0.60 as the tapir's threshold and her name
    And the tapir is not among the categories that PACHA-Valle v5 automates
    And the tapir stays a suggestion for annotators at 0.60, even with its precision proven

  @UC-25 @flow-V1
  Scenario: The expert does not trust the model and rejects it
    Given PACHA-Valle v4b, trained from scratch in run 17, has one evaluation, number 9, which failed
    And the validation F1 of PACHA-Valle v4b is 0.66 for the puma and 0.71 for Leopardus, against 0.79 and 0.84 for PACHA-Valle v4
    And the weights of PACHA-Valle v4b take about 81 MB
    When Elisa rejects PACHA-Valle v4b with these reasons, without waiting for another evaluation
    Then PACHA shows PACHA-Valle v4b Rejected
    And its record stays
    And its weights, about 81 MB, may now be deleted

  @UC-25 @flow-V2
  Scenario: The expert sets one threshold for every category
    Given PACHA-Valle v4 is Registered, with evaluation 12 reviewed as worth accepting
    And PACHA-Valle v4 names nine categories
    When Elisa sets 0.60 for every one of the nine categories
    Then PACHA shows the precision and recall that 0.60 gives each category at the test stations
    When Elisa accepts PACHA-Valle v4 on evaluation 12 with that threshold for all
    Then PACHA shows PACHA-Valle v4 Accepted, with 0.60 as the threshold of every category, its metrics and her name
    And no category is automated, and every one stays a suggestion for annotators

  @UC-25 @flow-V3
  Scenario: The model has several reviewed evaluations
    Given PACHA-Valle v4 has two reviewed evaluations: 12 on valle-2026-v1 and 16 on valle-2026-v2
    And valle-2026-v2 adds station EST16
    And each evaluation was reviewed as worth accepting
    When Elisa selects PACHA-Valle v4
    Then PACHA lists both evaluations with their verdicts
    When Elisa names evaluation 16
    Then the figures of evaluation 16 become the model's
    And Trigger retraining takes each category's expected correction rate from them
    And for the tapir a precision of 0.96 gives an expected correction rate of 4%

  @UC-25 @flow-V4
  Scenario: The expert leaves the decision for later
    Given PACHA-Valle v4 is Registered
    And the puma's recall is 0.44, 7 of its 16 test tracks
    When Elisa reads the thresholds and targets of PACHA-Valle v4
    And Elisa leaves without accepting or rejecting, so that the coordinator Carla Solís sees the puma's recall first
    Then PACHA-Valle v4 stays Registered

  @UC-25 @flow-V5
  Scenario: The coordinator changes the acceptance targets
    Given Carla Solís is an identified coordinator
    And the calibration error target is 0.05
    And evaluation 12's calibration error is 0.03, with a range from 0.01 to 0.04, judged at 0.05
    When Carla opens the acceptance targets in the organisation's settings
    Then PACHA shows each target with its default, and the ghosts target is not among them
    When Carla sets the calibration error target to 0.08
    Then PACHA shows version 2 of the targets, signed and dated by Carla, with the 0.05 it replaced
    And evaluation 12 keeps the verdict it was judged on at 0.05
    When Elisa later opens PACHA-Valle v4 to accept it on evaluation 12
    Then PACHA shows the recommended verdict as judged at 0.05
    And PACHA names the calibration error target as changed since, to 0.08
    When Elisa accepts PACHA-Valle v4
    Then the acceptance records 0.08 as in force
    And the acceptance is Elisa's, and the change of the target is Carla's

  @UC-25 @flow-V6
  Scenario: An expert raises the minimum of test tracks for a harder species
    Given the expert Nora finds the Andean bear hard to tell at night
    And in evaluation 12, already run, the Andean bear was judged with 58 test tracks
    When Nora opens the minimum of test tracks for the F1 drop in the organisation's settings
    Then PACHA shows the minimum with its default of 55
    When Nora raises the Andean bear's minimum from 55 to 80 test tracks
    Then PACHA shows the bear's minimum of 80, signed and dated by Nora, with the 55 it replaced
    And every other species keeps 55
    And evaluation 12 keeps the F1 test it was judged on, in which the bear was judged
    When evaluation 16 runs later with 70 test tracks of the Andean bear
    Then the bear is listed apart as «muy pocos datos» in evaluation 16
    When Elisa accepts PACHA-Valle v4 on evaluation 12
    Then the acceptance records 80 for the Andean bear as in force

  @UC-25 @flow-V7
  Scenario: An expert withdraws a category's automation from an Accepted model
    Given PACHA-Valle v4 is Accepted, with the mountain tapir automated at a threshold of 0.55
    And PACHA told Elisa that the tapir's precision in PACHA-Valle v4 is no longer proven
    When on 14 March Elisa opens PACHA-Valle v4 and withdraws the tapir's automation, with the reason that one test track was corrected to Andean bear
    Then PACHA shows the tapir as a suggestion for annotators, signed and dated by Elisa
    And from then on, at «Solo modelos», the tapir's labels are listed apart for a person
    And PACHA-Valle v4 stays Accepted
    And the tapir keeps its threshold of 0.55, and no other category changes

  @UC-25 @flow-V8
  Scenario: The model is an imported public model already in use, marked «sin probar»
    Given SpeciesNet v4, imported from its public source, is the species model in use, marked «sin probar»
    And annotators see its suggestions at the organisation's default threshold of 0.50
    And the ML practitioner Bruno ran evaluation 19 of SpeciesNet v4 on valle-2026-v1
    And Elisa reviewed evaluation 19 as worth accepting
    When Elisa selects SpeciesNet v4 to accept it
    Then PACHA recommends 0.60 for the tapir, picked on the validation stations
    When Elisa accepts SpeciesNet v4
    Then PACHA records her acceptance
    And SpeciesNet v4 stays the species model in use and never goes back to Registered
    And tapir suggestions now show from 0.60 instead of 0.50
    And the mark «sin probar» shows the result of evaluation 19

  @UC-25 @flow-E1
  Scenario: No reviewed evaluation is worth accepting
    Given PACHA-Valle v4b is Registered
    And its only evaluation, number 9, failed before it finished
    When Elisa selects PACHA-Valle v4b to accept it
    Then PACHA says that no reviewed evaluation is worth accepting and names evaluation 9 as failed
    And PACHA accepts nothing, and PACHA-Valle v4b stays Registered
    And Elisa may still reject the model
    And the use case fails

  @UC-25 @flow-E2
  Scenario: A category has no test animal at the test stations, so its threshold cannot be checked
    Given the Andean guan has no test animal at EST04, EST09, ALT02 or ALT06
    And the Andean guan appears only at EST07 and EST08, and EST07 is a validation station
    When Elisa selects PACHA-Valle v4 with evaluation 12
    Then PACHA names the Andean guan
    And PACHA proposes the threshold the validation stations give, 0.80, marked «sin comprobar»
    When Elisa keeps 0.80 and accepts the model
    Then the guan is not automated, and no analysis counts its labels by themselves
    And in Trigger retraining the guan's alert line is the flat 15%, marked «sin comprobar»
    When an expert makes the model current
    Then a guan proposal at 0.86 shows to annotators, and one at 0.62 does not

  @UC-25 @flow-E3
  Scenario: Another expert accepted or rejected the model meanwhile
    Given Carla Solís is a coordinator who is also an expert
    And Carla opened PACHA-Valle v4 to decide on it at 10:55
    When Elisa opens PACHA-Valle v4 at 10:58
    Then PACHA tells her «Carla Solís lo está decidiendo desde las 10:55»
    And nothing is blocked
    When Carla's acceptance reaches the cloud store at 11:02 and Elisa's at 11:05
    Then PACHA shows PACHA-Valle v4 Accepted by Carla at 11:02, with Carla's thresholds
    And Elisa's act stays in the history, marked not counted
    And the use case fails

  @UC-25 @flow-E4
  Scenario: The model was trained on a version saved without a fair split
    Given the ML practitioner Bruno trained a first model on piloto-2023-v1, the version of the 2023 pilot survey
    And the four stations of piloto-2023-v1 were too few to hold any back, so the version was saved without a fair split
    When Elisa selects that model to accept it
    Then PACHA names piloto-2023-v1 and says that it holds back no station
    And PACHA says that the model has no test at a new place and can never be accepted
    And Elisa may still reject the model
    And the use case fails

  @UC-25 @flow-E5
  Scenario: A label at the test stations changed after the model was accepted
    Given Elisa accepted PACHA-Valle v4 on evaluation 14, and the mountain tapir became automated
    And evaluation 14 had 73 tracks called tapir, all of them right, a low end of 0.950
    And the field of one of those tracks, at ALT06, became Final as tapir from the answers of the annotators Paula Ortiz, Hugo and Iván
    When in March the expert Nora corrects that track to Andean bear, which reopens its field for the other experts
    Then PACHA scores evaluation 14 again from the predictions it keeps and leaves the reopened track out
    And PACHA shows 72 of 72, a low end of 0.949, beside the original figures
    And PACHA tells Elisa that the tapir's precision is no longer proven, giving the low end before and after
    When Carla Solís and Elisa, both experts, agree with Nora, and the field becomes Final as Andean bear
    Then PACHA scores again and shows 72 right of 73, a low end of 0.926
    And the tapir stays automated until an expert withdraws its automation
    And the original figures stay
    Given Elisa's expert role has ended
    And the field of that track at ALT06 is Final as tapir, and evaluation 14 shows 73 tracks called tapir, all of them right, a low end of 0.950
    When Nora corrects that track to Andean bear
    Then PACHA tells every expert of the organisation, in place of Elisa, that the tapir's precision is no longer proven, giving the low end before and after

  @UC-25 @flow-E6
  Scenario: Another model was put in use for the job after the evaluation began
    Given evaluation 12 of PACHA-Valle v4 began on 10 March and compared it with PACHA-Valle v3, the species model then in use
    And on 12 March the expert Nora put PACHA-Valle v3b in use for the species
    When Elisa selects PACHA-Valle v4 to accept it on evaluation 12
    Then PACHA warns that PACHA-Valle v3b was put in use after the evaluation began
    And PACHA says that the F1 drop is measured against PACHA-Valle v3, the model the evaluation compared with
    When Elisa goes on with the acceptance
    Then PACHA shows PACHA-Valle v4 Accepted

  @UC-25 @flow-E7
  Scenario: A category has test animals at the test stations and none at the validation stations
    Given the Andean fox has 9 test tracks at EST04 and ALT02, of group 1
    And the Andean fox has none at EST01, EST07, ALT03 or ALT04, of group 2
    When Elisa selects PACHA-Valle v4 with evaluation 12
    Then PACHA names the Andean fox and proposes no threshold for it
    When Elisa sets 0.70 by hand for the fox
    Then PACHA shows that 0.70 finds 7 of the 9 test tracks
    When Elisa accepts PACHA-Valle v4
    Then the fox is not automated, whatever its figures
    When an expert makes the model current
    Then a fox proposal at 0.75 shows to annotators, and one at 0.60 does not

  @UC-25 @flow-E8
  Scenario: The F1 drop has no model in use to compare with, or no figures from it
    Given the ML practitioner Bruno trained PACHA-Valle v1, the organisation's first species model, while no species model was in use
    And Bruno ran evaluation 3 of PACHA-Valle v1
    When Elisa opens PACHA-Valle v1 to accept it
    Then PACHA says that the F1 drop does not apply
    And the recommended verdict rests on the calibration error, 0.03, with a range from 0.02 to 0.04, which passes
    Given evaluation 18 of PACHA-Valle v5 recorded PACHA-Valle v4 as the species model in use
    And PACHA-Valle v4 has no evaluation on valle-2026-v2, since Bruno declined the offer to evaluate it there
    When Elisa opens PACHA-Valle v5 to accept it
    Then the F1 drop reads «sin evidencia suficiente», naming PACHA-Valle v4
    And the recommended verdict reads «No hay evidencia suficiente»
    And in neither case does PACHA judge the F1 drop against another model
