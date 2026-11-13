# One scenario per flow of UC-11, written from the flow's own scenario (D-1047).
# Every person, survey, station and figure is invented; every number comes from the use case (D-1082).

Feature: Export the dataset
  A coordinator exports the data as a Camtrap DP package, the standard format
  for camera-trap data, at an evidence level she chooses. Every station leaves
  PACHA at about 11 km unless a coordinator locks an internal package or files
  for R with the exact places. Nothing inside PACHA changes, except the default
  licences, the lift of a mark not public and the version of a published package.

  @UC-11 @flow-main
  Scenario: A coordinator exports an internal package at the level of Final fields
    Given Greta is a coordinator
    And survey «Survey 2025» holds 23 deployments, 4,812 photos and videos, 1,307 observations and 12 identified tapirs
    And 96 of its media show people
    And 318 sequences hold fields that are not yet Final
    And Greta marked the deployment notes restricted
    And «Papelera» holds the 1,200 photos of a technician's personal card
    And one deployment holds 3 nights marked «hora no recuperable», with 40 photos
    And 2 tapirs have an unknown life stage
    And version 7 of the consensus rule is in force, and this computer has read 1,282 record files
    When Greta exports «Survey 2025» as an internal package, not for publication, to the folder D:\Exportes
    And Greta chooses the evidence level Final fields only
    And Greta takes the media files, but not those of the media showing people
    And Greta gives complete metadata, keeps the licences pre-filled from the organisation's defaults and does not ask for the exact places
    Then PACHA shows the package: 23 deployments, 4,812 photos and videos, 1,307 observations and 12 identified tapirs
    And deployments.csv gives the 3 nights marked «hora no recuperable» a row of their own with deploymentComments «hora no recuperable»
    And their 40 photos and their observations carry the same comment
    And before writing, PACHA states that the files of the 96 media showing people will be left out
    And PACHA states that every station's coordinates will be rounded to 0.1 degree, about 11 km, with the uncertainty recorded
    And PACHA states that the fields not yet Final, held by 318 sequences, will be left out
    And PACHA states that the deployment notes, a restricted field, will be left out
    And PACHA states that the 1,200 photos in «Papelera» will be left out
    When Greta confirms
    Then PACHA scans every file and finds no exact coordinate and no GPS metadata in the media files
    And PACHA writes the package, validated against Camtrap DP 1.0.2 without errors
    And the package carries a release record signed by Greta that names version 7 of the consensus rule and the 1,282 record files read
    And classifiedBy and setupBy carry the people's names
    And tapirs whose Final life stage is juvenile go out as subadult
    And tapirs whose Final life stage is young go out as juvenile
    And the 2 tapirs whose life stage is unknown go out with it empty
    And nothing inside PACHA changes
    Given survey «Canopy 2025» follows another sampling design and shares the deployment of CAM05 with «Survey 2025»
    When Greta exports «Survey 2025» and «Canopy 2025» together
    Then PACHA writes one package per sampling design
    And the deployment of CAM05 goes once into each design's package
    And its deploymentComments in each package name the other package
    When Greta exports «Survey 2025» at the model level
    Then the sequences of every category that the model's evaluation did not automate go out as unclassified
    And PACHA counts those sequences in what was left out

  @UC-11 @flow-V1
  Scenario: A coordinator exports a package for publication
    Given Greta, a coordinator, works from the office, where the cloud store can be reached
    And Hanna, an expert, gave answers on her own computer that morning
    And station CAM09 is protected since a puma, a sensitive species, was first named there
    And CAM09 has 41 photos, on each of which the camera prints CAM09
    And 96 photos and videos of the scope show people by an answer or a proposal
    And a new card from CAM07 holds 3 photos of hunters, on which no program proposed a person and which nobody has annotated yet
    And the package holds 340 clips from CAM07
    And in one answered clip, in which no answer or program saw a person, two hunters talk off camera and the sound records their voices
    And the organisation's signed choice on clips' sound is off
    And Greta marked the deployment notes restricted
    When Greta prepares «Survey 2025» for publication with the data licence CC BY 4.0
    Then PACHA first synchronises with the cloud store, which brings Hanna's answers
    And PACHA lists the scope's species, with the puma marked sensitive
    When Greta confirms the list
    Then every deployment goes out with its coordinates rounded to 0.1 degree, about 11 km, with the uncertainty recorded, and none at about 1 km
    And CAM09 has its location name hidden and its identifier randomised
    And one random code, such as X7Q2, replaces CAM09 in the deployment group, in the card name CAM09_R2 and in the file names
    And CAM09's 41 photos go out only as rows of media.csv without their files
    And the table that maps the random code to CAM09 stays in the coordinators' folder, and no file of the package holds it
    And the deployment notes stay out
    And classifiedBy reads «PACHA, regla de consenso v7», and setupBy stays empty
    And the 96 photos and videos that show people go in only as rows of media.csv marked not public, without their files, beside the observations of the people in them
    And the 3 photos of hunters go in the same way, since no person has answered their sequence
    And every clip, the one with the hunters' voices included, goes out without its sound
    When a coordinator signs the organisation's choice that allows clips' sound, and Greta prepares the package for publication again
    Then the clip with the hunters' voices goes out with its sound
    And before writing, PACHA counts the files left out by reason: 96 with a person or a vehicle in an answer or a proposal, 3 with no person's answer and 41 of a protected station

  @UC-11 @flow-V2
  Scenario: A coordinator exports a new version of a published dataset
    Given the package of «Survey 2025» of November 2026 was published as version 1.0
    And Greta, a coordinator, exported an internal package of «Survey 2025» in January 2027, which took no number
    And more fields of «Survey 2025» have become Final since November 2026
    When in March 2027 Greta exports «Survey 2025» again and names the package of version 1.0
    Then PACHA offers version 1.1, the next after 1.0
    When Greta keeps version 1.1 rather than typing 2.0
    Then PACHA treats the package as one for publication
    And PACHA synchronises with the cloud store first
    And Greta confirms the sensitive species
    And every station goes out rounded to 0.1 degree, about 11 km
    And PACHA writes version 1.1 into the metadata, with the earlier package's identifier as IsNewVersionOf
    And the published package 1.0 does not change

  @UC-11 @flow-V3
  Scenario: A coordinator exports analysis inputs for R
    Given version 7 of the consensus rule is in force
    And station CAM09 lies at 3,412 m, 240 m from a road and 1.8 km from a settlement
    When Greta, a coordinator, asks for the detection histories of the Andean bear in «Survey 2025» at the evidence level Final fields only
    And Greta sets occasions of 7 days and gives the habitat and the altitude as covariates
    Then PACHA presents the detection history, one row per station and one column per occasion
    And PACHA presents the covariates and a short R script that reads them with unmarked
    And the files carry a release record signed by Greta that names version 7 of the consensus rule and the record files read
    And each file names the level Final fields only
    And every station's place in the files is rounded to 0.1 degree, about 11 km
    And CAM09's altitude goes out as 3,400 m
    When Greta also asks for the distances to the nearest road and to the nearest settlement
    Then PACHA leaves both distances out of every file
    When Greta asks for the capture histories of the Andean bear with the camera file, for secr, with the exact places, and gives a password
    Then PACHA writes every station at its exact place
    And PACHA locks every file with Greta's password
    And PACHA marks each file «interno: coordenadas exactas»
    When Greta asks for the camtrapR record table
    Then PACHA also presents the camera table
    And the camera table's problem periods are the nights that UC-22 leaves out of the trap-nights
    And the camera table's notes say to run cameraOperation with hasProblems = TRUE

  @UC-11 @flow-V4
  Scenario: A coordinator sets the organisation's default licences
    When Greta, a coordinator, sets the organisation's default licences: CC BY 4.0 for the data and CC BY-NC 4.0 for the media
    Then PACHA shows the default licences saved, signed by Greta
    And Greta's next export starts with these licences
    And Greta may change them for a single package

  @UC-11 @flow-V5
  Scenario Outline: A coordinator lifts the mark not public from photos that show no person
    Given 96 media of «Survey 2025» show people by an answer or a proposal and are left out of its package for publication
    And 2 of them are photos of CAM06, a station where no sensitive species has been named
    And in these 2 photos the model took a tree stump for a person
    And an annotator answered <answer> on the sequence of these photos
    When Greta, a coordinator, states that the 2 photos show neither a person nor a vehicle
    Then <outcome>

    Examples:
      | answer    | outcome                                                                                                                                                                                 |
      | blank     | PACHA lifts their mark not public, signed by Greta, and the package for publication now takes their files, while the other 94 media showing people go in only as rows marked not public |
      | «persona» | PACHA names that answer and lifts nothing                                                                                                                                               |

  @UC-11 @flow-E1
  Scenario: Nothing in the scope reaches the evidence level
    Given the first cards of «Survey 2026» were imported a week ago
    And none of its fields is Final yet
    When Greta, a coordinator, asks for a package of «Survey 2026» at Final fields only
    Then PACHA says that nothing in the scope reaches the evidence level
    And PACHA writes no package
    And PACHA takes Greta back to the scope and the evidence level

  @UC-11 @flow-E2
  Scenario Outline: The coordinator chooses the files of media showing people for an internal package
    Given the organisation allowed, by a coordinator's signed choice, the files of media showing people in its packages not for publication
    And 96 media of «Survey 2025» show people
    When Greta, a coordinator, exports «Survey 2025» with its media files as a package not for publication
    And Greta chooses that the files of media showing people go in and gives the password that will lock the package
    Then PACHA says that 96 of its media show people
    When Greta <choice>
    Then <outcome>

    Examples:
      | choice                                           | outcome                                                                                                       |
      | confirms that they go into this internal package | PACHA locks the whole package with her password and marks it «interno: personas» in its name and its metadata |
      | declines                                         | PACHA takes her back to the export's choices, where she can leave those files out                             |

  @UC-11 @flow-E3
  Scenario: The package fails Camtrap DP validation
    Given the deployment at CAM06 has a camera tilt of 120 degrees, typed by mistake
    When Greta, a coordinator, exports «Survey 2025»
    Then PACHA lists the error: the tilt lies outside the −90 to 90 that Camtrap DP allows
    And nothing leaves PACHA
    When Greta corrects the tilt in the deployment and exports again
    Then PACHA writes the package

  @UC-11 @flow-E4
  Scenario Outline: The metadata are incomplete or wrong
    Given <problem>
    When Greta, a coordinator, exports <package>
    Then PACHA names <named>
    And PACHA takes Greta back to the export's choices

    Examples:
      | problem                                                   | package                                    | named                                          |
      | the carrion survey of 2025 has no contributors listed yet | the carrion survey of 2025                 | the missing contributors of that survey        |
      | Greta chose CC BY-SA 4.0 as the data licence              | «Survey 2025» as a package for publication | CC BY-SA 4.0 as a licence GBIF does not accept |

  @UC-11 @flow-E5
  Scenario Outline: Some media files are not on the computer and the cloud store cannot be reached
    Given Greta, a coordinator, works at a field station without a connection
    And 212 photos of CAM07 are not on this computer, and the Drive cannot be reached
    When Greta exports «Survey 2026» with its files
    Then PACHA names the 212 missing photos
    When Greta <choice>
    Then <outcome>

    Examples:
      | choice                                    | outcome                                                        |
      | confirms that only their references go in | PACHA builds the package with the references of the 212 photos |
      | declines                                  | PACHA takes her back to the export's choices                   |

  @UC-11 @flow-E6
  Scenario Outline: The destination lacks room, or the export stops
    Given Greta, a coordinator, writes the package of «Survey 2025» with its files, about 14 GB, to the USB drive E:
    When <event>
    Then PACHA <response>
    And PACHA leaves nothing on E:
    And <next_step>

    Examples:
      | event                                                                     | response                                                                                         | next_step                                     |
      | the drive has 5.9 GB free                                                 | says that the drive has 5.9 GB free                                                              | Greta can write the package to another drive  |
      | the export stops halfway                                                  | keeps the files already finished on Greta's computer, under the lock of the coordinators' folder | a retry continues from the last file finished |
      | the export stops halfway and a station becomes protected before the retry | keeps the files already finished on Greta's computer, under the lock of the coordinators' folder | a retry starts again from the beginning       |

  @UC-11 @flow-E7
  Scenario: A package for publication needs the cloud store
    Given Greta, a coordinator, works at a field station with no connection
    When Greta asks to export «Survey 2025» as a package for publication on GBIF
    Then PACHA says that a package for publication needs this computer synchronised with the cloud store at this moment
    And PACHA writes nothing
    When Greta exports an internal package for the team instead
    Then PACHA writes the internal package
    When the next day Greta publishes from the office
    Then PACHA synchronises with the cloud store before it builds the package for publication
    When on another day the office connection drops before the synchronisation finishes
    Then PACHA says that a package for publication needs this computer synchronised with the cloud store at this moment
    And PACHA writes nothing

  @UC-11 @flow-E8
  Scenario: The scan finds an exact coordinate typed into a deployment note
    Given in October 2026 nobody has marked the deployment notes restricted
    And the coordinates −0.4512, −78.1406 are typed into the deployment note of CAM04
    When Greta, a coordinator, exports «Survey 2025» as an internal package, without asking for the exact places
    And Greta confirms what will go in and what will be left out
    Then PACHA's scan names deployments.csv and the deployment note of CAM04
    And PACHA writes nothing to the destination
    When Greta marks the deployment notes restricted and exports again
    Then the deployment notes stay out
    And the scan finds no exact coordinate
    And PACHA writes the package
