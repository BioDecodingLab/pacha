# Acceptance tests of UC-21, Analyse observations, written from the scenarios
# of the approved expanded use case, because those scenarios are the basis of
# the test cases (D-1047). People, stations, sequences and the organisation's
# own model are invented, so the repository names no organisation or person
# (D-1082); every number, rate and interval is the use case's own. The Spanish
# texts in quotes are the screen texts that the use case gives.
Feature: Analyse observations
  The expert reads the records of a survey per species and per deployment, at
  an evidence level and an independence interval of the expert's choice.
  Nothing is recorded, because the records are only presented, and every
  result names its methods.

  Background:
    Given "Nadia" is a coordinator who also holds the expert role
    And "Henrik" is an expert but not a coordinator
    And the survey "Monitoring 2025" has 8 stations with effort, fewer than the twenty stations the coordinator set

  @UC-21 @flow-main
  Scenario: The analysis of a species shows its detections, its rate with a plain reading of the interval, and hides a field kept to coordinators
    Given "Nadia" marked the deployment note "Propietario del predio" restricted and kept it to coordinators
    And "Nadia" marked the observation field "Marca de caza" restricted and let experts and specialists see it
    When "Henrik" opens the analyses of "Monitoring 2025"
    Then the map shows every deployment at its generalised position, marked as detected, operated with no detection, or without effort
    And "Henrik" finds "Marca de caza" among the filters and "Propietario del predio" nowhere
    When "Henrik" sets the mountain tapir, the evidence level "Donde varios coincidieron" and the independence interval of 30 minutes
    Then PACHA shows the tapir's 81 independent detections and 3.9 per 100 trap-nights, with its bootstrap interval over stations of 1.7 to 6.5
    And beside the interval PACHA reads it as "otras 8 estaciones colocadas del mismo modo darían probablemente entre 1.7 y 6.5; con tan pocas estaciones, el rango real puede ser más ancho"
    And PACHA shows the species list with counts, the detections by month and hour, and naive occupancy with its warning
    And each result carries its filters and evidence level and names its methods in plain words
    And PACHA states the main finding in one sentence: "ST07" has the highest rate, 4.2 per 100 trap-nights, and "ST02", beside the road, had "ninguna"
    And a warning says that the survey has 8 stations with effort, fewer than the twenty the coordinator set, and that the interval may be narrower than the real range
    And nothing is recorded
    And no value of "Propietario del predio" shows in any filter or result

  @UC-21 @flow-V1
  Scenario: Detections by hour of the day fall into 24 one-hour bins per species
    When "Henrik" asks for the independent detections of "Monitoring 2025" by hour of the day, at "Donde varios coincidieron" and the independence interval of 30 minutes
    Then PACHA shows, for each species, its detections in 24 one-hour bins
    And 41 of the mountain tapir's 81 detections fall between 18:00 and 06:00, and none between 10:00 and 15:00
    And most of the Andean bear's 23 detections fall in daylight

  @UC-21 @flow-V2
  Scenario: Two scopes compared side by side show the same results and charts
    When "Henrik" compares two scopes of "Monitoring 2025", February to July against August to November
    Then PACHA shows both scopes side by side, with the same results and charts
    And the tapir's detection rate at "ST07" falls from 5.2 to 3.2 per 100 trap-nights
    And the tapir's detection rate at "ST13" falls from 2.4 to 0.8 per 100 trap-nights

  @UC-21 @flow-V3
  Scenario: The map sizes each deployment by the chosen metric and greys out one below the minimum effort
    Given "Nadia" set the organisation's minimum effort at 30 trap-nights
    And "Monitoring 2025" has 23 deployments at its 8 stations
    And the first deployment at "ST07" has 13 detections of the mountain tapir over 210 trap-nights
    And the third deployment at "ST11" ran 18 trap-nights
    When "Henrik" shows "Monitoring 2025" on the map by the mountain tapir's detection rate per 100 trap-nights
    Then PACHA colours and sizes each of the 23 deployments by that rate
    And the first deployment at "ST07", at 6.2, shows largest
    And the third deployment at "ST11", below the minimum effort, is greyed out
    And every rate is labelled descriptive, never abundance

  @UC-21 @flow-V4
  Scenario: Activity patterns show clock time, sun time and the overlap of two species with its interval
    When "Henrik" asks for the activity of the Andean bear and of people in "Monitoring 2025"
    Then PACHA shows the activity of each over the day, in clock time and in sun time
    And the bear's 23 detections peak between 07:00 and 10:00, and people's 58 between 08:00 and 16:00
    And the coefficient of their overlap is 0.62, with a bootstrap interval of 0.48 to 0.75

  @UC-21 @flow-V5
  Scenario: The inventory shows richness, Chao2, coverage, Hill numbers and the similarity of two altitude bands
    When "Henrik" asks for the inventory of the 8 stations of "Monitoring 2025"
    Then PACHA shows the species list of 14 species and an observed richness of 14
    And PACHA shows the accumulation curve, a Chao2 of 16.5 and a sample coverage of 0.94
    And PACHA shows the Hill numbers of order 0, 1 and 2 as 14, 7.9 and 5.2
    And PACHA shows a similarity of 0.71 between the band from 3,500 to 4,000 m and the band from 4,000 to 4,500 m

  @UC-21 @flow-V6
  Scenario: The elevation gradient places each station by its band of 500 m
    Given the station "ST16" lies in the band from 4,000 to 4,500 m
    When "Henrik" asks for the metrics of "Monitoring 2025" by altitude band
    Then PACHA shows richness, detection rate and naive occupancy per band of 500 m, with the deployments in each
    And "ST16" falls in the band from 4,000 to 4,500 m with the other stations of that band
    And the result says that the bands are 500 m wide

  @UC-21 @flow-V7
  Scenario: Behaviour and population structure come from the behaviour spans and the life stages
    When "Henrik" asks for the behaviour and structure of the mountain tapir in "Monitoring 2025"
    Then PACHA shows the share of time the tapir spends walking, 58%, and eating, 31%, with the other 11% in other behaviours
    And PACHA shows a mean group size of 1.2
    And PACHA shows a sex ratio of 1.5 males per female, with an interval of 0.7 to 3.1
    And PACHA shows the life stages of its 81 detections: 64 "Adulto", 11 "Juvenil" and 6 "Cría"

  @UC-21 @flow-V8
  Scenario: Identified individuals show their sightings, and only a coordinator sees the distance between their cameras
    Given the Andean bears "Oso andino 1" and "Oso andino 2" are identified in "Monitoring 2025" and re-sighted in "Monitoring 2024"
    When "Henrik" asks for the identified Andean bears of "Monitoring 2025"
    Then PACHA shows each bear with its detections, the cameras it visited, its re-sightings in "Monitoring 2024" and its timeline
    And PACHA shows no distance between cameras
    When "Nadia" asks for the same bears
    Then PACHA also shows 3.4 km as the largest distance between the cameras "Oso andino 1" visited, computed from the exact places

  @UC-21 @flow-V9
  Scenario: Human disturbance shows the rate of people and vehicles per camera and their overlap with each species
    When "Henrik" asks for the human and vehicle activity of "Monitoring 2025"
    Then PACHA shows on the map the detection rate of people and of vehicles at each camera, highest at "ST02", beside the road
    And for each species PACHA shows the overlap of its activity in time with theirs, 0.21 for the mountain tapir with people

  @UC-21 @flow-V10
  Scenario: Public mode generalises every station, randomises identifiers and drops restricted fields
    Given the mountain tapir, a sensitive species, was recorded at "ST03" and "ST07", and no sensitive species at "ST02"
    And "Nadia" let experts and specialists see the restricted field "Marca de caza"
    When "Henrik" switches the map of "Monitoring 2025" to public mode
    Then PACHA shows every deployment at its place generalised to 0.1 degrees, about 11 km, "ST02" as well as "ST03" and "ST07"
    And PACHA hides every location name
    And PACHA shows random identifiers in place of the station codes on the map, in every chart and list, and in the main-finding sentence
    And the main-finding sentence names the station with the highest rate by its random identifier, never as "ST07"
    And "Marca de caza" leaves the filters and every result
    And nothing is recorded
    When "Nadia" opens the map outside public mode
    Then "Nadia" sees the exact positions
    When "Nadia" switches to public mode
    Then "Nadia" sees every station at about 11 km

  @UC-21 @flow-V11
  Scenario: Inputs for R models come in the formats of unmarked, secr and camtrapR, with every place at about 11 km
    When "Henrik" asks for the detection history of the mountain tapir in "Monitoring 2025" for an occupancy model, with occasions of 7 days and the altitude band of 500 m as a covariate
    Then PACHA presents it in the format of unmarked, one row per station and one column per occasion, with a short R script
    When "Henrik" also asks for the distances to the nearest road and to the nearest settlement as covariates
    Then PACHA leaves those distances out
    When "Henrik" asks for the capture histories of the Andean bears with the camera file
    Then PACHA presents them in the format of secr, with their R script
    And the camera file gives each station at about 11 km, as every other file does
    When "Henrik" asks for the camtrapR record table
    Then PACHA also presents camtrapR's camera table
    And the camera table's problem periods are the nights that the sampling effort leaves out of the trap-nights
    And the camera table's notes say to run cameraOperation with hasProblems = TRUE
    When "Nadia" asks for the same capture histories
    Then "Nadia" gets the same files, with every station at about 11 km

  @UC-21 @flow-V12
  Scenario: The level "Solo modelos" counts only automated categories on which the models agree, and lists the rest for a person
    Given eight new cards of 2026 have no answer from anybody
    And PACHA ran the current models on each card right after its import: "MegaDetector v6" at the detection threshold of 0.2, and "PACHA-Valle v3"
    And at the test stations "MegaDetector v6" has a precision of 0.95 and a recall of 0.97 for animals
    And "PACHA-Valle v3" has one automated category, the mountain tapir, with a precision of 0.98 and a recall of 0.86 at the test stations
    And both models agree on the tapir above their thresholds in 212 sequences
    And in 37 sequences the models disagree or stay below a threshold
    And the cards hold 418 labels of categories that are not automated, 64 of them of the Andean bear
    When the expert "Greta" opens the eight new cards and chooses "Solo modelos"
    Then PACHA shows the analyses labelled model-only and names those two models as the models used, each with its precision and recall
    And the 212 sequences count, marked "solo modelo"
    And PACHA lists apart for a person the 37 sequences and the 418 labels
    And no sequence lacks a result of the models in use
    And no label at this level makes a field of the eight cards Final or enters a dataset version
    And the detector's threshold stays 0.2

  @UC-21 @flow-V13
  Scenario: A named view keeps the scope and filters on the expert's computer
    When "Henrik" keeps the scope of the tapir at "ST07" and "ST13" from August, at the first evidence level and 30 minutes, as the view "Tapir y ganado"
    Then PACHA shows the view kept on the computer of "Henrik" under "Tapir y ganado"
    And the view is not shared
    When "Henrik" opens the view again the next morning from what awaits
    Then PACHA shows the same scope and filters

  @UC-21 @flow-V14
  Scenario: Saved analyses are a PDF and a spreadsheet that keep their figures and never show an exact place or a restricted field
    Given "Nadia" let experts and specialists see the restricted field "Marca de caza"
    When "Henrik" saves the analyses of "Monitoring 2025" at "Donde varios coincidieron", with the independence interval of 30 minutes
    Then PACHA saves a PDF to read and a spreadsheet to reuse
    And each file carries the date, the survey, the evidence level and the methods
    And each file carries the version of the consensus rule and of the calibration in force and the count of Final fields it read
    And both files show every station at its place generalised to about 11 km, "ST02" as well as "ST03" and "ST07"
    And the PDF gives the tapir's 81 independent detections and 3.9 per 100 trap-nights, with its interval of 1.7 to 6.5, beside its plain reading
    And neither file holds a locality name or "Marca de caza"
    When "Nadia" saves the analyses of the Andean bears
    Then the files of "Nadia" show every station at about 11 km, with its height in its band of 500 m and no locality name or habitat
    And the files of "Nadia" give no distance between the cameras "Oso andino 1" visited, which the screen of "Nadia" still shows as 3.4 km
    When a later calibration reopens 40 tapir fields and the screen of "Henrik" shows 74 detections
    Then the PDF of "Henrik" still says 81 and names the version that made it

  @UC-21 @flow-V15
  Scenario: An expert who doubts a Final record behind a figure opens Correct a final record on it
    Given the life stage of the sequence "ST03_R1-0412" is Final as adult
    And "ST03_R1-0412" is in none of the batches of "Henrik"
    When "Henrik" reads the tapir's figures for 2025
    Then "Henrik" cannot find "ST03_R1-0412" by name
    When "Henrik" opens the record from its detection in the analysis
    Then PACHA starts Correct a final record on "ST03_R1-0412" and its life stage

  @UC-21 @flow-V16
  Scenario: A doubted field that is not Final goes to the other experts, and no answer changes
    Given the expert "Greta" is active
    And the species of the sequence "ST09_R2-0133" is not Final, and its leading answer is tapir
    When "Henrik" reads the tapir's figures for 2025 at "Todo lo que alguien anotó"
    And "Henrik" opens the record of "ST09_R2-0133" and writes the doubt "the photos show a bear"
    Then PACHA sends the field to the other experts, "Greta" among them, with the reason that an expert doubted it in an analysis
    And PACHA records the doubt of "Henrik"
    And "Greta" answers the field without seeing the other answers
    And no answer changes
    Given a coordinator has set "Greta" inactive, so "Henrik" is the only active expert
    And another field behind the tapir's figures for 2025 is not Final
    When "Henrik" opens the record of that field and writes a doubt
    Then the field joins the coordinators' list "necesita otro experto o un especialista"
    And no answer changes
    When "Henrik" reads the tapir's figures at "Solo modelos"
    And "Henrik" opens the record behind a model label and writes a doubt
    Then PACHA sends the label to the annotators for a check, as it does with the labels that "Solo modelos" lists apart
    And no answer changes

  @UC-21 @flow-E1
  Scenario: A level with nothing to analyse says how many sequences each other level would analyse
    Given eight new cards of 2026 have no answer from anybody, so no field is Final
    And "PACHA-Valle v3" has automated the mountain tapir, on which the models agree in 212 sequences
    When "Henrik" opens the eight new cards at "Donde varios coincidieron"
    Then PACHA says there is nothing to analyse at that level
    And PACHA says that "…y lo que revisó una experta" and "Todo lo que alguien anotó" would analyse none, and "Solo modelos" 212
    When "Henrik" chooses "Solo modelos"
    Then PACHA shows the analyses labelled model-only
    Given the models have automated no category
    When "Henrik" opens the eight new cards at "Donde varios coincidieron"
    Then PACHA says that no level would analyse any sequence
    And PACHA shows no analysis

  @UC-21 @flow-E2
  Scenario: Deployments without coordinates or with spans marked "hora no recuperable" are listed for the expert to include or leave out
    Given the third deployment at "ST16" in "Monitoring 2025" has no coordinates
    And the camera at "ST04" had its clock a year ahead in the third round, where 9 nights after a clock failure are marked "hora no recuperable"
    When "Henrik" opens the analyses of "Monitoring 2025"
    Then PACHA lists both deployments, each with its spans marked "hora no recuperable"
    When "Henrik" includes the deployment at "ST04" and leaves the one at "ST16" out
    Then the deployment at "ST04" is marked in the figures
    And its 9 nights stay out of the trap-nights and the rates
    And their media count in the species list, never in the detections by month or hour

  @UC-21 @flow-E3
  Scenario: An independence interval of 0 minutes computes nothing
    When "Henrik" sets the independence interval of the analysis of "Monitoring 2025" to 0 minutes
    Then PACHA computes nothing and says that the interval must be more than 0 minutes
    When "Henrik" gives the scope again with 30 minutes
    Then PACHA computes the analysis

  @UC-21 @flow-E4
  Scenario: Too few stations and too few detections carry a warning that names both minimums
    Given the puma has 6 independent detections in "Monitoring 2025", fewer than the twenty set for a species
    When "Henrik" analyses the puma in "Monitoring 2025"
    Then every result carries a warning that the survey has 8 stations with effort, fewer than the twenty the coordinator set
    And the warning says that the interval may be narrower than the real range
    And PACHA shows the puma's rate, 0.3 per 100 trap-nights, with a warning that names both minimums

  @UC-21 @flow-E5
  Scenario: A view that names a deleted survey or a field kept to coordinators opens with the filters that still apply
    Given "Henrik" keeps the view "Quebradas, tapir", which names the survey "Quebradas 2026", the mountain tapir and the restricted field "Marca de caza"
    And since then a coordinator deleted the survey "Quebradas 2026"
    And "Nadia" kept "Marca de caza" to coordinators
    When "Henrik" opens the view "Quebradas, tapir"
    Then PACHA opens the view with the filters that still apply, the mountain tapir among them
    And PACHA names the survey "Quebradas 2026" and the field "Marca de caza" as filters it could not apply
    And no value of "Marca de caza" shows in any result

  @UC-21 @flow-E6
  Scenario: A view name already in use asks for another name
    Given "Henrik" keeps a view named "Tapir y ganado"
    When "Henrik" keeps a new view as "Tapir y ganado"
    Then PACHA says the name is taken
    When "Henrik" names the new view "Tapir y ganado, agosto"
    Then PACHA shows the view kept on the computer of "Henrik" under "Tapir y ganado, agosto"

  @UC-21 @flow-E7
  Scenario: A survey with a single station shows no rate, no interval and no main finding
    Given the survey "Piloto 2025" has a single station, "ST14", from February to April 2025
    When "Henrik" analyses "Piloto 2025"
    Then PACHA shows the species list with counts, the detections by month and hour, and naive occupancy with its warning
    And each result carries the warning that the survey has fewer than the twenty stations with effort the coordinator set
    And PACHA says that a rate over one station is not computed, whatever its cameras or deployments
    And PACHA shows no detection rate, no interval and no main finding
    And nothing is recorded
