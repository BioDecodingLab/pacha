# Written from the expanded use case UC-22, one scenario per flow, because the scenarios
# of the use cases are the acceptance tests (D-1047). Every person, station, card, camera
# and survey is invented, and every number is the use case's own (D-1082).
Feature: Report sampling effort
  An expert reads the sampling effort of a survey or of deployments in trap-nights.
  PACHA records nothing: it only presents the effort. An exported report is two files,
  a PDF and a spreadsheet, that never change.

  Background:
    Given Elisa Montero is an identified expert

  @UC-22 @flow-main
  Scenario: The expert reads the effort per deployment, per station and per survey
    Given the survey "Campaña 2025" with its deployments, stations and dates
    And at station EST04 a second camera worked 40 nights beside the first camera, whose second card is EST04_R2
    And the coordinator Carla Solís imported card EST05_R2 into the deployment of EST05 by mistake
    And card EST05_R2 is a technician's personal card with 1,200 family photos over 30 nights
    And Carla sent card EST05_R2 to «Papelera» after PACHA told her that its 30 nights would leave the trap-nights of EST05
    And PACHA erased the files of card EST05_R2 30 days later and marked them «borrado»
    When Elisa asks for the effort of "Campaña 2025" at the default evidence level and with no period
    Then the survey's own dates count
    And PACHA shows each deployment with its period, its nights between start and end, and its trap-nights
    And PACHA shows each station with the nights that at least one of its cameras worked
    And PACHA shows the survey's effort as the sum over its stations
    And station EST04 counts the 40 nights of its two cameras once, in its 281 trap-nights
    And the 30 nights of card EST05_R2 stay out of the trap-nights of EST05
    And the result states the evidence level
    And the result names its methods in plain words: how a station's nights count once, and which nights stay out
    When Elisa narrows the scope to July 2025
    Then PACHA cuts each deployment that runs past July at July's edges and marks it partial, with the nights left outside
    And the deployments of the second round are cut at the end of July
    And the deployment EST03_R2, which worked from 8 May to 7 August, is cut at both ends
    And the deployment EST03_R2 counts 31 nights and leaves 60 outside
    When on 30 October 2026 Elisa asks for the effort of "Campaña 2026", which is still running
    Then the deployment of the other camera at EST07, which every visit found working, shows its nights to date and its nights covered by imported cards
    And that deployment shows 59 nights more to date than its imported cards cover, since its last imported card came out on 1 September
    And station EST07 and the survey also show both figures
    And only the covered nights feed the detection rates of UC-23
    When Elisa asks for the same effort at another evidence level
    Then none of these trap-nights changes

  @UC-22 @flow-V1
  Scenario: The expert checks camera operation and data quality in the camera operation matrix
    Given the survey "Época seca 2025" runs from 1 June to 31 July 2025
    And the deployment EST03_R2 worked from 8 May to 7 August
    When Elisa asks for the camera operation matrix of "Época seca 2025"
    Then PACHA shows a row per deployment and a cell per day
    And each cell is marked working, failed, worked without data, «hora no recuperable» or not deployed
    And the row of EST03_R2 stops at the survey's dates with the mark «parcial · 30 noches fuera de la campaña»
    And 61 of the 91 nights of EST03_R2 count for the survey
    And the matrix shows each effort gap, saying from when and why it runs
    And the matrix shows the timestamp issues and corrections, and the deployments without media
    When Elisa narrows the matrix to July 2025
    Then the row of EST03_R2 stops at July's first and last days with the mark «parcial · 60 noches fuera del periodo»
    And 31 nights of EST03_R2 count
    When Elisa asks for the matrix of the deployment of camera CAM 202 at EST04
    Then the matrix marks the 56 nights of its lost card as worked without data
    And 101 of its 157 nights count
    When Elisa asks for the matrix of "Campaña 2026", in which the deployment at EST06 was not found at a visit and has no end recorded
    Then the row of that deployment stands apart
    And its days after the last visit that found its camera working stay unmarked until a coordinator records its end

  @UC-22 @flow-V2
  Scenario: The expert exports the effort report to share it
    Given the survey "Campaña 2025" holds the deployment of EST20, which runs from 20 October 2025 to 20 January 2026, past the survey's end
    And the survey's trap-nights are 2,055
    When Elisa exports the effort of "Campaña 2025" at «Donde varios coincidieron», Final fields only
    Then PACHA saves a PDF to read and a spreadsheet to reuse
    And PACHA stamps each file with its date, "Campaña 2025", the evidence level «Donde varios coincidieron» and the methods
    And the methods in each file say how a station's nights count once and which nights stay out
    And both files carry the «parcial» mark of the deployment of EST20
    And both files write every station, EST04 among them, at about 11 km and never at its exact place, whoever saves them
    And both files read 2,055 trap-nights for the survey
    When a week later the coordinator Carla Solís takes the deployment of EST20 out of "Campaña 2025"
    Then the survey's trap-nights on screen go from 2,055 to 2,043
    And both exported files still read 2,055
    When Elisa exports the effort of "Campaña 2026" while the deployments at EST06 and EST07 wait for their end
    Then both files carry the note that the totals leave those two deployments out

  @UC-22 @flow-E1
  Scenario: No deployment of the scope counts a night inside the period
    Given the period of the survey "Campaña 2025" ended in October 2025
    When Elisa asks for the effort of "Campaña 2025" from December 2025 to January 2026
    Then PACHA says that it has nothing to report
    When Elisa asks again with the survey's own period
    Then PACHA shows the effort of "Campaña 2025" at three levels

  @UC-22 @flow-E2
  Scenario: A camera was not found at a visit and its deployment's end is not recorded yet
    Given the survey "Campaña 2026" with deployments of the second round at EST06 and EST07
    And those two deployments were not found at a visit, and nobody has recorded their end
    And the other camera at EST07 was found working at every visit
    When Elisa asks for the effort of "Campaña 2026"
    Then PACHA reports the two not-found deployments apart, without effort
    And PACHA shows the effort of every other deployment once, as usual
    And station EST07 still counts the nights of its other camera
    And the result states that the totals of the stations and of the survey leave the two not-found deployments out
    And Elisa may go on to the camera operation matrix or to the export
    When the coordinator Carla Solís records the last date each of those cameras was known to work
    Then that date ends each deployment, and PACHA stops reporting them apart
