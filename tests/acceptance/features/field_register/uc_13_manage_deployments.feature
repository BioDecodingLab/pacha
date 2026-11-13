# Acceptance tests of UC-13, Manage deployments, written from the scenarios of
# the approved expanded use case, because those scenarios are the basis of the
# test cases (D-1047). People, stations, places, cameras, cards and batches are
# invented, so the repository names no organisation or person (D-1082); every
# number and date is the use case's own. Each scenario starts from its own
# fixture.
Feature: Manage deployments
  The coordinator records where and when each camera was set up, ends the
  deployment when the camera is retrieved, and corrects the record when the
  field disagrees with it. With an Epicollect project, PACHA builds the
  deployments from the field register's entries, each entry a visit, and the
  coordinator checks and confirms them.

  Background:
    Given the coordinator is identified

  @UC-13 @flow-main-create
  Scenario: A new deployment is Active, with its placement as its first visit, and makes its camera Deployed
    Given the camera "CAM 207" is Registered
    And the survey "Monitoring 2026" exists
    And today is 19 October 2026 by PACHA's clock
    When the coordinator records a deployment with:
      | field              | value                                              |
      | camera             | CAM 207                                            |
      | station            | ST22, new, at "Mirador alto", with its coordinates |
      | start              | 19 October 2026 at 09:30                           |
      | UTC offset         | UTC-5                                              |
      | surveys            | Monitoring 2026                                    |
      | set up by          | the coordinator and a field technician             |
      | delay              | 30 seconds                                         |
      | capture setting    | three photos and a 15-second video                 |
      | detection geometry | empty                                              |
    Then PACHA shows the deployment Active, with its identifier
    And the deployment's first visit is its placement
    And PACHA shows "CAM 207" Deployed

  @UC-13 @flow-main-update
  Scenario: Ending a deployment leaves its camera Registered and recomputes its trap-nights without the unreadable card
    Given the camera "CAM 202" has stood at the station "ST04" since 15 May 2026, in the survey "Monitoring 2026"
    And the card "ST04_R2" of that deployment could not be read, so its 56 nights were worked without data
    And the camera's delay is recorded as 30 seconds
    When the coordinator records the end of the deployment on 19 October 2026 at 10:40, retrieved and working
    Then PACHA shows the deployment Ended, with its survey "Monitoring 2026"
    And PACHA shows "CAM 202" Registered
    And the deployment counts 101 trap-nights of its 157 nights
    When the coordinator corrects the camera's delay to 10 seconds
    Then PACHA shows the deployment with the delay of 10 seconds
    And the deployment's history holds the correction
    Given the camera "CAM 203" has stood at the station "ST05" since 15 May 2026
    And the last visit that found "CAM 203" working was the revision of 8 October 2026
    When the coordinator records the end of that deployment on 19 October 2026, retrieved and failed, before its last card "ST05_R4" is imported
    Then PACHA shows "CAM 203" Faulty
    And the deployment has a period without work from 8 October 2026, the last visit that found the camera working
    When the coordinator imports "ST05_R4", whose last photo with a confirmed time is later than 8 October 2026
    Then PACHA moves the start of the period without work to that photo
    And PACHA recomputes the deployment's trap-nights

  @UC-13 @flow-main-delete
  Scenario: Deleting a deployment without media returns its camera to Registered
    Given the coordinator recorded by mistake the deployment "D26-0602" of the camera "CAM 214" at the station "ST06" on 19 October 2026
    And the deployment "D26-0602" holds no photos or videos
    When the coordinator deletes the deployment "D26-0602"
    Then PACHA shows "D26-0602" removed from the lists
    And "CAM 214" is Registered
    And "D26-0602" stays in the history and can be restored

  @UC-13 @flow-main-retrieve
  Scenario: The coordinator sees a deployment with its exact coordinates, and an expert sees it read-only at its generalised position
    Given the deployment of the camera "CAM 201" at the station "ST03", from 2 February to 30 April 2026, is Archived, in the survey "Monitoring 2026"
    And the camera stood 14 days without battery in that deployment
    And the 6 nights from 10 to 16 April 2026 are marked "hora no recuperable" after its clock failed
    And the deployment is grouped with the next deployment at "ST03", from 15 May 2026
    And the Andean bear is a sensitive species
    And an Andean bear was recorded at the station "ST04", whose height band is 3,500 to 4,000 m
    And the deployment at "ST04" holds a visit of 8 October 2026 from Epicollect
    When the coordinator selects the deployment of "CAM 201" at "ST03"
    Then PACHA shows its camera, its place at the exact coordinates of "ST03", and its dates
    And PACHA shows its survey "Monitoring 2026" with the trap-nights it counts
    And PACHA shows its trap-nights less the 14 days without battery and the 6 nights marked "hora no recuperable"
    And PACHA shows its media, its sequences by state, its group with the next deployment at "ST03" and its visits in order
    When an expert opens the deployment at "ST04"
    Then the expert sees it read-only, with the station's code, its height band of 3,500 to 4,000 m and its generalised position of about 11 km
    And the expert sees neither the location's name, nor its habitat, nor the field team's names
    And the expert sees the visit of 8 October 2026 with its action, its date and its camera
    And the expert sees neither the GPS reading, nor the altitude, nor the observations the team typed

  @UC-13 @flow-main-list
  Scenario: Deployments are listed by survey, and an expert sees each at its station's code and generalised position
    Given the survey "Monitoring 2026" holds the deployments of the cameras "CAM 201" at "ST03" and "CAM 202" at "ST04"
    When the coordinator asks for the deployments of "Monitoring 2026"
    Then PACHA lists each with its place, its period, its state and its trap-nights
    When an expert asks for the deployments of "Monitoring 2026"
    Then the expert sees the list read-only, with each station's code and generalised position
    And the expert sees neither coordinates nor the field team's names

  @UC-13 @flow-V1
  Scenario: A camera placed where the last deployment ended joins the station's deployment group
    Given the camera "CAM 212" was stolen from the station "ST16", and its deployment ended on 27 August 2026
    And the camera "CAM 206" is Registered
    When the coordinator records a deployment of "CAM 206" at "ST16" from 19 October 2026
    Then PACHA proposes the deployment of "CAM 212", the one at "ST16" that ended last before 19 October 2026, as the previous one
    When the coordinator confirms it
    Then PACHA shows both deployments in the deployment group of "ST16", with their recording time added up
    And the 53 days between them count in no effort
    And the deployment of "CAM 212" stays Ended and "CAM 212" stays Lost
    Given the station "ST10" held two cameras, "CAM 203" and "CAM 215", and the deployment of "CAM 215" there ended after that of "CAM 203"
    And the camera "CAM 207" is Registered
    When the coordinator records a deployment of "CAM 207" at "ST10"
    Then PACHA proposes the deployment of "CAM 215", the one at "ST10" that ended last, as the previous one
    And the coordinator can confirm it or choose another

  @UC-13 @flow-V2
  Scenario: A stolen camera ends its deployment on the last date verified working, and the card's nights are worked without data
    Given the camera "CAM 212" has stood at the station "ST16" since 4 February 2026
    And its card was last taken out at the revision of 2 July 2026
    And at the revision of 27 August 2026 the team saw it working and left the card in
    When the coordinator records "CAM 212" as stolen on 19 October 2026, with 27 August 2026 as the last date verified working
    Then PACHA ends the deployment on 27 August 2026
    And PACHA marks the 56 nights from 2 July to 27 August 2026 as worked without data, out of the effort
    And PACHA shows "CAM 212" Lost, with the event "not found at a visit, stolen" in its history

  @UC-13 @flow-V3
  Scenario: Cancelling before saving records no deployment
    Given the camera "CAM 207" is Registered
    When the coordinator starts to record a deployment of "CAM 207" at the station "ST03"
    And the coordinator cancels
    Then PACHA discards what the coordinator entered
    And PACHA records no deployment and the list stays as it was
    And "CAM 207" stays Registered

  @UC-13 @flow-V4
  Scenario: A camera not yet registered is registered first, then chosen for the deployment
    Given the camera "CAM 218" is not among the cameras
    When the coordinator starts a deployment at the station "ST20" on 19 October 2026
    And the coordinator registers "CAM 218" first, a "Reconyx" "HyperFire 2"
    Then the coordinator comes back to the deployment with "CAM 218" chosen and Registered

  @UC-13 @flow-V5
  Scenario: A deployment whose only card cannot be read ends without media and never becomes Ingested
    Given the deployment of the camera "CAM 211" at the station "ST21" has been Active since 4 June 2026
    And its only card cannot be read
    When the coordinator ends the deployment on 19 October 2026 at 11:20, retrieved and working, without media, and records why
    Then PACHA shows the deployment Ended with no media
    And the deployment never becomes Ingested
    And PACHA shows "CAM 211" Registered
    And PACHA marks its 137 nights, from 4 June to 19 October 2026, as worked without data, in its record and in the camera operation matrix
    And those nights are out of the effort behind the detection rates and occupancy

  @UC-13 @flow-V6
  Scenario: A file exported from the Epicollect project is read with the saved mapping
    Given PACHA cannot reach the organisation's Epicollect project on 20 October 2026, because a manager removed its client app
    And the form's mapping was saved when the coordinator connected the project on 12 October 2026
    And the survey "Monitoring 2026" exists
    And the export "visitas-estaciones-2026-10-20.csv" holds the entries already registered and one new placement of the camera "CAM 203" at a new station "ST23" on 20 October 2026 at 08:15
    When the coordinator imports "visitas-estaciones-2026-10-20.csv" with the survey "Monitoring 2026" and the time zone UTC-5
    Then PACHA uses the saved mapping at once, and the coordinator matches nothing
    And PACHA builds the deployments with their visits, as it does from the project
    And PACHA does not suggest again the entries already registered
    And PACHA proposes one new deployment, of "CAM 203" at "ST23"
    When the coordinator checks it against its entry and confirms it
    Then PACHA records it with who imported it and when

  @UC-13 @flow-V7
  Scenario: The habitat stays in the coordinators' folder, and a period without work leaves the effort
    Given the deployment at the station "ST06" exists
    When the coordinator records the habitat "páramo at a lake shore" for that deployment
    And the coordinator records a period without work from 20 to 27 September 2026, when the camera lay overturned and took no photos
    Then PACHA shows both with the deployment
    And the habitat is kept in the coordinators' folder, where only a coordinator sees it
    And the shared folder holds only the habitat's unnamed number
    And those seven nights are out of the sampling effort

  @UC-13 @flow-V8
  Scenario: Connecting the Epicollect project checks the access and saves the form's mapping
    Given the organisation's Epicollect project has the form "Visitas a las estaciones"
    And a manager of the project created its client app on its details page
    When the coordinator gives the project's name and the client ID and client secret of its client app on 12 October 2026
    Then PACHA checks the access and shows the questions of the form as columns
    And PACHA keeps the client secret in the coordinators' folder and in the computer's secure store
    When the coordinator matches the form's questions once, the purposes and the carcass questions among them
    Then PACHA saves the mapping
    And a later import from the same form, an exported file among them, uses it at once

  @UC-13 @flow-V9
  Scenario: Importing a year of the field register builds the deployments with their visits
    Given the organisation's 2025 field register holds 363 entries
    And the coordinator's last time zone was UTC-5
    And camera 22 has seven entries, written five ways: "CAM CT 22", "CAMCT22", "CAM 22", "CAM22" and "CAM CT22"
    And camera 22 was placed at "Rio Claro" on 27 February 2025, revised on 28 March and 7 May, and retrieved working on 2 July
    And camera 22 was placed at "Bosque Alto" on 23 July 2025, revised on 19 September and retrieved working on 7 November
    And the team wrote the station "Rio Claro" three ways
    And an entry typed "Rio Claro" has its reading 60 m from the station
    And an entry typed "Rio Klaro" has its reading 20 m from the station
    And another entry typed "Rio Claro" has its reading 400 m from the station
    And the control photos of camera 31 disagree with its retrieval of 9 October 2025
    And the import cannot rebuild the times of camera 31 after 21 September 2025
    And the form of 2025 asks neither question on the clock
    And camera 20 was placed on 22 August 2025 for biodiversity and carcasses, with a chicken supplied as the carcass
    When the coordinator imports the register on 23 October 2026, from 1 January to 31 December 2025
    Then the time zone starts as UTC-5
    And PACHA builds 164 deployments, with 145 cameras grouped from 238 spellings and 173 stations from 262
    And camera 22's entries make two deployments
    And the placement at "Rio Claro" makes camera 22 Deployed, the revisions keep it Deployed and the retrieval of 2 July makes it Registered
    And the entries 60 m and 20 m from "Rio Claro" join that station
    And the entry 400 m away becomes a proposed new station with a doubt
    And PACHA marks the stretch of camera 31 as a doubt
    And its 18 nights, from 21 September to 9 October 2025, are marked "hora no recuperable" and stay out of the effort
    And its media count only for which species were seen
    And no visit carries answers on the clock, so each card's arrival photo is checked when the card is imported
    And the deployment of camera 20 carries both purposes as values, which go to Camtrap DP as its deploymentTags
    And the purposes create or fill no survey
    And the deployment of camera 20 has carcass as its feature and bait marked as used
    And the chicken's weight and state stay for viewing
    When the coordinator confirms the deployments without doubts
    Then PACHA records them with who imported them and when
    And "CAM 22" enters the cameras
    And the five visits that took a card out wait for their cards
    And each visit's GPS reading, the station's name and altitude, the team's names and the observations go to the coordinators' folder
    And the shared folder holds only the station's code and its height band

  @UC-13 @flow-V10
  Scenario: A restored deployment counts again, and a record that depends on it blocks the undo of the restore
    Given the coordinator deleted by mistake the deployment of the camera "CAM 209" at the station "ST11" on the morning of 19 October 2026
    And its 1,230 photos and videos stopped counting
    When the coordinator asks for the deleted deployments
    Then PACHA lists that deployment without a mark that restoring it needs a fix
    When the coordinator restores it that afternoon
    Then PACHA finds no conflict
    And PACHA shows it back in the lists, Active as it was
    And its media and observations count again in analyses and exports
    And "CAM 209" is Deployed
    When the coordinator records a period without work in it
    And the coordinator tries to undo the restore
    Then PACHA says what blocks the undo

  @UC-13 @flow-V11
  Scenario: A visit added by hand is marked so, and a visit already registered is not saved twice
    Given the revision of the camera "CAM 204" of 6 May 2026 at the station "ST06" is registered from Epicollect
    And on 16 June 2026 the field team revised "CAM 204" and left its card in, but the entry never reached Epicollect
    When the coordinator adds by hand to the deployment at "ST06" a revision on 6 May 2026, with the camera on and no card taken out or put in
    Then PACHA says that revision is already registered
    And PACHA saves nothing
    When the coordinator adds by hand a revision on 16 June 2026 at 10:00, with the camera on and no card taken out or put in
    Then PACHA records the visit, marked as added by hand
    And the deployment stays Active, with "CAM 204" Deployed

  @UC-13 @flow-V12
  Scenario: Only the nights of the unreadable card among several are worked without data
    Given the deployment of the camera "CAM 202" at the station "ST04", from 15 May 2026, has taken three cards out:
      | card     | from           | to             |
      | ST04_R1  | 15 May 2026    | 2 July 2026    |
      | ST04_R2  | 2 July 2026    | 27 August 2026 |
      | ST04_R3  | 27 August 2026 | 8 October 2026 |
    When the coordinator records that "ST04_R2" cannot be read, and why
    Then PACHA marks only its 56 nights, from 2 July to 27 August 2026, as worked without data
    And those nights are out of the effort behind the detection rates and occupancy
    And "ST04_R1" and "ST04_R3" keep their nights
    And the deployment stays Active

  @UC-13 @flow-V13
  Scenario: Replacing the client app removes the old secret from every coordinator's computer
    Given the Epicollect project is connected, and the organisation has a second coordinator
    And on 20 October 2026 a manager replaced the project's client app after a laptop with the secret was lost
    When the coordinator gives PACHA the new client ID and secret
    Then PACHA checks the access and shows the project connected with the new client app
    And PACHA keeps the new secret in the coordinators' folder and in the coordinator's secure store
    And PACHA removes the old secret from the folder and from the coordinator's secure store at once
    And the deployments already imported stay as they are
    When the second coordinator's computer makes its next update, at 08:30 on 21 October 2026
    Then that computer removes the old secret from its secure store

  @UC-13 @flow-V14
  Scenario: An entry changed in Epicollect after it was registered is shown answer by answer and rebuilds its deployments
    Given the revision of camera 22 of 7 May 2025 at "Rio Claro" was registered from its entry, typed at 11:53
    And on 15 October 2026 the coordinator corrected its time to 09:53 in PACHA
    And on 20 October 2026 the field team changed its camera in Epicollect from "CAM 22" to "CAM 23"
    When the coordinator imports the register again
    Then PACHA shows the visit answer by answer beside what PACHA holds
    And PACHA proposes the camera "CAM 23"
    And PACHA keeps the time 09:53, since Epicollect did not change the time
    And nothing changes until the coordinator confirms
    When the coordinator accepts "CAM 23"
    Then PACHA builds again the deployments of that visit and shows them beside what it holds
    And the deployment of "CAM 22" at "Rio Claro" no longer holds the revision of 7 May and keeps its dates, 27 February to 2 July 2025
    And the deployment of "CAM 23" at "Rio Claro", over the same dates, now holds it
    When the coordinator confirms them
    Then PACHA records the visit with "CAM 23" and the time 09:53, with who confirmed the change and when
    And no other visit and no other deployment changes
    Given the coordinator corrected in PACHA the camera of the revision of 28 March 2025 at "Rio Claro" to "CAM 24"
    And the field team changed the camera of that entry in Epicollect to "CAM 23"
    When the coordinator imports the register again
    Then PACHA shows "CAM 23" and "CAM 24" side by side for the coordinator to choose
    And nothing changes until the coordinator chooses one and confirms

  @UC-13 @flow-V15
  Scenario: PACHA's lists for the Epicollect form fill its search questions, and a new station typed in the field is proposed
    Given PACHA holds 145 cameras, 173 stations and 178 cards for the 2026 season
    And the 2025 register holds 481 card ids, which group into 106 cards of the series "CAM", 59 of the series "PTR" and 13 of the series "CEN"
    And on 12 November 2026 the field team placed "CAM 23" at a station not yet listed and typed "Loma Verde" in the box for a new station
    When the coordinator asks for the lists for the form
    Then PACHA presents its cameras, its stations and its cards as three lists for the form's search questions
    And PACHA lists 79 other spellings of card ids for the coordinator to check
    And PACHA proposes the two optional questions on the clock: whether the team found the clock wrong, and the time the camera showed before the correction
    When the coordinator imports the register
    Then PACHA proposes "Loma Verde" as a new station
    When the coordinator confirms it as a new station
    Then "Loma Verde" joins the list of stations for the next import into the form

  @UC-13 @flow-V16
  Scenario: Registered entries deleted in Epicollect are deleted or kept only as the coordinator chooses
    Given two visits brought from Epicollect on 18 October 2026 no longer exist there:
      | station | action   | time  |
      | ST03    | revision | 09:50 |
      | ST20    | revision | 10:40 |
    And another registered visit at "ST03" on 18 October 2026 at 10:05 has the same camera, station, day and action as the visit of 09:50
    And the visit of 09:50 holds the card "ST03_R5"
    When PACHA runs its daily check on 19 October 2026 at 07:40
    Then PACHA suggests deleting the visit of 09:50 at "ST03"
    And PACHA suggests keeping the visit of 10:40 at "ST20", saying why
    And PACHA shows the card "ST03_R5" and proposes to move it to the visit of 10:05
    When the coordinator accepts both suggestions and agrees to the move
    Then PACHA shows the deployment at "ST03" built again without the visit of 09:50, with its dates and trap-nights unchanged
    When the coordinator confirms
    Then "ST03_R5" is recorded at the visit of 10:05
    And the history of "ST03" no longer shows the visit of 09:50
    And the history of "ST20" says that its visit is no longer in Epicollect
    And the check of 20 October 2026 does not offer the visit at "ST20" again

  @UC-13 @flow-V17
  Scenario: Deleting a wrong replacement offers to reopen the deployment it replaced
    Given the coordinator recorded by mistake that "CAM 208" replaced "CAM 210" at the station "ST13", which ended the deployment of "CAM 210" that day
    And "CAM 210" has had no event since that swap
    And the deployment of "CAM 208" at "ST13" holds no photos or videos
    When the coordinator deletes the deployment of "CAM 208" at "ST13"
    Then PACHA says which deployment it replaced and offers, in one sentence, to reopen it and return "CAM 210" to Deployed
    When the coordinator accepts the offer
    Then PACHA shows the deployment of "CAM 208" removed and "CAM 208" Registered
    And the deployment of "CAM 210" at "ST13" is Active again
    Given the coordinator recorded by mistake that "CAM 219" replaced "CAM 213" at the station "ST11", which ended the deployment of "CAM 213" that day
    And "CAM 213" has since gone out to the station "ST12"
    And the deployment of "CAM 219" at "ST11" holds no photos or videos
    When the coordinator deletes the deployment of "CAM 219" at "ST11"
    Then PACHA says that "CAM 213" is Deployed at "ST12"
    And PACHA makes no offer to reopen the deployment of "CAM 213" at "ST11"
    When the coordinator deletes without the offer
    Then PACHA shows the deployment of "CAM 219" removed
    And "CAM 213" stays Deployed at "ST12"

  @UC-13 @flow-E1
  Scenario: A camera deployed elsewhere cannot be chosen for a deployment or brought by a swap
    Given the camera "CAM 202" has been Deployed at the station "ST04" since 15 May 2026
    And the cameras "CAM 207" and "CAM 216" are Registered
    When the coordinator records a deployment at the station "ST13" with the camera "CAM 202"
    Then PACHA says that "CAM 202" is Deployed at "ST04" since 15 May 2026
    When the coordinator chooses "CAM 207" instead
    Then the deployment at "ST13" names "CAM 207"
    When the coordinator records by hand a swap at "ST13" that brings "CAM 202"
    Then PACHA says that "CAM 202" is Deployed at "ST04" since 15 May 2026
    When the coordinator names "CAM 216" as the camera the swap brings
    Then the swap brings "CAM 216"

  @UC-13 @flow-E2
  Scenario: A start that overlaps another deployment of the camera, or a visit before the placement, is refused
    Given the camera "CAM 217" had a deployment at the station "ST20" from 20 October 2025 to 20 January 2026
    When the coordinator records "CAM 217" at the station "ST03" from 1 October 2025, in the survey "Monitoring 2025"
    Then PACHA says that this start overlaps the deployment of "CAM 217" at "ST20", from 20 October 2025 to 20 January 2026
    When the coordinator changes the start to 15 October 2026 and the survey to "Monitoring 2026"
    Then PACHA records the deployment of "CAM 217" at "ST03"
    When the coordinator adds by hand on 20 October 2026 a revision of that deployment dated 16 October 2025
    Then PACHA says that the date falls before the deployment's placement
    When the coordinator corrects the date to 16 October 2026
    Then PACHA records the revision

  @UC-13 @flow-E3
  Scenario: Deleting a deployment that holds media warns what stops counting and what stays
    Given the deployment of the camera "CAM 209" at the station "ST11" holds 1,230 photos and videos and 2,460 answers
    And the open batches "B26-0903-4f2a" and "B26-0914-b81e" hold 21 and 14 of its sequences
    When the coordinator deletes that deployment on the morning of 19 October 2026
    Then PACHA warns that it holds 1,230 photos and videos and 2,460 answers
    And PACHA warns that "B26-0903-4f2a" and "B26-0914-b81e" hold 21 and 14 of its sequences, which stay there
    And PACHA says that answers given meanwhile count for the consensus rule at once, and only analyses and exports wait for the restore
    And PACHA says that media of another deployment are moved there through Import media
    When the coordinator confirms
    Then PACHA shows the deployment removed

  @UC-13 @flow-E4
  Scenario: A longitude without its minus sign is named as wrong, with its distance from the other deployments
    Given the survey "Monitoring 2026" holds other deployments
    When the coordinator records "CAM 207" at the new station "ST22" in "Monitoring 2026" and types the longitude without its minus sign
    Then PACHA says that the longitude looks wrong
    And PACHA says it puts "ST22" 17,465 km from the other deployments of its surveys
    When the coordinator adds the sign and saves
    Then PACHA records the deployment at "ST22"
    When the coordinator records "CAM 216" at the new station "ST24" in "Monitoring 2026", in a new valley farther from the other deployments than the organisation's setting
    Then PACHA warns that "ST24" stands farther from the other deployments of its surveys than the organisation's setting, and gives the distance
    When the coordinator confirms the value as it is
    Then PACHA records the deployment at "ST24" with that value

  @UC-13 @flow-E5
  Scenario: Nights outside every survey of the deployment are warned of and count in none
    Given the survey "Monitoring 2026" starts on 12 January 2026
    When the coordinator records the camera "PF 1702" at the station "ST18" from 8 January 2026, in "Monitoring 2026"
    Then PACHA warns that 4 nights, 8 to 11 January 2026, fall outside all its surveys and count in none
    And PACHA shows the period of "Monitoring 2026"
    When the coordinator keeps the dates and the survey
    Then PACHA records the deployment from 8 January 2026

  @UC-13 @flow-E6
  Scenario: An end before the last photo with a confirmed time is refused
    Given the card "ST04_R3" of the deployment of "CAM 202" at the station "ST04" is imported
    And it holds photos with confirmed times until 7 October 2026 at 23:51
    When the coordinator ends the deployment on 1 October 2026
    Then PACHA says that "ST04_R3" holds photos with confirmed times until 7 October 2026 at 23:51
    When the coordinator corrects the end to 19 October 2026
    Then PACHA ends the deployment on 19 October 2026

  @UC-13 @flow-E7
  Scenario: A change saved by another coordinator meanwhile is shown before the coordinator saves again
    Given the coordinator is changing the delay of the deployment of "CAM 201" at "ST03", from 15 May 2026, to 10 seconds on the office computer
    And at 14:05 a second coordinator saved the habitat "montane forest" for the same deployment
    When the coordinator saves
    Then PACHA shows the deployment as it is now, with the habitat of 14:05
    When the coordinator makes the change of the delay again on that version
    Then the deployment has the delay of 10 seconds and the habitat "montane forest"

  @UC-13 @flow-E8
  Scenario: A new question of the form is named, and left unmatched its answers are kept as written
    Given PACHA cannot reach the Epicollect project on 21 October 2026
    And the export "visitas-estaciones-2026-10-21.csv" was made after someone added the question "Observaciones" to the form
    When the coordinator imports "visitas-estaciones-2026-10-21.csv"
    Then PACHA uses the saved mapping and names the new column "14_Observaciones", which matches nothing
    When the coordinator leaves "14_Observaciones" unmatched
    Then PACHA saves the new mapping
    And the answers of "14_Observaciones" are kept as written, for viewing only
    And PACHA imports the entries with all the other columns
    Given another export of the project lacks the question of the action
    When the coordinator imports that export
    Then PACHA names the missing question of the action
    And PACHA reads nothing
    When the coordinator matches another question of the export to the action
    Then PACHA saves the new mapping
    And PACHA imports the entries

  @UC-13 @flow-E9
  Scenario: A refused client app is reported with the time PACHA last read entries
    Given PACHA last read the Epicollect project's entries on 19 October 2026 at 17:40
    And a manager of the project removed its client app
    When PACHA tries to read the project on 20 October 2026
    Then PACHA says that Epicollect refuses the client ID and secret
    And PACHA says that it last read entries on 19 October 2026 at 17:40
    When the coordinator gives the client ID and secret of a new client app
    Then PACHA checks the access and shows the project connected with the new client app

  @UC-13 @flow-E10
  Scenario: A file that is not an export of the Epicollect project is refused
    When the coordinator gives PACHA the Excel matrix "st_diversidad_2025.xlsx"
    Then PACHA says it reads only an export of the Epicollect project, in CSV or JSON
    And PACHA says it does not read an Excel matrix in version 1
    And PACHA reads nothing
    When the coordinator gives an export of the project in CSV instead
    Then PACHA reads its entries

  @UC-13 @flow-E11
  Scenario: Entries confirmed meanwhile on another computer are not recorded twice
    Given PACHA shows the same four Epicollect entries on the coordinator's office computer and field laptop on 19 October 2026
    And the coordinator confirmed them on the field laptop at 09:10
    When the coordinator confirms them on the office computer at 09:12
    Then PACHA shows that the four were recorded at 09:10 from the field laptop, by the coordinator
    And PACHA records none of them twice

  @UC-13 @flow-E12
  Scenario: A period without work that covers imported media is warned of and kept with its reason
    Given the deployment of "CAM 204" at the station "ST06" counts 259 trap-nights
    And 59 of its imported photos and videos fall between 6 and 13 July 2026
    When the coordinator records a period without work from 6 to 13 July 2026 with the reason "La cámara se cayó"
    Then PACHA warns that 59 photos and videos already imported fall inside the period
    And PACHA says that those seven nights and those media count neither in the effort nor in the detection rates
    And PACHA says that the media still count for which species were seen
    When the coordinator keeps the period
    Then the deployment counts 252 trap-nights

  @UC-13 @flow-E13
  Scenario: A restore whose camera went elsewhere is given an end before the conflict
    Given on 6 October 2026 the coordinator deleted the deployment of "PF 1702" at the station "ST18", Active since 8 January 2026
    And the field team took "PF 1702" down that day, and on 10 October 2026 it went out to the station "ST19"
    When the coordinator restores the deployment at "ST18" on 19 October 2026
    Then PACHA says that "PF 1702" is Deployed at "ST19" since 10 October 2026, so the deployment cannot come back Active
    And PACHA proposes to end the deployment at "ST18" before then
    When the coordinator gives its end, 6 October 2026, retrieved and working, and confirms
    Then PACHA shows the deployment at "ST18" back in the lists, Ended
    And its media count again
    And "PF 1702" stays Deployed at "ST19"
    And the coordinator can undo the restore until something recorded since depends on it
    Given the coordinator deleted the Active deployment of the camera "PF 1703" at the station "ST17", and "PF 1703" has had no event since
    And another deployment recorded since uses the identifier of that deployment
    When the coordinator restores the deployment at "ST17"
    Then PACHA names the identifier as the only conflict and proposes another identifier
    When the coordinator accepts the identifier and confirms
    Then PACHA shows the deployment at "ST17" back in the lists, Active
    And "PF 1703" is Deployed again at "ST17"

  @UC-13 @flow-E14
  Scenario: Visits that cannot all be true become doubts with a proposed fix, never fixed silently
    Given eight cameras, "CAM 21" among them, were placed on 24 February 2025 and placed again between 22 July and 18 August 2025, 30 to 54 km away, with no retrieval between
    And "CAM 118" was placed on 19 March 2025 and again on 15 July 2025 190 km away, with no later visit at its first place
    And "CAM 119" was placed on 19 March 2025 and again on 15 July 2025 190 km away, and a revision at its first place followed on 2 August 2025
    And "CAM 20" was placed and moved 251 m on 22 August 2025
    And the last stretch of camera 31 has 18 nights, from 21 September to 9 October 2025, whose times the import cannot rebuild
    When the coordinator imports the register of 2025
    Then PACHA marks the first deployment of "CAM 21" as missing its retrieval
    And PACHA proposes to end it at the last photo of its last card with a confirmed time
    And PACHA makes the same proposal for "CAM 118"
    And PACHA offers "CAM 119" as two cameras for the coordinator to name, or as one camera with a missing retrieval
    And the move of "CAM 20" ends its deployment and starts a new one at the new point, at a new station, with a doubt
    And the 18 nights of camera 31 stay out of the effort, marked "hora no recuperable"
    And nothing changes until the coordinator confirms or changes each fix
    When the coordinator confirms each fix
    Then PACHA records the deployments as confirmed

  @UC-13 @flow-E15
  Scenario: A placement typed by hand that an Epicollect entry already holds is offered as that entry and never saved twice
    Given an Epicollect entry not yet registered holds the placement of "CAM 22" at "Rio Claro" on 27 February 2025
    When the coordinator records by hand a deployment of "CAM 22" at "Rio Claro", placed on 27 February 2025
    Then PACHA says, before saving, that an Epicollect entry not yet registered holds a placement of the same camera, at the same station, on the same day
    And PACHA offers to register the entry instead
    When the coordinator registers the entry
    And the coordinator tries again to save the deployment typed by hand
    Then PACHA says the placement is already registered
    And PACHA saves nothing twice
