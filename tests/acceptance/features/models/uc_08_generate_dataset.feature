Feature: Generate dataset
  A coordinator or an ML practitioner turns the sequences that people
  classified into a dataset version, for training a model on its target
  fields. PACHA draws whole stations at random, checks them, and holds them
  back as the test set. Each scenario comes from one flow of the expanded use
  case UC-08. Every person, station, locality, survey and code is invented;
  every number is the use case's own.

  Background:
    Given an organisation with the default settings
    And coordinator "Alma" and ML practitioner "Kofi" are identified

  @UC-08 @flow-main
  Scenario: The coordinator generates the first version of a new line, with whole stations held back
    Given the monitoring of 2025 and 2026 covers 20 stations in two localities: "KUY01" to "KUY12" in "Kuyana" and "TAR01" to "TAR08" in "Tarumi"
    And the coordinators of the organisation chose, by a signed choice, that its versions include media showing people
    And 120 photos of the scope are marked "hora no recuperable"
    And "MegaDetector v6" drew every box of the scope at its threshold of 0.2
    When Alma asks for a version of that scope at the default evidence level, Final fields only, with the species as the target field
    Then PACHA offers Alma the choice to leave out the media showing people
    When Alma keeps the media showing people in
    Then the preview shows 10 categories in 30,000 photos, 46 of them showing people, included
    And the night share leaves out the 120 photos marked "hora no recuperable" and says so
    And no warning about several detectors appears
    And PACHA puts the 20 stations in a random order fixed by the scope, the settings and the line's number, 1
    And PACHA holds back whole stations until about a fifth of the tracks are held back: "KUY04", "KUY09", "TAR02" and "TAR06"
    And their 6,000 photos all go to the test and none to training
    And the draw passes the following checks:
      | check                                         | result                                  |
      | stations held back                            | 4, at least the 3 required              |
      | largest share of the test tracks at a station | at most half                            |
      | held-back stations in each locality           | 2                                       |
      | habitats with a held-back station             | both, the páramo and the montane forest |
      | species with no held-back station             | the Andean guan only                    |
    And Alma sees the localities by name
    And on the laptop of Kofi the same draw holds back the same stations and shows "localidad 1" where Alma sees "Kuyana"
    And PACHA puts the 20 stations in five groups of four for cross-validation by station
    And group 2, "KUY01", "KUY07", "TAR03" and "TAR04", validates every training run on the version
    And group 2 gives each category its recommended threshold
    And a run trains on the 12 stations of groups 3 to 5
    And the agreement on the species is 0.84
    When Alma merges the margay into its genus
    Then the preview marks "Leopardus", with 41 test tracks, as below the minimum of 55 of the F1 test that judges a new model
    And that test will list "Leopardus" apart as "muy pocos datos"
    When Alma names the new line "highland-2026" and confirms
    Then PACHA records "highland-2026-v1", the first version of a new line, since its split is drawn afresh
    And PACHA records it with its hash and with no parent version
    And PACHA records the random order that passed
    Given a model was trained on "highland-2026-v1"
    When Kofi evaluates that model with all three designs, the default
    Then the score of the version is the one on its four held-back stations, 78%
    And three more figures say how far to trust the 78%:
      | design                                  | figure   |
      | cross-validation across the five groups | 76% ± 6% |
      | each locality held out in turn          | 65%      |
      | the latest survey, held out             | 72%      |
    Given a second organisation, "Upland Trust", whose coordinators have not chosen that its versions include media showing people
    When a coordinator of Upland Trust asks for a version of its monitoring, Final fields only, with the species as the target field
    Then PACHA leaves out the media showing people and offers no choice to keep them
    And the preview shows the media showing people as left out

  @UC-08 @flow-V1
  Scenario: The author or a coordinator deletes a wrongly generated version that no training run names and no evaluation rests on, and the list hides a version no longer in use
    Given Alma generated yesterday a version of the wrong survey, the monitoring of 2024
    And no training run used that version and no evaluation rests on it
    And Kofi generated yesterday version "lowland-2026-v1" from the wrong survey, and no training run names it
    And Kofi generated version "foothill-2026-v1" wrongly too, and queued a training run on it that has not started
    And two training runs and one evaluation used version "highland-2025-v2"
    And version "highland-2026-v2" extends version "highland-2026-v1", and no training run used "highland-2026-v1"
    When Kofi tries to delete the version of the monitoring of 2024
    Then PACHA refuses, since only the author of a version or a coordinator may delete it
    When Alma deletes the version of the monitoring of 2024
    Then PACHA shows it removed
    When Alma deletes version "lowland-2026-v1" of Kofi
    Then PACHA shows it removed
    When Alma tries to delete version "foothill-2026-v1"
    Then PACHA refuses, since a training run names it, whatever the state of the run
    When Alma tries to delete version "highland-2025-v2"
    Then PACHA refuses, since a version that a training run used, or that an evaluation rests on, is never deleted
    When Alma tries to delete version "highland-2026-v1"
    Then PACHA refuses, since version "highland-2026-v2" extends it
    Given no current or accepted model trained on "highland-2025-v2", and no evaluation of such a model rests on it
    And the newer version "highland-2025-v3" of its line exists
    When Alma opens the list of versions
    Then the list hides "highland-2025-v2", since it is no longer in use
    And the list shows "highland-2025-v3"
    When Alma asks to see the old versions
    Then the list shows "highland-2025-v2", which stays recorded

  @UC-08 @flow-V2
  Scenario: The coordinator merges a category with too few training crops into its genus, or drops it instead
    Given the margay has 94 training crops at the 12 stations of groups 3 to 5 of "highland-2026-v1"
    When PACHA shows the preview of "highland-2026-v1"
    Then the preview marks the margay as below the minimum of 150 training crops
    And the preview shows the crops of group 2 apart and does not count them
    And PACHA proposes merging the margay into its genus, "Leopardus", together with the tigrillo, the other category of that genus
    When Alma accepts the proposal
    Then the version has 9 categories
    And PACHA draws the split again on the 9 categories, from the same random orders
    And the first order that passes still holds back "KUY04", "KUY09", "TAR02" and "TAR06"
    Given a second preview over the same 20 stations, in which the margay again has 94 training crops at the stations of groups 3 to 5
    When Alma drops the margay instead of merging it
    Then the version has 9 categories, and the tigrillo stays a category of its own
    And the tracks of the margay lose only their species and the fields that depend on it
    And every track of the margay stays in the version for its other fields
    And PACHA draws the split again on the categories as Alma confirmed them, from the same random orders

  @UC-08 @flow-V3
  Scenario: The ML practitioner abandons a version with too few answered behaviours, or one begun for a retraining request
    When Kofi starts a version with the behaviour as its target field
    Then the preview shows that only 2,980 photos have the behaviour Final
    When Kofi abandons the version to wait for more answers
    Then no version is recorded
    Given Kofi follows a retraining request on the tapir and names version "highland-2026-v1", which the new version extends
    And PACHA wrote to the shared folder the record of the begun version
    When Kofi abandons that version
    Then PACHA removes the record of the begun version, so the abandoned preview keeps nothing
    And no version is recorded

  @UC-08 @flow-V4
  Scenario: The ML practitioner extends a version for a retraining request on the tapir, or because the dataset grew
    Given Kofi asked for a retraining after the correction rate of the tapir passed its line in October, 22% against 20%
    And version "highland-2026-v1" holds back "KUY04", "KUY09", "TAR02" and "TAR06"
    And station "KUY16", set up in 2026, is new to the line
    When Kofi follows the request and names it with the version it extends, "highland-2026-v1"
    Then the request becomes "Atendido"
    And PACHA writes to the shared folder the record of the begun version: Kofi, the date, the tapir request and "highland-2026-v1"
    And the record reaches the other computers at their next update
    And the new version keeps the species as its target field and the four test stations "KUY04", "KUY09", "TAR02" and "TAR06"
    And the deployments made since at "KUY09" and "TAR02" go to the test too
    And the new version takes the evidence level Final fields only, 1 frame per second, up to 40 crops per track and the share of the test set, one in five
    And the new version includes the media showing people, because the choice of the organisation still says so
    And PACHA gives "KUY16" the same random draw at the share of one in five and records the draw, 0.13
    And "KUY16" goes to the test, since 0.13 is below 0.20, and joins group 1
    And groups 2 to 5 keep their stations, so group 2, "KUY01", "KUY07", "TAR03" and "TAR04", still validates every run
    When Kofi confirms the version
    Then PACHA records "highland-2026-v2" and removes the record of the begun version
    Given a model was trained on "highland-2026-v2"
    When Kofi evaluates that model
    Then the model gets a core score of 80% on the four old test stations, which compares with the 78% of "highland-2026-v1"
    And the model gets an extended score of 79% on all five test stations
    When Kofi evaluates the current model again on "highland-2026-v2", to compare
    Then PACHA records an evaluation of the current model that rests on "highland-2026-v2"
    Given the dataset of version "ridge-2026-v1" grew with new deployments, and no retraining request names it
    And "ridge-2026-v1" has the species as its target field, four test stations and five groups
    When Kofi begins a version and names only "ridge-2026-v1", the version it extends
    Then the new version keeps the target field, the four test stations and the five groups of "ridge-2026-v1"
    And no retraining request becomes "Atendido"
    When Kofi confirms the version
    Then PACHA records "ridge-2026-v2", whose parent is "ridge-2026-v1"

  @UC-08 @flow-V5
  Scenario: The coordinator exports a version for training outside PACHA, and a copy meant for publication drops the marked files
    Given version "highland-2026-v1" holds 46 photos showing people
    And 12 of its photos, in which an annotator or the detector saw a vehicle, carry the mark "no público"
    And Alma erased 2 of its photos last month, marked "borrado"
    When Alma exports "highland-2026-v1"
    Then the folder holds the annotations in the COCO Camera Traps format, with each station by its identifier, such as "KUY09", never its coordinates
    And the annotations give each image's sequence, track and split
    And the folder holds the views for detectors and for classifiers, the Croissant metadata, the datasheet, the statistics of the preview and the checksums
    And the folder holds the manifest of the version with its hash, and the random order that passed its checks, with those checks
    And the export marks the 46 photos showing people not for publication
    And no file of the folder, the datasheet and the Croissant metadata included, places a station finer than about 11 km
    And the 12 photos with a vehicle carry the mark "no público"
    And the 2 photos marked "borrado" are not in the folder, which says it left 2 out
    And nothing in the version changes
    When Alma makes a copy of the export meant for publication
    Then the copy drops the files of the 46 photos showing people and of the 12 photos marked "no público"
    And the copy keeps the rows of those photos, marked

  @UC-08 @flow-E1
  Scenario: A scope that only the model analysed has nothing to train on, and one where no field is Final needs a wider evidence level
    Given the cards of the deployment at station "KUY11" were imported last week and only the model has analysed them
    When Alma asks for a version of that deployment
    Then PACHA says that a dataset trains only on people's answers, so there is nothing to train on
    Given one annotator answered each of the 320 sequences of the deployment at station "KUY12", imported last month
    When Kofi asks for a version of that deployment at the default evidence level, Final fields only
    Then PACHA says that no field of the scope meets the evidence level chosen
    And PACHA offers Kofi to wait for more answers or to choose a wider level, such as every human answer
    And no version is recorded
    When Kofi chooses the wider level, every human answer
    Then the preview holds the 320 sequences, each with its one human answer

  @UC-08 @flow-E2
  Scenario: A category recorded only at two large stations gets no held-back station, and its evaluation reads the five groups
    Given the version's scope holds 1,440 tracks
    And the Andean guan was recorded only at stations "KUY07" and "KUY08", which hold 230 and 180 of those tracks
    And the test takes about 288 tracks, so either station, held back, would hold more than half of them
    When PACHA draws the split
    Then no draw that passes the checks holds back "KUY07" or "KUY08"
    And PACHA lists the Andean guan as having no held-back station, with "KUY07" and "KUY08"
    When Alma keeps the Andean guan
    Then the Andean guan gets no figure from the held-back stations
    And "KUY07" and "KUY08" fall in different groups of the five groups
    Given a model was trained on the version
    When Kofi evaluates that model with the five groups
    Then the line of the Andean guan says "no se probó en un lugar nuevo" and gives its result from the five groups
    When Kofi evaluates that model again only at the four held-back stations, without the five groups
    Then the line of the Andean guan says that it has no figure, because the five groups did not run

  @UC-08 @flow-E3
  Scenario: A pilot survey of four small stations cannot have a fair split, and a run on it takes its epochs from the last validated run or the base model
    Given the pilot survey of 2023 holds four stations, "KUY01" to "KUY04", with 97 tracks: 31, 26, 22 and 18
    When Alma asks for a version of the pilot survey
    Then PACHA finds before drawing that no draw can hold back the three stations required, since the draw stops once the stations held back hold about a fifth of the tracks, about 19
    And PACHA warns that a model trained on the version can never be accepted for use
    When Alma records the version anyway, so that Kofi can try a first model
    Then PACHA holds back no station, and all 97 tracks train
    And the version has no five groups and no validation stations
    And the version says it has no test at a new place
    Given the last validated training run of the organisation chose its number of epochs
    When Kofi starts a training run on the version
    Then the run trains for the number of epochs that the last validated run chose
    And the run records that no validation chose it
    Given a second organisation, "Upland Trust", has no validated training run and records a version with no validation stations
    When a training run starts on that version
    Then the run trains for the default number of epochs of its base model, and records that no validation chose it

  @UC-08 @flow-E4
  Scenario: A version whose sequences each have one answer carries no agreement figure
    Given each sequence of the monitoring of 2024 was answered by one person in annotation batches
    When Alma asks for a version of the monitoring of 2024
    Then PACHA says that it will record the version without an agreement figure
    When Alma goes on and confirms
    Then the version carries a visible warning that it has no agreement figure

  @UC-08 @flow-E5
  Scenario: Two stations a few metres apart count as one unit of the split
    Given stations "KUY13" and "KUY14" stand a few metres apart, on the two banks of a stream, and their cameras photograph the same animals at the same moments
    And the survey "Streams 2026" holds both stations, with 140 tracks between them
    And 12 photos were imported twice from one card at "KUY13"
    When Alma asks for a version of the survey "Streams 2026"
    Then PACHA lists the near-identical photos of "KUY13" and "KUY14" side by side
    And PACHA draws "KUY13" and "KUY14" as one unit, so both end on the same side of the split
    And in the checks the pair counts as one station, with the 140 tracks of both
    And holding back "KUY13" and "KUY14" counts as one of the three stations required
    When Alma leaves out one copy of each of the 12 photos imported twice, keeps the other, and confirms
    Then the version holds one copy of each of those 12 photos

  @UC-08 @flow-E6
  Scenario: The kept test stations fail a check and PACHA keeps them, or a fresh draw starts a new line
    Given the random draw gave each of the four test stations of "highland-2026-v1", "KUY04", "KUY09", "TAR02" and "TAR06", about a quarter of the test tracks
    And station "KUY09" has had many new visits since
    When Kofi generates "highland-2026-v2", which keeps those stations
    Then "KUY09" holds 60% of the test tracks
    And PACHA warns that the check that no station holds more than half of the test tracks fails
    And PACHA keeps the test stations, so that the scores of v2 stay comparable with those of v1
    When Kofi confirms the version
    Then PACHA records "highland-2026-v2" with the four kept test stations
    Given Kofi begins another version on "highland-2026-v1", in which "KUY09" holds 60% of the test tracks
    When Kofi abandons that version and starts a new line, "summit-2026", over the same scope
    Then PACHA draws the test stations of "summit-2026-v1" afresh, from a random order of its own
    And that random order takes the line's number, 2, since "summit-2026" is the second line drawn on the scope
    And that random order differs from the one of "highland-2026", the first line drawn on the scope
    When Kofi confirms the version
    Then PACHA records "summit-2026-v1", with no parent version

  @UC-08 @flow-E7
  Scenario: No split places every rare value after 100,000 draws, and their evaluation reads the five groups
    Given the cub "Cría" was recorded only at "KUY03" and "KUY12"
    And the bear "Oso 03" was recorded only at "KUY04", "KUY09" and "TAR06"
    When Kofi asks for a version of the same 20 stations with all six fields as its target fields
    And no draw passes, since every draw that holds back a station of the cub and a station of "Oso 03" breaks another check
    Then after 1,000 draws without a pass PACHA keeps drawing up to 100,000
    And PACHA says that it made 100,000 draws
    And PACHA names "Cría", recorded at "KUY03" and "KUY12", and "Oso 03", recorded at "KUY04", "KUY09" and "TAR06", as values it could not place at a held-back station
    When Kofi keeps them without a test at a new place
    Then PACHA draws again with "Cría" and "Oso 03" left out of the check
    And PACHA shows the first split that passes
    Given a model was trained on the version
    When Kofi evaluates that model with the five groups
    Then the lines of "Cría" and "Oso 03" say "no se probó en un lugar nuevo" and show their result from the five groups
    When Kofi evaluates that model again without the five groups
    Then the lines of "Cría" and "Oso 03" say that they have no figure

  @UC-08 @flow-E8
  Scenario: Two versions extending the same version for the same request take the next numbers
    Given on 3 November Kofi begins "highland-2026-v2" on "highland-2026-v1" for the retraining request on the tapir
    And PACHA writes the record of the begun version to the shared folder
    And the computer of Alma receives the record at its next update
    When Alma starts a version on "highland-2026-v1" for the same request the next day
    Then PACHA warns Alma that Kofi began "highland-2026-v2" on 3 November
    When Alma goes on and records the version
    And the version of Kofi reaches the cloud store first
    Then the version of Kofi keeps the name "highland-2026-v2"
    And the version of Alma arrives later as "highland-2026-v3", with the same parent, "highland-2026-v1"
    And PACHA tells Alma so
    And the version of Alma keeps the hash it had when Alma saved it
