# Acceptance tests of UC-15, Back up media, written from the scenarios of the
# approved expanded use case, because those scenarios are the basis of the test
# cases (D-1047). People, stations, cards, files and disk labels are invented,
# so the repository names no organisation or person (D-1082); every number and
# date is the use case's own.
Feature: Back up media
  The coordinator makes a second, verified copy of a deployment's media, card
  by card, as soon as each card is imported. A password locks the
  coordinators' part of the backup.

  Background:
    Given the coordinator is identified
    And the disk "DISK-A" is recorded as a backup place of the organisation, kept by the coordinator in a drawer at the office

  @UC-15 @flow-main
  Scenario: A deployment backed up and verified on a disk becomes Archived, and its cards may be erased
    Given the 2025 deployment of the camera "CAM 205" at the station "ST07", from 4 March to 29 October 2025, is Ingested
    And it holds 21,904 photos, 63.5 GB, from the cards "ST07_R1" to "ST07_R5"
    And "DISK-A" lacks about 60 MB of record files of the three folders and has 2.79 TB free
    And nothing was erased since the last backup on "DISK-A"
    And the coordinators' backup password was given at an earlier backup
    And the camera at "ST07" writes no GPS
    When the coordinator asks on 22 October 2026 to back up that deployment onto "DISK-A"
    Then PACHA shows "DISK-A" as the organisation's, kept by the coordinator
    And PACHA shows that it will copy 21,904 photos, 63.5 GB, and about 60 MB of record files, against 2.79 TB free
    And PACHA shows nothing to remove
    And PACHA states no time yet
    When the coordinator confirms
    Then PACHA copies each file from the local store
    And after the first minute, at the 58 MB per second it has measured, PACHA shows that the copy will take about 16 to 20 minutes
    And PACHA locks the record files of the coordinators' folder and of the third folder with the coordinators' backup password, without asking for it again
    And PACHA locks no original
    And PACHA reads each copy back from the disk and compares it with its fingerprint
    And PACHA shows 21,904 files verified on "DISK-A" on 22 October 2026
    And the deployment is Archived
    And PACHA shows that the cards "ST07_R1" to "ST07_R5" may now be erased

  @UC-15 @flow-V1
  Scenario: Verifying a backup again reads the copies back and writes nothing
    Given the 2025 deployment at the station "ST03" is Archived, backed up on "DISK-A" on 12 November 2025 with 16,412 copies, 47.6 GB
    And "DISK-A" already holds every record file, and nothing was erased since its last backup
    When the coordinator selects that deployment
    Then PACHA shows that it was backed up on "DISK-A" on 12 November 2025
    When the coordinator asks to verify it again
    Then PACHA shows that it will verify the 16,412 copies, 47.6 GB, on "DISK-A"
    And PACHA shows nothing to copy or remove
    When the coordinator confirms on 22 October 2026
    Then PACHA reads the 16,412 copies back and compares each with its import fingerprint
    And PACHA shows all 16,412 verified on 22 October 2026
    And the deployment is still Archived
    And nothing is written to "DISK-A"

  @UC-15 @flow-V2
  Scenario: A second backup on a cloud account is verified by the provider's own hash, and each file records both places
    Given the 2025 deployment at the station "ST03" has 16,412 photos, 47.6 GB, verified on "DISK-A"
    When the coordinator asks for a second copy of that deployment
    Then PACHA does not offer "DISK-A"
    When the coordinator names the coordination's OneDrive, with 716 GB free, and records it as the organisation's, kept by the coordinator
    Then PACHA shows the 16,412 photos, 47.6 GB, and the record files to copy
    When the coordinator confirms
    Then PACHA copies them
    And after the first minute, at the 2.4 MB per second it has measured to OneDrive, PACHA shows about 5 to 6 hours for the whole copy
    And PACHA locks the coordinators' part with the coordinators' backup password
    And PACHA compares each copy with OneDrive's own hash, QuickXorHash, without a download
    And PACHA shows the copies verified at the end
    And each file records both places

  @UC-15 @flow-V3
  Scenario: Withdrawing before the copy starts copies nothing
    Given the coordination's OneDrive is recorded as a backup place with 716 GB free
    And the deployment at the station "ST07" is Ingested with 21,904 photos, 63.5 GB
    When the coordinator chooses that deployment and the coordination's OneDrive
    Then PACHA shows 21,904 photos, 63.5 GB, against 716 GB free
    When the coordinator withdraws
    Then nothing is copied
    And the deployment at "ST07" stays Ingested
    And no backup place is recorded for it

  @UC-15 @flow-V4
  Scenario: A card of an Active deployment is backed up as soon as it is imported
    Given the card "ST03_R5" of the 2026 deployment at the station "ST03" was swapped at the service visit of 8 September 2026
    And the coordinator has just imported "ST03_R5", which holds 1,980 photos
    And the deployment is Active
    When the coordinator asks to back up the card "ST03_R5" onto "DISK-A"
    And the coordinator confirms
    Then PACHA shows the 1,980 photos verified on "DISK-A"
    And PACHA shows that the card "ST03_R5" may now be erased
    And the deployment stays Active

  @UC-15 @flow-V5
  Scenario: Restoring everything from a backup takes the record files from the members' computers and leaves out an erased photo
    Given on 26 October 2026 a member with edit rights deleted the organisation's PACHA folder of the cloud store by mistake
    And "DISK-A" holds the 2025 deployments at the stations "ST03" and "ST07" and the card "ST03_R5" of the 2026 deployment at "ST03"
    And on 24 October 2026 the coordinator emptied the bin, which erased the photo "ST07_R4_0233" that "DISK-A" still holds
    And the members' computers hold every record file, including the record that marks "ST07_R4_0233" erased
    And "DISK-A" was locked with the coordinators' backup password of 12 November 2025
    When the coordinator asks to restore everything from "DISK-A" into a new empty folder
    Then PACHA shows that it will restore 40,295 photos, about 117 GB, and the record files, against 1.9 TB free
    And PACHA says that the coordinators' part needs the coordinators' backup password of 12 November 2025
    And PACHA states no time yet
    When the coordinator gives the password and confirms
    Then PACHA first takes the record files from the members' computers and restores no record file from the disk
    And after the first minute, at about 3 MB per second to the cloud store, PACHA shows about 10 to 12 hours for the restore
    And PACHA copies the photos back and leaves out "ST07_R4_0233", whose record stays marked erased
    And PACHA puts the coordinators' part into a new coordinators' folder shared only with the coordinators
    And PACHA puts the third folder's record files into a new third folder, and the rest into the new shared folder
    And PACHA checks each record file against its signature and each photo against the fingerprint recorded at its import
    And PACHA shows the 40,295 photos and the record files verified in the new folders

  @UC-15 @flow-V6
  Scenario: A lost backup disk stops counting, and a deployment left without a verified copy returns to Ingested
    Given the deployment at the station "ST07" is Archived, with its only verified copy on "DISK-A"
    And the 2025 deployment at "ST03" is Archived, with a second verified copy on the coordination's OneDrive
    And the cards "ST03_R5" and "ST11_R1" of Active 2026 deployments are backed up only on "DISK-A"
    And on 10 January 2027, after the last backup on "DISK-A", the coordinator erased the photo "ST07_R2_0101"
    When the coordinator records "DISK-A" as lost on 15 January 2027
    Then PACHA stops counting the copies on "DISK-A"
    And the deployment at "ST07" returns from Archived to Ingested, and PACHA lists it for a new backup
    And PACHA no longer offers the cards "ST07_R1" to "ST07_R5" for erasure
    And PACHA no longer offers "ST03_R5" or "ST11_R1" for erasure
    And their 2026 deployments stay Active
    And the 2025 deployment at "ST03" stays Archived
    And "DISK-A" stays on the list of backups not yet cleaned, marked lost, with "ST07_R2_0101" named

  @UC-15 @flow-V7
  Scenario: A backup removes what was erased since the last run and replaces a blanked record file
    Given the last backup on "DISK-A" was on 22 October 2026
    And the card "ST11_R1" of the Active 2026 deployment at the station "ST11" was just imported, with 2,310 photos, 6.8 GB
    And on 24 October 2026 the photo "ST07_R4_0233" was erased
    And on 4 November 2026 the coordinator sent the photo "ST03_R2_0815" to the bin with a reason and emptied the bin, which erased it
    And a volunteer annotator was anonymised at the volunteer's request
    And on 6 November 2026 the coordinator blanked an answer of a restricted field at "ST07"
    And the photo "ST07_R1_0042" has waited in the bin since 8 November 2026
    And the coordination's OneDrive still holds "ST03_R2_0815"
    When the coordinator asks on 10 November 2026 to back up the card "ST11_R1" onto "DISK-A"
    Then PACHA shows that it will remove the two erased photos and the annotator's person files from "DISK-A"
    And PACHA shows that it will replace the record file of the blanked answer with its blanked version
    And PACHA lists the coordination's OneDrive as a backup not yet cleaned
    When the coordinator confirms
    Then PACHA removes the two photos and the person files from the disk and replaces that record file
    And "DISK-A" keeps "ST07_R1_0042"
    And PACHA copies and verifies the 2,310 photos
    And PACHA shows that "ST11_R1" may now be erased
    And "DISK-A" leaves the list of backups not yet cleaned
    And the coordination's OneDrive stays on that list until its next backup
    And the deployment at "ST03" stays Archived with 16,411 photos verified on "DISK-A", and the one at "ST07" with 21,903
    And the records of "ST07_R4_0233" and "ST03_R2_0815" stay, marked erased
    And the deployment at "ST11" stays Active

  @UC-15 @flow-V8
  Scenario: The organisation's first backup takes a new password, typed twice, and a removed coordinator role asks for another
    Given the organisation has made no backup
    And the 2025 deployment at the station "ST03" is Ingested
    When the coordinator backs up that deployment onto "DISK-A" on 12 November 2025
    Then PACHA says that the coordinators' part needs a new coordinators' backup password, kept apart from the disk
    When the coordinator types the password twice, the second entry differing by one letter
    Then PACHA says that the two entries differ
    When the coordinator types both entries again, and they match
    Then PACHA locks the record files of the coordinators' folder and of the third folder, and the originals that carry GPS, with the password
    And PACHA keeps the password in protected form in the coordinators' folder
    And the backup records the password that locks it by the date it was given
    When the coordinator role of a second coordinator is removed on 3 February 2027
    And the coordinator makes the next backup
    Then PACHA asks the coordinator for a new password the same way
    And the backups made before keep the password of 12 November 2025

  @UC-15 @flow-V9
  Scenario: Bringing a place up to date copies only the record files it lacks
    Given every card on the coordination's OneDrive, those of the 2025 deployment at the station "ST03", was backed up there before
    And since its last backup the members have written about 5 MB of record files, and nothing it holds was erased
    When the coordinator asks on 30 October 2026 to bring the coordination's OneDrive up to date
    Then PACHA shows no media to copy, the record files to copy and nothing to remove
    When the coordinator confirms
    Then PACHA copies the record files and locks those of the coordinators' part
    And PACHA compares each with OneDrive's own hash and shows them verified on 30 October 2026
    And PACHA copies no photo
    And the deployment at "ST03" stays Archived

  @UC-15 @flow-E1
  Scenario: A destination that is not connected is named, with the room the backup needs
    Given the disk "DISK-B" is recorded as a backup place and is not connected to this computer
    And the deployment at the station "ST07" holds 21,904 photos, 63.5 GB
    When the coordinator chooses "DISK-B" to back up that deployment
    Then PACHA says that "DISK-B" is not connected to this computer and that the backup needs 63.5 GB
    And the backup fails
    When the coordinator asks on 26 October 2026 to restore from "DISK-A", which is not plugged in
    Then PACHA says that the backup is not connected
    And the restore fails

  @UC-15 @flow-E2
  Scenario: Copies that fail verification fail only their card, and the next backup copies them again
    Given the deployment at the station "ST07" is Ingested with 21,904 photos from the cards "ST07_R1" to "ST07_R5"
    When the coordinator backs it up onto "DISK-A", and 3 copies, all from the card "ST07_R3", do not match their import fingerprint
    Then PACHA shows the 3 files, and the backup fails
    And "ST07_R3" does not count as backed up and is not offered for erasure
    And the deployment at "ST07" stays Ingested
    And "ST07_R1", "ST07_R2", "ST07_R4" and "ST07_R5" count as backed up and may now be erased
    When the coordinator starts the backup again
    Then PACHA copies only the 3 files again
    And PACHA shows 21,904 files verified, "ST07_R3" that may now be erased, and the deployment Archived

  @UC-15 @flow-E3
  Scenario: A copy that stops counts the cards verified before the stop, and the retry copies only what is missing
    Given the deployment at the station "ST07" is Ingested with 21,904 photos from the cards "ST07_R1" to "ST07_R5"
    When the cable of "DISK-A" comes loose at file 11,240 of the backup
    Then PACHA shows 11,240 files verified and 10,664 missing
    And the backup appears as failed in Follow background work
    And "ST07_R1" and "ST07_R2", whose files were all verified before the stop, count as backed up and may now be erased
    And "ST07_R3", "ST07_R4" and "ST07_R5" may not be erased
    And the deployment at "ST07" stays Ingested
    When the coordinator plugs the disk in again and retries
    Then PACHA copies only the 10,664 missing files
    Given a restore from "DISK-A" into a new empty folder of the cloud store covers 40,295 photos
    When the restore stops at photo 30,000 of 40,295
    And the coordinator retries the restore
    Then PACHA continues from the last photo restored and verified
    And PACHA restores only the 10,295 photos left

  @UC-15 @flow-E4
  Scenario: A destination on the local store's disk or in the cloud store's account is refused
    Given PACHA keeps its media on disk C:
    When the coordinator chooses the folder "C:\Respaldos PACHA" as the destination
    Then PACHA says that the folder is on disk C:, where PACHA keeps its media, so a failed disk would take both the files and their copy
    When the coordinator chooses a folder "Respaldos" in the cloud store's account, beside the PACHA folder
    Then PACHA says that the folder is in the cloud store's account, so closing that account would take both
    When the coordinator chooses "DISK-A" instead
    Then PACHA shows what it will copy onto "DISK-A"

  @UC-15 @flow-E5
  Scenario: A personal account that is not recorded as the organisation's is refused as a destination
    Given the coordination's OneDrive is recorded as a backup place
    When the coordinator chooses the OneDrive of the coordinator's own account as the destination
    Then PACHA says that it accepts only a place that a coordinator recorded as a disk or an account that the organisation owns, with the coordinator who keeps it
    And PACHA says that the coordinator's own account is not recorded as one
    When the coordinator chooses the coordination's OneDrive instead
    Then PACHA shows what it will copy onto the coordination's OneDrive

  @UC-15 @flow-E6
  Scenario: A lost password restores the photos without GPS and nothing of the coordinators' part
    Given "DISK-A" holds 40,295 photos and the record files, locked with the coordinators' backup password
    When the coordinator restores everything from "DISK-A" into a new empty folder with a wrong password
    Then PACHA says that the password does not open the coordinators' part and asks for it again
    When the coordinator types a wrong password again
    And the coordinator says that the password is lost
    Then PACHA restores the 40,295 photos and the record files of the shared folder
    And PACHA says that the coordinators' part of this backup cannot be opened, so it restores nothing of that part
    And the originals that carry GPS stay unrestored
    And each photo comes back as the members' copy without GPS, so no photo is lost

  @UC-15 @flow-E7
  Scenario: Without a connection to the cloud store the backup copies nothing
    Given the computer has no internet connection on 5 November 2026
    And "DISK-A" is connected
    When the coordinator asks to back up the card "ST03_R5" onto "DISK-A"
    Then PACHA says that the backup needs a connection to the cloud store
    And no file is written to the disk
    And no card is offered for erasure
    And the deployment keeps its state

  @UC-15 @flow-E8
  Scenario: Photos moved into an Archived deployment make it Ingested until the next backup copies them
    Given the 2025 deployment at the station "ST03" has been Archived since 12 November 2025
    And 120 photos of the card "ST09_R3" were imported by mistake under the station "ST09"
    When the coordinator moves those 120 photos into the deployment at "ST03" on 22 October 2026
    Then PACHA shows the deployment at "ST03" Ingested again, with the 120 files that lack a verified copy
    And PACHA tells the coordinators
    When the coordinator makes the next backup
    Then PACHA copies only those 120 files
    And the deployment at "ST03" is Archived again
