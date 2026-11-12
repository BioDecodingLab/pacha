Feature: UC-50 Follow background work
  Each person sees the long operations that PACHA runs on that person's computer:
  running, waiting and finished, with their progress, and cancels, retries or dismisses them.
  A cancelled task is discarded whole, except a training run, which keeps its last checkpoint
  for seven days, and a photo transfer, which stays listed until its photos are in the cloud store.
  Every person, organisation, card and figure named here is invented.

  @UC-50 @flow-main
  Scenario: A person asks what PACHA is doing on this computer
    Given Valeria Montes, a coordinator, imported card EST03_R3 with six photos on a slow connection, the import finishing at 10:52
    And the last synchronisation finished at 10:40
    When Valeria Montes asks what PACHA is doing
    Then PACHA shows the import of EST03_R3, finished at 10:52 with its six photos
    And PACHA shows the model's run over the card, started after the import, with 4 of the 6 photos done and about 2 seconds left
    And PACHA shows the upload of the six photos to Drive: 55 MB at 0.5 Mbit/s, about 15 minutes left, and less than a day left at Drive's 750 GB a day
    And the upload shows the 55 MB that the photos take on the computer until they are up
    And PACHA shows the last synchronisation, finished at 10:40
    And asking changes no task and no record
    Given Martín, an annotator, has tasks on the laptop of Martín
    When Martín asks what PACHA is doing
    Then PACHA shows Martín only the tasks of Martín
    Given on the organisation's shared office computer, a detector run of Lorena Castillo, an annotator, waits behind an inference run that Valeria Montes started there under the login of Valeria Montes
    When Lorena Castillo asks what PACHA is doing on that computer
    Then PACHA shows Lorena Castillo only the tasks started under the login of Lorena Castillo
    And the detector run shows only that it waits for a task of another person on this computer, with no name, organisation or progress
    Given Iván Robles is an ML practitioner of the organisation and of a university group
    And run 19 of the group runs on the workstation of Iván Robles, with evaluation 14 of the organisation waiting behind it
    And Iván Robles cancelled run 18 of the group two days ago during epoch 7, just after its checkpoint of epoch 6
    And Iván Robles cancelled a dataset generation of the organisation the same day
    When Iván Robles asks what PACHA is doing
    Then PACHA shows run 19 and evaluation 14 «En cola» behind it, each with its organisation's name
    And run 18 shows Failed with the reason «cancelada» and its checkpoint of epoch 6, listed five more days, after which PACHA deletes the checkpoint
    And the dataset generation shows cancelled, discarded whole, listed five more days
    Given in a second case run 19 stops interrupted
    When the hardware becomes free
    Then evaluation 14 starts by itself
    When Iván Robles retries run 19
    Then run 19 queues behind evaluation 14
    Given a week later Valeria Montes starts the upload of a season's 4 TB
    When Valeria Montes asks what PACHA is doing
    Then the upload shows 5.3 days at best
    When the upload reaches Drive's 750 GB on its first day and Drive refuses more
    Then the list shows the upload waiting for the daily limit
    When the daily limit refreshes
    Then the upload continues by itself, with no act of Valeria Montes

  @UC-50 @flow-V1
  Scenario: A person cancels a task
    Given Valeria Montes, a coordinator, uploads the six photos of card EST03_R3
    When Valeria Montes cancels the upload
    Then PACHA shows the upload cancelled
    And the photos stay on the computer and go up only when Valeria Montes starts the upload again
    And the restart skips any photo already complete, while the records keep synchronising
    Given Valeria Montes runs an archive import of 40 cards
    When Valeria Montes cancels the archive import at card 31
    Then the 30 cards finished stay imported and card 31 is discarded
    Given Valeria Montes started the emptying of «Papelera» for a technician's personal card
    When Valeria Montes views the emptying in the list of background work
    Then PACHA offers no way to cancel the emptying
    Given a backup run of Valeria Montes has already dropped 3 of the 5 files erased since its last run
    When Valeria Montes cancels the backup run
    Then the 3 files stay out of that backup
    And the backup stays on the list of backups not yet cleaned
    Given Iván Robles, an ML practitioner, trains run 19, at epoch 10, just after its checkpoint of epoch 9
    When Iván Robles cancels run 19
    Then run 19 ends Failed with the reason «cancelada» and keeps its checkpoint of epoch 9 for the seven days it stays listed
    And during those seven days «Retomar desde el punto de control» in Train the model may start a new run from the checkpoint (UC-29 V3, V4)
    And on the eighth day PACHA deletes the checkpoint
    Given 6 of the 10 runs of evaluation 14 have finished
    When Iván Robles cancels evaluation 14
    Then PACHA first warns how many hours those 6 runs took
    And PACHA then discards the evaluation whole, the checkpoints of its runs included

  @UC-50 @flow-V2
  Scenario: A person retries a task that failed or was interrupted
    Given the detector run on batch EST26-0625-a71f stopped with 412 of its 900 files finished when the laptop of Martín, an annotator, went off
    When Martín retries the detector run
    Then the detector run continues from file 413
    Given run 19 on the workstation of Iván Robles, an ML practitioner, stopped during epoch 10 when the graphics card's driver crashed
    When Iván Robles retries run 19
    Then run 19 continues from its checkpoint of epoch 9 (UC-29 E3)
    Given the export of «Muestreo 2025» by Valeria Montes, a coordinator, stopped on Friday under version 7 of the consensus rule and 1,282 record files
    And on Monday the rule is at version 8 and 300 more record files have arrived
    When Valeria Montes retries the export of «Muestreo 2025» on Monday
    Then the export continues with version 7 and the 1,282 record files, so the package keeps one state under its release record
    Given the export of «Muestreo 2024» by Valeria Montes stopped the same Friday
    And Samuel, a former annotator, was anonymised on Saturday at the request of Samuel
    When Valeria Montes retries the export of «Muestreo 2024» on Monday
    Then PACHA says that a contributor was anonymised since the stop
    And the export starts again from the beginning
    Given a download that Martín started on Thursday stopped when the laptop of Martín went off
    And on Friday Valeria Montes made Martín an expert, which changes the access of Martín
    When Martín retries the download
    Then PACHA says that the access changed since the stop
    And the download starts again from the beginning

  @UC-50 @flow-V3
  Scenario: PACHA starts again after the computer lost power
    Given Valeria Montes, a coordinator, imports a card, with 211 of its 400 files finished
    And at the same moment Valeria Montes uploads photos, fetches the Epicollect register, runs a backup and synchronises a record file, half of it uploaded
    When the power goes off and PACHA opens again
    Then PACHA checks that the disk is locked before Valeria Montes asks anything
    And PACHA rebuilds the half-uploaded record file from the outbox
    And PACHA runs the missed synchronisation at once
    And only then do the photo upload and the Epicollect fetch continue by themselves
    And the import shows interrupted because the computer went off
    And the 211 finished files stay imported, and nothing of file 212 is applied
    And the backup shows interrupted and waits for a retry
    When Valeria Montes retries the import
    Then the import continues with file 212

  @UC-50 @flow-V4
  Scenario: A person dismisses a task that failed or was interrupted
    Given a power cut left the import of a card on the computer of Valeria Montes, a coordinator, interrupted with 211 of its 400 files finished
    When Valeria Montes dismisses the import
    Then PACHA treats the import as cancelled and discards the 211 files
    And PACHA lists the import seven days, marked cancelled
    And importing the card starts again from file 1
    Given a crash of the graphics card's driver interrupted run 20 of Iván Robles, an ML practitioner, during epoch 5, just after its checkpoint of epoch 4
    When Iván Robles dismisses run 20
    Then run 20 ends Failed with the reason «cancelada» and keeps the checkpoint of epoch 4 for the seven days it stays listed
    And neither task offers «Reintentar» afterwards

  @UC-50 @flow-V5
  Scenario: A person starts a cancelled photo transfer again
    Given on Monday Valeria Montes, a coordinator, cancelled the upload of the six photos of card EST03_R3, with 2 of them complete
    And on the eighth day the list still shows the upload, with that day's reminder that its photos are not in the cloud store
    When Valeria Montes starts the upload again
    Then PACHA skips the 2 photos already complete and uploads the other 4
    And PACHA shows the upload finished and stops the reminder
    Given Lorena Castillo, an annotator, cancelled a download of 120 photos at photo 40
    When Lorena Castillo starts the download again within seven days
    Then the download skips the 40 photos already received
    And the download leaves the list after seven days, like any other cancelled task

  @UC-50 @flow-E1
  Scenario: A task fails
    Given Lorena Castillo, an annotator, downloads the 120 photos of a batch
    When the connection drops and the download fails with 40 photos received
    Then PACHA retries the download by itself after 1, 2 and 4 minutes
    And PACHA then shows the download failed, with the reason and the 40 photos already received
    When Lorena Castillo retries the download later
    Then the download continues with the other 80 photos
    Given Valeria Montes, a coordinator, uploads photos
    When one photo fails its fingerprint check right after upload three times
    Then PACHA uploads the photo again from the local copy of Valeria Montes after each failure
    And after the third failure PACHA stops that upload and keeps the photo on the computer
    And PACHA tells Valeria Montes and every other coordinator

  @UC-50 @flow-E2
  Scenario: Cancelling a task that is writing a file
    Given an export of Valeria Montes, a coordinator, is writing its last file
    When Valeria Montes cancels the export
    Then PACHA shows the export stopping at its next safe point
    And the export finishes that file and then stops, so no half-written file is left
    And PACHA shows the export cancelled and discarded whole
    And none of its files remain
