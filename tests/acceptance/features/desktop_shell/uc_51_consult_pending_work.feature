Feature: UC-51 Consult pending work
  Each person sees what awaits them on opening PACHA: the next thing to do for each role,
  the pending items with their counts, the work of the week, recent activity and the notices.
  Opening PACHA records nothing, except notices marked read, which stay on the person's computer,
  and a coordinator's answer to the yearly question on the field register's notes and audio.
  Every person, organisation, sequence, batch and figure named here is invented.

  @UC-51 @flow-main
  Scenario: Each person sees what awaits them on opening PACHA
    Given Lorena Castillo, an annotator, holds batch EST26-0518-3c9e with 57 sequences left
    And the median time of Lorena Castillo puts the 57 sequences at about 5 minutes
    And Lorena Castillo gave 96 answers this week
    And the species of sequence EST03_R1-0412, on which Lorena Castillo flagged a doubt, became Final as mountain tapir, and Irene Vásquez, an expert, answered the doubt
    And the count of sequence EST03_R1-0398, which Lorena Castillo answered, was reopened and needs more answers
    When Lorena Castillo opens PACHA on Monday morning
    Then PACHA shows as the next thing to do sequence EST03_R1-0421, the next of the 57 sequences left in batch EST26-0518-3c9e, about 5 minutes of work
    And PACHA shows the 96 answers of the week
    And PACHA shows that the species of EST03_R1-0412 became Final as mountain tapir, and that Lorena Castillo can now read the answer of Irene Vásquez to the doubt (UC-45 V3)
    And PACHA shows two unread notices: the photos of the batch are on the computer, and the count of EST03_R1-0398 was reopened and needs more answers
    Given Valeria Montes is a coordinator and an expert, and the organisation's three experts are Valeria Montes, Irene Vásquez and Beatriz Lozano
    And the assignment of Martín, an annotator, on batch EST26-0601-b2d4 has had no answer for 19 days, the item that has waited longest
    And the review batch EST25-0930-rev1 of Valeria Montes holds 62 doubts
    And two assignments have had no answer for 14 days or more, the assignment of Martín among them
    And one group of 4 late answers from Samuel, an annotator, on batch EST25-0915-77e0 waits for a coordinator to count or leave it
    And 3 fields wait because the three experts have all answered them and no other expert exists
    And 82 of the 100 places of the organisation's unverified Google client are used
    And the secret of the organisation's client expires in 60 days
    And SpeciesNet v4, marked «sin probar», has been in use for 3 months
    When Valeria Montes opens PACHA on the laptop of Valeria Montes on the first Monday of the month
    Then PACHA shows as the coordinator's next thing to do the assignment of Martín on batch EST26-0601-b2d4, with no answer for 19 days
    And PACHA shows as the expert's next thing to do the first of the 62 doubts of review batch EST25-0930-rev1
    And the coordinator's items show two assignments with no answer for 14 days or more
    And the coordinator's items show one group of 4 late answers from Samuel on batch EST25-0915-77e0
    And the coordinator's items show 3 fields listed as «necesita otro experto o un especialista»
    And the coordinator's items show 82 of the 100 places of the unverified Google client used, with the warning that 80 are passed (UC-44 E14)
    And the coordinator's items show a reminder that the client's secret expires in 60 days (UC-46 V3)
    And the notices of Valeria Montes hold the notice that the count of EST03_R1-0398 was reopened
    And PACHA shows the expert the reminder that SpeciesNet v4, marked «sin probar», has been in use for 3 months
    Given Beatriz Lozano, an expert, escalated sequence EST03_R1-0377 to Noemí Cárdenas, a specialist, by name
    And Valeria Montes named Noemí Cárdenas on review batch EST25-1010-rev2, due in 9 days
    And the access of Noemí Cárdenas ends on 31 December 2026
    When Noemí Cárdenas opens PACHA
    Then PACHA shows sequence EST03_R1-0377, review batch EST25-1010-rev2 due in 9 days, and that the access ends on 31 December 2026
    Given Iván Robles, an ML practitioner, has one run in progress, two evaluations finished, one retraining request «Pendiente», and one evaluation that a power cut interrupted
    When Iván Robles opens PACHA
    Then PACHA shows the run in progress, the two evaluations finished, the retraining request «Pendiente» and the interrupted evaluation waiting for a retry (UC-40, UC-39)
    Given on Thursday no coordinator's computer has synchronised for three days
    When Lorena Castillo opens PACHA
    Then a notice of Lorena Castillo says that no coordinator's computer has synchronised for three days (UC-10 E28)
    And opening PACHA records nothing: no answer, field, assignment or group of late acts changes
    And the notices stay unread until each person marks them read

  @UC-51 @flow-V1
  Scenario: A person opens a pending item
    Given the review batch EST25-0930-rev1 of Valeria Montes, a coordinator and an expert, holds 62 doubts
    When Valeria Montes, as an expert, opens the 62 doubts of review batch EST25-0930-rev1
    Then PACHA starts Review sequence (UC-16) on that batch

  @UC-51 @flow-V2
  Scenario: A person shows only the unread notices and marks one read
    Given Lorena Castillo, an annotator, has two unread notices, one saying that the photos of batch EST26-0518-3c9e are on the computer
    When Lorena Castillo shows only the unread notices
    And Lorena Castillo marks read the notice about the photos of batch EST26-0518-3c9e
    Then that notice leaves the list and one notice remains unread
    When Lorena Castillo shows all notices
    Then the notice about the photos appears again, shown as read
    And nobody else sees the read mark
    And no record file holds the read mark

  @UC-51 @flow-V3
  Scenario: A person finds something by name
    Given sequence EST03_R1-0412 is in the batch of Lorena Castillo, an annotator
    And other sequences whose name holds 0412 are in no batch of Lorena Castillo
    When Lorena Castillo types «0412»
    Then PACHA shows sequence EST03_R1-0412 and no other sequence whose name holds 0412
    When Lorena Castillo picks EST03_R1-0412
    Then PACHA opens the sequence
    When Valeria Montes, a coordinator, types «0412»
    Then PACHA shows every sequence whose name holds 0412, as Consult sequences (UC-52) allows
    When Lorena Castillo types «CAM 22», a camera's name
    Then PACHA shows nothing, since only a coordinator finds cameras
    Given Noemí Cárdenas, a specialist, holds no batch
    And Beatriz Lozano, an expert, escalated sequence EST03_R1-0377 to Noemí Cárdenas by name
    When Noemí Cárdenas types «0377»
    Then PACHA shows sequence EST03_R1-0377

  @UC-51 @flow-V4
  Scenario: Nothing awaits the person
    Given Alicia, an annotator, holds no batch and has no unread notice
    And 12 batches are on offer, and the experts gave batch EST26-0625-a71f the highest priority (UC-20)
    When Alicia opens PACHA
    Then PACHA says that nothing awaits Alicia and that Alicia may take a batch, with 12 on offer (UC-01)
    And PACHA recommends EST26-0625-a71f because the experts gave it the highest priority

  @UC-51 @flow-V5
  Scenario: A member holds no role yet
    Given Hugo Salinas, a coordinator, shared the organisation's folder in Google Drive with Iván Robles
    And Iván Robles signed up and no coordinator has given Iván Robles a role
    When Iván Robles opens PACHA
    Then PACHA says that Iván Robles is a member awaiting a role and that a coordinator must give one
    And PACHA shows no batch, no offer, no sequence and no notice of the organisation's work
    And nothing is recorded
    When Valeria Montes, a coordinator, opens PACHA on the laptop of Valeria Montes
    Then the pending items of Valeria Montes list Iván Robles among the members awaiting a role
    When Valeria Montes gives Iván Robles the ML practitioner role (UC-36) and Iván Robles opens PACHA again
    Then PACHA shows Iván Robles the ML practitioner's items

  @UC-51 @flow-V6
  Scenario: A coordinator answers the yearly line on the field register's typed notes and recorded audio
    Given the field register holds typed notes and 14 audio recordings of the visits
    And Teresa Ortega is also a coordinator
    When Valeria Montes, a coordinator, answers «no» on 4 November 2026 to the yearly line asking whether the field register's typed notes and recorded audio are still needed
    Then PACHA first shows what would go: the typed notes and the 14 audio recordings of the visits, which each backup also drops at its next run
    When Valeria Montes confirms
    Then PACHA records the answer, signed by Valeria Montes
    And PACHA sends the typed notes and the 14 audio recordings to «Papelera», where they wait 30 days and can be restored
    And after the 30 days PACHA erases them as «Borrar el archivo» does, their records staying marked «borrado»
    And the visits keep their standard answers, such as the camera, the card and the times
    And the line leaves the first screen of every coordinator, Teresa Ortega among them
    And PACHA asks again on 4 November 2027

  @UC-51 @flow-E1
  Scenario: A person works offline
    Given the computer of Valeria Montes, a coordinator, last synchronised two hours ago
    And the field station has no internet
    When Valeria Montes opens PACHA at the field station
    Then PACHA shows what the computer holds
    And PACHA says that the computer last synchronised two hours ago
    And PACHA warns that the figures that depend on other people may be out of date
