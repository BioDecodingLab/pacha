Feature: Manage observation fields
  An expert or a coordinator defines what annotators record about an animal, such as the species, the sex and the behaviour, and the values each can take (UC-43).
  A change is valid only under the signature of an expert or a coordinator; a restricted mark, its readers, its lifting and the blanking of its answers need a coordinator's (D-801, D-955).
  "Cuántos" and "Tipo de observación" stay PACHA's and fixed (D-802).
  Every person, place, station, sequence and version name below is invented, as are "Venado del monte" and "Largo de la cola en mm".
  The figures are those of the use case; 1,200 mm and 20 mm restate its 120 cm and 2 cm.

  @UC-43 @flow-main-create
  Scenario: A new number field takes its range and tolerance as the consensus rule's first setting
    Given Celia, a coordinator and an expert, is identified
    And Nuria, an expert, reads PACHA in English
    When Celia creates "Largo de la cola", a number field in centimetres from 0 to 120, depending on "Especie"
    And Celia sets that an answer agrees when it lies within 2 cm of the weighted median of the answers
    And Celia writes no English name
    Then PACHA offers only one answer per animal for the number field, with no time ranges
    And PACHA shows "Largo de la cola" added, with its unit, its range and its tolerance
    And the range and the tolerance count at once as the consensus rule's first setting for the field, signed by Celia
    And Nuria sees the field as "Largo de la cola"
    When three annotators answer 41, 43 and 42 for one Andean fox, "Zorro andino"
    Then the answers agree, and the field becomes Final at their weighted median, 42
    And answers of 40, 42 and 44 would agree too, since each lies within 2 cm of 42

  @UC-43 @flow-main-update
  Scenario: Updating a field adds, retires and links values without asking Final sequences again
    Given Celia, a coordinator and an expert, is identified
    And "Qué hace" holds the twelve starting values that PACHA gave the organisation
    And 12,000 behaviour fields are already Final
    And the behaviour field of sequence RIO07_R1-0210 is still Open
    And "Largo de la cola" depends on "Especie", and an open batch of 60 sequences asks it
    And "Sexo" is already Final on RIO07_R1-0233, one of those 60 sequences
    And Alba, an annotator, answered "Corre" on sequence RIO07_R1-0198
    And Celia keeps "Altura de la vegetación" to the coordinators
    When Celia adds to "Qué hace" the value "Se revuelca", with its English name "Wallows" and the one-line definition "Se tumba y se revuelca en el barro"
    Then before she saves, PACHA shows "Qué hace" as annotators will be asked it, with its thirteen values in order and their definitions
    When Celia saves
    Then PACHA shows "Qué hace" with thirteen values
    And the answers given before "Se revuelca" existed give it no votes
    And the 12,000 Final behaviour fields stay Final on their twelve values
    And only answers given after she saved vote on "Se revuelca"
    And the vote on the still Open behaviour field of RIO07_R1-0210 counts its twelve earlier values, as for a Final field
    And "Se revuelca" enters the vote on RIO07_R1-0210 only if an answer given after she saved names it
    When Celia makes "Largo de la cola" depend on "Sexo" as well as on "Especie" and saves
    Then the open batch of 60 sequences also asks "Sexo" wherever it is not Final, and not on RIO07_R1-0233
    When Celia retires the value "Corre" and saves
    Then annotators no longer see "Corre"
    And Alba's answer "Corre" on RIO07_R1-0198 stays as given and keeps counting
    When Celia opens "Cuántos" and then "Tipo de observación"
    Then each shows that it is PACHA's and offers no change
    When Celia opens "Largo de la cola" to measure it in millimetres
    Then PACHA offers no change of its unit
    When Celia retires "Largo de la cola" and creates the number field "Largo de la cola en mm", from 0 to 1,200 mm, within 20 mm
    Then PACHA shows "Largo de la cola" retired under its own name, and "Largo de la cola en mm" added in millimetres
    And the open batch of 60 sequences no longer asks "Largo de la cola"
    When Irene, an expert, opens "Altura de la vegetación"
    Then Irene sees it only as hidden and cannot change it

  @UC-43 @flow-main-delete
  Scenario: Deleting an unused value or field removes it, and an open batch judges its sequences again
    Given Celia, a coordinator and an expert, added the value "Excava" to "Qué hace" by mistake an hour ago
    And no answer uses "Excava"
    And an open batch of 40 sequences asks "Largo de la cola", which nobody has answered yet
    And that batch also asks the species, which is already Final on its sequence RIO07_R1-0240
    When Celia deletes the value "Excava"
    Then PACHA shows "Excava" removed
    When Celia deletes the field "Largo de la cola"
    Then PACHA removes "Largo de la cola" from the open batch
    And PACHA judges the 40 sequences of that batch again by the fields it still asks
    And RIO07_R1-0240, whose species is Final, is complete and leaves the batch

  @UC-43 @flow-main-retrieve
  Scenario: Selecting a field shows its names, values and earlier names, and hides a restricted field's values
    Given "Especie" holds "Zorro andino", Lycalopex culpaeus, whose earlier name was "Lobo de páramo"
    And "Especie" holds the retired value "Venado", used by 47 answers
    And Celia, a coordinator, keeps "Altura de la vegetación" to the coordinators
    When Celia, a coordinator and an expert, selects "Especie"
    Then PACHA shows its names in Spanish and English, what it records, and that one answer takes one value
    And PACHA shows its values with their scientific names, "Zorro andino" with its earlier name "Lobo de páramo"
    And PACHA shows the retired "Venado", still readable in its 47 answers
    And PACHA shows how many answers use each value
    When Irene, an expert, selects "Altura de la vegetación"
    Then PACHA shows it only as hidden, without its values or their counts

  @UC-43 @flow-main-list
  Scenario: The listing shows each observation field with the number of its values, current or retired
    Given the organisation holds PACHA's default fields: the species, "Cuántos", "Tipo de observación", "Sexo", the life stage and "Qué hace"
    And the life stage holds adult, juvenile and young, and "Qué hace" holds its twelve starting values
    When Celia, a coordinator, lists the organisation's observation fields
    Then PACHA shows each field with the number of its values, current or retired
    And the life stage shows 3 values, and "Qué hace" shows 12

  @UC-43 @flow-V1
  Scenario: Withdrawing before saving discards what was typed
    Given Celia, a coordinator and an expert, starts to create "Largo de la cola"
    And Celia has typed its name and its unit
    When Celia withdraws before saving
    Then PACHA discards what she typed
    And the organisation's fields are as they were

  @UC-43 @flow-V2
  Scenario: A species table adds new rows, refuses those in use and proposes threat categories to the coordinators
    Given "Especie" already holds the Andean bear and the puma
    And the organisation's species table has 44 rows, each with a common and a scientific name
    And the table carries the class, order, family, common and scientific names, the threat categories of the IUCN and of the national red list, and the feeding guild
    And the table lists the mountain tapir as vulnerable or worse
    And the mountain tapir is not on the organisation's sensitive list
    When Celia, a coordinator and an expert, gives that table to "Especie"
    Then PACHA adds 42 of the 44 species
    And PACHA refuses the Andean bear and the puma as already in use
    And the table's orders, such as Carnivora and Perissodactyla, join the list of specialties
    And PACHA shows the table's threat categories as proposals to the coordinators
    And the sensitive list stays as it was, without the mountain tapir, until a coordinator accepts the species listed as vulnerable or worse in Configure the consensus rule, after a preview of the locations that would change

  @UC-43 @flow-V3
  Scenario: Splitting a species keeps the answers as given, and merging two names makes their answers agree
    Given "Tigrillo" is on the organisation's sensitive list, with the threat category Vulnerable, and holds 386 answers
    And the species field of sequence RIO05_R2-0117 is Final as "Tigrillo"
    And the species field of one sequence is Open with "Venado colorado" from Alba and Iker, annotators, and "Venado rojo" from Hugo, an annotator
    And neither "Venado colorado" nor "Venado rojo" is sensitive
    When Celia, a coordinator and an expert, adds "Tigrillo andino", Leopardus pardinoides, and "Tigrillo del norte", Leopardus tigrinus
    And Celia retires "Tigrillo" and names the change as a split
    Then PACHA shows the 386 answers to "Tigrillo" as they were given
    And each field Final as "Tigrillo", that of RIO05_R2-0117 among them, stays Final at the genus Leopardus, and its species question goes to the experts
    And the two new values take the threat category of "Tigrillo", Vulnerable, and its place on the sensitive list until a coordinator changes them in Configure the consensus rule
    When Alba gives the first answer that names "Tigrillo andino" at station RIO08
    Then PACHA shows station RIO08 at about 11 km
    When Celia merges "Venado colorado" and "Venado rojo" into "Venado colorado andino"
    Then "Venado colorado andino" is not sensitive
    And the Open sequence holds three agreeing answers of "Venado colorado andino", a lead of 4.16 points from three people, above 2.94
    And the species of that sequence becomes Final as "Venado colorado andino"

  @UC-43 @flow-V4
  Scenario: Values marked to be seen first come first
    Given "Qué hace" holds the value "Mira la cámara"
    When Celia, a coordinator and an expert, marks "Mira la cámara" as a value annotators see first
    Then PACHA shows "Qué hace" with "Mira la cámara" first and the other values after it

  @UC-43 @flow-V5
  Scenario: A field marked restricted hides from everyone not admitted and leaves the open batches
    Given Celia, a coordinator, created "Altura de la vegetación" with the values "Baja", "Media" and "Alta"
    And an open annotation batch of 100 sequences asks the species and "Altura de la vegetación", which nobody has answered yet
    And the species of 30 of those sequences is already Final
    When Celia marks "Altura de la vegetación" as restricted, keeps it to the coordinators and leaves the default of one agreeing answer to make it Final
    Then PACHA shows the field hidden to everyone else, so Alba, an annotator, and Irene, an expert, no longer see it
    And every answer the field receives from now on goes to the coordinators' folder, not to the folder shared with experts and specialists
    And the field's name and its three values stay in the configuration in the shared folder
    And PACHA records the mark with Celia's signature
    And the open batch now asks the species only, and PACHA judges each of its sequences again
    And the 30 sequences whose species is already Final are complete and leave the batch, and the other 70 stay
    And PACHA offers no restricted mark for "Cuántos" or "Tipo de observación"

  @UC-43 @flow-V7
  Scenario: Changing who may read a restricted field moves its answers after a count and a confirmation
    Given Celia, a coordinator, restricted "Madriguera" with experts and specialists admitted
    And the 120 answers to "Madriguera" sit in the folder shared with coordinators, experts and specialists
    When Celia keeps "Madriguera" to the coordinators
    Then PACHA shows that the 120 answers would move to the coordinators' folder
    When Celia confirms
    Then PACHA moves the 120 answers and records the change with Celia's signature
    And Irene, an expert, and Sara, a specialist, no longer see "Madriguera"
    And the computers of Irene and Sara delete their copy of "Madriguera" at their next update
    When Celia later asks to lift the mark of "Madriguera"
    Then PACHA first warns that the 120 answers would move to the shared folder, where every member can read them outside PACHA

  @UC-43 @flow-E1
  Scenario: A name or scientific name already held, whatever its capitals, is refused
    Given "Especie" holds the retired value "Venado" and the value "Puma", whose scientific name is Puma concolor
    When Celia, a coordinator and an expert, adds the value "venado" to "Especie"
    Then PACHA says that the retired value "Venado" already holds that name, whatever the capitals, and adds nothing
    When Celia gives the name again as "Venado de páramo"
    Then PACHA adds "Venado de páramo" to "Especie"
    When Celia adds the value "Puma andino" with the scientific name Puma concolor
    Then PACHA refuses it, since "Puma" already holds that scientific name
    Given Irene, an expert, adds "Venado del monte" to "Especie" on another computer, and her value reaches the cloud first
    And Celia's computer has not yet received Irene's value
    When Celia adds the value "Venado del monte", free on her computer, a few seconds after Irene
    Then Celia's value stays in the history, marked not counted
    And PACHA tells Celia

  @UC-43 @flow-E2
  Scenario: Retiring a value the model still proposes warns of the proposals and keeps them as made
    Given the model in use for "Especie" proposes "Conejo andino" in 88 sequences
    And 270 answers use "Conejo andino"
    When Celia, a coordinator and an expert, retires "Conejo andino" from "Especie"
    Then PACHA warns that the model in use proposes it in 88 sequences, and that those proposals stay as made
    When Celia confirms
    Then PACHA shows "Conejo andino" retired, still readable in its 270 answers
    And the 88 proposals stay as made, and PACHA offers no annotator "Conejo andino" in them from then on
    And Teo, an ML practitioner, may map the model's category again in Import an external model

  @UC-43 @flow-E3
  Scenario: A value in use cannot be deleted, and a deletion beaten by an answer does not count
    Given 3 answers use the value "Descansa" of "Qué hace"
    When Celia, a coordinator and an expert, tries to delete "Descansa"
    Then PACHA says that what is in use is retired instead, and deletes nothing
    When Celia retires "Descansa" with Update
    Then its 3 answers stay readable
    When on another day Celia deletes "Excava", which her computer shows unused
    And an answer of Alba, an annotator, naming "Excava" reached the cloud a minute before Celia's deletion
    Then the deletion does not count and stays in the history, marked not counted
    And PACHA tells Celia
    When Celia retires "Excava" instead
    Then annotators no longer see "Excava"
    And Alba's answer naming "Excava" stays as given and keeps counting

  @UC-43 @flow-E4
  Scenario: A change by someone else meanwhile shows the field as it is now
    Given Celia, a coordinator and an expert, opens "Qué hace" to add "Se rasca"
    When Irene, an expert, adds "Bosteza" to "Qué hace" while Celia types
    And Irene's change reaches Celia's computer
    Then PACHA shows Celia "Qué hace" as it is now, with "Bosteza"
    When Celia adds "Se rasca" over it
    Then "Qué hace" holds both "Bosteza" and "Se rasca"

  @UC-43 @flow-E7
  Scenario: A table without a recognised column of scientific names adds nothing
    Given Celia, a coordinator and an expert, holds a species table whose scientific names are in a column PACHA does not recognise
    When Celia gives that table to "Especie"
    Then PACHA says that the column of scientific names is missing and adds nothing
    When Celia gives that column the heading PACHA asks for and gives the table again
    Then PACHA reads the table and shows the values it added

  @UC-43 @flow-E8
  Scenario: Restricting a field that has answers warns of what stays readable, and blanking removes the texts from the shared folder
    Given annotators gave "Madriguera" 120 answers
    And Alba, an annotator, answered "Madriguera", the species and the count of sequence RIO07_R1-0250
    And the answers to "Madriguera" on RIO07_R1-0250 agree
    And the open annotation batch RIO26-0701-5d2b asks "Madriguera" and the species, and the species of its sequence RIO07_R1-0251 is Final
    And "sierra-2026-v1" carries "Madriguera"
    And the package "Monitoreo 2025" 1.0 was exported with "Madriguera" as an observation tag
    When Celia, a coordinator, marks "Madriguera" as restricted and lets experts and specialists also see and answer it
    Then PACHA warns that the 120 values stay readable in the shared folder, by every member outside PACHA, unless she blanks them
    And PACHA lists "sierra-2026-v1" as a dataset version that carries the field and keeps its values readable unless she blanks the answers
    And PACHA says that every later export of "sierra-2026-v1" drops the field and says so
    And PACHA lists the package "Monitoreo 2025" 1.0, which it cannot recall
    When Celia confirms and blanks the 120 answers
    Then PACHA keeps their values in the folder shared with coordinators, experts and specialists
    And PACHA removes the text of each answer to "Madriguera" from the shared folder and keeps its fingerprint
    And PACHA blanks those values in "sierra-2026-v1", whose manifest keeps each value's fingerprint, and marks the version with how many values it blanked
    And the same annotators' answers to the species and the count, Alba's on RIO07_R1-0250 among them, and every other answer in those record files, stay as they were
    And every signature still checks
    And every other computer replaces its copy of those answers at its next update
    And PACHA lists the backups not yet cleaned until each backup replaces those answers at its next run
    And each sequence whose answers to "Madriguera" agree, RIO07_R1-0250 among them, is Final for it, with the default of one agreeing answer
    And PACHA shows "Madriguera" hidden to Alba while Irene, an expert, still sees and answers it
    And PACHA shows the mark recorded with Celia's signature
    And PACHA removes "Madriguera" from every open annotation batch that asks it, RIO26-0701-5d2b among them, and judges each of their sequences again by the fields they still ask
    And RIO07_R1-0251, whose species is Final, is complete and leaves batch RIO26-0701-5d2b

  @UC-43 @flow-E9
  Scenario: A dependency that would make a field depend on itself is refused, naming the circle
    Given "Lleva cría" depends on "Sexo"
    When Celia, a coordinator and an expert, makes "Sexo" depend on "Lleva cría"
    Then PACHA refuses, naming the circle: "Sexo" would depend on "Lleva cría", which depends on "Sexo"
    And "Sexo" keeps depending on the species alone

  @UC-43 @flow-E10
  Scenario: Of two changes to the same version of a field, the one that reached the cloud first counts
    Given "Especie" holds the value "Venado"
    When Celia, a coordinator and an expert, renames "Venado" to "Ciervo andino" on her laptop at 10:47:05
    And Irene, an expert, splits "Venado" at 10:47:20 on another computer that has not received the rename
    And the rename reaches the cloud first
    Then the rename counts
    And Irene's split stays in the history, marked not counted
    And PACHA tells Irene so and shows her the field with the new name "Ciervo andino"
    When Irene makes the split again over "Ciervo andino"
    Then PACHA records the split over the field as it is now

  @UC-43 @flow-E11
  Scenario: A field that others depend on cannot be retired until they go first
    Given "Lleva cría" depends on "Sexo"
    And Alba, an annotator, answered "Sexo" and "Lleva cría" on sequence RIO07_R1-0260
    When Celia, a coordinator and an expert, tries to retire "Sexo"
    Then PACHA names "Lleva cría" and retires nothing
    When Celia retires "Lleva cría" and then "Sexo"
    Then PACHA shows both fields retired, and Alba's answers to them on RIO07_R1-0260 stay readable

  @UC-43 @flow-E12
  Scenario: A field that others depend on cannot be restricted alone
    Given "Lleva cría" depends on "Sexo"
    When Celia, a coordinator, marks "Sexo" as restricted, kept to the coordinators
    Then PACHA names "Lleva cría" and marks nothing, since an answer that an animal carries young would tell its sex
    When Celia marks "Lleva cría" restricted, kept to the coordinators, and then "Sexo"
    Then PACHA records both marks with Celia's signature
    And Alba, an annotator, sees neither field
