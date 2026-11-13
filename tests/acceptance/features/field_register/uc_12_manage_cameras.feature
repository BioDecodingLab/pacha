# Acceptance tests of UC-12, Manage cameras, written from the scenarios of the
# approved expanded use case, because those scenarios are the basis of the test
# cases (D-1047). People, owners, stations and camera labels are invented, so
# the repository names no organisation or person (D-1082); every number and
# date is the use case's own. Each scenario starts from its own fixture, so one
# camera label can carry a different history in two scenarios.
Feature: Manage cameras
  The coordinator keeps the register of cameras and records what happens to
  each one. Experts, specialists, annotators and ML practitioners see the list
  and a camera's history read-only, never its owner or its comment.

  Background:
    Given the coordinator is identified
    And the owners "Owl Ridge Trust", "Southridge Institute" and "Partner Fund" are recorded

  @UC-12 @flow-main-create
  Scenario: A registered camera stays Registered until a deployment names it
    Given the make "Bushnell" with its model "119938C" is recorded
    And today is 19 October 2026 by PACHA's clock
    When the coordinator registers the camera "CAM 214" with the make "Bushnell", the model "119938C", the owner "Owl Ridge Trust" and the comment "bought in October 2026"
    Then PACHA shows the camera "CAM 214" Registered
    And the camera "CAM 214" has the make "Bushnell", the model "119938C", the owner "Owl Ridge Trust" and the comment "bought in October 2026"

  @UC-12 @flow-main-update
  Scenario: Dated events change a camera's state, and corrected details keep the earlier identifier as a spelling
    Given the camera "CAM 205" is Faulty, with its last event "retrieved and failed" on 2 June 2026 at the station "ST07"
    And the camera "CAM 213" is Deployed at the station "ST11" since 28 April 2026, with its last event "repaired" on 10 March 2026
    And the camera "CAM 212" is Deployed at the station "ST16", last verified working on 27 August 2026
    And the camera "CAM 224" is Registered
    And the camera "CAM 260" is Registered and the field register's form lists it
    And today is 19 October 2026 by PACHA's clock
    When the coordinator starts the event "repaired" for "CAM 205"
    Then the event's date starts as 19 October 2026
    And PACHA allows the dates from 2 June 2026 to 19 October 2026
    When the coordinator records the event "repaired" for "CAM 205" on 19 October 2026
    Then PACHA shows "CAM 205" Registered, with "repaired" on 19 October 2026 in its history
    When the coordinator corrects the comment of "CAM 205" to "repaired at the October workshop"
    Then "CAM 205" has the comment "repaired at the October workshop"
    When the coordinator starts an event for "CAM 213"
    Then PACHA allows the dates from 28 April 2026 to 19 October 2026
    When the coordinator chooses the event "retrieved and working" for "CAM 213"
    Then PACHA opens the form for visits of Manage deployments
    And PACHA records no event for "CAM 213"
    And "CAM 213" stays Deployed
    When the coordinator records "CAM 212" not found at a visit, stolen, on 19 October 2026, with 27 August 2026 as the last date verified working
    Then "CAM 212" is Lost
    And the deployment of "CAM 212" at "ST16" ends on 27 August 2026
    And the 53 nights between 27 August 2026 and 19 October 2026 count in no effort
    When the coordinator records the event "withdrawn from use" for "CAM 224" with the typed reason "lent to Southridge Institute until December"
    Then "CAM 224" is Retired
    And an expert sees "CAM 224" Retired in its history without the typed reason
    When the coordinator corrects the identifier "CAM 260" to "CAM 226"
    Then a later visit of the field register that names "CAM 260" matches the camera "CAM 226"

  @UC-12 @flow-main-delete
  Scenario: A camera that no deployment names leaves the lists and can be restored
    Given the camera "CAM 211", a "Reconyx" "HyperFire 2", was registered on 8 September 2026
    And no deployment names "CAM 211"
    And today is 19 October 2026 by PACHA's clock
    When the coordinator deletes "CAM 211"
    Then PACHA shows "CAM 211" removed from the lists
    And "CAM 211" is among the deleted cameras that can be restored

  @UC-12 @flow-main-retrieve
  Scenario: The coordinator sees a camera's details and history, and an expert sees them without the owner or the comment
    Given the camera "CAM 205", a "Browning" "Recon Force Elite HP5" owned by "Owl Ridge Trust", is Faulty
    And "CAM 205" has the comment "the screen does not turn on and the sensor has not fired since 2 June"
    And "CAM 205" was registered on 20 February 2025 and retrieved with a failure on 2 June 2026, when the camera "PF 1701" replaced it
    And "CAM 205" had two deployments at the station "ST07", from 4 March to 29 October 2025 and from 2 February to 2 June 2026
    When the coordinator selects "CAM 205"
    Then PACHA shows its identifier, the make "Browning", the model "Recon Force Elite HP5", the owner "Owl Ridge Trust", its comment and the state Faulty
    And PACHA shows its events in order, from its registration on 20 February 2025 to its retrieval with a failure on 2 June 2026
    And PACHA shows its two deployments at "ST07" in order, with no current one
    When an expert selects "CAM 205"
    Then the expert sees "CAM 205" read-only, without its owner or its comment
    And the expert sees its two deployments by the station's code "ST07" only
    And the expert sees its events without coordinates, the field team's names or a reason a coordinator typed

  @UC-12 @flow-main-list
  Scenario: The coordinator narrows the list of cameras by owner, and an expert sees no owner in the list
    Given the cameras "CAM 205", owned by "Owl Ridge Trust", and "PF 1701", owned by "Partner Fund", are registered
    And "PF 1701" is Deployed at the station "ST07"
    When the coordinator asks for the cameras owned by "Owl Ridge Trust"
    Then PACHA lists "CAM 205" with its state and its owner
    And PACHA does not list "PF 1701"
    When an expert asks for the cameras
    Then the expert sees each camera with its state and no owner
    And the expert sees "PF 1701" at the station's code "ST07" only

  @UC-12 @flow-V1
  Scenario: A swap recorded in the form for visits ends one deployment and starts the next without a gap
    Given the camera "CAM 212" is Deployed at the station "ST16" since 4 February 2026
    And the last visit that found "CAM 212" working was the revision of 27 August 2026
    And the card taken out on 19 October 2026 holds no photo with a confirmed time after 27 August 2026
    And the camera "CAM 207" is Registered
    When the coordinator opens, from the cameras, the form for visits of Manage deployments
    And the coordinator records a swap at "ST16" on 19 October 2026, with "CAM 212" not on, the card taken out, the card put in and "CAM 207" brought in
    Then the deployment of "CAM 212" at "ST16" ends on 19 October 2026 as a retrieval with a failure
    And a deployment of "CAM 207" at "ST16" starts on 19 October 2026
    And both deployments belong to the deployment group of "ST16", so the station's dates run on without a gap
    And the deployment of "CAM 212" has a period without work from 27 August 2026
    And those 53 nights leave the effort
    And "CAM 212" is Faulty and "CAM 207" is Deployed
    And the cameras record no event of their own for "CAM 212" or "CAM 207"

  @UC-12 @flow-V2
  Scenario: Cancelling before saving discards the new camera
    When the coordinator starts to register the camera "CAM 214"
    And the coordinator cancels
    Then PACHA discards what the coordinator entered
    And "CAM 214" is not in the list of cameras

  @UC-12 @flow-V3
  Scenario: Cameras registered from a list skip identifiers already in use and propose restoring a deleted camera
    Given the cameras "CAM 205" and "CAM 207" are registered
    And the camera "CAM 211" of "Owl Ridge Trust" is deleted
    And the make "Reconyx" with its model "HyperFire 2" is recorded
    When the coordinator registers the cameras of a list whose rows are:
      | identifier | make    | model       | owner           |
      | CAM 214    | Bushnell | 119938C     | Owl Ridge Trust |
      | CAM 215    |         |             | Owl Ridge Trust |
      | CAM 216    | Bushnell | 119938C     | Owl Ridge Trust |
      | CAM 217    | Reconix | HyperFire 2 | Owl Ridge Trust |
      | CAM 205    | Bushnell | 119938C     | Owl Ridge Trust |
      | CAM 207    | Bushnell | 119938C     | Owl Ridge Trust |
      | CAM 211    | Reconyx | HyperFire 2 | Owl Ridge Trust |
    Then PACHA first asks whether "Reconix" means the recorded make "Reconyx"
    When the coordinator picks "Reconyx"
    Then PACHA registers "CAM 214", "CAM 215", "CAM 216" and "CAM 217" as Registered
    And "CAM 217" is a "Reconyx" "HyperFire 2"
    And PACHA refuses "CAM 205" and "CAM 207" and says which camera already has each identifier
    And PACHA lists the row "CAM 211" with the proposal to restore the deleted camera "CAM 211"
    And PACHA registers nothing for the row "CAM 211" until the coordinator chooses

  @UC-12 @flow-V4
  Scenario: A deleted camera comes back in the state it had before the deletion
    Given the camera "CAM 203", a "Reconyx" "HyperFire 2", was Registered when the coordinator deleted it on 6 October 2026
    And today is 19 October 2026 by PACHA's clock
    When the coordinator asks for the deleted cameras
    Then PACHA lists "CAM 203" without a mark that restoring it needs a fix
    When the coordinator restores "CAM 203"
    Then PACHA finds no conflict
    When the coordinator confirms the restore
    Then PACHA shows "CAM 203" back in the lists, Registered
    When the coordinator asks to undo the restore while nothing recorded since depends on it
    Then PACHA first warns what the undo will change and asks for confirmation
    When the coordinator confirms the undo
    Then "CAM 203" is among the deleted cameras again
    Given a new camera registered since then uses the identifier "CAM 203"
    When the coordinator asks for the deleted cameras
    Then PACHA lists the deleted "CAM 203" with a mark that restoring it needs a fix
    When the coordinator restores the deleted "CAM 203"
    Then PACHA names the new camera that uses "CAM 203" as the conflict
    And PACHA proposes restoring the deleted camera as "CAM 203-b", or under another identifier the coordinator types
    When the coordinator accepts "CAM 203-b" and confirms the restore
    Then PACHA shows "CAM 203-b" back in the lists, Registered
    And the new camera keeps the identifier "CAM 203"

  @UC-12 @flow-V5
  Scenario: Undoing a wrong theft reopens the deployment and keeps both events in the history
    Given the camera "CAM 212" has been Deployed at the station "ST16" since 4 February 2026
    And on 27 August 2026 the coordinator recorded "CAM 212" not found at a visit, stolen, which ended that deployment
    And "CAM 212" has no later deployment
    And no other camera has taken "ST16"
    And today is 19 October 2026 by PACHA's clock
    When the coordinator asks to undo the last event of "CAM 212"
    Then PACHA checks for a later deployment of the camera, then for a newer deployment with media at the station, then for one without media
    And PACHA shows the event, and that "CAM 212" returns to Deployed and its deployment at "ST16" is open again
    When the coordinator confirms
    Then PACHA records a correcting event
    And "CAM 212" is Deployed and its deployment at "ST16" is open
    And the history of "CAM 212" keeps both events
    And this undo cannot itself be undone
    Given the last event of the camera "CAM 218" is its retrieval with a failure from the station "ST20" on 10 October 2026
    And that retrieval added to its deployment at "ST20" a period without work from 1 October 2026
    And "CAM 218" has no later deployment, and no other camera has taken "ST20"
    When the coordinator asks to undo the last event of "CAM 218"
    Then PACHA's window says that "CAM 218" returns to Deployed and its deployment at "ST20" is open again
    And the window also says that 9 nights return to the effort
    When the coordinator confirms
    Then "CAM 218" is Deployed and its deployment at "ST20" is open
    And that deployment has no period without work from 1 October 2026
    And its effort counts those 9 nights again

  @UC-12 @flow-V6
  Scenario: The photos of an imported card propose the camera's make and model
    Given the camera "CAM 213" has stood at the station "ST11" since 28 April 2026, in place of "CAM 209", with no make or model recorded
    And the make "Bushnell" with its model "119938C" is recorded
    And the coordinator confirmed the deployment of "CAM 213" at "ST11"
    When the coordinator imports the card "ST11_R2" into that deployment on 17 October 2026, its photos naming "BUSHNELL" and "119938C"
    Then PACHA proposes the make "Bushnell" and the model "119938C" for "CAM 213"
    And "CAM 213" keeps no make or model until the coordinator confirms
    When the coordinator confirms the proposal
    Then PACHA shows "CAM 213" as a "Bushnell" "119938C"
    And PACHA notes that the make and model came from the card "ST11_R2"
    Given the camera "CAM 219" has no make or model recorded, and the coordinator confirmed its deployment at the station "ST12"
    When the coordinator imports into that deployment a card whose photos name no make or model
    Then PACHA proposes nothing for "CAM 219"
    And the make and model of "CAM 219" stay to be chosen from their lists

  @UC-12 @flow-V7
  Scenario: Undoing a wrong retrieval deletes the newer deployment that holds no media yet
    Given the camera "CAM 210" has been Deployed at the station "ST13" since 3 February 2026
    And on 14 October 2026 the coordinator recorded by mistake that "CAM 210" was retrieved working from "ST13" and that "CAM 208" took its place there
    And the camera "CAM 219" is Deployed at the station "ST12"
    And the deployment of "CAM 208" at "ST13" holds no photos yet
    And today is 19 October 2026 by PACHA's clock
    When the coordinator asks to undo the retrieval of "CAM 210"
    Then PACHA shows that "CAM 210" returns to Deployed and its deployment at "ST13" is open again
    And PACHA shows that the deployment of "CAM 208" at "ST13" is deleted, and can be restored
    And PACHA shows that "CAM 208" returns to Registered
    And PACHA also offers to change the result of the retrieval instead
    When the coordinator confirms the undo
    Then PACHA does all of it at once
    And PACHA shows "CAM 210" Deployed with its deployment at "ST13" open, and "CAM 208" Registered
    And the history of each camera keeps what happened
    And the deployment of "CAM 219" at "ST12" does not change

  @UC-12 @flow-V8
  Scenario: Changing a retrieval's result to a failure removes six nights from the effort
    Given the camera "CAM 210" was retrieved from the station "ST13" on 14 October 2026
    And the coordinator recorded it as "retrieved and working"
    And its last photo dates from 8 October 2026, six nights before the retrieval
    When the coordinator asks to change the result of the retrieval of "CAM 210"
    Then the window opens with one plain sentence
    And the sentence says that "CAM 210" goes from Registered to Faulty
    And the sentence says that 6 nights leave the effort of its deployment at "ST13"
    And the sentence says that the photos at the station stay as they are
    When the coordinator confirms
    Then "CAM 210" is Faulty
    And the history of "CAM 210" keeps the first result and the correction
    And the sampling effort of its deployment at "ST13" no longer counts those 6 nights

  @UC-12 @flow-V9
  Scenario: Confirming a deployment built from the field register registers its new camera
    Given PACHA built from the 2025 field register a deployment of camera 22 at "Rio Claro", from its placement on 27 February 2025 to its retrieval working on 2 July 2025
    And the field team wrote the camera five ways in seven visits: "CAM CT 22", "CAMCT22", "CAM 22", "CAM22" and "CAM CT22"
    And "CAM 22" is not among the cameras
    And the form lists the cameras
    And on 12 March 2026 the field team placed a donated camera at the station "ST18" and typed "CAM-230" in the box for a new camera
    When the coordinator confirms that deployment
    Then PACHA registers the camera "CAM 22" from its five spellings
    And the deployment made "CAM 22" Deployed, and its retrieval on 2 July 2025 leaves it Registered
    When the coordinator imports the field register
    Then PACHA proposes the camera "CAM 230", since no camera on the form's list matches it
    When the coordinator confirms "CAM 230" as new
    Then "CAM 230" enters the cameras
    And its deployment at "ST18" makes "CAM 230" Deployed
    Given the camera "CAM 25" is Deployed at the station "ST19" by a 2026 deployment the coordinator confirmed earlier
    And PACHA built from the 2025 field register a deployment of "CAM 25" with four visits
    When the coordinator confirms that 2025 deployment
    Then the four visits join the history of "CAM 25"
    And "CAM 25" stays Deployed at "ST19", because only its latest confirmed deployment by date sets its state
    Given the camera "CAM 211" of "Owl Ridge Trust" is deleted
    And PACHA built from the field register a deployment whose visits name camera 211 of "Owl Ridge Trust"
    When the coordinator confirms that deployment
    Then PACHA first proposes restoring the deleted camera "CAM 211" with its history
    When the coordinator confirms the restore
    Then "CAM 211" is back in the lists with its history
    And the confirmed deployment names "CAM 211"

  @UC-12 @flow-E1
  Scenario: An identifier that another camera already has is refused, and a deleted camera's identifier proposes its restore
    Given the camera "CAM 205", a "Browning" "Recon Force Elite HP5", is Faulty
    And the camera "CAM 211" of "Owl Ridge Trust" was deleted on 19 October 2026
    And the camera "CAM 213" is registered
    When the coordinator registers a camera of "Owl Ridge Trust" with the identifier "CAM 205"
    Then PACHA says that "CAM 205" is already the "Browning" "Recon Force Elite HP5", Faulty
    And PACHA keeps what the coordinator entered
    When the coordinator corrects the identifier to "CAM 214"
    Then PACHA shows the camera "CAM 214" Registered
    When the coordinator corrects the identifier of "CAM 213" to "CAM 211"
    Then PACHA only says that the deleted camera "CAM 211" holds the identifier
    When the coordinator registers a camera of "Owl Ridge Trust" with the identifier "CAM 211"
    Then PACHA proposes restoring the deleted camera "CAM 211" with its history
    When the coordinator declines the restore and keeps "CAM 211" for the new camera
    Then PACHA shows the new camera "CAM 211" Registered
    When the coordinator later restores the deleted camera "CAM 211"
    Then PACHA names the new camera "CAM 211" as the conflict
    And PACHA proposes restoring the deleted camera under another identifier, such as "CAM 211-b"

  @UC-12 @flow-E2
  Scenario: An event that does not fit the camera's state is refused with the events that fit
    Given the camera "CAM 209" has been Lost at the station "ST11" since 28 April 2026
    When the coordinator records the event "repaired" for "CAM 209"
    Then PACHA says that "CAM 209" is Lost
    And PACHA says that from Lost only "recovered", "recovered damaged" and "written off" fit
    When the coordinator records the event "recovered" for "CAM 209"
    Then "CAM 209" is Registered

  @UC-12 @flow-E3
  Scenario: Deleting a camera that deployments name warns first and keeps their link
    Given the camera "CAM 205" is named by two ended deployments at the station "ST07", one of the 2025 survey and one of the 2026 survey
    And today is 19 October 2026 by PACHA's clock
    When the coordinator deletes "CAM 205"
    Then PACHA warns that two deployments name it, at "ST07", and that neither is still open
    And PACHA warns that those deployments keep their link to it and show it as deleted
    When the coordinator confirms
    Then "CAM 205" leaves the lists
    And its deployments, their photos and their trap-nights stay as they were
    And "CAM 205" can be restored
    Given the camera "CAM 213" is named by an ended deployment of the 2025 survey at the station "ST11" and by the open deployment of the 2026 survey there
    And "CAM 213" is Deployed
    When the coordinator deletes "CAM 213"
    Then PACHA warns that two deployments name it, at "ST11", and that the deployment of the 2026 survey is still open
    When the coordinator confirms
    Then "CAM 213" leaves the lists and stays Deployed
    And its deployment of the 2026 survey at "ST11" stays open
    And a card of "CAM 213" is still imported into that deployment
    And PACHA refuses to place "CAM 213" in any new deployment
    When the next visit at "ST11" is recorded
    Then that visit ends the deployment of "CAM 213" at "ST11"

  @UC-12 @flow-E4
  Scenario: An event dated outside the dates allowed records nothing
    Given the camera "CAM 205" is Faulty, with its last event "retrieved and failed" on 2 June 2026
    And the camera "CAM 213" is Deployed at the station "ST11" since 28 April 2026, with its last event "repaired" on 10 March 2026
    And today is 19 October 2026 by PACHA's clock
    When the coordinator records the event "repaired" for "CAM 205" on 20 May 2026
    Then PACHA says that the dates allowed run from 2 June 2026 to 19 October 2026
    And PACHA records nothing
    When the coordinator corrects the date to 19 October 2026
    Then "CAM 205" is Registered
    When the coordinator records "CAM 213" not found at a visit on 20 April 2026
    Then PACHA says that the dates allowed run from 28 April 2026, the start of its current deployment, to 19 October 2026
    And PACHA records nothing until the coordinator corrects the date

  @UC-12 @flow-E5
  Scenario: A change saved by another coordinator meanwhile is shown before the coordinator saves again
    Given the coordinator is changing the comment of "CAM 212" on the office computer to "carries a 64 GB card since the October visit"
    And at 14:05 a second coordinator, on the field computer, saved the comment "battery changed on 17 October, the strap is worn" on "CAM 212"
    When the coordinator saves
    Then PACHA shows "CAM 212" as it is now, with the change of 14:05
    When the coordinator makes the change again on that version, keeping both notes
    Then "CAM 212" carries both notes
    Given the last event of "CAM 212" is "not found at a visit, stolen" on 27 August 2026
    And the coordinator asked to undo it, and PACHA's window names that event
    And at 14:05 the second coordinator, on the field computer, recorded another event of "CAM 212"
    When the coordinator confirms the undo
    Then PACHA refuses the undo, because the last event of "CAM 212" is no longer the one its window named
    And PACHA shows "CAM 212" as it is now
    And nothing is undone
    When the coordinator asks again to undo the last event of "CAM 212"
    Then PACHA's window names the event of 14:05

  @UC-12 @flow-E6
  Scenario: A new make close to a recorded one asks which the coordinator means
    Given the make "Reconyx" with its model "HyperFire 2" is recorded
    When the coordinator registers "CAM 214" and adds the make "Reconix"
    Then PACHA names the recorded make "Reconyx" and asks which the coordinator means
    When the coordinator picks "Reconyx" and its model "HyperFire 2"
    Then "CAM 214" is a "Reconyx" "HyperFire 2"
    And the list of makes keeps one spelling

  @UC-12 @flow-E7
  Scenario: Photos that name another make, model or serial number warn of a card in the wrong deployment
    Given the camera "CAM 204" at the station "ST06" is recorded as a "Reconyx" "HyperFire 2"
    And the "Bushnell" "119938C" cameras deployed are "CAM 201" at "ST03" and "CAM 202" at "ST04"
    When the coordinator imports the card "ST06_R5" into the deployment of "CAM 204" on 17 October 2026, its photos naming "BUSHNELL" "119938C"
    Then PACHA shows both makes and models
    And PACHA warns that the card may be in the wrong deployment, or the make and model of "CAM 204" wrong
    When the coordinator corrects "CAM 204" to a "Bushnell" "119938C" and records the serial number its photos carry
    Then the warning goes
    When a card of "CAM 202" is imported into the deployment of "CAM 204" by mistake, its photos carrying another serial number
    Then PACHA warns in the same way, although the make and model match
    When the coordinator chooses the deployment of "CAM 202" at "ST04" for the card
    Then the card belongs to the deployment of "CAM 202" at "ST04"

  @UC-12 @flow-E8
  Scenario: The undo is refused when the newer deployment at the station already holds photos
    Given on 2 June 2026 the field team retrieved "CAM 205" from the station "ST07" and left "PF 1701" in its place
    And the coordinator recorded both
    And the deployment of "PF 1701" at "ST07" holds 3,918 photos from two cards
    And today is 19 October 2026 by PACHA's clock
    When the coordinator asks to undo the retrieval of "CAM 205"
    Then PACHA refuses the undo and says that those photos show the replacement happened
    And PACHA names the deployment of "PF 1701" at "ST07"
    And PACHA offers to change the result of the retrieval instead
    When the coordinator declines the offer
    Then "CAM 205" stays Faulty
    And its deployment at "ST07" still ends on 2 June 2026
    And the deployment of "PF 1701" and its photos stay as they were
    Given the last event of the camera "CAM 213" is "not found at a visit, lost" at the station "ST11"
    And the camera "CAM 219" was deployed at "ST11" since, and its deployment holds photos
    When the coordinator asks to undo the last event of "CAM 213"
    Then PACHA refuses the undo in the same way and names the deployment of "CAM 219" at "ST11"
    And PACHA offers nothing else, because only a retrieval can have its result changed
    And nothing changes

  @UC-12 @flow-E9
  Scenario: A later deployment of the camera blocks the undo and the change of the retrieval's result
    Given the camera "CAM 202" was retrieved working from the station "ST04" on 19 October 2026
    And "CAM 202" went out to the station "ST22" on 22 October 2026
    And today is 23 October 2026 by PACHA's clock
    When the coordinator asks to undo the retrieval of "CAM 202"
    Then PACHA refuses, because "CAM 202" has a deployment at "ST22" since 22 October 2026
    And PACHA names the deployment at "ST22"
    And PACHA names the ended deployment of "CAM 202" at "ST04", whose retrieval result the coordinator can correct in Update of Manage deployments
    And nothing changes
    When the coordinator asks to change the result of the retrieval of "CAM 202"
    Then PACHA refuses in the same way
    And nothing changes
    Given "CAM 202" in fact stopped working at "ST04" on 13 October 2026
    When the coordinator corrects the retrieval result of the deployment of "CAM 202" at "ST04" to a failure, in Update of Manage deployments
    Then the deployment at "ST04" gains a period without work from 13 October 2026 to its retrieval on 19 October 2026
    And the sampling effort of the deployment at "ST04" no longer counts those 6 nights
    And "CAM 202" stays Deployed at "ST22"

  @UC-12 @flow-E10
  Scenario: The last date verified working cannot fall before the last photo with a confirmed time
    Given the camera "CAM 206" has stood at the station "ST09" since 3 March 2026
    And its card "ST09_R2", taken out at the revision of 30 July 2026, is imported and holds photos up to 30 July 2026
    And only the photos up to 12 July 2026 have a confirmed time
    And today is 19 October 2026 by PACHA's clock
    When the coordinator records "CAM 206" not found at a visit, stolen, with 10 July 2026 as the last date verified working
    Then PACHA refuses the date and says that the earliest date allowed is 12 July 2026
    And "CAM 206" stays Deployed and its deployment stays open
    When the coordinator corrects the last date verified working to 30 July 2026
    Then PACHA ends the deployment of "CAM 206" on 30 July 2026
    And PACHA shows "CAM 206" Lost
