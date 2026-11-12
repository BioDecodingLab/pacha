Feature: UC-46 Found the organisation
  The person who sets PACHA up for an organisation founds it and becomes its first coordinator.
  PACHA guides the founder through the storage client, creates the organisation's folders,
  and writes the signed founding record, the founder's person record and the default settings.
  Every person, organisation, drive and folder named here is invented.

  @UC-46 @flow-main
  Scenario: A founder founds the organisation on a shared drive through the guided client
    Given Valeria Montes has PACHA installed and a personal Google account
    And the laptop of Valeria Montes has its disk locked with BitLocker
    When Valeria Montes picks Google Drive and a personal account
    And Valeria Montes creates the client with PACHA's guide in Google Cloud Console: a project, Drive's interface for programs switched on, the consent screen and a «Desktop app» client, published
    Then PACHA checks each step of the guide
    And PACHA asks Valeria Montes to confirm the publishing on the console's page, since the client file does not say it
    And before the founding, PACHA states that the account offers 15 GB shared with Gmail and Photos
    And PACHA states that a file in the founder's own Drive uses the storage of whoever adds it, and a file on a shared drive uses the storage of the organisation that owns the drive
    And PACHA states that Google shows its warning once to each new person and admits at most 100 people to an unverified client
    And PACHA states that a shared drive holds at most 500,000 items, trash included, a limit that does not bind a folder of the founder's own Drive
    And PACHA states that a season brings about 390,000 files and every computer adds record files all year, so a shared drive fills early in the second season
    And PACHA states that every coordinator hears when the store reaches 80% of the limit, 400,000 items
    When Valeria Montes signs in through the client and picks the shared drive «Fauna»
    Then PACHA states that the members of a shared drive open every folder in it, the coordinators' folder too
    And PACHA states that the members of «Fauna» must be only the coordinators, every other member being given the shared folder, and an expert or a specialist also the third folder of the restricted fields opened to them
    When Valeria Montes gives «Fundación Páramo Vivo» as the organisation's name, a full name, a display name and an address
    Then PACHA keeps the signing key of the laptop in the operating system's secure store as the first trusted key of «Fundación Páramo Vivo»
    And PACHA prints a recovery code made from the founder's spare key
    And the shared drive «Fauna» holds the folder «PACHA · Fundación Páramo Vivo» with the shared folder and the coordinators' folder inside
    And PACHA says that the sharing settings of «Fauna» apply, since Google offers no «editors can share» setting for the folders of a shared drive, and that the access check reports any extra access
    And the person record of Valeria Montes holds the coordinator role
    And the person file in the shared folder holds the full name and the display name of Valeria Montes
    And the person file in the coordinators' folder holds the address of Valeria Montes
    And the founding record, signed with the founder's key, names Valeria Montes by identifier only and carries the client
    And PACHA writes the default settings
    And PACHA shows the join code, which carries the client and the fingerprint of the founding record
    And PACHA shows one checklist of the steps left, each marked as the founder goes: write the confidentiality commitment, accepted by the founder on saving it; invite people; give the species table; import the camera register; connect Epicollect; import the card archive; and review the consensus rule
    And PACHA shows no warning about the disk lock
    And no file of the shared folder holds the address of Valeria Montes
    And no signed record holds the name of Valeria Montes

  @UC-46 @flow-V1
  Scenario: An organisation's folder with that name already exists in the place picked
    Given the shared drive «Fauna» holds the folder «PACHA · Fundación Páramo Vivo» with a valid founding record
    When Valeria Montes picks the shared drive «Fauna» and gives «Fundación Páramo Vivo» as the organisation's name
    Then PACHA shows «Fundación Páramo Vivo» and its founder, checked against the signature of the founding record
    And the founding ends, so that Valeria Montes signs up instead (UC-44) or founds the organisation under another name
    And nothing is recorded

  @UC-46 @flow-V2
  Scenario: The founder withdraws before the organisation is saved
    Given Valeria Montes has given «Fundación Páramo Vivo» as the organisation's name
    When Valeria Montes withdraws before founding
    Then nothing is recorded
    And no folder «PACHA · Fundación Páramo Vivo» appears in the place Valeria Montes picked

  @UC-46 @flow-V3
  Scenario: A coordinator replaces the organisation's client before its secret expires
    Given a partner organisation was founded on OneDrive on 1 December 2026
    And the secret of the partner organisation's client expires on 1 December 2028
    And Valeria Montes is a coordinator of the partner organisation
    When the date reaches 2 October 2028, 60 days before the expiry
    Then PACHA reminds Valeria Montes among the pending items (UC-51)
    When Valeria Montes registers a new secret in the Azure portal with PACHA's guide, expiring on 2 October 2030, 24 months later
    Then PACHA checks the new secret
    And PACHA signs, with the key of Valeria Montes, a client record that carries the expiry date of 2 October 2030 and replaces the client in the founding record
    And the founding record stays as it is
    And PACHA shows a new join code, which carries the new client and the same fingerprint of the founding record
    And every other computer takes the client record at its next synchronisation, through the old client while the old client still works
    And nobody signs in again, since the client keeps its identifier and only its secret is new
    Given the laptop of Bruno S., an annotator, stayed off until 5 December 2028
    When the laptop of Bruno S. starts
    Then PACHA refuses Bruno S.
    When Bruno S. pastes the new join code that Valeria Montes sends
    Then Bruno S. works again

  @UC-46 @flow-V4
  Scenario: The founder's storage account belongs to a Google Workspace organisation
    Given Renata Cueva, the coordinator of the Reserva Laguna Azul, founds the reserve with an account of the reserve's Google Workspace
    And two of the reserve's twelve volunteers use personal Gmail accounts
    When Renata Cueva reaches the client step of PACHA's guide
    Then PACHA says that an Internal client shows no Google warning and has no limit of 100 people, but admits only the accounts of the Workspace
    And PACHA says that an External client admits any Google account, with the warning and the limit of 100 people
    When Renata Cueva picks External
    Then the guide creates an External client, which Renata Cueva publishes as in the main flow
    And the founding continues at step 1 of the main flow with the External client

  @UC-46 @flow-E2
  Scenario: The storage has no accounts, such as a plain network drive
    Given the Asociación Cerro Verde keeps its files on a network drive at its office, which has no accounts
    And Elisa Paz, its coordinator, founds the organisation there
    When Elisa Paz picks the network drive
    Then PACHA says that the drive has no accounts and needs no client, and skips the guide that creates one
    And PACHA says that members need no join code, since they open the drive's folder directly
    And PACHA says that it keeps a user name and a password of its own, in protected form
    And PACHA says that only the drive's own permissions keep the coordinators' folder closed, and that the access check reads those permissions
    When Elisa Paz gives a user name and a password
    And Elisa Paz picks the folder «Proyectos» on the drive as the place for the organisation's folder
    And Elisa Paz gives «Asociación Cerro Verde» as the organisation's name, a full name, a display name and contact details
    Then the folder «Proyectos» holds the folder «PACHA · Asociación Cerro Verde» with its two folders inside
    And PACHA shows no join code
    And PACHA opens no storage console and creates no client
    And nothing is written outside «Proyectos»

  @UC-46 @flow-E3
  Scenario: The cloud storage cannot be reached
    Given Google Drive is down while the office network answers
    When Valeria Montes signs in to found the organisation
    Then PACHA says that Drive cannot be reached
    And PACHA shows the connection state: the network answers and Drive does not
    And the founding fails with nothing recorded

  @UC-46 @flow-E4
  Scenario: A write of the founding is refused, or the connection to the store is lost during it
    Given Valeria Montes founds «Fundación Páramo Vivo» with a personal Google account in the founder's own Drive
    And the 15 GB of that Drive, shared with Gmail and Photos, are full
    When PACHA creates «PACHA · Fundación Páramo Vivo» with its two folders and Drive refuses the write of the founding record
    Then PACHA says that the write was refused
    And PACHA removes the three folders it created and keeps nothing
    And «Fundación Páramo Vivo» is not founded and no join code is shown
    And the Drive of Valeria Montes holds no folder «PACHA · Fundación Páramo Vivo»
    Given in a second test the office network drops after PACHA creates the three folders
    When the founding tries to go on
    Then PACHA says that the connection was lost
    And PACHA records nothing on the laptop of Valeria Montes
    And PACHA removes the three folders as soon as Drive answers again

  @UC-46 @flow-E9
  Scenario: The founder declines PACHA's access to the storage
    Given Valeria Montes has pasted the client into PACHA
    When Valeria Montes signs in with Google and declines, on the consent page, the access to Drive that PACHA asks for
    Then PACHA says that it needs that access to make the organisation's folders
    And PACHA names what that access reaches, as Google words it
    And PACHA says that nothing was recorded
    When Valeria Montes signs in again and allows the access
    Then PACHA keeps the client Valeria Montes pasted and does not open the console again

  @UC-46 @flow-E10
  Scenario: The organisation's name or the founder's full name is missing
    Given Valeria Montes has signed in and picked the place for the organisation's folder
    When Valeria Montes gives a display name and an address but leaves the organisation's name and the full name empty
    Then PACHA says that the organisation's name and the full name are missing
    And PACHA keeps what Valeria Montes entered
    When Valeria Montes writes «Fundación Páramo Vivo» and «Valeria Montes», a first name and a surname being enough
    Then the founding goes on at step 4 of the main flow

  @UC-46 @flow-E11
  Scenario: The client fails PACHA's check
    Given Valeria Montes has not switched on Drive's interface for programs in the console project
    When Valeria Montes pastes the new client into PACHA
    Then PACHA's check finds that Drive refuses the client's calls
    And PACHA says that Drive's interface for programs is not switched on
    And PACHA opens that page of the console
    And nothing is recorded
    When Valeria Montes switches the interface on
    Then PACHA's check passes

  @UC-46 @flow-E12
  Scenario: A folder with that name holds no valid founding record
    Given the shared drive «Fauna» holds a folder «PACHA · Fundación Páramo Vivo» with no founding record, copied there by hand from an old test
    When Valeria Montes picks the shared drive «Fauna» and gives «Fundación Páramo Vivo» as the organisation's name
    Then PACHA says that the folder holds no valid founding record, so PACHA cannot tell which organisation the folder belongs to
    And the folder's files stay as they were
    And no founding record, person file or join code appears in the folder
    Given in a second case the folder «PACHA · Fundación Páramo Vivo» on «Fauna» holds a founding record whose signature fails its check
    When Valeria Montes picks the shared drive «Fauna» and gives «Fundación Páramo Vivo» as the organisation's name
    Then PACHA says that the folder holds no valid founding record, so PACHA cannot tell which organisation the folder belongs to
    And PACHA writes nothing into the folder
    And the founding ends, so that Valeria Montes founds the organisation under another name or in another place, such as the shared drive «Fauna 2026»

  @UC-46 @flow-E13
  Scenario: The computer login already holds another storage account
    Given Valeria Montes works in «Fundación Páramo Vivo» under a Windows login, through a personal Google account
    When Valeria Montes wants to found the partner organisation Red Valle Alto on OneDrive and signs in with a Microsoft account under the same login
    Then PACHA says that each person needs a computer login of their own, that a login holds one storage account, and that nothing was recorded
    And «Fundación Páramo Vivo» stays as it was
    And no folder appears on OneDrive
