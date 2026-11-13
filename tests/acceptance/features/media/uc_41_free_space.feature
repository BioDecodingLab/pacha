Feature: Free space
  A coordinator frees space on this computer with "Liberar espacio" and removes the local files of backed-up media (UC-41).
  Those media become "sin copia local", every record stays, and the computer fetches each removed file again from the cloud store when it needs it (D-969).
  Every person, place, station, card and file name below is invented; the figures are those of the use case.

  @UC-41 @flow-main
  Scenario: Freeing a backed-up deployment removes its local files and keeps every record
    Given Celia, a coordinator, holds on her computer all 16,412 files of the 2025 deployment of RIO03, 47.6 GB
    And each of those files has a verified backup and a whole copy in the cloud store, by its fingerprint
    And none of the deployment's sequences is being worked on her computer
    And the deployment is Archived ("Archivado")
    And twelve of its videos carry GPS coordinates, and her computer holds their originals
    When Celia chooses the 2025 deployment of RIO03
    Then PACHA shows that 16,412 files, 47.6 GB, would go
    And PACHA checks the original of each of the twelve videos against its copy in the coordinators' folder, never against the members' copy without the tags
    When Celia confirms with "Liberar espacio"
    Then PACHA checks each file again just before it goes: its backup is still verified, and the hash that the cloud store gives still matches its fingerprint
    And PACHA shows the 16,412 files removed from her computer, now "sin copia local"
    And PACHA shows their records kept as they were and 47.6 GB freed
    And PACHA keeps no file
    When Celia later opens one of the twelve videos
    Then its original comes back from the coordinators' folder with its GPS tags, as it went
    And the records, the 16,412 copies in the cloud store, the copies on other computers and the deployment's state "Archivado" do not change

  @UC-41 @flow-V1
  Scenario: The coordinator withdraws and the files stay
    Given Celia, a coordinator, holds on her computer the files of the 2025 deployment of RIO03
    And tomorrow Celia reviews the sequences of RIO03 with Irene, an expert, at the field station, on a slow connection
    When Celia chooses the 2025 deployment of RIO03
    Then PACHA shows that 47.6 GB would go
    When Celia withdraws
    Then the files stay on her computer

  @UC-41 @flow-E1
  Scenario: A deployment without a verified backup or a whole copy in the cloud store stays out
    Given Celia, a coordinator, holds on her computer the 2025 deployments of RIO03, RIO07 and RIO09
    And each of the 16,412 files of RIO03 has a verified backup and a whole copy in the cloud store
    And RIO07 is Ingested, and none of its 21,904 photos has a verified backup
    And each of the 9,870 photos of RIO09 has a verified backup
    And the copy of RIO09_R2_0415.JPG in the cloud store no longer matches its fingerprint
    When Celia chooses the 2025 deployments of RIO03, RIO07 and RIO09
    Then PACHA says that the photos of RIO07 have no verified backup and leaves RIO07 out
    And PACHA names RIO09_R2_0415.JPG as having no whole copy in the cloud store and leaves RIO09 out
    When Celia confirms RIO03 alone with "Liberar espacio"
    Then PACHA shows the 16,412 files of RIO03 removed from her computer, their records kept as they were and the space freed
    And the 21,904 photos of RIO07 and the 9,870 photos of RIO09 stay on her computer

  @UC-41 @flow-E2
  Scenario: The coordinator's own open batch holds a deployment back, and other people's batches do not
    Given Celia, a coordinator who also holds the annotator role, holds on her computer the 2025 deployments of RIO03 and RIO07
    And both deployments are backed up and whole in the cloud store
    And Celia's own batch RIO26-0625-a71f, whose assignment is Being worked, still has 40 sequences of RIO07
    And the open batch of Iker, an annotator, has 25 other sequences of RIO07, and his computer holds its own copies
    When Celia asks to free the media of the 2025 deployments of RIO03 and RIO07
    Then PACHA warns that her open batch needs the files of RIO07
    And PACHA says nothing of the 25 sequences in Iker's batch
    When Celia confirms with "Liberar espacio" without RIO07
    Then PACHA frees the files of RIO03, which become "sin copia local"
    And PACHA keeps the files of RIO07
    And Celia's batch, Iker's batch and the files on Iker's computer do not change

  @UC-41 @flow-E3
  Scenario: A dataset version that references the files is named, with a warning on the time to fetch them again
    Given Celia, a coordinator, holds on her computer the 16,412 files of the 2025 deployment of RIO03
    And "sierra-2026-v1" references those 16,412 files
    When Celia asks to free the media of the 2025 deployment of RIO03
    Then PACHA names "sierra-2026-v1" as referencing 16,412 of its files
    And PACHA warns that fetching them again from the cloud store takes time, more on a slow connection
    And PACHA does not say that the training could not be repeated
    When Celia confirms with "Liberar espacio", RIO03 included
    Then PACHA frees the 16,412 files, which become "sin copia local"
    And "sierra-2026-v1" and the 16,412 copies in the cloud store do not change
    And nothing goes to the "Papelera"

  @UC-41 @flow-E4
  Scenario: A deployment with no file left on this computer stays out
    Given the 14,236 photos of the 2025 deployment of RIO04 have been "sin copia local" since 3 February 2026
    And Celia, a coordinator, holds on her computer the 16,412 files of the 2025 deployment of RIO03
    When Celia chooses the 2025 deployments of RIO03 and RIO04
    Then PACHA shows that the media of RIO04 are already "sin copia local" and leaves RIO04 out
    When Celia confirms with "Liberar espacio"
    Then the 16,412 files of RIO03 become "sin copia local"
    And the records of RIO04 and its copies in the cloud store do not change

  @UC-41 @flow-E5
  Scenario: A run on this computer that reads the files is named and goes on after they are freed
    Given Celia, a coordinator, started this morning a run of "MegaDetector v6" large over card RIO03_R1 on her computer
    And that run has read 3,100 of the card's 5,870 photos
    And Teo, an ML practitioner, has a run going on his own computer over the same media
    When Celia asks to free the media of the 2025 deployment of RIO03
    Then PACHA names Celia's run
    And PACHA does not name Teo's run, because it reads Teo's copies
    When Celia leaves RIO03 out
    Then no deployment is left, and the 16,412 files of RIO03 stay on her computer
    And PACHA removes nothing, and Celia's run goes on
    When Celia asks again to free the media of the 2025 deployment of RIO03
    And Celia confirms with "Liberar espacio", RIO03 included
    Then PACHA frees the 16,412 files of RIO03, which become "sin copia local"
    And Celia's run goes on and fetches each of the 2,770 photos it has not yet read from the cloud store as it reaches them, more slowly
    And the run's detections are the same as they would have been

  @UC-41 @flow-E6
  Scenario: A power cut during the removal leaves a count of what went and a retry removes the rest
    Given Celia, a coordinator, is freeing the 16,412 files of RIO03 on her computer at the organisation's office
    When the power goes off at file 9,000 of 16,412
    And PACHA opens again
    Then PACHA shows that the removal was interrupted because the computer went off
    And PACHA shows 9,000 files removed and 7,412 still here
    When Celia retries
    Then PACHA removes the rest

  @UC-41 @flow-E7
  Scenario: Without a connection nothing more is removed, and a later run with a connection removes the rest
    Given Celia, a coordinator, is freeing the 16,412 files of the 2025 deployment of RIO03 at the organisation's office
    When the office's connection drops at file 6,000
    Then PACHA says that freeing space needs a connection to check the cloud store
    And the 6,000 files already removed stay "sin copia local"
    And the 10,412 files not yet removed stay on her computer with that reason
    When Celia chooses RIO03 again the next morning at the field station, with no connection
    Then PACHA says the same at once and removes nothing
    When Celia frees RIO03 again back online
    Then PACHA removes the 10,412 files left
    And the records and the 16,412 copies in the cloud store do not change

  @UC-41 @flow-E8
  Scenario: A file that fails its check again during the removal stays with its reason
    Given Celia, a coordinator, frees the 16,412 files of the 2025 deployment of RIO03, 47.6 GB
    When PACHA reaches photo RIO03_R2_0412.JPG, of 3.1 MB, and the hash that the cloud store gives no longer matches the photo's fingerprint
    Then PACHA keeps RIO03_R2_0412.JPG on her computer with that reason
    And PACHA removes the other 16,411 files, which become "sin copia local"
    And PACHA shows the 16,411 files removed, 47.6 GB freed less the photo's 3.1 MB, and RIO03_R2_0412.JPG kept with its reason
    And the photo's record, its backup and the other 16,411 copies in the cloud store do not change
