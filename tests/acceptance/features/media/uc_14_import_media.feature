# One scenario per flow of UC-14, written from the flow's own scenario (D-1047).
# Every person, card, camera, station, survey and backup drive is invented; every number comes from the use case (D-1082).
# UC-14 has no exception E1, so the exceptions start at E2.

Feature: Import media
  A coordinator imports the photos and videos of a card under its deployment,
  at the visit that took the card out: the first such visit after the card's
  first photo. PACHA groups the media into sequences by the grouping interval,
  and the models in use then classify them on the computer that imported them.

  @UC-14 @flow-main
  Scenario: A coordinator imports the last card of a station
    Given Greta is a coordinator
    And card CAM03_R4 is the last card of station CAM03 in survey «Survey 2025»
    And the folder's name matches station CAM03 by the project's pattern
    And the card holds 2,412 files that carry GPS coordinates
    And no coordinator turned on a model for a field other than the species
    When on 3 November 2025 Greta gives card CAM03_R4 with the grouping interval of 30 seconds
    Then PACHA shows the card's visit and the retrieval that took it out
    And PACHA shows that the card holds 2,412 files that carry GPS coordinates, with the period they span
    And PACHA shows that no file falls outside the deployment's period and no file is already imported
    And PACHA shows 702 sequences at 30 seconds
    And PACHA suggests 60 seconds, a round value inside the widest stretch where the number of sequences does not change
    When Greta keeps 30 seconds and confirms the import
    Then PACHA copies and checks the files, recording each file as it copies it
    And the 2,412 originals go only to the coordinators' folder
    And the shared folder receives copies without the GPS tags, so no shared file holds the camera's exact place
    And PACHA shows the media, their 702 sequences and the deployment Ingested
    And PACHA shows the share of night media, measured from CAM03's generalised position and its height band of 500 m, the same figure for every role
    And PACHA says that MegaDetector v6 and PACHA-Species v3 are classifying the card's 702 sequences on this computer, a task Greta can follow and cancel
    And no other field's model runs

  @UC-14 @flow-V1
  Scenario: A coordinator imports again a card whose earlier copy was cut
    Given the import of card CAM05_R4 on 3 November 2025 left 37 files that failed their check and 12 files it never copied
    And 3 of the card's sequences that will change carry answers by Nadia and Bruno, annotators
    When on 4 November 2025 Greta, a coordinator, gives card CAM05_R4 again
    Then PACHA lists the 49 files whose earlier copy failed or is missing
    When Greta confirms
    Then PACHA copies only those 49 files
    And PACHA shows the 37 files replaced and the 12 files added, with no record duplicated
    And 11 of the 12 added files join the existing sequences they fall within at 30 seconds
    And 1 added file starts a sequence of its own
    And PACHA joins no two sequences
    And PACHA names the 14 sequences that gained or changed photos and the new one
    And the 3 of them that carry answers go to the experts for a look
    And PACHA tells Nadia, Bruno and the coordinators
    And the models run again on the 15 sequences

  @UC-14 @flow-V2
  Scenario: A coordinator gives a card that was already imported in full
    Given the 2,106 files of card CAM03_R3 are recorded since 10 September 2025
    When Greta, a coordinator, gives card CAM03_R3 again
    Then PACHA shows that every file is already recorded, since 10 September 2025
    When Greta cancels the import
    Then nothing changes

  @UC-14 @flow-V3
  Scenario: A coordinator moves media imported into the wrong deployment before anyone answered them
    Given on 10 September 2026 Greta, a coordinator, imported card CAM06_R5 into CAM04's deployment by mistake
    And its 1,744 media made 508 sequences, which nobody has answered and no open batch holds
    And the model's guesses on 3 of those sequences name an Andean bear, a sensitive species
    When on 19 October 2026 Greta selects the media and CAM06's deployment in survey «Survey 2026»
    Then PACHA makes station CAM06 protected before the move shows
    And everyone but coordinators now sees station CAM06 at about 11 km
    And PACHA shows the media moved to CAM06's deployment
    And PACHA shows the sequences regrouped in both deployments and both deployments' figures recomputed
    And card CAM06_R5 moves with its 1,744 media to the visit of CAM06 that took it out
    And PACHA computes the states of both deployments again
    And MegaDetector v6 and PACHA-Species v3 run again on the regrouped sequences

  @UC-14 @flow-V4
  Scenario: A coordinator imports time-lapse photos
    Given the field team set the camera of card CAM16_R5 to take one photo every 30 minutes
    When Greta, a coordinator, imports card CAM16_R5 and says its files are time-lapse photos
    Then PACHA leaves the grouping interval empty
    And PACHA makes each of the 2,016 photos a sequence of its own
    And batches, answers and analyses treat each of those sequences as any sequence

  @UC-14 @flow-V5
  Scenario: A coordinator restores media missing from the cloud store
    Given at a synchronisation on 18 October 2026, Greta's computer does not find 14 files of card CAM04_R5 in the organisation's cloud store
    And 3 of the 14 files are originals that carry GPS coordinates, kept in the coordinators' folder
    And photo 10140230.JPG, one of the 14, waits in «Papelera», where a coordinator sent it on 17 October
    And on 16 October a coordinator sent a 15th photo of that card, 10140207.JPG, to «Papelera» with her reason and emptied the bin the same day
    And the backup on the external drive BACKUP-01 has not run since, so it still holds photo 10140207.JPG
    When Greta, a coordinator, selects CAM04's deployment
    Then PACHA asks for the coordinators' backup password
    When Greta types the backup password
    Then PACHA shows the 14 files restored from the verified backup on BACKUP-01
    And the 3 originals return to the coordinators' folder
    And photo 10140230.JPG returns to «Papelera» until 16 November
    And the other 10 files return to the shared folder without GPS tags
    And PACHA skips photo 10140207.JPG, which stays out of the cloud store, its record marked «borrado»
    And no record changes

  @UC-14 @flow-V6
  Scenario: A coordinator cancels the import of a folder that holds half a card
    Given the field team is still copying card CAM04_R5 from the SD card into its folder
    When Greta, a coordinator, starts the import of CAM04_R5
    And Greta sees that the folder holds only half the card and cancels
    Then PACHA copies nothing

  @UC-14 @flow-V7
  Scenario Outline: The card's visit is a revision at which the camera kept recording
    Given on 8 September 2026 the field team swapped the card of UNIT 201 at station CAM03 at a service visit
    And the camera keeps recording
    And <earlier_import>
    When Greta, a coordinator, imports card CAM03_R5
    Then PACHA shows that the card's visit is that revision, which kept the deployment Active
    And PACHA shows the media and their sequences
    And the deployment is <state> after the import

    Examples:
      | earlier_import                                                                        | state                                    |
      | no card of the deployment's retrieval is imported yet                                 | Active, and the next card will add to it |
      | an archive imported CAM03_R6, the card of the deployment's retrieval, before CAM03_R5 | Ingested, as it was before CAM03_R5      |

  @UC-14 @flow-V8
  Scenario: A coordinator regroups a card's sequences before anyone answered them
    Given Greta, a coordinator, has just imported card CAM06_R5 with 30 seconds
    And the card holds no time-lapse photos
    And nobody has answered its 508 sequences yet
    And the models' run on the card is at sequence 300 of 508
    When Greta sees that a deer's visits are split into two sequences each and gives 60 seconds
    Then PACHA shows the sequences regrouped, 463 now
    And the models' run restarts on the 463 new sequences

  @UC-14 @flow-V9
  Scenario: A coordinator imports an archive of many cards from a shared drive
    Given the organisation's shared Drive holds the folder «Survey 2025», a tree of locality folders that hold revision folders like CAM03_R1
    And the folder holds 40 cards, 98,000 files and 1.5 TB in all
    And cards CAM09_R1 to CAM09_R3 come from a camera that writes GPS coordinates, 7,236 files in all
    And the camera of card CAM06_R3 lost its clock
    And card CAM07_R4 holds files of the station's second camera
    When Greta, a coordinator, picks the folder «Survey 2025» and the pattern of the project's folder names
    Then PACHA reads the tree once, without downloading the photos
    And PACHA proposes each card folder with its deployment and visit, grouped by deployment
    And PACHA proposes the survey «Survey 2025», read from the campaign folder, for each deployment
    When Greta confirms the survey, confirms, corrects or skips each proposal, completes CAM08's deployment, and assigns or skips the folders that match nothing
    Then before it starts, PACHA gives at least 2 days for the archive, mostly the upload at Drive's limit of 750 GB a day
    And PACHA imports the cards one by one, copying them and never moving them
    And the source folders in the Drive stay as they were
    And Drive copies the originals of CAM09_R1 to CAM09_R3 only into the coordinators' folder
    And the 7,236 files of those cards pass once through this computer, which uploads their copies without the tags to the shared folder
    And when PACHA finishes, cards CAM06_R3 and CAM07_R4 wait in «Tarjetas por resolver»
    And the sequences of those two cards enter no batch while they wait
    And the other cards are imported
    When Greta resolves card CAM06_R3
    Then card CAM06_R3 leaves «Tarjetas por resolver»

  @UC-14 @flow-V10
  Scenario: A coordinator cancels an archive import while it copies
    Given Greta, a coordinator, is importing the 40 cards of «Survey 2025» from the organisation's Drive
    And 1,100 files of card 31 are already copied inside Drive
    When Greta cancels the archive import at card 31
    Then PACHA shows the 30 cards finished, which stay imported
    And PACHA shows card 31 discarded whole
    And PACHA removes the 1,100 files of card 31 from the coordinators' folder and from the shared folder
    And nothing of card 31 stays in the cloud store
    When Greta imports the archive again
    Then PACHA hides the 30 folders already imported, which Greta can show again

  @UC-14 @flow-V11
  Scenario: The card's visits are not in PACHA yet
    Given no visit of 2025 of camera UNIT 22 is in PACHA
    And the photos of card UNIT22_R1 end on 28 March 2025
    And Epicollect holds four entries of the station: placed on 27 February, revised on 28 March and on 7 May, and retrieved working on 2 July
    And card UNIT22_R2 sits in the same folder
    When Greta, a coordinator, imports card UNIT22_R1 from her computer
    Then PACHA says that the folder's name matches no station by the project's pattern
    When Greta maps the folder once to station Hollow Creek
    Then PACHA keeps the mapping
    And PACHA proposes the whole deployment from Epicollect, with its four entries as its visits
    When Greta confirms
    Then PACHA records the deployment with its visits
    And card UNIT22_R1 goes to the revision of 28 March
    And card UNIT22_R2 finds the revision of 7 May by itself
    Given camera UNIT 216 was set up at the new station CAM15 on 21 September 2026 with no entry in Epicollect
    When Greta imports card CAM15_R1 of UNIT 216
    Then PACHA finds nothing to propose
    And Greta registers the card's deployment herself

  @UC-14 @flow-V12
  Scenario: A coordinator moves media whose sequences carry answers or sit in an open batch
    Given card CAM06_R5 was imported into CAM04's deployment by mistake
    And of its 508 sequences, 38 carry answers, 2 of them naming an Andean bear, a sensitive species
    And another 20 sequences sit in the open batch of Bruno, an annotator
    And a dataset version already holds some of the card's sequences
    When on 19 October 2026 Greta, a coordinator, moves the card's media to CAM06's deployment in survey «Survey 2026»
    Then PACHA says that 38 sequences carry answers and 20 sit in an open batch
    When Greta confirms
    Then PACHA makes station CAM06 protected before the move shows, so everyone but coordinators sees it at about 11 km
    And PACHA moves the 508 sequences whole, the 38 with their answers, and regroups none
    And Bruno's batch keeps its 20 sequences, now at CAM06
    And the card moves with its media to the visit of CAM06 that took it out
    And PACHA recomputes both deployments' states and figures
    And the dataset version keeps its sequences as they were
    And PACHA marks the dataset version and its evaluations with the list of those media, now at CAM06

  @UC-14 @flow-V13
  Scenario Outline: Nobody will annotate the card, and its species come from the models alone
    Given Sven, the organisation's biologist, holds the expert role and wants the species of card CAM11_R3 from the models alone
    And the card holds 200 sequences: 170 of photos and 30 with a clip
    And no category of PACHA-Species v3 is automated yet
    When Greta, a coordinator, imports card CAM11_R3
    Then at the end of the import PACHA says that PACHA-Species v3, on the boxes of MegaDetector v6 at its detection threshold of 0.2, is classifying the card's 200 sequences
    And PACHA estimates about 1 s per photo sequence and about 12 s per clip sequence, 530 s in all, about 9 minutes on Greta's laptop's processor
    And Greta follows the run in Follow background work
    When <run_end>
    And Sven reads the card at the evidence level model, «Solo modelos», in Analyse observations
    Then no label counts by itself
    And PACHA lists apart for a person <listed_apart>

    Examples:
      | run_end                                                                                     | listed_apart                                                                                                                             |
      | the run ends                                                                                | the species labels of the 177 sequences where MegaDetector v6 found an animal, and the 23 where it found nothing, never counted as empty |
      | Greta cancels the run at minute 8, so the run writes nothing and nothing restarts by itself | all 200 sequences, as sequences without a model result, each with «Ejecutar el modelo ahora»                                             |

  @UC-14 @flow-V14
  Scenario: A coordinator corrects a clock that ran one hour fast all season
    Given card CAM03_R4 was imported on 3 November 2025 with 2,412 files in 702 sequences, many already answered
    And the control photos of the card read 15:12, while the field form records the retrieval visit at 14:12
    When in December 2025 Greta, a coordinator, selects the card and opens the time correction from its control photos
    And Greta gives the control photos' real time from the field form
    Then PACHA moves the card's 2,412 files back one hour and keeps the camera's times beside them
    And PACHA measures the card's share of night media again
    And the 702 sequences keep their grouping
    And PACHA checks the card again with the corrected times
    And the card's first photo still falls after the same visits, so the card stays at its retrieval
    And no file falls outside the deployment's period

  @UC-14 @flow-V15
  Scenario: A coordinator cancels the import of a card while it copies
    Given Greta, a coordinator, is copying card CAM08_R2, 2,050 files, on the office computer
    When at file 900 Greta cancels the import in Follow background work
    Then PACHA discards the card whole: it removes the 900 files copied and their records
    And nothing of the card reaches the cloud store
    And CAM08's deployment and visits stay as they were
    When the next day Greta gives the card again
    Then PACHA copies the card from the start

  @UC-14 @flow-E2
  Scenario: The card's first photos fall before the deployment's start
    Given CAM13's deployment starts on 12 January 2026
    And the team set the camera up on 10 January
    And card CAM13_R1 begins with 38 photos taken on 10 and 11 January
    When Greta, a coordinator, imports card CAM13_R1 into CAM13's deployment
    Then PACHA shows the 38 photos with their times as outside the deployment's period
    And PACHA treats their times as confirmed, since they are the card's first photos
    When Greta says the photos belong to this deployment and corrects its start
    Then PACHA shows the card's visit and what it read again, with no file outside the period

  @UC-14 @flow-E3
  Scenario: The card reader comes loose during the copy
    Given card CAM07_R5 holds 2,136 files
    When Greta, a coordinator, imports the card and the card reader comes loose after 1,206 files arrived
    Then PACHA shows 1,150 files that passed their check
    And PACHA shows 56 files that arrived unchecked, marked unverified
    And PACHA shows the 930 missing files
    And the import fails
    When Greta gives the card again
    Then PACHA copies only the 56 unverified files and the 930 missing files

  @UC-14 @flow-E4
  Scenario: The camera's clock stopped and wrote one same time on 214 photos
    Given card CAM07_R3 holds 3,150 photos of the deployment that ran from 4 March to 29 October 2025
    And in May the clock stopped at a moment nobody knows and wrote 214 photos at 1 January 2019, 00:00
    And at the revision of 15 July the technician changed the batteries, set the clock and only then took the control photo
    And the revision's entry carries no answer on the clock
    And the retrieval's arrival photo reads 29 October 2025 at 10:58
    When Greta, a coordinator, imports the card
    Then PACHA shows where the times leave the deployment's period: the 214 photos with one same time
    And PACHA offers the control photos of the visits' Epicollect entries
    When Greta picks on the card the team's photos at installation, at the revision and at retrieval
    Then PACHA marks those photos camera setup
    When Greta gives their real times from the field form: 4 March 2025 at 09:15, 15 July 2025 at 10:02 and 29 October 2025 at 11:02, each the time the photo shows
    Then PACHA takes the revision's arrival photo, the last of the 214, and asks whether it shows the team arriving
    When Greta says yes
    Then PACHA finds that the clock read 1 January 2019 at 00:00 when the team arrived on 15 July at 10:00
    And PACHA finds that the clock failed between the installation and the revision
    And the 1,616 photos from 4 March to the jump in May keep their times
    And the 1,320 photos after the revision keep their times
    And the retrieval's arrival photo lies within 30 minutes of the visit, so the clock was right then
    And the 214 photos keep their camera time and are marked with timestamp issues and «hora no recuperable»
    And each of the 214 photos is a sequence of its own, never one sequence of 214
    And the 214 photos count for the species seen and stay out of the activity patterns
    And the nights from the last photo with a confirmed time in May to the revision of 15 July are marked «hora no recuperable» and stay out of the deployment's trap-nights
    And PACHA shows the corrected period and sequences, with no file outside the period
    When Greta confirms the visit and the import
    Then PACHA imports the card

  @UC-14 @flow-E5
  Scenario: Some files have no readable time
    Given six files of card CAM20_R5 have no time in their metadata
    When Greta, a coordinator, imports the card
    Then PACHA lists the six files
    When Greta leaves the six files out and confirms the import
    Then PACHA leaves the six files on the card and records none of them
    And PACHA imports the other files
    And PACHA lists the six files in the result of the import

  @UC-14 @flow-E6
  Scenario: A video cannot be decoded
    Given one video of card CAM13_R5 was cut when the battery died
    When Greta, a coordinator, imports the card
    Then PACHA shows the result of the import with that video marked unreadable
    And PACHA says why: the file ends before its last frame
    And PACHA keeps the video as a medium of the deployment
    And the video enters no batch until it is repaired

  @UC-14 @flow-E7
  Scenario: Some files come from the station's second camera
    Given station CAM07 has two cameras side by side
    And 212 files of card CAM07_R4 carry the serial number of the second camera
    When Greta, a coordinator, imports card CAM07_R4
    Then PACHA shows the 212 files of the second camera
    When Greta says they belong to the second camera's deployment
    Then PACHA reads the card again with the 212 files placed there

  @UC-14 @flow-E8
  Scenario: The card would leave less than 2 GB free
    Given card CAM04_R6 holds 58.4 GB
    And Greta's computer has 21.7 GB free
    When Greta, a coordinator, imports card CAM04_R6
    Then PACHA says the card's size, 58.4 GB, and the free space, 21.7 GB
    And the import fails

  @UC-14 @flow-E9
  Scenario: The grouping interval is zero
    When Greta, a coordinator, types 0 seconds as the grouping interval
    Then PACHA says that the interval must be more than 0 seconds
    When Greta types 30 seconds
    Then PACHA accepts the interval

  @UC-14 @flow-E10
  Scenario: Two files share a name because the camera restarted its numbering
    Given the camera of CAM20 restarted its file numbering after a battery change
    And card CAM20_R4 holds two files named 06120001.JPG with different times and content
    When Greta, a coordinator, imports card CAM20_R4
    Then PACHA shows both files, told apart by their times and content
    And PACHA imports both files

  @UC-14 @flow-E11
  Scenario: Some files are already recorded under another deployment
    Given 120 files of card CAM06_R4 are already recorded under CAM04's deployment in survey «Survey 2026»
    When Greta, a coordinator, imports card CAM06_R4
    Then PACHA shows the 120 files with CAM04's deployment
    When Greta leaves them out
    Then PACHA shows the card's visit and what it read again, without the 120 files

  @UC-14 @flow-E12
  Scenario: The card's sequences carry answers and cannot be regrouped
    Given 212 sequences of card CAM13_R4 carry answers
    When Greta, a coordinator, tries to regroup card CAM13_R4 with 60 seconds
    Then PACHA lists the 212 sequences that carry answers
    And nothing changes

  @UC-14 @flow-E13
  Scenario: A missing photo has no verified copy and its card was formatted
    Given photo 10140221.JPG of card CAM20_R5 is missing from the cloud store
    And the backup holds no verified copy of it
    And the SD card was already formatted
    When Greta, a coordinator, restores the photo
    Then PACHA says that no verified copy is available
    When Greta marks the medium lost with the reason «tarjeta formateada»
    And Greta has its sequence annotated from the other two photos, marked incomplete
    Then PACHA shows the medium lost, with its record and metadata kept
    And the deployment's trap-nights do not change

  @UC-14 @flow-E14
  Scenario: The source folders were not shared with the coordinator's account
    Given the folders of «Survey 2025» on the organisation's Drive are not shared with Greta's account
    When Greta, a coordinator, picks the folder «Survey 2025» for an archive import
    Then PACHA says that the folders were not shared with her account
    When the drive's owner shares the folders with Greta's account
    And Greta picks the folder again
    Then PACHA reads the folder tree

  @UC-14 @flow-E15
  Scenario: The backup drive is not connected
    Given 14 files of card CAM04_R5 are missing from the cloud store
    And their verified copy lives on the external drive BACKUP-01, which is in the office safe
    When Greta, a coordinator, asks to restore the 14 files
    Then PACHA says that the verified copy lives on BACKUP-01, which is not connected
    And PACHA restores nothing
    When the next morning Greta connects BACKUP-01 and asks again
    Then PACHA restores the 14 files

  @UC-14 @flow-E16
  Scenario: The same card is imported from two computers at once
    Given card CAM03_R5 holds 1,980 files
    And Greta, a coordinator, gives the card on the office computer at 10:00
    When Greta gives the card again on her field laptop at 10:01, before the office import has recorded any file
    Then the laptop shows none of the 1,980 files already imported
    When Greta confirms on the laptop
    Then both computers copy the card at once, each recording each file as it copies it
    And the laptop meets the 1,200 files that the office computer recorded between 10:02 and 10:15
    And the laptop shows those files by their fingerprints, imported by Greta, with the times
    And the laptop records none of them twice and goes on with the rest
    And the laptop records the card's last file at 10:21
    And the laptop alone groups the 1,980 files into sequences and starts the models' run
    And both computers show the result of the import
    And each of the 1,980 files is recorded once
    Given Greta gives card CAM03_R5 on the office computer at 10:00 and on her field laptop at 10:01
    And both computers copy the card at once
    When at 10:10 Greta cancels the office import
    Then the office computer removes the files it copied and their records
    And the laptop also copies the files it had skipped
    And each of the 1,980 files is recorded once

  @UC-14 @flow-E17
  Scenario: The deployment is deleted from another computer during the import
    Given Greta, a coordinator, is importing card CAM12_R2 on her field laptop
    When Greta deletes CAM12's deployment on the office computer, thinking it a duplicate
    Then the laptop shows the deployment as it is now, deleted
    When Greta restores the deployment
    Then the import returns to the card's visit and what it read
    And the files already recorded stay with CAM12's restored deployment
    When Greta confirms again
    Then the import goes on with the rest of the files

  @UC-14 @flow-E18
  Scenario: The card cannot be read at all
    Given the SD card of CAM21 cracked in the field
    And UNIT 211's deployment has no other card
    When Greta, a coordinator, inserts the card
    Then PACHA says the card cannot be read
    And the import fails
    When Greta tries another reader
    Then PACHA says the card cannot be read
    When Greta ends UNIT 211's deployment without media
    Then PACHA marks the deployment's nights as worked without data

  @UC-14 @flow-E19
  Scenario: The arrival photo lies beyond the tolerance and shows the team arriving
    Given camera UNIT 205 stands at station CAM07 from 4 March 2025
    And in May its batteries sag and its clock restarts 5 hours behind
    And on 15 July at 10:00 the team arrives for a revision, and the camera writes 05:00 on its photo of them
    And the technician sets the clock and takes the control photo, on which the camera writes 10:03, the time typed in the visit
    And the visit carries no answer on the clock
    And the organisation's tolerance is 30 minutes
    And a photo read as 12 May at 03:10 follows one read as 12 May at 07:55
    When Greta, a coordinator, imports card CAM07_R3
    Then PACHA shows the last file before the visit's control photo, read as 05:00, beside the visit's 10:00
    And PACHA asks whether that photo shows the team arriving
    When Greta says yes
    Then PACHA marks the photo camera setup
    And PACHA measures the clock's error on arrival: 5 hours behind
    And PACHA finds that the clock failed between the placement of 4 March, whose control photo shows no error, and the revision
    And PACHA moves the photos from the jump of 12 May to 15 July forward by 5 hours, keeping the camera's times beside them
    And PACHA leaves the earlier photos as they are
    And PACHA shows the card's visit and what it read again, with the corrected times
    Given the visit's form asked the two questions on the clock
    And the visit says that the clock was wrong and showed 05:00
    When Greta imports card CAM07_R3
    Then PACHA measures the same error on arrival, 5 hours behind, without asking Greta about the arrival photo
