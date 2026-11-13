Feature: UC-36 Manage people
  A coordinator keeps the register of the organisation's people and their roles.
  The roles decide which folders a person holds: every role holds the shared folder;
  coordinators, experts and specialists hold the third folder; only coordinators hold
  the coordinators' folder. Any person disconnects her own computers and chooses her language.
  Every person, organisation, address and figure is invented.

  Background:
    Given Beatriz Soria is an identified coordinator of the organisation
    And the coordinators opened the restricted field «Marca de caza» to experts and specialists, so the third folder exists

  @UC-36 @flow-main-create
  Scenario: Create records an annotator, shares only the shared folder and shows the join code
    Given the organisation keeps its folders on Google Drive
    And felix.n@correo.example left a sign-in on the HPC «Nimbo» through a job kit, as an ML practitioner of another organisation
    When Beatriz invites Félix N. on 21 October 2026 with the full name Félix Navas, the address felix.n@correo.example of his Google account and the annotator role
    Then PACHA shares the organisation's shared folder with that account through Drive
    And PACHA shares neither the coordinators' folder nor the third folder
    And PACHA cancels no HPC sign-in
    And the sign-in of felix.n@correo.example stays on the HPC «Nimbo»
    And PACHA shows Félix Navas recorded, active, as an annotator, with the join code to send him
    And the address stays in the coordinators' folder, and the shared folder holds only its fingerprint
    When Félix signs up and writes his display name «Félix N.»
    Then his display name joins his person file in the shared folder

  @UC-36 @flow-main-update
  Scenario: Changing roles shares or withdraws exactly the folders the roles hold, and setting a person inactive protects her unsent answers
    Given Nadia Ortiz is an ML practitioner
    And Nadia holds only the shared folder
    And Irene Lara holds the expert and the annotator roles
    And Irene answered the species of LOM03_R1-0210 as an expert, and that answer counts 3.48 points, an expert's weight
    And Olga is an expert whose laptop holds 12 unsent answers
    And 2 of those answers are to «Marca de caza», a restricted field that the coordinators opened to experts and specialists
    And in another organisation, whose folders sit on a shared drive, Óscar Vidal holds the coordinator and the expert roles
    When Beatriz gives Nadia the annotator role too on 21 October 2026
    Then PACHA shows Nadia active, with both roles
    And the folders that Nadia holds do not change
    When Beatriz removes the expert role of Irene on 2 November 2026
    Then PACHA withdraws the third folder from Irene at once
    And Irene's PACHA deletes its copy of the third folder, and the records built from it, at its next synchronisation
    And the shared folder stays shared with Irene
    And Irene's answer on the species of LOM03_R1-0210 still counts 3.48 points, an expert's weight
    When Beatriz later removes the annotator role of Irene, her last role
    Then PACHA withdraws the shared folder from Irene as well
    When Lidia Campos, the coordinator of the other organisation, removes the coordinator role of Óscar Vidal
    Then PACHA removes Óscar Vidal from the shared drive's members at once
    And PACHA shares the shared folder and the third folder with him directly, so that he no longer opens the coordinators' folder
    When Beatriz sets Olga inactive on 3 November 2026 for the rainy season
    Then Olga's PACHA saves the 12 answers in a file for a coordinator
    And Olga's PACHA locks the 2 answers to «Marca de caza» so that only a coordinator's PACHA can open them
    And the other 10 answers stay as they are

  @UC-36 @flow-main-delete
  Scenario: Deleting a person whom nothing points at withdraws the folder, erases the person files and blanks the display name
    Given Beatriz invited Félix N. on 21 October 2026, and he signed up that evening on his laptop with the display name «Félix N.»
    And nothing points at Félix N. beyond his sign-up and his laptop's key: no assignment, no answer, no import
    And Beatriz keeps the backup disk COPIA-A4, last backed up on 21 October 2026 at 23:00, which holds his person files
    When Beatriz deletes the record of Félix N. the next day
    Then PACHA shows Félix N. removed and the shared folder no longer shared with felix.n@correo.example
    And no other folder needs withdrawing
    And his laptop's key stops counting
    And at its next start with a connection, his PACHA deletes the organisation's whole local copy on the laptop
    And once the act passes the arrival check, PACHA erases his person files and writes a signed note of their erasure
    And PACHA blanks the text «Félix N.» of his display-name record and keeps its fingerprint
    And PACHA lists the backups that still hold his person files
    And the list names the backup disk COPIA-A4 of 21 October 2026
    When the next backup run on COPIA-A4 ends
    Then COPIA-A4 no longer holds his person files
    And PACHA no longer lists COPIA-A4 among the backups that hold them

  @UC-36 @flow-main-retrieve
  Scenario: Retrieve shows a person's contact, roles, assignments, computers and acts
    Given Sara Gil is an active annotator with the address sara.gil@correo.example
    And Sara signed up with the display name «Sara G.»
    And Sara holds the assignments LOM25-1002-7f3a, Being worked at 12%, and LOM25-0918-3a6e, Complete
    And Sara's laptop at home last synchronised today at 7:50, and the organisation's computer two minutes ago
    And neither computer of Sara has its key revoked
    And Sara has imported, started and accepted nothing
    And Celia, a coordinator, imported card LOM03_R2
    When Beatriz selects Sara Gil
    Then PACHA shows her full name Sara Gil, her address sara.gil@correo.example and her display name
    And PACHA shows her role, annotator, and her status, active
    And PACHA shows her assignments LOM25-1002-7f3a Being worked at 12% and LOM25-0918-3a6e Complete
    And PACHA shows her two connected computers, each with when it last synchronised and with no key revoked
    And PACHA shows that she has imported, started and accepted nothing

  @UC-36 @flow-main-list
  Scenario: The list of people shows roles, status and open load, and how many people hold the coordinators' folder
    Given Beatriz Soria and Celia are the organisation's two active coordinators
    And Sara Gil is an active annotator who holds the assignment LOM25-1002-7f3a, Being worked, and LOM25-0918-3a6e, Complete
    When Beatriz asks for the people
    Then PACHA lists each person with her roles, her status and her open load
    And PACHA lists Sara Gil as an active annotator with an open load of 1, the assignment that is not Complete
    And PACHA says that 2 people hold the coordinators' folder, that is, the exact places of every survey
    When Beatriz asks for the people with the annotator role
    Then PACHA lists only the people with the annotator role
    And the list holds Sara Gil and neither Beatriz Soria nor Celia

  @UC-36 @flow-V1
  Scenario: Withdrawing before saving records nobody and shares nothing
    When Beatriz starts to invite Félix N. as an annotator
    And Beatriz withdraws, since the start date is not agreed yet
    Then PACHA discards what she entered
    And Félix N. is not in the list of people, and no folder was shared

  @UC-36 @flow-V2
  Scenario: The specialist role shares the third folder until its end date
    Given Alba Reyes signed up on 16 October 2026 and holds no other role
    When Beatriz gives Alba Reyes the specialist role until 19 April 2027, with the specialty «carnívoros», 7 days per escalation and 10 per review batch
    Then PACHA shows the role recorded and signed by Beatriz
    And once the act passes the arrival check, PACHA shows the third folder shared with Alba Reyes
    And the coordinators' folder stays closed to Alba Reyes
    When Alba Reyes answers the species of LOM03_R1-0330 on 2 March 2027
    Then her answer counts 3.48 points, a specialist's weight
    When 19 April 2027 passes
    Then Alba Reyes takes no new escalations or review batches
    And her answers stay and keep the weight of the role she held when they arrived
    And her answer on the species of LOM03_R1-0330 still counts 3.48 points, a specialist's weight
    And PACHA withdraws the shared folder and the third folder from Alba Reyes
    And her PACHA deletes its copy of the third folder at its next synchronisation
    When Beatriz cuts the review batch LOM27-0421-9b2e on 21 April 2027 and asks who can take it
    Then PACHA does not list Alba Reyes among the people who can take it

  @UC-36 @flow-V3
  Scenario: Granting a role again shares the folders again, after cancelling any HPC sign-in
    Given the specialist role of Noemí Cano ended on 18 October 2026
    And Rocío Marín left the organisation, and Beatriz removed her coordinator role
    And Rocío's storage account left a sign-in on the HPC «Nimbo» through a job kit
    When Beatriz grants Noemí Cano the specialist role again, with the end date 30 June 2027
    Then PACHA shows the role recorded and signed
    And once the act passes the arrival check, PACHA shares the shared folder and the third folder with Noemí Cano again
    And Noemí's PACHA downloads the organisation's copy again
    And the coordinators' folder stays closed to Noemí
    When Beatriz grants Rocío Marín the coordinator role again in 2027
    Then PACHA first cancels the sign-in that Rocío's account left on the HPC «Nimbo»
    And only then does PACHA share the shared folder, the third folder and the coordinators' folder with Rocío

  @UC-36 @flow-V4
  Scenario: Revoking a stolen computer keeps earlier answers, rejects later ones and asks the person to disconnect it
    Given Sara Gil works on her laptop at home and on the organisation's computer
    And 5 answers that Sara's laptop at home signed reached the cloud store last week
    And Sara also belongs to a second organisation, where Beatriz holds no role
    When Sara's laptop at home is stolen and Beatriz revokes its key
    Then PACHA shows the key revoked, signed by Beatriz
    And the 5 answers that the laptop signed and that arrived before the revocation stay valid and still count
    And the organisation's computer keeps working for Sara
    And PACHA sends Sara a notice, on the organisation's computer, to disconnect the laptop in «Tu registro»
    When 3 answers that the stolen laptop signed reach the cloud store after the revocation
    Then PACHA rejects the 3 answers, and they count for nothing
    When Sara disconnects the laptop in «Tu registro»
    Then the laptop is revoked in the second organisation too

  @UC-36 @flow-V5
  Scenario: The coordinator consults the use cases and folders of each role
    When Beatriz asks what each role allows
    Then PACHA shows the use cases that each role may start
    And the annotator may start Take a batch, and the ML practitioner may start Train the model
    And PACHA shows that every role holds the shared folder
    And PACHA shows that the coordinator, the expert and the specialist hold the third folder
    And PACHA shows that only the coordinator holds the coordinators' folder too
    And PACHA shows which part of a use case a role may do where it may do only part
    And the expert changes only a survey's design, and the annotator only consults surveys

  @UC-36 @flow-V6
  Scenario: A person disconnects her own stolen computer, once in each organisation she belongs to
    Given Hugo, an annotator, belongs to the organisation and to a second organisation
    And Hugo's laptop at home was stolen
    And the laptop at home last synchronised on 2 November 2026 at 19:15, and the organisation's computer five minutes ago
    When Hugo opens «Tu registro» on the organisation's computer and asks for his connected devices
    Then PACHA shows each of his computers, the one he is using, and when each last synchronised
    And PACHA shows that the laptop at home last synchronised on 2 November 2026 at 19:15
    When Hugo disconnects his laptop at home
    Then PACHA revokes the laptop's key twice, signed by Hugo, once in each organisation
    And the organisation's computer keeps working

  @UC-36 @flow-V7
  Scenario: A new member with the same full name is recorded once the coordinator confirms, and opening the other record discards the entry
    Given Eva Durán is an active annotator since 2025, with the address eva.d@correo.example
    When Beatriz invites a new volunteer, Eva Durán, with eva.duran@correo.example and the annotator role
    Then PACHA warns that a member with the full name Eva Durán already exists, an active annotator since 2025, with another address
    When Beatriz opens the other record instead
    Then PACHA discards what Beatriz entered
    And PACHA shows the record of the first Eva Durán, with eva.d@correo.example
    And PACHA records no new member
    When Beatriz invites the new volunteer, Eva Durán, again with eva.duran@correo.example and the annotator role
    Then PACHA warns that a member with the full name Eva Durán already exists, an active annotator since 2025, with another address
    And PACHA asks whether this is another person
    When Beatriz confirms that it is another person
    Then PACHA records the new Eva Durán, active, as an annotator
    And PACHA shares the shared folder with eva.duran@correo.example and shows the join code to send her

  @UC-36 @flow-V8
  Scenario: A person changes her language from her own record
    Given Olga is an expert
    When Olga opens «Tu registro» from her name at the top of PACHA and chooses English
    Then PACHA shows its screens in English from then on

  @UC-36 @flow-V9
  Scenario: A coordinator who loses the role has her backups listed for another coordinator to recover
    Given Rocío Marín, a coordinator, keeps the disk COPIA-B7, backed up on 12 November 2025
    And COPIA-B7 holds the 16,412 photos of the 2025 deployment of LOM03 and the coordinators' part of the data
    When Beatriz removes the coordinator role of Rocío Marín, who leaves the organisation
    Then PACHA lists the backup that Rocío keeps, with its place, what it holds and its date
    When Beatriz collects the disk from Rocío
    Then PACHA records Beatriz as the keeper of COPIA-B7

  @UC-36 @flow-V10
  Scenario: Setting a person inactive first lists the media her computer has not sent yet, and going on deletes them from it
    Given Celia, a coordinator, imported card LOM03_R2 at a field station and sent only its records
    And about 2,400 photos of card LOM03_R2 are on Celia's laptop and not yet in the cloud store
    When Beatriz sets Celia inactive while Celia is on leave
    Then PACHA lists about 2,400 photos of card LOM03_R2 that the cloud store does not hold yet
    And PACHA says that setting Celia inactive would delete them from her laptop, and only the card would keep them
    When Beatriz waits
    Then nothing changes
    And Celia stays active, and the photos of card LOM03_R2 stay on her laptop
    When Celia's laptop sends the photos that evening
    Then the cloud store holds the photos of card LOM03_R2
    Given a month later Celia imports card LOM03_R3 at a field station and sends only its records
    And about 2,400 photos of card LOM03_R3 are on Celia's laptop and not yet in the cloud store
    When Beatriz sets Celia inactive
    Then PACHA lists about 2,400 photos of card LOM03_R3 that the cloud store does not hold yet
    When Beatriz goes on knowingly
    Then PACHA sets Celia inactive
    When Celia's laptop next starts with a connection
    Then Celia's PACHA deletes the 2,400 photos with the rest of the organisation's local copy on her laptop
    When Beatriz imports card LOM03_R3 again from the original card, which the field technician still has
    Then the import adds the photos of card LOM03_R3 that the cloud store lacked

  @UC-36 @flow-V11
  Scenario: On a network drive PACHA records the person but shows no join code and shares nothing
    Given a small organisation keeps its folders on a network drive at its office, with Teresa Villa as its coordinator
    When Teresa Villa records Iker Soto, a volunteer, as an annotator
    Then PACHA shows Iker Soto recorded and active, and no join code
    And PACHA shares nothing
    When Teresa Villa gives Iker Soto read access to the shared folder in the drive's own permissions
    And Iker Soto opens the drive's folder and signs up with a user name and a password of PACHA's own
    Then his sign-up waits as a member awaiting a role until Teresa Villa confirms it in «Personas»

  @UC-36 @flow-V12
  Scenario: Excluding the answers of a former expert sends the fields that leave Final back for the answers they still need
    Given Raúl Ibáñez holds the expert role
    And excluding Raúl Ibáñez's answers would take 12 fields out of Final, among them the species of LOM03_R1-0437
    And Sara Gil, an annotator, answered the species of LOM03_R1-0437
    And Raúl Ibáñez answered the species of LOM03_R1-0440, which is Final as puma and would stay Final as puma without his answer
    When Beatriz removes the expert role of Raúl Ibáñez on 4 November 2026 and chooses to exclude his answers
    Then PACHA previews the 12 fields that would leave Final, such as the species of LOM03_R1-0437
    And the preview leaves out the species of LOM03_R1-0440
    When Beatriz confirms
    Then PACHA records the exclusion, signed by Beatriz
    And the 12 fields go back for the answers they still need, and each field's screen shows what the field still needs
    And PACHA tells the authors of their answers and the coordinators
    And PACHA tells Sara Gil, as the author of an answer on the species of LOM03_R1-0437
    And Raúl Ibáñez's answers stay in the history
    And the species of LOM03_R1-0440 stays Final as puma and does not go back for answers

  @UC-36 @flow-E1
  Scenario: A storage account that already belongs to a person is refused, and of two records made apart only the first to arrive counts
    Given Eva Durán joined in 2025 as an active annotator with the address eva.d@correo.example
    And Celia is the organisation's second coordinator
    When Beatriz invites Eva with eva.d@correo.example and the annotator role
    Then PACHA says that the record already exists: Eva Durán, annotator, active, with that address
    When Beatriz invites Félix N. at 9:02 on 21 October 2026, and Celia invites the same account at 9:04, before Beatriz's record reaches her computer
    And the record of 9:04 reaches the cloud store after the record of 9:02
    Then the record of 9:04 does not count and stays in the history
    And PACHA tells Celia, and the record of 9:04 shares nothing
    And the share of the record of 9:02 stands

  @UC-36 @flow-E2
  Scenario: A person whom answers point at cannot be deleted and is retired by status instead
    Given Mario Pons is inactive since 1 October 2026, and his answers point at him
    When Beatriz tries to delete Mario Pons
    Then PACHA says that he is retired by status instead
    And PACHA keeps Mario Pons

  @UC-36 @flow-E3
  Scenario: A person who holds an open assignment cannot be set inactive
    Given Hugo holds the open assignment LOM25-1010-4c1d
    And Hugo is an active annotator
    When Beatriz sets Hugo inactive
    Then PACHA lists the assignment LOM25-1010-4c1d
    And Hugo stays active

  @UC-36 @flow-E5
  Scenario: An invitation without the address of the storage account says what is missing
    When Beatriz invites Félix N. with the annotator role and leaves the address empty
    Then PACHA says that the address of Félix N.'s storage account is missing
    When Beatriz gives felix.n@correo.example and invites
    Then PACHA shows Félix N. recorded, active, as an annotator

  @UC-36 @flow-E6
  Scenario: A coordinator cannot set herself inactive while another active coordinator exists
    Given Celia is the organisation's second active coordinator
    When Beatriz selects her own record to set herself inactive
    Then PACHA says that Celia must do it
    And nothing changes
    And Beatriz stays an active coordinator

  @UC-36 @flow-E7
  Scenario: An active person must be set inactive before anonymising, which then removes the name from every record
    Given Nadia Ortiz, an ML practitioner, is active and started two training runs
    And Nadia asks that her name not stay in PACHA
    When Beatriz anonymises Nadia Ortiz's record
    Then PACHA says that Nadia must be set inactive first
    When Beatriz sets Nadia inactive and anonymises the record after the warning of what anonymising destroys
    Then the two training runs of Nadia stay under «Persona anonimizada 1»
    And once the act passes the arrival check, PACHA erases her person files and writes a signed note of their erasure
    And PACHA blanks the text of her display-name record and keeps its fingerprint, so that no record shows the name Nadia

  @UC-36 @flow-E8
  Scenario: A change that another coordinator made meanwhile is shown, and the coordinator makes her change again
    Given Celia is the organisation's second coordinator
    And Beatriz opens the record of Olga, an expert, on her office laptop and changes her roles
    And Beatriz's change gives Olga the ML practitioner role too
    When Celia gives Olga the annotator role too, and that change reaches the laptop with a synchronisation while Beatriz still edits
    And Beatriz saves
    Then PACHA does not save Beatriz's change
    And PACHA shows Olga as she is now, with both roles
    And Olga does not hold the ML practitioner role
    When Beatriz changes Olga's roles again on that version
    And Beatriz saves
    Then PACHA shows Olga with Beatriz's change
    And Olga holds the expert, the annotator and the ML practitioner roles

  @UC-36 @flow-E9
  Scenario: The only active coordinator cannot remove her own coordinator role
    Given Beatriz is the organisation's only active coordinator and also holds the expert role
    When Beatriz removes her own coordinator role to keep only the expert role
    Then PACHA refuses, since the organisation must keep one active coordinator
    When Beatriz lists the people
    Then PACHA says that she is the only active coordinator and suggests naming another

  @UC-36 @flow-E11
  Scenario: PACHA never disconnects the computer the person is using
    Given Hugo, an annotator, works on the organisation's computer
    When Hugo tries to disconnect that same computer, taking it for his laptop at home
    Then PACHA says that it never disconnects the computer he is using
    And PACHA says that he may disconnect it from another of his computers, or a coordinator may revoke it
    And nothing changes
    And the key of the organisation's computer stays valid

  @UC-36 @flow-E12
  Scenario: A revocation made while the cloud store is full goes into the reserve and counts from its arrival
    Given the organisation's cloud store is full
    And Hugo's laptop was stolen
    When Beatriz revokes the key of Hugo's laptop at 18:30
    Then PACHA does not refuse, and the revocation goes into the reserve of room kept for security acts
    And PACHA shows the revocation made and signed by Beatriz, counting from its arrival at 18:30
    When Beatriz invites Félix N. with felix.n@correo.example and the annotator role at 18:40
    Then PACHA says that the invitation needs the cloud, as every other act still does
    And PACHA saves nothing of the invitation
    When the thief answers 40 sequences at 21:00 on the stolen laptop
    And room returns at 22:00, and the 40 answers reach the store after the revocation
    Then the 40 answers count for nothing

  @UC-36 @flow-E13
  Scenario: An anonymised record cannot be set active again
    Given Nadia Ortiz was anonymised as «Persona anonimizada 1», which keeps her two training runs
    When Nadia comes back in 2027, and Beatriz tries to grant «Persona anonimizada 1» a role again
    Then PACHA refuses and says that Nadia signs up as a new person, at her role's starting reliability
    And «Persona anonimizada 1» stays inactive, and its two training runs stay under it
