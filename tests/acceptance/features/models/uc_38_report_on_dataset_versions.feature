Feature: Report on dataset versions
  An ML practitioner or a coordinator lists the dataset versions and what used them (UC-38).
  The list records nothing and stays on screen: PACHA never saves it as a file, because it carries people's names (D-857).
  Every person, place, station and version name below is invented; the figures are those of the use case.

  @UC-38 @flow-main
  Scenario: The list shows each version newest first, with its line, its split and what rests on it
    Given Teo, an ML practitioner, and Celia, a coordinator, are identified
    And Teo generated "sierra-2026-v2" from its parent "sierra-2026-v1" for his own retraining request, now "Atendido"
    And Teo made that request after the tapir's correction rate passed its line in October, 22% against 20%
    And "sierra-2026-v2" sits at the first evidence level, with the species as its target field
    And "sierra-2026-v2" holds back RIO04, RIO09, LOM02 and LOM06, kept from "sierra-2026-v1", and RIO16, new to the line
    And RIO16 was drawn at 0.13, below the share of 0.20
    And RIO09 holds 60% of the test tracks of "sierra-2026-v2"
    And Teo's evaluation of the current model rests on "sierra-2026-v2"
    And "sierra-2026-v1" holds 9 categories in 30,000 photos, with the margay merged with the tigrillo into Leopardus
    And 46 of those photos show people, included by the organisation's signed choice
    And MegaDetector v6 drew the boxes of "sierra-2026-v1" at its threshold of 0.2
    And "sierra-2026-v1" splits its 20 stations as follows:
      | part                   | stations                   |
      | held back for the test | RIO04, RIO09, LOM02, LOM06 |
      | group 2, validation    | RIO01, RIO07, LOM03, LOM04 |
      | training               | the other 12               |
    And training runs 17 and 18 trained on "sierra-2026-v1"
    And the model of run 18 is the current one, and the model of run 17 was rejected
    And Teo's evaluation of a model trained on "sierra-2026-v1", 78% at its four test stations, rests on "sierra-2026-v1"
    And "sierra-2026-v1" holds 40 photos of card RIO06_R5 at RIO04
    And Celia moved card RIO06_R5 to RIO06 on 19 October 2026
    And "sierra-2026-v1" started a new line with a fresh draw
    And its test stations, apart from RIO04, which was drawn again, replaced RIO10, LOM03 and LOM04 of "sierra-2025-v2"
    And no newer version exists in the lines of "sierra-2025-v2" and "sierra-2024-v1"
    And the model trained on "sierra-2025-v1" is retired, and no evaluation of such a model rests on it
    And "sierra-2025-v2" is a newer version of the line of "sierra-2025-v1"
    And Celia marked the field "Madriguera" restricted after "sierra-2026-v1" was saved
    And the version of the 2023 pilot survey, saved without a fair split with stations RIO01 to RIO04, is still in use
    When Teo asks for the dataset versions without narrowing them by survey, period or target field
    Then PACHA lists the versions newest first by date, with "sierra-2026-v2" first and its hash
    And "sierra-2026-v2" shows its parent "sierra-2026-v1" and the retraining request it attends, with its reason
    And "sierra-2026-v2" shows the first evidence level, the species as its target field, and its five test stations, RIO16 drawn at 0.13, below the share of 0.20
    And "sierra-2026-v2" warns that RIO09 holds 60% of the test tracks, a check the kept split no longer passes
    And "sierra-2026-v2" shows the evaluation that rests on it and says that it may not be deleted
    And "sierra-2026-v2" lists its changes from "sierra-2026-v1": RIO16 added to the test, the examples per category with their counts in both versions, and the answers used
    And "sierra-2026-v1" shows its 9 categories with their counts, the margay and the tigrillo merged into Leopardus, its 46 photos that show people, and MegaDetector v6 at 0.2
    And "sierra-2026-v1" names its 20 stations by their codes, grouped by their part in the split
    And "sierra-2026-v1" shows runs 17 and 18 with their models, one current and one rejected, and the evaluation that rests on it, 78% at its four test stations
    And "sierra-2026-v1" says that it may not be deleted, since training runs used it, an evaluation rests on it and "sierra-2026-v2" extends it
    And "sierra-2026-v1" lists the 40 photos of card RIO06_R5, each at RIO04 when the version was saved and at RIO06 now
    And "sierra-2026-v1" shows no parent and says that it started a new line with a fresh draw
    And "sierra-2026-v1" says that its scores and those of the line of "sierra-2025-v2" do not compare
    And "sierra-2026-v1" shows the field "Madriguera" to Teo by its name only, marked restricted, with none of its values or counts
    And the version of the 2023 pilot survey shows RIO01 to RIO04 all as training, with no test station and no group 2
    And the version of the 2023 pilot survey says that it has no test at a new place
    And the list also shows "sierra-2025-v2" and "sierra-2024-v1"
    And the list hides "sierra-2025-v1" without deleting it, and offers "Mostrar las antiguas (1)"
    And PACHA records nothing
    When Celia asks for the same dataset versions
    Then "sierra-2026-v1" shows Celia every value and count of the field "Madriguera"

  @UC-38 @flow-V2
  Scenario: A version whose media are absent counts each kind apart and says whether it can be repeated
    Given Teo, an ML practitioner, is identified
    And a coordinator's computer reported 12 photos of station RIO07 that "sierra-2026-v1" holds missing from the cloud store
    And Celia, a coordinator, marked 2 of those 12 photos lost after the backup proved damaged too
    And Celia emptied from the "Papelera" 3 other photos of RIO07 that "sierra-2026-v1" holds, at the legal request of a visitor who appears in them
    And 4 more photos of RIO07 that "sierra-2026-v1" holds have waited in the "Papelera" since 2 November 2026
    And Celia moved 1 more photo of RIO07 that "sierra-2026-v1" holds to the coordinators' folder with "retener", because the law requires keeping it
    When Teo asks for the dataset versions
    Then "sierra-2026-v1" shows a separate count for each kind of absent media:
      | kind                                       | count |
      | awaiting a restore                         | 10    |
      | lost                                       | 2     |
      | waiting in the "Papelera"                  | 4     |
      | erased, marked "borrado"                   | 3     |
      | moved to the coordinators' folder          | 1     |
    And PACHA says that a training or an evaluation on "sierra-2026-v1" cannot be repeated until a coordinator restores the 10 photos from the backup
    And PACHA says that a coordinator can still restore the 4 photos in the "Papelera" until 2 December 2026, and that after that date "sierra-2026-v1" can never be repeated in full
    And PACHA says that a restore skips the 3 erased photos
    And PACHA says that "sierra-2026-v1" can never be repeated in full, because of the lost, the erased and the retained photos
    And PACHA says that a version reads only the shared folder, where the retained photo no longer is
    And PACHA records nothing, and "sierra-2026-v1", its hash and its labels do not change
    Given "bosque-2026-v1" lacks only 3 photos of RIO08 that Celia erased, marked "borrado", and 1 photo of RIO08 that she moved to the coordinators' folder with "retener"
    When Teo asks for the dataset versions again
    Then "bosque-2026-v1" shows 3 photos erased, marked "borrado", and 1 photo moved to the coordinators' folder, with no photo awaiting a restore
    And PACHA says that a restore skips the 3 erased photos and that "bosque-2026-v1" can never be repeated in full

  @UC-38 @flow-V3
  Scenario: Asking for the old versions adds them, marked no longer in use, and deletes nothing
    Given Teo, an ML practitioner, sees the list of dataset versions offering "Mostrar las antiguas (1)"
    And a training run used "sierra-2025-v1", and its model is now retired
    And "sierra-2025-v2" is a newer version of the line of "sierra-2025-v1"
    When Teo chooses "Mostrar las antiguas (1)"
    Then PACHA adds "sierra-2025-v1", marked no longer in use, with its hash, its line, the training run that used it and its retired model
    And PACHA says that a newer version of its line exists, "sierra-2025-v2"
    And PACHA shows that "sierra-2025-v1" may not be deleted, since a training run used it
    And PACHA records nothing, and "sierra-2025-v1", its hash and its labels do not change

  @UC-38 @flow-E1
  Scenario: No version matches the target field asked for
    Given Teo, an ML practitioner, abandoned the only dataset version he started with the behaviour as its target field
    When Teo asks for the dataset versions whose target field is the behaviour
    Then PACHA shows an empty list
    And PACHA says that no version no longer in use matches either
    And PACHA offers no "Mostrar las antiguas"
    And PACHA records nothing
