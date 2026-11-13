# Written from the expanded use case UC-23, one scenario per flow, because the scenarios
# of the use cases are the acceptance tests (D-1047). Every person, station, card, model
# and survey is invented, and every number is the use case's own (D-1082).
Feature: Compute detection rates
  An expert reads the detection rate of each species in a survey, also called the relative
  abundance index. The rate is pooled over the survey, and its interval resamples the
  survey's stations. The rate describes abundance and never estimates it. PACHA records
  nothing, and an exported report is two files, a PDF and a spreadsheet, that never change.

  Background:
    Given Elisa Montero is an identified expert

  @UC-23 @flow-main
  Scenario: The expert reads the rate of each species pooled over the survey
    Given the survey "Campaña 2025" has 8 stations with effort and 2,055 trap-nights over its own dates
    And the coordinator set a minimum of twenty stations with effort
    And two fields of the survey are not Final, one at EST03 and one at EST02
    And at EST03 the model PACHA-Valle v3 guessed mountain tapir, nobody accepted the guess, and the annotator Paula Ortiz answered Andean fox
    And at EST02 MegaDetector v6 found nothing, and only the annotator Iván answered mountain tapir
    And 14 sequences of the survey have no boxes
    And the coordinator Carla Solís sent 400 old photos of EST02, holding 3 tapir detections, to «Papelera» to free space in the cloud store
    And Carla sent card EST05_R2, a technician's personal card of 30 nights, to «Papelera» after importing it into the deployment of EST05 by mistake
    And PACHA erased both sets of files after 30 days and kept their records, marked «borrado»
    When Elisa asks for the rates of "Campaña 2025" over the survey's own dates at «Donde varios coincidieron», with an independence interval of 30 minutes
    Then PACHA shows for the mountain tapir 81 independent detections over 2,055 trap-nights, 3.9 per 100 trap-nights
    And the rate's 95% interval runs from 1.7 to 6.5, from 1,000 resamples of the survey's 8 stations, each drawn with all its deployments
    And under the rate PACHA shows the detections and trap-nights of each station and of each deployment
    And station EST07 alone holds 25 of the 81 detections, and station EST06 none
    And beside the interval PACHA reads «otras 8 estaciones colocadas del mismo modo darían probablemente entre 1.7 y 6.5; con tan pocas estaciones, el rango real puede ser más ancho»
    And PACHA does not say what cameras at every place in the páramo would measure
    And the two fields that are not Final stay out of the 81 detections
    And the result states that 14 sequences without boxes fell back to their file times
    And the methods line names the evidence level, the independence interval and its unit, the trap-nights counted per station, the rate and its interval
    And the unit of the independence interval is the deployment, or the station where two cameras ran together
    And a warning says that the survey has 8 stations with effort, fewer than the twenty the coordinator set
    And the warning says that with so few stations the interval may be narrower than the real range
    And the 81 detections leave out the 3 detections on the erased photos of EST02
    And the 2,055 trap-nights leave out the 30 nights of card EST05_R2
    When Elisa asks for the same rates at «Todo lo que alguien anotó»
    Then the two fields that are not Final still add no tapir detection
    And the field at EST03 counts for the Andean fox, since the model's guess has no vote
    And at EST02 the detector's «nothing found» weighs its default of 1.39 points against Iván's 1.39
    And the tie at EST02 stays out, so that sequence counts for no species
    And PACHA records nothing, and no answer changes

  @UC-23 @flow-V1
  Scenario: The expert compares two surveys side by side
    Given the model PACHA-Valle v4, whose evaluation automated the mountain tapir and the puma
    And the survey "Campaña 2025" has 8 stations with effort, and the coordinator set a minimum of twenty
    And the coordinator set a minimum of twenty independent detections for a species
    When Elisa compares "Campaña 2025" with "Campaña 2026" at «Solo modelos», each on its own dates
    Then PACHA shows the index of each survey side by side, each pooled over its own deployments and dates
    And PACHA labels the result model-only and names PACHA-Valle v4 as the model used
    And the labels of every category other than the tapir and the puma are listed apart for a person
    And the puma reads 0.2 per 100 trap-nights in 2025, interval 0.0 to 0.5, from 5 detections
    And the puma reads 0.5 per 100 trap-nights in 2026, interval 0.1 to 0.9, from 4 detections
    And the tapir reads 3.9 per 100 trap-nights in 2025, interval 1.6 to 6.3
    And the tapir reads 1.6 per 100 trap-nights in 2026, interval 0.7 to 2.6
    And every 2025 rate warns that the survey has 8 stations with effort, fewer than the twenty the coordinator set
    And each puma rate warns that its 5 or 4 detections are fewer than the twenty set for a species

  @UC-23 @flow-V2
  Scenario: The expert exports the rates to share them
    Given the survey "Campaña 2025" has 8 stations with effort, and the coordinator set a minimum of twenty
    When Elisa exports the rates of "Campaña 2025" at «Donde varios coincidieron», with an independence interval of 30 minutes
    Then PACHA saves a PDF to read and a spreadsheet to reuse
    And PACHA stamps each file with its date, the survey, the evidence level and the methods
    And the methods name the independence interval and its unit, the trap-nights counted per station, the rate and its interval
    And both files carry the warning that the survey has 8 stations with effort, fewer than the twenty set, so the interval may be narrower than the real range
    And wherever either file gives a station's place, such as that of EST07, it is the generalised place at about 11 km, whoever saves it
    And the PDF reads 3.9 per 100 trap-nights for the mountain tapir, with its interval of 1.7 to 6.5 and the same plain words under it
    And the spreadsheet holds the figures as data that an analyst loads into R without retyping
    When annotations later change and Elisa asks for the rates again
    Then the screen shows the new figures
    And the two files still read 3.9 and 1.7 to 6.5

  @UC-23 @flow-E1
  Scenario: The survey has fewer than two stations with effort
    Given the survey "Piloto 2025" has a single station, EST14, from February to April 2025
    And the survey "Piloto 2026" has two stations, EST06 and EST07
    And the only deployment of EST06 has no end recorded yet
    When Elisa asks for the rates of "Piloto 2025"
    Then PACHA says that it computes no index over fewer than two stations with effort
    And the use case fails
    When Elisa asks for the rates of "Piloto 2026"
    Then PACHA counts only EST07 as a station with effort and gives the same answer
    When the deployment of EST07 also lacks its end and Elisa asks for the rates of "Piloto 2026"
    Then PACHA says that no station has effort

  @UC-23 @flow-E2
  Scenario: Nothing in the survey meets the evidence level
    Given the cards of the survey "Campaña 2026" were imported on 12 October 2026 and nobody has annotated them yet
    And PACHA-Valle v4 automates the mountain tapir and the puma
    When Elisa asks for the rates of "Campaña 2026" at «Donde varios coincidieron», Final fields only
    Then PACHA says that it finds nothing to count at that level
    And PACHA gives each other level's count of detections: 0 at «…y lo que revisó una experta», 0 at «Todo lo que alguien anotó» and 108 at «Solo modelos»
    And all 108 detections are of the mountain tapir and the puma
    When Elisa chooses «Solo modelos»
    Then PACHA shows the rates and labels the result model-only

  @UC-23 @flow-E3
  Scenario: Some deployments carry timestamp issues, so the times between their detections are unreliable
    Given the deployment of EST04 from August to November 2025, whose camera's clock ran a year ahead and could not be rebuilt for one span
    And outside its span marked «hora no recuperable» that deployment holds 6 tapir detections and 92 trap-nights
    When Elisa computes the rates of "Campaña 2025"
    Then PACHA lists the deployment of EST04 with its span marked «hora no recuperable»
    When Elisa leaves that deployment out
    Then PACHA shows the rates without its detections and trap-nights
    And the mountain tapir reads 75 independent detections over 1,963 trap-nights, 3.8 per 100 trap-nights
    When Elisa includes that deployment
    Then the deployment is marked as included
    And the tapir reads 81 detections over 2,055 trap-nights
    And the nights and detections of its span marked «hora no recuperable» still stay out of the rates

  @UC-23 @flow-E4
  Scenario: The independence interval is not positive
    When Elisa asks for the rates of "Campaña 2025" with an independence interval of 0 minutes
    Then PACHA says that the interval must be more than 0 minutes
    And PACHA computes nothing
    When Elisa asks again with an independence interval of 60 minutes
    Then PACHA computes the rates

  @UC-23 @flow-E5
  Scenario: The data are too few for a result: fewer stations with effort, or fewer independent detections of a species, than the minimums the coordinator set, twenty of each by default
    Given the survey "Campaña 2025" has 8 stations with effort
    And the coordinator set the minimums at twenty stations with effort and twenty independent detections for a species
    And the puma has 6 independent detections
    When Elisa asks for the rates of "Campaña 2025" at «Donde varios coincidieron», with an independence interval of 30 minutes
    Then every rate carries a warning that the survey has 8 stations with effort, fewer than the twenty the coordinator set
    And the warning says that the interval may be narrower than the real range
    And PACHA shows the puma's rate, 0.3 per 100 trap-nights, with a warning that names both minimums
    When the coordinator sets the station minimum to 8 and Elisa asks again
    Then no rate carries the station warning
    And the puma's rate still warns of its 6 detections

  @UC-23 @flow-E6
  Scenario: Some deployments have no end recorded yet, because their camera was not found at a visit
    Given the deployments of the second round at EST06 and EST07 in "Campaña 2026" were not found at a visit
    And nobody has recorded their end yet
    When Elisa asks for the rates of "Campaña 2026"
    Then PACHA names those two deployments apart
    And their detections and nights stay out of the rates until a coordinator records the last date each camera was known to work

  @UC-23 @flow-E7
  Scenario: The period reaches outside the survey's own dates
    Given the survey "Campaña 2025" runs from 1 February to 31 October 2025
    When Elisa asks for the rates of "Campaña 2025" from 1 January to 31 December 2025
    Then PACHA names the survey's own dates and says that only a period inside them counts
    And PACHA computes nothing yet
    When Elisa narrows the period to 1 March to 30 June 2025
    Then PACHA counts only the detections and trap-nights of those four months
