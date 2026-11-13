Feature: UC-31 Compare the training results
  An ML practitioner compares Finished training runs in one table and may choose one.
  PACHA records nothing: the choice lasts while the table is open.
  Every person, station, model and figure is invented.

  Background:
    Given Nadia is an identified ML practitioner

  @UC-31 @flow-main
  Scenario: The table compares only the field both runs learned, ranks the runs by macro F1 and keeps the chosen run marked while it is open
    Given runs 18 and 17 are Finished and both learned the species on sierra-2026-v1
    And run 17 also learned the sex
    And run 18 used an input size of 640 pixels and run 17 of 512 pixels
    And evaluation 12 gave PACHA-Sierra v4, the model that run 18 made, a macro F1 of 0.81 for a new place
    And both runs were measured on the same 4 stations of group 2
    And run 18 chose epoch 12 and run 17 chose epoch 19
    And run 18 has an overall accuracy of 0.93 and a macro F1 of 0.89
    And run 17 has an overall accuracy of 0.89 and a macro F1 of 0.83
    And no Andean fox appears on those 4 stations
    When Nadia selects runs 18 and 17 to compare
    Then PACHA shows one table with the runs as columns and the figures as rows
    And the table compares the species and names it
    And the table shows no rows for the sex
    And the table shows the settings of each run, among them the model size and the input size
    And the input size reads 640 pixels for run 18 and 512 pixels for run 17
    And the table bolds the best validation figure of each row and no figure in the rows of settings
    And the table lists the Andean fox apart and leaves it out of macro F1
    And PACHA recommends run 18 and says that it ranks by macro F1
    And the table shows no figure for a new place
    And the table does not show the macro F1 of 0.81 of evaluation 12
    When Nadia chooses run 18 with «Elegir» at the head of its column
    Then PACHA marks that column «Elegida» beside its recommendation
    And PACHA records nothing, and runs 18 and 17, their figures and the list of runs stay as they were
    When Nadia closes the table
    Then the mark «Elegida» is gone

  @UC-31 @flow-V1
  Scenario: Comparing one category shows its precision, recall and F1 for each run
    Given runs 18 and 17 are Finished and both learned the species on sierra-2026-v1
    And the same 4 stations of group 2 hold 16 pumas
    And run 17 finds 14 of the pumas and calls 2 other animals pumas
    And run 18 finds 15 of the pumas and calls 4 other animals pumas
    When Nadia selects runs 18 and 17 and names the puma
    Then PACHA shows for run 17 a precision of 0.88, a recall of 0.88 and an F1 of 0.88
    And PACHA shows for run 18 a precision of 0.79, a recall of 0.94 and an F1 of 0.86
    And PACHA records nothing, and both runs stay as they were

  @UC-31 @flow-V2
  Scenario: Runs that share two learned fields get one block of rows and one recommendation per field
    Given runs 22 and 23 are Finished and both learned the species and the sex on sierra-2026-v1
    And for the species, run 22 has a macro F1 of 0.88 and run 23 of 0.85
    And for the sex, run 22 has a macro F1 of 0.71 and run 23 of 0.76
    When Nadia selects runs 22 and 23 to compare
    Then PACHA shows one block of rows for the species and one for the sex, each named after its field
    And each block holds the overall accuracy, the macro F1 and the metrics per category of its field
    And each block bolds its own best validation figures
    And PACHA recommends run 22 for the species and run 23 for the sex
    And PACHA says that each field ranks by its own macro F1
    When Nadia chooses run 22 with «Elegir»
    Then PACHA records nothing

  @UC-31 @flow-V3
  Scenario: Runs that tie on macro F1 are both recommended, and overall accuracy breaks no tie
    Given runs 18 and 20 are Finished and both learned the species on sierra-2026-v1
    And both runs reach a macro F1 of exactly 0.890 on the 4 stations of group 2
    And run 20 has an overall accuracy of 0.94 and run 18 of 0.93
    When Nadia selects runs 18 and 20 to compare
    Then PACHA recommends both runs and says that they tie on macro F1
    And PACHA does not break the tie by overall accuracy
    When Nadia chooses run 20 with «Elegir»
    Then PACHA records nothing

  @UC-31 @flow-E1
  Scenario: A selected run that is not Finished stops the table, and PACHA names it with its state
    Given runs 18 and 17 are Finished
    And run 16 is Failed, cancelled at epoch 12
    When Nadia shows the Failed runs and selects runs 18, 17 and 16 to compare
    Then PACHA builds no table
    And PACHA names run 16 with its state, Failed
    And PACHA names neither run 18 nor run 17
    When Nadia removes run 16 and compares runs 18 and 17
    Then PACHA shows the table of runs 18 and 17
    And run 16 and its record stay as they were

  @UC-31 @flow-E2
  Scenario: Runs trained on different dataset versions are not ranked against each other
    Given runs 18 and 17 are Finished on sierra-2026-v1
    And run 12 is Finished on sierra-2025-v2
    When Nadia selects runs 18, 17 and 12 to compare
    Then PACHA refuses to build the table
    And PACHA names sierra-2026-v1 with runs 18 and 17, and sierra-2025-v2 with run 12

  @UC-31 @flow-E3
  Scenario: Runs that share no learned field are not ranked against each other
    Given runs 18, 17 and 21 are Finished on sierra-2026-v1
    And runs 18 and 17 learned the species, and run 21 learned the sex
    When Nadia selects runs 18 and 21 to compare
    Then PACHA builds no table
    And PACHA says that run 18 learned the species and run 21 the sex
    When Nadia selects runs 18 and 17 to compare
    Then PACHA shows the table of runs 18 and 17

  @UC-31 @flow-E4
  Scenario: Runs on a version that holds back no station have no validation figures to compare
    Given runs 24 and 25 are Finished on sierra-2026-v2, a version that holds back no station
    And each run trained for 12 epochs, the number that run 18, the last validated run, chose
    And each run records that no validation chose its number of epochs
    When Nadia selects runs 24 and 25 to compare
    Then PACHA builds no table
    And PACHA says that no validation measured runs 24 and 25
    And PACHA points to Run the evaluation for their figures
    And runs 24 and 25 and their records stay as they were
