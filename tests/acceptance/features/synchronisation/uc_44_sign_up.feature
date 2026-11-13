Feature: Sign up
  A person whom the organisation invited, by sharing its shared folder with her, records herself in PACHA (UC-44).
  She signs in with her storage account through her organisation's client, PACHA guides her step by step, and she receives the role the coordinator gave her or waits for one (D-772).
  Each computer has its own signing key for each organisation she joins, which the first coordinator's computer to receive its registration stamps (D-885, D-954).
  Every person, organisation, account, folder and place below is invented; the figures are those of the use case.

  @UC-44 @flow-main
  Scenario: An invited volunteer signs up, receives the recorded role and a key that a coordinator's computer stamps
    Given Celia Ibarra, a coordinator of "Fundación Monte Sol", recorded Adrián Cuevas as an annotator and sent him the join code
    And Celia shared the organisation's shared folder, inside "PACHA · Fundación Monte Sol", with Adrián's Google account
    And the organisation's client is not verified by Google
    And Adrián's Windows laptop runs in Spanish and has "Cifrado de dispositivo" on
    When Adrián opens PACHA for the first time
    Then PACHA starts in Spanish, with the switch "Español | English" on its first screen
    And PACHA tells him that the log of record files shows, for every act, who made it and when
    And PACHA tells him that every member can read the log, also outside PACHA, and that the organisation keeps it for its research and reviews it once a year
    When Adrián pastes the join code and signs in with his Google account
    Then Google shows its warning once, since the organisation's client is not verified
    And PACHA finds the shared folder that Celia shared with him and checks its founding record against the fingerprint in his code
    And PACHA shows "Fundación Monte Sol" and that Celia shared its folder
    When Adrián confirms the organisation
    Then PACHA fills in his full name, Adrián Cuevas, from Celia's record
    When Adrián keeps his full name, writes the display name "Adrián C." and accepts the organisation's commitment to keep confidential the people he sees in its photos and videos
    Then PACHA finds his disk locked and shows no warning
    And PACHA shows him as an annotator, with his account matched to his record
    And PACHA shows this computer's key for the organisation created and listed among his devices
    And PACHA signs his display name with that key as a record of its own
    And PACHA copies the shared folder alone
    And PACHA tells him that the other members can read his answers, assignments, progress and hand-back reasons
    And Celia's computer, the first coordinator's computer to receive the registration, checks that his Google account, his contact in the coordinators' folder, wrote it
    And Celia's computer stamps his key
    And the other members' computers trust his key by Celia's stamp, not by the storage's record of who wrote the file
    And his role stays annotator, and the coordinators' folder and the third folder stay closed to him

  @UC-44 @flow-V2
  Scenario: Withdrawing before the record is saved, or declining the commitment, records nothing
    Given Adrián C. has signed in and sees "Fundación Monte Sol"
    When Adrián stops before giving a display name, to ask Celia, a coordinator, which name volunteers use
    And Adrián withdraws
    Then nothing is recorded
    When Adrián signs up again later
    Then PACHA asks him first for the join code and keeps nothing of his first attempt
    When on another day Leo Navas, a new volunteer, gives his names, reads the organisation's commitment and declines it
    Then PACHA treats the decline as withdrawing
    And PACHA records nothing, creates no key and copies nothing of the organisation to his laptop

  @UC-44 @flow-V3
  Scenario: A person without a join code may found an organisation instead
    Given no organisation exists yet
    And Celia has no join code
    When Celia opens PACHA
    Then PACHA says that a coordinator of her organisation sends the join code
    And beside that message PACHA offers to found an organisation
    When Celia chooses to found the organisation
    Then the use case continues in Found the organisation
    And Sign up records nothing

  @UC-44 @flow-V4
  Scenario: A member who signs in on another computer gets a new key for it, stamped by a coordinator's computer
    Given Nuria Bosch, an expert of "Fundación Monte Sol", already has a record and a computer with its own key
    And the organisation has opened one restricted field to experts and specialists
    And Nuria's new laptop is a Mac with FileVault on
    When Nuria opens PACHA on the new laptop, pastes the organisation's join code again and signs in with her Google account
    Then PACHA checks the organisation's founding record against her code and recognises her account
    And PACHA finds the laptop's disk locked and shows no warning
    And PACHA creates this laptop's signing key for the organisation, registers it under her record beside her other computer and lists it among her connected devices
    And PACHA tells the coordinators that Nuria added a computer
    And PACHA copies the third folder, which holds the restricted field's values, to the laptop and keeps it under its own lock
    And the computer of Óscar Font, a coordinator, is the first to receive the registration, checks that Nuria's Google account wrote it, and stamps the new key
    And the other computers trust the new key by that stamp
    And her record, her role and her other computer's key stay as they are
    And PACHA does not ask her again for her names or the commitment
    And her review batch arrives at the first synchronisation
    When Lidia Olmos, a member of "Asociación Llano Alto" on its network drive, adds a second laptop weeks after she signed up and gives her PACHA user name and password
    Then the computer of Rut Campos, the coordinator, stamps the new key, because its registration proves that its author knows Lidia's password

  @UC-44 @flow-V5
  Scenario: Folders of several organisations open only for their join codes and stay apart on the computer
    Given "Fundación Monte Sol" and "Red Bosque Seco" each shared their folder with Adrián C.
    And Celia shared the folder of "Fundación Monte Sol"
    When Adrián pastes the join code of each organisation and signs in
    Then PACHA opens only the folders whose founding records match the two codes
    And PACHA shows each organisation and who shared its folder, Celia for "Fundación Monte Sol"
    When Adrián confirms both, gives his names in each and accepts each organisation's commitment, whose text that organisation wrote
    Then PACHA keeps each organisation apart on his computer, with its own data, its own synchronisation, and his role and his display name there
    And each organisation has a key of this computer made for that organisation alone, so that no key links the two
    And a switch at the top names the organisation he works in

  @UC-44 @flow-V6
  Scenario: A later invitation from another organisation is offered at the next start
    Given Alba Ferrer, an annotator, signed up with "Fundación Monte Sol" a month ago
    And "Red Bosque Seco" has shared its folder with her
    When PACHA starts next
    Then PACHA finds the new folder, checks its founding record and asks whether she joins "Red Bosque Seco"
    When Alba pastes the join code of "Red Bosque Seco", gives her display name there and accepts its commitment, whose text that organisation wrote
    Then "Red Bosque Seco" appears in her switch, apart from "Fundación Monte Sol"

  @UC-44 @flow-V7
  Scenario: A disk without its lock draws a warning at every start and stops nothing
    Given Celia, a coordinator, recorded Noa Prieto as an annotator
    And Noa's Windows laptop at home has "Cifrado de dispositivo" off
    When Noa signs up and PACHA checks the disk of her laptop
    Then PACHA warns her that this computer's disk is not locked and says how to turn the lock on
    And PACHA saves her record as an annotator, creates and registers her key, and copies the shared folder of the organisation to her laptop
    When PACHA starts the next morning
    Then PACHA warns her again
    When Noa turns "Cifrado de dispositivo" on and PACHA starts again
    Then PACHA shows no warning
    And her record, her role and her key stay as they were
    Given Celia recorded Ainhoa Lerma as an expert
    And the organisation has opened one restricted field to experts and specialists
    And Ainhoa's Windows laptop has "Cifrado de dispositivo" off
    When Ainhoa signs up and PACHA checks the disk of her laptop
    Then PACHA warns her that this computer's disk is not locked and says how to turn the lock on
    And PACHA saves her record as an expert and copies the shared folder and the third folder to her laptop
    And PACHA keeps the copy of the third folder under its own lock, with the key in Windows' key store

  @UC-44 @flow-V8
  Scenario: A person invited as a coordinator receives the three folders under PACHA's own lock
    Given Celia, a coordinator, records Eva Montes as a coordinator in "Personas"
    And PACHA shares with Eva's Google account the shared folder, the coordinators' folder and the third folder
    And Eva's Windows laptop has "Cifrado de dispositivo" on
    When Eva signs up and PACHA checks the disk of her laptop
    Then PACHA finds the disk locked and shows no warning
    And PACHA shows her as a coordinator and copies the three folders
    And PACHA keeps the copies of the coordinators' folder and the third folder, and the records it builds from them, under its own lock, with the key in Windows' key store
    And Celia's computer checks that Eva's Google account wrote her key registration, and stamps it
    And no other member gains access to the coordinators' folder, and the access check reports nothing

  @UC-44 @flow-E1
  Scenario: A cloud store written by a newer PACHA asks for that version first
    Given PACHA 1.3 wrote the record files of "Fundación Monte Sol"
    And Alba Ferrer, an annotator, uses an old desktop that still has PACHA 1.2
    When Alba signs in
    Then PACHA says that version 1.3 is needed
    And PACHA downloads version 1.3 in the background and checks its signature
    And nothing is recorded
    When Alba restarts PACHA and signs up again
    Then version 1.3 installs at the start, and her sign-up goes on

  @UC-44 @flow-E2
  Scenario: A person nobody recorded signs up as a member awaiting a role and the coordinators are alerted
    Given Óscar Font, a coordinator, shared the shared folder, inside "PACHA · Fundación Monte Sol", with Teo directly in Google Drive
    And PACHA has turned off "editors can share" there, so only a coordinator can share it
    And no coordinator recorded Teo
    And Celia, a coordinator, sent Teo the join code at his request
    When Teo pastes the join code and signs in
    Then PACHA tells him that he is a member awaiting a role
    When Teo writes his full name, Teo Salgado, and the display name "Teo", and accepts the organisation's commitment
    Then PACHA finds his disk locked, creates this computer's key for the organisation and copies the shared folder alone
    And Celia's computer, the first coordinator's computer to receive his sign-up, writes the Google account the folder was shared with into his person file in the coordinators' folder
    And Celia's computer checks that the same account wrote his key registration, and stamps it
    And PACHA alerts the coordinators at once
    And the access check keeps Teo in its report until a coordinator gives him a role
    And the coordinators' folder stays closed to him
    When Celia gives Teo the ML practitioner role in "Personas"
    Then the access check no longer keeps Teo in its report

  @UC-44 @flow-E3
  Scenario: On a network drive without accounts, PACHA keeps its own protected password and a coordinator confirms each first sign-up
    Given "Asociación Llano Alto" keeps its folder "PACHA · Asociación Llano Alto" on a network drive at its office, which has no accounts
    And Rut Campos, its coordinator, recorded Lidia Olmos in "Personas"
    And Bruno Paz, an annotator, had opened the drive's folder and signed up as "lidia", with a password he chose and Lidia's full name
    And Rut saw the sign-up "lidia" waiting, asked Lidia in person and removed it
    And the office's Windows computer has "Cifrado de dispositivo" on
    When Lidia opens PACHA under her own login on the office's computer
    Then PACHA asks for no join code and opens no client
    And PACHA says that the drive has no accounts, so it keeps a user name and a password of its own, in protected form
    When Lidia opens the drive's folder directly and gives the user name "lolmos" and a password
    Then PACHA reads the founding record of the folder, finds its founder's signature valid and shows "Asociación Llano Alto"
    When Lidia writes her full name and the display name "Lidia", and accepts the organisation's commitment
    Then PACHA finds the disk locked and shows no warning
    And PACHA creates this computer's key for the organisation and registers it under her record
    And PACHA keeps no password in plain form and writes nothing outside the organisation's folder
    And her sign-up waits as a member awaiting a role
    And no computer stamps Lidia's key while her sign-up waits
    When Rut confirms Lidia's sign-up in "Personas" a day later
    Then Rut's computer stamps Lidia's key

  @UC-44 @flow-E4
  Scenario: An account with no organisation's folder is named, and PACHA offers to found one
    Given Celia, a coordinator, invited Adrián C. at his first Google account only
    When Adrián signs in with his second Google account, adrian.c.casa@correo.example
    Then PACHA says that no organisation's folder was shared with that account, and names the account
    And PACHA says that a coordinator must share the folder with him, and offers to found an organisation instead
    When Adrián declines and signs in again with the invited account
    Then PACHA finds the shared folder that Celia shared with that account, and the sign-up goes on

  @UC-44 @flow-E5
  Scenario: A folder whose founding record lacks its founder's valid signature is refused
    Given Darío Lugo, a former volunteer, shared with Hugo Lara, an annotator, a folder named "PACHA · Fundación Monte Sol"
    And Darío wrote its founding record by hand, without the founder's signature
    And Darío sent Hugo a join code he made himself, which carries the fingerprint of that record
    When Hugo pastes Darío's code and signs in
    Then PACHA says that the folder's founding record fails its check and names Darío Lugo as the one who shared it
    And PACHA does not show the folder as "Fundación Monte Sol"
    And PACHA records nothing
    When Hugo tells Celia, a coordinator, and pastes the organisation's join code that she sends him
    Then PACHA does not open Darío's folder
    And PACHA finds the organisation's shared folder that Celia shared with him
    And PACHA asks him for his full name and his display name

  @UC-44 @flow-E6
  Scenario: An empty full name or a display name already used in the organisation is refused
    Given Nuria, an expert, uses the display name "Nuria" in "Fundación Monte Sol"
    When Sara Quiles signs up and gives the display name "Nuria", a nickname
    Then PACHA says that a member already uses that display name and keeps what Sara entered
    When Sara gives the display name "Sara Quiles"
    Then PACHA accepts the name
    When Teo, whom nobody invited in PACHA, signs up the same week and leaves "Tu nombre completo" empty
    Then PACHA says that the full name is missing and that a first name and a surname are enough
    When Teo writes a first name and a surname
    Then PACHA accepts the full name

  @UC-44 @flow-E7
  Scenario: A computer login already used by another person or another storage account records nothing
    Given Hugo, an annotator, already uses PACHA under a login of the organisation's computer
    When Alba Ferrer signs up under that same login
    Then PACHA says that each person needs her own computer login, because the signing key and the local store belong to that login
    And nothing is recorded
    When Alba signs up under her own login
    Then the sign-up goes on under her own login
    When Alba, who works for "Fundación Monte Sol" with her Google account under her own login, is invited by "Red Bosque Seco" on OneDrive
    And Alba signs in to "Red Bosque Seco" with a Microsoft account under that same login
    Then PACHA says that a login holds one storage account, so a person with two storage accounts uses two logins
    And PACHA records nothing
    When Alba opens a second login on the computer and signs up there
    Then the sign-up goes on under the second login
    When Alba logs out of the second login and logs in to her own
    Then PACHA shows "Fundación Monte Sol" there, while "Red Bosque Seco" opens only under the second login

  @UC-44 @flow-E10
  Scenario: Declined or blocked access to the storage records nothing and says why
    Given Celia, a coordinator, invited Adrián C. and Irene Moll at their Google accounts
    When Adrián signs in with Google and declines on the consent page the access to Drive that PACHA asks for
    Then PACHA says that it needs that access to open the organisation's folder, what that access reaches, and that nothing was recorded
    When Adrián signs in again and allows the access
    Then the sign-up goes on
    When Irene, an expert, first signs in with her employer's Google Workspace account, whose administrator blocks apps such as PACHA
    Then PACHA says that her organisation's administrator blocks the access, as Google reports it, and that nothing was recorded
    When Irene signs in with the Google account that Celia invited
    Then the sign-up goes on

  @UC-44 @flow-E11
  Scenario: A missing or cut join code is refused and nothing is recorded
    Given Noa Prieto installed PACHA on her laptop at home
    When Noa opens PACHA without a join code
    Then PACHA says that a coordinator of her organisation sends the code when inviting her
    And PACHA records nothing
    When Noa asks Celia, a coordinator, for the code and pastes the code Celia sends, with its end cut off by her e-mail program
    Then PACHA says that this code is not valid
    And PACHA records nothing
    When Noa copies the whole code again and pastes it
    Then the sign-up goes on

  @UC-44 @flow-E12
  Scenario: A look-alike organisation's folder that matches no join code stays closed
    Given a former volunteer founded "Fundación Monte Sol", spelled with a Cyrillic "о" in place of the Latin "o", in his own Drive on the organisation's own client
    And he shared that folder with Irene, an expert
    And Celia, a coordinator, sent Irene the join code but has not yet shared the organisation's shared folder with her
    When Irene pastes the join code and signs in
    Then PACHA does not open the one folder shared with her
    And PACHA says that the folder does not match her code, names who shared it, and records nothing
    When Irene asks Celia to share the folder, Celia shares it, and Irene signs up again
    Then PACHA finds the folder that matches her code

  @UC-44 @flow-E13
  Scenario: Of two equal display names taken within minutes, the first in the record series counts
    Given twelve volunteers sign up for "Fundación Monte Sol" between 9:00 and 9:10 at an induction day
    And each computer holds the person files only up to its last exchange, up to five minutes old
    When Laia Soler, an annotator, writes the display name "Laia" at 9:02
    And Laia Mir, an annotator, writes the display name "Laia" at 9:04
    Then neither computer stops the name
    When the records arrive
    Then PACHA counts the record of Laia Soler, which comes first in the record series, and not that of Laia Mir
    When Laia Mir's PACHA starts next
    Then PACHA tells her that another member already uses "Laia" and asks her for another
    When Laia Mir writes "Laia M."
    Then PACHA writes "Laia M." as a record signed with her computer's key
    And her person record, her role as annotator and her key stay as they are
    And PACHA does not ask her again for the commitment

  @UC-44 @flow-E14
  Scenario: Google refuses a sign-up once an unverified client has admitted 100 people
    Given the organisation's client is not verified, and the organisation takes 30 volunteers a season
    And Celia, a coordinator, saw the warning of Consult pending work at the 80th place in the third season
    And 100 people have signed up through the client by the fourth season
    When Mía Carrasco, a new volunteer, pastes the join code and signs in
    Then Google refuses her
    And PACHA tells her that the organisation's client is full, that nothing was recorded and that a coordinator will send a new join code
    And PACHA alerts the coordinators at once
    When Celia replaces the client and sends Mía the new join code
    And Mía pastes the new join code and signs in
    Then Google admits her, and her sign-up goes on

  @UC-44 @flow-E15
  Scenario: A key registration written by the wrong account, or without proof of the password, is rejected
    Given Nuria, an expert, has her own Google account as the contact in her person file in the coordinators' folder
    When Hugo, an annotator, writes from his own Google account a key registration under Nuria's person record into the shared folder
    And Hugo signs 2 answers with that key
    Then Celia's computer, the first coordinator's computer to receive the registration, finds that Hugo's account wrote it
    And Celia's computer does not stamp the registration and marks it rejected with the reason
    And PACHA alerts every coordinator, naming Nuria's record, Hugo's account and his computer
    And no computer trusts the key, and PACHA never applies the 2 answers signed with it
    And at its next synchronisation Hugo's PACHA says that the computer was not accepted and that a coordinator must check it
    And Nuria's record, her role and her own keys stay as they are
    When on the network drive of "Asociación Llano Alto", Bruno Paz, an annotator, writes a registration of a key of his own under the record of Lidia Olmos, on the day she adds a second laptop
    Then the computer of Rut Campos, the coordinator, finds that the registration does not prove that its author knows Lidia's PACHA password
    And Rut's computer does not stamp it and alerts the coordinators
    And no computer trusts that key
