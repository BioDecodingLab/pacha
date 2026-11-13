Feature: UC-35 Manage surveys
  A coordinator keeps the register of surveys, the campaigns that group deployments.
  An expert changes only a survey's design. Experts and specialists consult surveys with
  their deployments; annotators and ML practitioners consult them without.
  Each survey counts only the nights of its deployments that fall inside its own period.
  Every person, institution, station and figure is invented.

  Background:
    Given Beatriz Soria is an identified coordinator

  @UC-35 @flow-main-create
  Scenario: Create records a survey and keeps a name typed as a person's for coordinators only
    When Beatriz creates the survey Monitoreo 2027, from 1 February to 15 December 2027, with its design and these contributors:
      | contributor           | given as                           | role                   |
      | Beatriz Soria         | chosen from her account            | principal investigator |
      | Instituto Bosque Alto | typed and marked as an institution | partner                |
      | Ramiro Paz            | typed and left unmarked            | field technician       |
    Then PACHA shows the survey created, with its identifier MON27 and no deployments yet
    And PACHA keeps the name Ramiro Paz in the coordinators' folder, as a person's
    When Irene Lara, an expert, opens Monitoreo 2027
    Then Irene sees Beatriz Soria and Instituto Bosque Alto among its contributors, and never Ramiro Paz

  @UC-35 @flow-main-update
  Scenario: One save that extends the period and adds a deployment gives one warning with the trap-nights before and after
    Given Monitoreo 2026 runs from 12 January to 30 November 2026 and counts 2,163 trap-nights
    And none of the deployments of Monitoreo 2026 runs past 30 November 2026
    And the deployment of LOM20 from 20 October 2025 to 20 January 2026 belongs to Monitoreo 2025, which counts 2,055 trap-nights
    When Beatriz extends Monitoreo 2026 to 20 December 2026
    And in the same save Beatriz adds the deployment of LOM20, chosen from the list narrowed to Monitoreo 2025
    Then PACHA gives one warning: Monitoreo 2026 goes from 2,163 to 2,171 trap-nights
    And the warning says that the extension adds none and that reports already made keep their figures
    When Beatriz confirms
    Then PACHA shows the deployment of LOM20 counting 8 nights in Monitoreo 2026, from 12 to 20 January 2026
    And Monitoreo 2026 counts 2,171 trap-nights
    And the deployment stays in Monitoreo 2025, which still counts 2,055 trap-nights

  @UC-35 @flow-main-delete
  Scenario: Delete removes a survey created by mistake from the lists and keeps it in the history
    Given the survey Prueba de cámaras nuevas was created by mistake and groups no deployment
    When Beatriz deletes Prueba de cámaras nuevas
    Then PACHA shows the survey removed from the lists
    And the survey stays in the history, and Beatriz can restore it

  @UC-35 @flow-main-retrieve
  Scenario: Each role sees a survey with the area, deployments and contributors that the role allows
    Given Monitoreo 2025 counts 2,055 trap-nights
    And Monitoreo 2025 runs from 3 February to 31 October 2025, with the design «una cámara cada 2 km a lo largo de senderos»
    And Monitoreo 2025 lists two contributors: Beatriz Soria, an account of PACHA, and Ramiro Paz, a field worker typed by hand
    And Beatriz Soria is its principal investigator, and Ramiro Paz its field technician
    And the deployment of LOM20 from 20 October 2025 to 20 January 2026 belongs to Monitoreo 2025
    And the deployment of LOM20 is Ingested
    And the deployment of LOM21 from 3 February to 30 June 2025 belongs to Monitoreo 2025
    And station LOM21 is protected, since a proposal there named the mountain tapir, a sensitive species
    And the species of sequence LOM20_R1-0105 is Final as puma
    And sequence LOM20_R1-0131 is still Open with an answer of tayra, and no field of Monitoreo 2025 is Final as tayra
    When Beatriz opens Monitoreo 2025
    Then PACHA shows its name, period and design
    And PACHA shows its area, derived from its deployments' places, exact because Beatriz is a coordinator
    And the area that Beatriz sees uses the exact place of LOM21, never its generalised position of about 11 km
    And PACHA shows its contributors with their roles, Beatriz Soria marked as an account of PACHA, and Ramiro Paz
    And PACHA shows its deployments with their states and the nights each counts inside its period
    And the deployment of LOM20 shows its state, Ingested
    And the deployment of LOM20 counts only the 12 nights from 20 to 31 October 2025
    And PACHA shows its 2,055 trap-nights and its species list to date, which says that it counts fields at Final only
    And the species list holds the puma and leaves out the tayra
    When Irene Lara, an expert, opens Monitoreo 2025
    Then PACHA shows Irene the area drawn from the deployments' generalised positions, never from exact coordinates
    And the area that Irene sees uses about 11 km for LOM21 and about 1 km for LOM20
    And PACHA shows Irene the deployments, with Beatriz Soria as the only contributor and never Ramiro Paz
    When Sara Gil, an annotator, opens Monitoreo 2025
    Then PACHA shows Sara its name, period and design, Beatriz Soria as contributor, its 2,055 trap-nights and its species list
    And the species list that Sara sees holds the puma and leaves out the tayra
    And Sara sees no area, no list of deployments and no Ramiro Paz
    And nothing changes

  @UC-35 @flow-main-list
  Scenario: The list of surveys shows each survey with its period and its number of deployments
    Given Monitoreo 2025 groups 23 deployments
    And Monitoreo 2026 runs from 12 January to 30 November 2026
    When Beatriz asks for the surveys
    Then PACHA lists each survey with its period and its number of deployments
    And Monitoreo 2025 shows 23 deployments
    And Monitoreo 2026 shows the period from 12 January to 30 November 2026

  @UC-35 @flow-V1
  Scenario: Withdrawing before saving discards what was typed
    Given the list of surveys holds Monitoreo 2025 and Monitoreo 2026
    When Beatriz starts a survey named Monitoreo invierno
    And Beatriz withdraws before saving
    Then PACHA discards what she typed
    And the list of surveys stays as it was

  @UC-35 @flow-V2
  Scenario: Restoring a deleted survey names its conflict and its fix, and the restore can be undone only while nothing depends on it
    Given the survey Piloto 2024, PIL24, was deleted on 3 October 2026
    And PIL24 groups three deployments, none deleted since, which count 251 trap-nights
    And on 12 October 2026 a new survey, PIL24B, took the name Piloto 2024
    When Beatriz asks for the deleted surveys and restores PIL24
    Then PACHA names the conflict and proposes the name Piloto 2024 (restaurada)
    When Beatriz confirms that name
    Then PIL24 returns to the lists, and its three deployments and their 251 trap-nights count through it again
    When Beatriz undoes the restore at once, before anything recorded depends on it
    Then PACHA warns that PIL24 will leave the lists again under the name Piloto 2024
    And the warning says that its three deployments and their 251 trap-nights will stop counting through it
    When Beatriz confirms
    Then PIL24 is deleted again, as Piloto 2024
    When Beatriz restores PIL24 again and confirms the name Piloto 2024 (restaurada)
    And Beatriz adds the deployment of LOM05 to PIL24
    And Beatriz asks to undo the restore
    Then PACHA refuses the undo
    And PACHA names the addition of LOM05's deployment as the act that blocks the undo

  @UC-35 @flow-V3
  Scenario: Adding deployments by a date range leaves out deleted ones and counts only the nights inside the period
    Given Época seca 2026 runs from 1 July to 30 September 2026 and has no deployments yet
    And the period of Época seca 2026 overlaps 10 deployments, one of them deleted in August
    And none of the other 9 has a period without work, nights worked without data or nights «hora no recuperable»
    And Monitoreo 2026 counts 2,163 trap-nights
    And the deployment of LOM12 from 15 June to 15 October 2026, one of the 9, also belongs to Monitoreo 2026
    When Beatriz adds deployments to Época seca 2026 by a date range
    Then the range opens on the survey's own period
    And PACHA leaves the deleted deployment out and shows the other 9, which would count 828 nights inside the period
    When Beatriz confirms
    Then PACHA gives no warning, since the survey counted no trap-nights
    And Época seca 2026 counts 828 trap-nights, only those of July to September
    And Monitoreo 2026 still counts 2,163 trap-nights
    And the deployment of LOM12 still belongs to Monitoreo 2026

  @UC-35 @flow-E1
  Scenario: A name already in use is refused with the survey that holds it
    Given the survey Monitoreo 2025 exists
    When Beatriz names a new survey Monitoreo 2025
    Then PACHA says that the survey Monitoreo 2025 already holds that name
    When Beatriz names it Monitoreo 2027
    Then PACHA shows the survey created, with its identifier

  @UC-35 @flow-E2
  Scenario: Deleting a survey that groups deployments warns that they keep the reference and stop counting through it
    Given Monitoreo 2025 groups 23 deployments
    And the deployment of LOM20 from 20 October 2025 to 20 January 2026 also belongs to Monitoreo 2026, where it counts 8 nights
    When Beatriz deletes Monitoreo 2025
    Then PACHA warns that the 23 deployments keep the reference, show the survey as deleted and stop counting through it
    And the warning adds that the deployment of LOM20 still counts its 8 nights in Monitoreo 2026
    When Beatriz confirms
    Then Monitoreo 2025 leaves the lists

  @UC-35 @flow-E3
  Scenario: Removing a deployment from a survey that counts trap-nights warns with the figures before and after
    Given Monitoreo 2025 counts 2,055 trap-nights, and the organisation reported its effort to a donor
    And the deployment of LOM20 from 20 October 2025 to 20 January 2026 belongs to Monitoreo 2025
    And the same deployment belongs to Monitoreo 2026, where it counts 8 nights
    When Beatriz removes the deployment of LOM20 from Monitoreo 2025
    Then PACHA gives one warning: Monitoreo 2025 goes from 2,055 to 2,043 trap-nights
    And the warning says that reports already made keep their figures
    When Beatriz confirms
    Then Monitoreo 2025 counts 2,043 trap-nights
    And the deployment of LOM20 still counts its 8 nights in Monitoreo 2026

  @UC-35 @flow-E4
  Scenario: A period whose end precedes its start is refused with the dates that conflict
    When Beatriz gives a new survey the period from 1 February 2027 to 15 January 2027
    Then PACHA says which dates conflict
    When Beatriz corrects the end to 15 December 2027
    Then PACHA shows the survey created, with its identifier

  @UC-35 @flow-E5
  Scenario: A change that someone else made meanwhile is shown before the coordinator saves again
    Given Monitoreo 2026 runs from 12 January to 30 November 2026
    And Beatriz extends Monitoreo 2026 to 20 December 2026
    When Irene Lara, an expert, changes the design of Monitoreo 2026 meanwhile
    And Beatriz saves
    Then PACHA does not save Beatriz's extension
    And PACHA shows Beatriz the survey as it is now, with Irene's design and its end on 30 November 2026
    When Beatriz extends Monitoreo 2026 again to 20 December 2026
    And Beatriz saves
    Then PACHA shows Monitoreo 2026 ending on 20 December 2026, with Irene's design
