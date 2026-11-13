# One scenario per flow of UC-10, written from the flow's own scenario (D-1047).
# Every person, organisation, card, station and dataset version is invented; every number comes from the use case (D-1082).

Feature: Synchronise
  A computer sends its new records and media to the cloud store and receives
  everyone else's, by itself in the background or on request. Each send writes
  one signed and stamped record file for each folder that has new records, and
  every computer checks each file it receives before it applies the records.
  Every flow runs for one organisation.

  @UC-10 @flow-main
  Scenario: An expert synchronises on request
    Given Olga is an expert whose outbox holds two review answers
    And Olga's computer last listed the cloud store at 10:35
    And the shared folder has received three new record files since then, one from Iker and two from Nadia, annotators
    And those files make the species of sequence CAM03_R1-0412 Final as Cervicabra
    When at 10:40 Olga asks to synchronise
    Then PACHA packs the two answers into one record file in the shared folder
    And PACHA seals each answer with its own fingerprint and signs the list of those fingerprints with Olga's computer key
    And PACHA has the file stamped and sends it
    And PACHA asks Drive for the record files added, changed, moved or removed since 10:35
    And PACHA checks each record against its fingerprint and each file's signature, stamps and place in its series
    And PACHA applies the three new files
    And PACHA shows that two answers went up and five came down
    And PACHA shows that the species of CAM03_R1-0412 became Final as Cervicabra
    And PACHA tells no coordinator anything, since every check passed
    And no file in the cloud store changes
    When Greta, a coordinator, synchronises with her answers and the exact place of a new deployment
    Then PACHA writes two record files: one in the coordinators' folder and one in the shared folder
    And each file takes its place in Greta's computer's series in its own folder
    Given the Ridge Trust is an organisation whose store is a network drive, which gives no fingerprints
    When Edda, the Ridge Trust's coordinator, synchronises and her computer uploads a photo
    Then PACHA reads the photo back from the network drive and computes its fingerprint
    And PACHA checks the photo against that fingerprint

  @UC-10 @flow-V1
  Scenario: PACHA synchronises by itself, and an urgent act goes up at once
    Given Iker, an annotator, labels sequences all morning
    And Iker's computer last sent at 9:55
    When the clock reaches 10:00, 10:05 and 10:10
    Then Iker's computer receives at 10:00, at 10:05 and at 10:10
    And Iker's computer sends his new answers at 10:10, fifteen minutes after its last send, in one file
    When at 10:03 Greta, a coordinator, cancels a batch
    Then the cancellation goes up at once
    And every other computer receives it at its next exchange, within five minutes
    When at 10:05 Iker's computer receives a file of Nadia's that fails its signature
    Then Iker's computer applies nothing from that file, which stays in the folder, marked rejected with the reason
    And PACHA tells the coordinators which computer the file names
    Given the Ridge Trust's store is a network drive, whose replies carry no time
    When Petra's computer, a member of the Ridge Trust, synchronises by itself
    Then PACHA takes its time from the three time servers

  @UC-10 @flow-V2
  Scenario: A new computer synchronises for the first time
    Given Olga, an expert, gets a new laptop at the end of March
    When the new laptop synchronises for the first time
    Then PACHA shows the new laptop's key
    And PACHA says that the laptop will receive the bundles of the season's weeks and the files sent since Monday, in about three minutes
    When Olga confirms
    Then PACHA checks each bundle against its signed record and each file inside
    And PACHA receives this week's files
    And PACHA derives every field by replaying the answers, rule versions and calibrations in the order the cloud stamped them
    And PACHA shows what was exchanged
    And only then can Olga start working

  @UC-10 @flow-V3
  Scenario: A coordinator sends the records now and leaves the media for later
    Given Greta, a coordinator, works at a field station on a slow connection
    And Greta's outbox holds her answers and the import records of card CAM03_R2, whose 2,412 photos are not yet in the store
    When Greta asks to synchronise the records only
    Then her answers and the import records of CAM03_R2 go up at once
    And the card's photos wait, and PACHA lists them as still waiting
    And no computer reports the photos missing until Greta's computer records that all 2,412 photos are in the store
    When the card also holds videos
    Then Greta's computer records that the card's media are in the store only once its last video has reached the store too

  @UC-10 @flow-V4
  Scenario: The first coordinator's computer on Monday packs last week's record files into bundles
    Given the shared folder received 812 record files last week and the coordinators' folder 37
    When on Monday at 7:50 Greta's computer is the first coordinator's computer to synchronise
    Then Greta's computer packs the 812 files of the shared folder into one bundle of about 1.2 MB
    And Greta's computer packs the 37 files of the coordinators' folder into another bundle
    And Greta's computer uploads both bundles and checks them against Drive's fingerprints
    And Greta's next record file lists each bundle's fingerprint and its files
    And the original files stay where they were
    When at 7:52 the computer of Ilse, a second coordinator, synchronises
    Then Ilse's computer finds Greta's bundle record for that week and packs nothing
    When Greta's computer, away for three Mondays, is the first coordinator's computer to synchronise on the fourth
    Then Greta's computer packs each of the three missed weeks in the same way
    When the computers of Greta and Ilse both pack the same week within the same minute
    Then the bundle with the earliest stamp counts
    And the other bundle is kept, marked repeated

  @UC-10 @flow-V5
  Scenario Outline: An annotator looks for a new version of PACHA
    Given Iker, an annotator, runs version 1.0 and three of his answers are not yet sent
    When Iker asks whether a new version of PACHA exists
    Then PACHA downloads version 1.1 in the background and checks its signature
    And when version 1.1 is ready, PACHA shows what changed
    And PACHA warns that three of Iker's answers are not yet sent
    When Iker <choice>
    Then version 1.1 installs <when>

    Examples:
      | choice                               | when                       |
      | waits for the next send and restarts | at the restart             |
      | does not restart                     | the next time PACHA starts |

  @UC-10 @flow-V6
  Scenario: A coordinator's computer countersigns the key of a new computer
    Given on 12 March Nadia, an annotator, signs in on a second laptop
    And the second laptop's PACHA makes its key and registers it under Nadia's record
    When at 9:05 the second laptop sends Nadia's first 14 answers from it
    Then every other computer keeps the 14 answers waiting and applies none of them
    When at 9:10 the computer of Greta, a coordinator, receives the registration
    Then Greta's computer checks that the Drive account that wrote it is the account in Nadia's record
    And Greta's computer countersigns the registration in its next record file
    And PACHA tells the coordinators that Nadia added a computer
    And each computer applies the 14 answers at its next exchange after the countersignature arrives
    When in April someone deletes the record file that registered the key and Olga's computer uploads it again
    Then Drive names Olga's account as the file's writer
    And every computer, a laptop synchronising for the first time included, still trusts Nadia's key by Greta's countersignature
    And the 14 answers count everywhere
    Given the Ridge Trust is an organisation whose store is a network drive, which has no storage accounts
    And Edda is the Ridge Trust's coordinator
    And Petra's first sign-up waited until Edda confirmed it in «Personas»
    When weeks later Petra adds a second laptop
    Then Edda's computer countersigns the new key because its registration proves that its author knows Petra's PACHA password

  @UC-10 @flow-V7
  Scenario: A coordinator erases photos and blanks the answers of a restricted field
    Given a person photographed at CAM09 asks the organisation on 1 March to erase the 3 photos of her
    And the laptops of Nadia, Iker and Bruno, the annotators who took that batch, hold copies of the photos
    And Greta, a coordinator, restricted the field «Madriguera» to coordinators after 120 answers were given
    And 40 of those answers lie in the week of 6 October, already bundled
    And dataset version season-2026-v1 carries the field «Madriguera»
    When Greta erases the 3 photos with «Borrar el archivo» and the reason «solicitud de la persona fotografiada»
    Then the photos skip the 30 days of «Papelera», as a legal request
    And Greta's computer removes the 3 files from Drive
    And at their next synchronisation, the laptops of Nadia, Iker and Bruno delete their copies
    And the 3 photos' records stay, marked «borrado»
    And no computer reports them missing or offers to restore them
    When Greta instead sends 3 other photos to «Papelera» as old media that nobody needs
    Then the 3 photos stay restorable for 30 days
    And on the 31st day, the first coordinator's computer to synchronise signs their erasure and removes them from Drive
    When the same day Greta blanks the 120 answers to «Madriguera»
    Then Greta's computer first writes the 120 values, signed and each naming its original answer, into the coordinators' folder
    And Greta's computer then uploads the record file that holds her signed act
    And only after that does it write to Drive copies of the record files that hold the answers
    And each answer in those copies loses its body and keeps its other seven envelope fields and its fingerprint
    And every computer replaces its copies at its next synchronisation
    And the field's state on the coordinators' computers does not change, since the 120 values still count from the coordinators' folder
    And Iker's signature on his files still checks, and his other answers in them still count
    And Greta's computer blanks the «Madriguera» values in season-2026-v1 and marks the version with how many it blanked
    And Greta's computer packs the week of 6 October again with the blanked copies
    And Greta's computer signs a new bundle record that supersedes the old one and deletes the old bundle
    And Olga's new laptop, synchronising for the first time, receives only the new bundle
    When Nadia's laptop meets a blanked copy before Greta's signed act arrives
    Then Nadia's laptop keeps that file waiting and uploads no original
    When later someone deletes one of the blanked files from Drive
    Then Olga's computer, which holds the original, uploads the blanked copy
    When someone empties the text of an answer without a coordinator's signed act
    And a day passes without that act
    Then PACHA tells the coordinators
    And the file counts as edited and is rejected
    When Greta erases the text of a message
    Then the message shows «mensaje eliminado» in its place on every computer

  @UC-10 @flow-V8
  Scenario: A station becomes protected while earlier records hold its position at about 1 km
    Given station CAM09 has been ordinary all season, so every member other than a coordinator sees it at about 1 km
    And that position sits in a record file in the shared folder, copied by the laptops of Nadia, Iker and Bruno, annotators
    When on 14 March Bruno answers Leopardus pardinoides, a sensitive species, on a sequence from CAM09
    Then PACHA protects station CAM09 and writes its position at about 11 km from then on
    When Greta's computer is the first coordinator's computer to synchronise after that answer
    Then Greta's computer signs an act that blanks every earlier record that holds CAM09's position at about 1 km
    And Greta's computer uploads the act before the blanked copies
    And at their next synchronisation the three laptops replace their copies
    And Nadia's laptop then shows CAM09 only at about 11 km
    And a laptop that never synchronises again, and a backup made before the blanking, keep the old position

  @UC-10 @flow-E1
  Scenario: The cloud store cannot be reached
    Given Iker, an annotator, last synchronised at 8:12
    And Iker labels at a station without signal
    When Iker's computer tries to synchronise
    Then PACHA says the computer is not connected and that it last synchronised at 8:12
    And Iker's 23 answers wait in the outbox
    When the connection returns at 12:40
    Then the 23 answers go up

  @UC-10 @flow-E2
  Scenario: The power goes off while a record file is sent
    Given Greta's computer is sending a record file
    When the power goes off before the file's signed last line arrives
    Then the file counts for nobody
    When PACHA opens again
    Then PACHA sends the file again from the outbox, whole
    And the store holds one copy of the file, applied once

  @UC-10 @flow-E3
  Scenario: The cloud store is full
    Given two days earlier PACHA told every coordinator that room was running out
    When the organisation's Drive reaches its storage limit at 11:20
    And Iker, an annotator, synchronises
    Then PACHA says the store is full and when Iker's last exchange succeeded
    And Iker's answers wait in his outbox
    When Greta, a coordinator, tries to cancel a batch
    Then PACHA says it needs the cloud and saves nothing
    And everyone keeps reading
    When Greta synchronises
    Then PACHA tells Greta that the store is full
    When Greta revokes the key of a stolen laptop
    Then the revocation goes through into the reserve PACHA keeps for security and privacy acts
    When Greta erases with «Borrar el archivo» a photo that a person asked to have erased
    Then the erasure goes through into the reserve
    When Greta's computer removes a copy of the coordinators' folder found in the shared folder
    Then the removal goes through into the reserve

  @UC-10 @flow-E4
  Scenario Outline: An expert corrects a Final field while an annotator answers it
    Given the species of sequence 0412 is Final as Cervicabra
    And <experts>
    When Olga, an expert working offline, corrects the species from Cervicabra to Venado
    And meanwhile Nadia, an annotator, answers Cervicabra on the same field
    And both answers reach the cloud store
    Then both answers are kept
    And every computer recalculates the field with the consensus rule
    And Olga's correction reopens the field
    And the field goes to <destination>
    And PACHA tells Nadia, the other authors of the field's answers and the coordinators
    And the field shows what it still needs to close
    And Nadia's answer counts like any other

    Examples:
      | experts                                   | destination                                                         |
      | the organisation has other active experts | the organisation's other experts                                    |
      | Olga is the only active expert            | the coordinators' list as «necesita otro experto o un especialista» |

  @UC-10 @flow-E5
  Scenario: An answer arrives before the batch it belongs to
    Given the file that created a batch is late
    When Iker's answer on sequence 0425 of that batch arrives before the batch
    Then PACHA keeps the answer waiting
    When the batch arrives eight minutes later
    Then PACHA applies the answer

  @UC-10 @flow-E6
  Scenario: The cloud store holds record files of a newer version of PACHA
    Given Iker's laptop runs PACHA 1.0
    And Olga's newest files are in the format that version 1.1 writes
    When Iker's laptop synchronises
    Then PACHA says version 1.1 is needed and downloads it
    And Iker's laptop applies none of the newer files
    And a banner urges Iker to update
    And Iker's answers keep going up as he makes them, and version 1.1 reads them
    When Iker restarts at the end of the day
    And the next synchronisation runs
    Then version 1.1 applies all the newer files it had left unread
    And version 1.1 reads the older files as well, so nothing in the cloud is rewritten for the new format

  @UC-10 @flow-E7
  Scenario: The computer lacks room for the media it should receive
    Given Nadia, an annotator, has 1.6 GB free
    And a coordinator gave Nadia a batch whose photos need 2.3 GB
    When Nadia's computer synchronises
    Then PACHA receives the records but not the photos of the batch
    And PACHA shows what was exchanged and that those photos did not fit, with 2.3 GB needed and 0 GB free above the 2 GB it keeps free
    And PACHA tells the coordinators at once, with Nadia's name, the batch and the same two figures
    When Nadia's free room falls below 500 MB
    Then PACHA refuses Nadia's next answer and shows what takes the room
    When Nadia frees space
    Then PACHA lets Nadia go on by itself

  @UC-10 @flow-E8
  Scenario: A person's access ends before what she sent arrived
    Given Bruno, an annotator, sends answers that arrive at 9:55
    When at 10:00 Greta, a coordinator, ends Bruno's access
    And more of Bruno's answers arrive at 10:12
    Then Bruno's answers that arrived at 9:55 count
    And Bruno's answers that arrived at 10:12 are kept, marked not counted
    And Bruno's computer receives nothing more

  @UC-10 @flow-E9
  Scenario: An expert's role is removed while she reviews offline
    Given Olga, an expert, reviews offline
    When at 10:00 Greta, a coordinator, removes Olga's expert role
    And Olga's reviews arrive at 10:20
    Then Olga's reviews are kept but do not count as an expert's answers
    And PACHA tells the coordinators
    And a coordinator may count the reviews

  @UC-10 @flow-E10
  Scenario: Someone who should not can open a folder
    Given the coordinators' folder is shared in Drive with Iker, an annotator
    And a link to the shared folder is open to anyone
    And the coordinators opened a restricted field to experts and specialists, and the third folder that holds its values is shared with Nadia, an annotator, and with Olga, an expert
    And «editors can share» is turned on for the shared folder
    When Greta's computer synchronises at 9:05
    Then Greta's computer reads who can open each folder from Drive
    And PACHA alerts every coordinator, naming each folder and access
    And PACHA removes at once Iker's access to the coordinators' folder and the open link
    And PACHA removes at once Nadia's access to the third folder, while Olga keeps hers
    And the alert says what PACHA removed
    And Iker keeps the shared folder, as a member
    And Greta's computer turns «editors can share» off for the shared folder
    Given the Ridge Trust is an organisation whose store is a network drive
    When the computer of Edda, the Ridge Trust's coordinator, synchronises
    Then Edda's computer reads who can open each folder from the network drive's own permissions

  @UC-10 @flow-E11
  Scenario: No notary, or only one, answers when a record file is sent
    Given the computer of Greta, a coordinator, is online
    When at 10:40 no notary answers and Iker's file 0003 goes up marked stamp pending
    Then the three fields that file 0003 touches are provisional
    When Greta's computer receives file 0003 at 10:41
    Then Greta's computer checks that its clock is right and witnesses file 0003 at once with that time
    When at 10:45 the notaries answer
    Then Iker's computer obtains the stamps of file 0003's fingerprint, dated 10:45:21
    And Iker's next file, at 10:55, carries those stamps
    And file 0003 itself never changes
    And every computer counts file 0003 from 10:41, and the stamps of 10:45:21 only confirm that order
    Given no coordinator's computer is online
    When at 10:40 no notary answers and Iker's file 0003 goes up marked stamp pending
    And at 10:45 the notaries answer with stamps dated 10:45:21
    Then every computer counts file 0003 from 10:45:21
    Given only Sectigo answers when Iker's file 0003 goes up at 10:40
    When file 0003 receives Sectigo's stamp of 10:40
    Then PACHA asks DigiCert, the next notary of the list, for the second stamp
    And file 0003 stays marked stamp pending and counts provisionally from 10:40 until the second stamp arrives
    Given Olga's file 0007 went up at 9:55 with both stamps
    And someone removed the stamps of 9:55 from a copy of file 0007
    When at 10:05 Greta's computer witnesses that copy
    Then the witness changes nothing, and file 0007 still counts from 9:55

  @UC-10 @flow-E12
  Scenario: A laptop is restored from a backup made before its last send
    Given on Monday at 18:50 Iker, an annotator, answers puma on photo 17, and the answer waits in his outbox
    And at 19:00 Windows Backup copies Iker's laptop with puma still waiting
    And at 19:05 PACHA sends puma in file 0002
    And on Tuesday at 10:00 the disk fails, and a technician restores Monday's 19:00 backup on a new disk
    When at 10:30 Iker opens PACHA and its first automatic synchronisation starts
    Then before it sends, PACHA finds file 0002 of Iker's key in the cloud, which the restored laptop does not remember
    And PACHA sends nothing and asks Iker for a new key
    When Iker confirms
    Then PACHA makes the new key, registered under Iker's record, and tells the coordinators
    And PACHA receives everything
    And PACHA removes puma from the outbox, because the cloud already has it, and sends the rest
    When at 10:40 the computer of Greta, a coordinator, countersigns the new key's registration
    Then every computer applies the files of the new key from then on
    When a second copy of puma still reaches the cloud store
    Then the copy of Monday 19:05 counts, since it has the earliest stamp
    And the other copy is kept, marked repeated

  @UC-10 @flow-E13
  Scenario: Someone edits a record file in the cloud store
    Given Olga's computer received Iker's file 0004 at 10:56
    And Nadia's computer has not received file 0004
    When someone opens file 0004 in Drive and changes Cervicabra to Venado
    Then the changed record no longer matches its own fingerprint, so no computer applies the file
    And the file stays in the folder, marked rejected with the reason
    And PACHA tells Greta, a coordinator
    And Olga's computer uploads the original again
    And Nadia's computer receives the original, checks it and applies it
    When the storage itself damages another of Iker's files
    Then no computer applies the damaged file, which stays in the folder, marked rejected with the reason
    And PACHA tells Greta
    And the first computer that holds the file's original uploads it again

  @UC-10 @flow-E14
  Scenario: Someone deletes a record file from the cloud store
    Given Olga's computer holds Iker's file 0003
    And Nadia's computer has not received file 0003
    When at 11:00 someone deletes file 0003 from the cloud store
    And at 11:02 Nadia's computer finds file 0004 of Iker's key but not 0003
    Then Nadia's computer names the missing file by its computer and number and applies everything else
    And PACHA tells Greta, a coordinator
    When at 11:05 Olga's computer finds file 0003 gone
    Then Olga's computer uploads file 0003 again
    And at its next exchange Nadia's computer takes file 0003 in its place and recalculates the fields it touched
    When someone deletes Iker's last file, 0004, which no later file names
    Then Iker's computer, or any other computer that holds file 0004, finds it gone and names it
    And that computer uploads file 0004 again

  @UC-10 @flow-E15
  Scenario: A record file or a key registration is forged
    Given Greta's computer countersigned the registration of Iker's computer key
    When someone with edit rights on the shared folder writes a file in Iker's name, signed with another key
    And the file's records answer Venado on ten sequences of card CAM03_R1
    Then no computer applies the file
    And the file stays in the folder, marked rejected
    And PACHA tells Greta, a coordinator, that a file claims Iker's computer without its signature
    When Olga's computer uploads again the deleted file that registered Iker's key
    Then every computer still trusts Iker's key by Greta's countersignature
    And Iker's answers keep counting
    When on another day Kurt, an annotator, writes from his own Drive account a registration of a key of his under Nadia's record
    Then Greta's computer sees that Kurt's account is not the account in Nadia's record
    And Greta's computer refuses to countersign the registration and tells the coordinators which account wrote it
    And no computer trusts that key, so no file it signs counts
    Given the Ridge Trust is an organisation whose store is a network drive, and Edda is its coordinator
    When Kurt writes a registration of a key of his own under Petra's record, on the day Petra adds a second laptop
    Then Edda's computer finds that the registration does not prove that its author knows Petra's PACHA password
    And Edda's computer refuses to countersign it and tells the coordinators
    And no file that key signs counts

  @UC-10 @flow-E16
  Scenario: Someone removes or forges the stamps of a record file
    Given Olga's file 0007, with her 30 reviews, went up at 9:55 with both stamps
    And at 10:00 Greta, a coordinator, removes Olga's expert role
    When someone deletes the two stamps from the file's last line
    And Olga's computer finds at its next exchange that the store's copy no longer matches its own
    Then Olga's computer uploads the original again
    And every computer counts the original from its stamps, 9:55
    And the altered copy stays, marked rejected
    And PACHA tells Greta
    When a stamp of another of Olga's files does not verify against its notary's certificate
    Then that file fails its checks, so no computer applies it
    And that file stays in the folder, marked rejected with the reason
    And PACHA tells Greta
    Given in 2027 Certum ends its free service, and PACHA 1.3 drops it from the list for new stamps
    When Anton, an ML practitioner, updates to 1.3 first
    Then Anton's computer still counts the 2026 files that Certum stamped, as the computers on 1.2 do
    When Certum's key is revoked without a reason
    Then PACHA stamps each weekly bundle again with Sectigo
    And two bundles a week, one per folder, make 104 bundles a year and 104 requests
    And at one request every 15 seconds, the requests take about 26 minutes, against about 67 hours for the 16,000 record files of a season

  @UC-10 @flow-E17
  Scenario: Someone copies a record file or a record back into the cloud store
    Given every computer holds Iker's file 0003, with his 18 answers of Monday
    When on Friday someone copies file 0003 back into the store
    Then every computer finds that it already holds file 0003 of Iker's key, byte for byte
    And no computer applies it again
    And the copy is kept, marked repeated
    When a record in another copied file carries an identifier already used with other content
    Then the copy of that record with the earliest stamp counts
    And the other copy is kept, marked as a reused identifier
    And PACHA tells Greta, a coordinator
    When on Saturday someone copies back the original of one of Iker's files whose «Madriguera» answer Greta blanked
    Then Greta's computer finds the blanked text in it and removes the copy from Drive at once
    And PACHA tells the coordinators
    And the blanked copy counts

  @UC-10 @flow-E18
  Scenario: A record file arrives from a stolen laptop whose key was revoked
    Given Iker's laptop is stolen at 18:00
    And at 18:30 Greta, a coordinator, revokes its key
    When at 21:00 the thief answers 40 sequences and the stolen laptop sends them in a file stamped 21:05
    Then every computer finds the key revoked at 18:30, so the file counts for nothing
    And the file stays in the store, marked not counted with its reason
    And Greta sees the file, with the laptop that sent it, among the acts that were never allowed, which no coordinator can count
    When a file of that key without stamps, which the cloud store dates 18:20, arrives
    Then that file counts for nothing until a stamp or a witness shows that it arrived before 18:30

  @UC-10 @flow-E19
  Scenario: An expert sets her laptop's clock back
    Given at 10:00 Greta, a coordinator, removes Olga's expert role
    When at 10:20 Olga sets her laptop's clock back to 9:50 and reviews 12 sequences
    Then Olga's records carry 10:20, from the cloud's time and PACHA's stopwatch
    And PACHA reminds Olga that her clock is off
    When Olga's file arrives with stamps of 10:25, after the change
    Then Olga's reviews are kept but do not count as an expert's
    When a record in Olga's file claims the time 9:50
    Then the stamps of 10:25 still decide when that record counts
    And the coordinators see the gap between 9:50 and the stamps

  @UC-10 @flow-E20
  Scenario: A medium in the cloud store is replaced or uploaded again after its erasure
    Given the computer that imported card CAM03_R1 has recorded that all the card's photos are in the store
    And Greta, a coordinator, erased 3 photos of CAM09 with «Borrar el archivo»
    When someone replaces the third photo of sequence CAM03_R1-0412 in Drive with a photo of a puma taken elsewhere
    And Greta's computer synchronises
    Then Greta's computer finds that the fingerprint Drive gives for that file no longer matches the one recorded at the card's import
    And PACHA tells the coordinators and marks the photo unverified, so that no batch offers it
    And PACHA sends the altered file to no computer, and no record changes
    And PACHA reports nothing about the 3 erased photos of CAM09
    When Greta restores the original from the verified backup
    Then the photo is verified again
    And the restore skips the 3 erased photos
    When someone deletes another photo of card CAM03_R1 from Drive
    And Greta's computer synchronises
    Then Greta's computer finds that photo missing, and PACHA tells the coordinators
    When Greta restores that photo from the verified backup
    Then that photo is verified again
    When on 20 March someone uploads one of the 3 erased photos to Drive again
    Then Greta's computer deletes it from Drive at its next synchronisation, though its fingerprint matches its import record
    And PACHA tells the coordinators
    And no computer receives the photo

  @UC-10 @flow-E21
  Scenario: Someone swaps the names of two record files
    When someone renames Iker's files 0003 and 0004 in Drive, swapping their names
    Then PACHA reads each file's computer and number from its signed first line
    And PACHA applies both files in their place
    And PACHA tells Greta, a coordinator, that two files' names no longer match their first lines

  @UC-10 @flow-E22
  Scenario: Someone copies a file of the coordinators' folder into the shared folder
    Given Greta's file 0012 in the coordinators' folder holds the exact coordinates of three new deployments
    When someone copies file 0012 into the shared folder
    Then no computer applies the copy from there, since its first line names the coordinators' folder
    And Greta's computer, the first coordinator's computer to find the copy, removes it at once from the shared folder
    And PACHA tells every coordinator what it removed and from where
    And every computer that took the copy deletes its own
    Given the coordinators opened a restricted field to experts and specialists, whose values sit in the third folder
    When someone copies a file of the third folder into the shared folder
    Then Greta's computer removes that copy at once from the shared folder
    And PACHA tells every coordinator what it removed and from where
    When someone copies file 0012 into the third folder, which the experts and specialists read
    Then Greta's computer removes that copy at once from the third folder
    And PACHA tells every coordinator what it removed and from where
    When someone copies a file of another organisation's PACHA into the shared folder by mistake
    Then PACHA ignores the file, reports it and leaves it in place

  @UC-10 @flow-E23
  Scenario: An annotator grants himself the coordinator role with a changed copy of PACHA
    Given Iker, an annotator, runs a changed copy of PACHA
    When Iker's copy writes a record that grants him the coordinator role, signed with his real key, beside his answers
    Then every computer checks the act against the state at its arrival
    And the record counts for nothing, since an annotator cannot grant roles
    And the record stays in the history, marked not counted with its reason
    And Greta, a coordinator, sees it among the acts that were never allowed, which no coordinator can count
    And Iker's answers in the same file count as usual

  @UC-10 @flow-E24
  Scenario: A file that PACHA never imported appears among the media
    When someone drops a photo of a puma into the folder of card CAM03_R1 in Drive
    Then PACHA ignores the photo, since no import record names it
    And PACHA tells Greta, a coordinator, where the photo is

  @UC-10 @flow-E25
  Scenario: A weekly bundle no longer matches its signed record
    Given Greta's computer signed the bundle record of the week of 6 October in the shared folder
    And that week holds 812 record files
    When someone replaces the bundle of that week
    And Olga's new laptop synchronises for the first time
    Then the laptop finds that the bundle no longer matches the fingerprint in Greta's signed record
    And the laptop sets the bundle aside and receives the week's 812 files one by one, each checked
    And PACHA tells Greta

  @UC-10 @flow-E26
  Scenario: A person file is an old version, or was erased
    Given Oskar Varga is an annotator whose display name is «Oskar V.»
    When Greta, a coordinator, corrects Oskar's full name
    Then the correction makes version 4 of his person file and a signed note that 4 is current
    When a member restores version 3 from Drive's history, validly signed
    Then no computer shows the names of version 3, since its number is below 4
    Given Olga's laptop has been offline for a week and holds Nadia's person files
    When Greta anonymises Nadia, an annotator
    Then Greta's PACHA signs a note that Nadia's person files are erased
    And Olga's laptop deletes them at its next synchronisation and never uploads them again

  @UC-10 @flow-E27
  Scenario: The store nears the item limit of its shared drive
    Given the organisation's store sits on a shared drive that holds at most 500,000 items
    When the folder reaches 400,000 items, 80% of the limit
    Then PACHA tells Greta, a coordinator, at her next synchronisation that 100,000 items remain
    And PACHA tells every other coordinator at her own next synchronisation
    And imports and answers go on
    When only the reserve of items is left
    Then PACHA refuses Iker's next answer, as for a full store
    And Greta's revocation of a stolen laptop's key still goes through

  @UC-10 @flow-E28
  Scenario: No coordinator's computer synchronises for three days
    Given Greta is the organisation's only active coordinator
    And while Greta works at the office, her computer writes its daily signed record even on days it only receives, so no notice appears
    When Greta spends three weeks at a field station without signal
    Then on the third day without a record file from Greta's computer, Nadia and every other member see a notice
    And the notice says that no coordinator's computer has synchronised for three days
    And the notice says that these are stopped: the access check, the witnessing of pending files, the countersigning of new keys, the removal of the copies that E17, E20 and E22 find, the blanking of a protected station's earlier positions and the weekly bundle
    And the notice asks the coordinators to keep one computer online
    When Bruno, an annotator, signs in on a new laptop in the second week and sends answers from it
    Then those answers wait, unapplied, on every other computer
    When Greta's computer synchronises again
    Then the notice ends
    And Greta's computer runs the access check and witnesses the files still pending
    And Greta's computer countersigns Bruno's new key, so that his waiting answers count
    And Greta's computer packs the three missed weeks

  @UC-10 @flow-E29
  Scenario: A photo fails its fingerprint check after upload
    Given Greta, a coordinator, imports card CAM03_R1, and her computer uploads its photos to the cloud store
    When the fingerprint the storage gives for one photo does not match the one PACHA computed
    Then PACHA uploads that photo again from Greta's copy and checks it again
    When the photo fails twice more
    Then PACHA stops sending that photo and keeps Greta's copy
    And PACHA tells Greta and the other coordinators which photo failed
    And the card's other photos are in the cloud store
    When Greta's computer uploads a weekly bundle that fails its fingerprint check three times
    Then Greta's computer stops uploading that bundle and keeps it
    And PACHA tells every coordinator

  @UC-10 @flow-E30
  Scenario: The sole coordinator's only computer is stolen
    Given Greta is the organisation's only active coordinator, and her laptop is her only computer
    And when Greta became a coordinator, PACHA made her spare key and printed it as a recovery code, which she keeps on paper
    When on 2 April the laptop is stolen
    And Greta's new laptop registers a new key under her record
    And Greta revokes the stolen laptop's key on the new laptop
    Then every other computer keeps unapplied every act Greta makes on the new laptop, the revocation included
    When Greta types her recovery code on the new laptop
    Then Greta's spare key countersigns the new key's registration
    And every computer trusts the new key
    And Greta's revocation of the stolen laptop's key goes through
