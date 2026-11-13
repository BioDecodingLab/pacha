# Written from the expanded use case UC-26, one scenario per flow, because the scenarios
# of the use cases are the acceptance tests (D-1047). Every person, station, batch and
# model of the organisation is invented, and every number is the use case's own (D-1082),
# except in the second case of E6: the use case gives it no figures, so its model
# PACHA-Valle v5, its evaluation 17 and its time of 10:20 are invented.
Feature: Set the current model
  An expert makes a model current for its job: the detector, the species model or the
  model of another field. She also sets the detection threshold of each detector. PACHA
  runs the current models on every card right after its import, and annotators see their
  proposals. Each job has at most one current model, and the model that held the job
  before becomes Superseded.

  Background:
    Given Elisa Montero is an identified expert
    And PACHA-Valle v4 is Accepted on evaluation 12

  @UC-26 @flow-main
  Scenario: The expert makes an Accepted model the current species model
    Given PACHA-Valle v3 is the current species model
    And SpeciesNet v4 is an imported public model marked «sin probar»
    And on Elisa's laptop PACHA timed PACHA-Valle v3 at 32 minutes per 1,000 media and PACHA-Valle v4 at 47
    And at the unseen stations PACHA-Valle v4 names 15 fewer animals wrongly per 1,000 than PACHA-Valle v3
    And PACHA-Valle v4 names every species that PACHA-Valle v3 names
    When Elisa asks to choose the species model
    Then PACHA shows side by side PACHA-Valle v3 as the current model, PACHA-Valle v4 as Accepted, and SpeciesNet v4 marked «sin probar»
    And each model shows its minutes per 1,000 media and the errors of its job per 1,000 at the unseen stations
    And SpeciesNet v4 shows «sin probar» in place of its errors and its evaluation's measures, and still shows its minutes
    And PACHA names the trade-off: 15 fewer animals named wrongly for 15 more minutes per 1,000 media
    When Elisa selects PACHA-Valle v4
    Then PACHA lists no species that PACHA-Valle v3 proposes and PACHA-Valle v4 does not name
    When Elisa makes PACHA-Valle v4 current
    Then PACHA shows PACHA-Valle v4 as the current species model and PACHA-Valle v3 as Superseded
    And from now on PACHA runs PACHA-Valle v4 on every card right after its import
    And a sequence of an old card gets the proposals of PACHA-Valle v4 when a computer opens it
    And the old cards get them in bulk only when someone runs PACHA-Valle v4 over them

  @UC-26 @flow-V1
  Scenario: The expert reverts to a superseded model whose weights remain
    Given PACHA-Valle v4 is the current species model
    And PACHA-Valle v3 is Superseded and still has its weights
    And PACHA-Valle v3 names every species that PACHA-Valle v4 names
    When a week later Elisa finds that PACHA-Valle v4 names tapirs wrongly at night at the new station EST16
    And Elisa selects PACHA-Valle v3
    Then PACHA lists no species that PACHA-Valle v4 proposes and PACHA-Valle v3 does not name
    When Elisa makes PACHA-Valle v3 current again
    Then PACHA shows PACHA-Valle v3 as the current species model
    And PACHA-Valle v4 becomes Superseded and keeps its weights

  @UC-26 @flow-V2
  Scenario: The expert sets a comparison model beside the current species model
    Given Carla Solís is a coordinator who is also an expert
    And PACHA-Valle v3 is the current species model
    And PACHA-Valle v4 is the only Accepted model other than PACHA-Valle v3
    And PACHA-Valle v4 alone proposes, in a sequence at EST09 that nobody has answered, a species on the organisation's sensitive list
    When Carla asks to set the comparison model of the species model
    Then PACHA offers PACHA-Valle v4
    When Carla sets PACHA-Valle v4 as the comparison model
    Then PACHA shows PACHA-Valle v4 as the comparison model beside PACHA-Valle v3
    And PACHA runs PACHA-Valle v4 beside PACHA-Valle v3 on the sequences not yet complete and records its proposals as PACHA-Valle v4's
    And in batch EST26-0625-a71f the annotator Paula Ortiz sees one proposal naming both models where they agree, and both proposals where they disagree
    And where Paula accepts the proposal of PACHA-Valle v4, the field gets her 1.39 points as her own answer
    And where Paula answers another species, the proposal of PACHA-Valle v4 adds nothing to the field
    And PACHA protects station EST09 at once
    And no proposal of PACHA-Valle v3 is replaced, PACHA-Valle v3 stays the current species model, and no Final field reopens
    When a week later Carla makes PACHA-Valle v4 current
    Then PACHA-Valle v3 becomes Superseded, and the comparison slot is empty
    Given another organisation whose only Accepted model is its current species model
    When an expert of that organisation asks to set the comparison model
    Then PACHA says that no other Accepted model exists, and nothing changes

  @UC-26 @flow-V3
  Scenario: The expert sets the detection threshold of a detector
    Given MegaDetector v6 (MDV6-mit-yolov9-c) is the current detector at its default threshold of 0.2
    And at 0.2 the organisation's benchmark found that it missed 5 of 60 animal photos at night
    And of the sequences nobody has answered, 52 show «nothing found» at 0.2 and a detection at 0.15
    And a sequence nobody has answered at EST16 holds a box of score 0.17
    And one of the 52 sequences, at EST05, holds a person box of score 0.16
    And the annotator Paula Ortiz answered a sequence of batch EST26-0625-a71f, which is not yet complete, at 0.2
    When Elisa opens the choice of the detector, selects MegaDetector v6 and types 0.15
    Then PACHA shows at once, from the stored results and with no new run, that 52 sequences nobody has answered would move from «nothing found» to a detection
    And none would move the other way
    When Elisa confirms 0.15
    Then PACHA records 0.15 as the threshold of MegaDetector v6, with her name and 3 November 2026
    And the annotator Iván, opening the sequence at EST16, sees the box of score 0.17 that 0.2 hid, with its track and the current species model's proposal for it
    And the sequence at EST05 shows its person box of score 0.16, and PACHA marks that photo not public
    And the sequence of batch EST26-0625-a71f keeps the boxes it was first answered on, at 0.2, until it is complete
    And MegaDetector v6 stays the current detector, the current species model does not change, and no other detector's threshold changes
    Given a photo at EST02 whose person box scored 0.25 carries the mark not public
    When Elisa raises the threshold to 0.3 and confirms
    Then the photo at EST02 keeps its mark not public until a coordinator signs its lift
    Given MegaDetector v6 large is not yet current and has a stored result on 140 sequences nobody has answered
    When Elisa selects MegaDetector v6 large and types a threshold
    Then PACHA counts only those 140 sequences and says so

  @UC-26 @flow-E1
  Scenario: The model is neither Accepted, nor Superseded with its weights, nor an untested imported public model
    Given PACHA-Valle v4 is the current species model
    And PACHA-Valle v4b is Registered, was never evaluated and is not an imported public model
    When the expert Nora tries to make PACHA-Valle v4b current
    Then PACHA says that PACHA-Valle v4b is Registered
    And PACHA says that only an imported public model may become current before an evaluation
    And PACHA-Valle v4 stays the current species model
    And the use case fails

  @UC-26 @flow-E2
  Scenario: The current model changed meanwhile
    Given PACHA-Valle v3 is the current species model
    And SpeciesNet v4 is an imported public model marked «sin probar»
    And Elisa reads the comparison, which lists 1 species that PACHA-Valle v3 proposes and SpeciesNet v4 does not name
    When the expert Nora makes PACHA-Valle v4 current on her own laptop at 10:12
    And Elisa asks to make SpeciesNet v4 current
    Then PACHA shows that PACHA-Valle v4 is now current, set by Nora at 10:12
    And PACHA shows the comparison again
    When Elisa selects SpeciesNet v4 again
    Then PACHA lists the 2 species that PACHA-Valle v4 proposes and SpeciesNet v4 does not name
    And until Elisa chooses again, PACHA-Valle v4 stays the current species model and SpeciesNet v4 does not become current

  @UC-26 @flow-E3
  Scenario: The model proposes a value the organisation retired
    Given PACHA-Valle v3 is the current species model
    And the organisation retired the value «Zorro» from the species list in favour of «Lobo de páramo»
    And PACHA-Valle v4 still proposes «Zorro»
    When Elisa makes PACHA-Valle v4 current
    Then PACHA warns that its proposals of «Zorro» will show as retired
    When Elisa declines
    Then PACHA-Valle v3 stays the current species model, and Elisa chooses again among the models
    When Elisa makes PACHA-Valle v4 current again and confirms
    Then PACHA shows PACHA-Valle v4 as the current species model and PACHA-Valle v3 as the one it superseded

  @UC-26 @flow-E4
  Scenario: Some models have not been timed on this computer
    Given PACHA-Valle v3 is the current species model
    And Elisa uses a laptop the organisation gave her this week
    And SpeciesNet v4 is an imported public model marked «sin probar»
    When Elisa asks to choose the species model
    Then PACHA shows PACHA-Valle v3, PACHA-Valle v4 and SpeciesNet v4 marked not timed on this computer
    And PACHA says that timing them on the fixed set of the organisation's media takes about 9 minutes
    When Elisa asks PACHA to time them
    Then the comparison reads 32, 47 and 61 minutes per 1,000 media

  @UC-26 @flow-E5
  Scenario: The current species model was never evaluated on the new detector's boxes
    Given PACHA-Valle v4 is the current species model and reads the boxes of MegaDetector v6, the current detector
    And PACHA-Valle v4 was never evaluated on the boxes of MegaDetector v6 large
    When Elisa tries to make MegaDetector v6 large the current detector
    Then PACHA warns that PACHA-Valle v4 reads the boxes of MegaDetector v6 and was never evaluated on those of MegaDetector v6 large
    When Elisa keeps the pair
    Then MegaDetector v6 stays the current detector
    And the use case fails
    When the expert Nora has PACHA-Valle v4 evaluated on the boxes of MegaDetector v6 large
    And Elisa tries again to make MegaDetector v6 large the current detector
    Then PACHA gives no warning
    And PACHA shows MegaDetector v6 large as the current detector

  @UC-26 @flow-E6
  Scenario: The comparison model or the detector's threshold changed meanwhile
    Given the expert Nora has had the choice of the detector open since 9:45
    When Elisa opens the choice of the detector at 9:50
    Then PACHA tells her that Nora has the same choice open since 9:45
    When Elisa selects MegaDetector v6, at 0.2, and types 0.15
    Then the preview shows 52 sequences moving to a detection
    When Nora records 0.18 on her own laptop at 9:58
    And Elisa confirms 0.15
    Then PACHA shows that Nora set 0.18 at 9:58
    And PACHA shows the preview again from 0.18
    And the preview shows that 21 sequences nobody has answered would move from «nothing found» to a detection at 0.15, and none the other way
    And the threshold of MegaDetector v6 stays 0.18 until Elisa confirms again
    When Elisa confirms 0.15 again
    Then PACHA records 0.15 as the threshold of MegaDetector v6
    Given PACHA-Valle v3 is the current species model, with no comparison model set
    And PACHA-Valle v5 is Accepted on evaluation 17
    When Elisa asks to set the comparison model of the species model
    Then PACHA offers PACHA-Valle v4 and PACHA-Valle v5
    When Nora sets PACHA-Valle v5 as the comparison model on her own laptop at 10:20, while Elisa is choosing one
    And Elisa sets PACHA-Valle v4 as the comparison model
    Then PACHA shows that Nora set PACHA-Valle v5 as the comparison model at 10:20
    And PACHA offers again PACHA-Valle v4 and PACHA-Valle v5, so that Elisa chooses from what is true now
    And PACHA-Valle v5 stays the comparison model until Elisa chooses again
    When Elisa sets PACHA-Valle v4 as the comparison model again
    Then PACHA shows PACHA-Valle v4 as the comparison model beside PACHA-Valle v3, in place of PACHA-Valle v5

  @UC-26 @flow-E7
  Scenario: The threshold lies below the lowest score the stored results keep, or above 1
    Given MegaDetector v6 is the current detector at 0.2
    And each stored detector result keeps every box down to the lowest score of 0.05
    When Elisa selects MegaDetector v6 and types 0.02
    Then PACHA refuses 0.02 and says that the stored results keep boxes only down to 0.05, so a lower threshold could be neither previewed nor shown
    When Elisa types 1.5
    Then PACHA refuses 1.5 as above 1
    When Elisa types 0.15
    Then PACHA shows the preview for 0.15
    And the threshold of MegaDetector v6 stays 0.2 until Elisa confirms
