Feature: Measure inter-observer agreement
  A coordinator measures how much the annotators agree with one another on the
  sequences they worked in common. PACHA records nothing, because it only
  presents the agreement figures, with two exceptions: a coordinator who is
  also an expert shows hidden answers on purpose, or Generate dataset (UC-08)
  records the figures on a dataset version. Each scenario comes from one flow
  of the expanded use case UC-09. Every person, station, survey and code is
  invented; every number is the use case's own.

  Background:
    Given an organisation with the default consensus rule
    And coordinator "Alma" is identified

  @UC-09 @flow-main
  Scenario: The coordinator measures every field of a survey and then compares species at the genus
    Given the annotation batches of the survey "Census 2025" hold 412 sequences with more than one answer on the species
    And 40 answers are discarded on every field, and 130 answers come from review batches or are Superseded
    And Alma discarded, for the count alone, the 60 counts of annotator "Iker" on batch "KUY25-0915-77e0"
    And the latest dataset version, "highland-2026-v1", recorded a species alpha of 0.84 over the monitoring of 2025 and 2026, at the species
    When Alma measures every field of the survey "Census 2025" in its annotation batches, with species answers agreeing at the species
    Then PACHA shows 412 sequences with more than one answer on the species
    And PACHA shows that it left out 40 discarded answers and 130 answers of review batches or Superseded ones on the species
    And PACHA shows 100 discarded answers on the count and 40 on the species
    And the species answers of Iker on batch "KUY25-0915-77e0" still count in the alpha of the species
    And the count rests on 391 sequences with more than one answer
    And PACHA deletes no answer of Iker
    And PACHA shows the following Krippendorff's alpha for each field, with its 95% interval and its mark:
      | field      | level   | alpha | interval low | interval high | mark                    |
      | species    | nominal | 0.86  | 0.82         | 0.90          | Se puede confiar        |
      | count      | ratio   | 0.71  | 0.58         | 0.78          | No alcanza              |
      | life stage | ordinal | 0.78  | 0.70         | 0.85          | Conclusiones tentativas |
      | sex        | nominal | 0.81  | 0.74         | 0.87          | Conclusiones tentativas |
      | individual | nominal | 0.93  | 0.85         | 0.98          | Se puede confiar        |
    And PACHA gives each mark from the lower end of the interval, as follows:
      | field   | lower end | line          | mark             |
      | species | 0.82      | reaches 0.800 | Se puede confiar |
      | count   | 0.58      | under 0.667   | No alcanza       |
    And PACHA shows the species first, with 91% raw agreement, against 0.84 on "highland-2026-v1", named with its scope and its level
    And the life stage leaves out the 7% of its answers that are "No se ve"
    And PACHA shows beside each alpha its share of "No lo sé", such as 2% on the species and 9% on the sex, with each person's share in the detail
    And PACHA shows the following alpha for each value of the behaviour:
      | value      | alpha | interval low | mark       |
      | Comiendo   | 0.74  | 0.65         | No alcanza |
      | Caminando  | 0.52  |              | No alcanza |
      | Olfateando | 0.46  |              | No alcanza |
    And "Acicalándose", seen in 4 of the 412 sequences, shows no interval and no mark, since it is too rare
    And for a value seen in 4 of 412 sequences, the guidance asks for more sequences than the 412 of the scope
    And PACHA shows that, of the 37 sequences where people disagree on the species, tigrillo with margay explains 14 and fox with dog 9
    When Alma returns to the choice of the level and chooses the genus
    Then the species alpha rises to 0.91 and the 37 sequences fall to 23
    And PACHA marks the 0.84 of "highland-2026-v1" beside it as measured at the species
    Given the survey holds two blind batches, of stations "KUY10" and "TAR03"
    And in the blind batch of "KUY10", annotators "Tobias" and "Nora" boxed the same 55 animals, and their placed boxes match on 50 at the line of 0.50
    And Nora also boxed 3 animals that Tobias did not, and on 2 others their placed boxes sit on different photos of the sequence
    And a box drawn without looking would match about 1 animal in 55 by its position alone
    When Alma reads the box score of the survey
    Then PACHA shows the box score 0.58, averaged over the ten lines from 0.50 to 0.95
    And PACHA scores each blind batch on its own, with the chance taken from that batch's other photos, and gives the survey the batches' average weighted by their animals
    And the detail shows the score of each blind batch, "KUY10" and "TAR03"
    And the matched boxes overlap 0.79 on average
    And PACHA leaves the 5 animals of Nora and Tobias out of the score and shows beside it that it left 5 out, and why
    And at the line of 0.50 the boxes of Nora and Tobias score (50 − 1) ÷ (55 − 1) = 0.91, once the free match by position is taken out
    And outside the blind batches PACHA shows that people kept 66% of the detector's boxes and corrected 34%
    And the keep-or-fix alpha is 0.73: of the boxes two people both saw, both kept 60%, both corrected 28% and they split on 12%
    And the tracks reach 0.90 on whether a track is a real animal, and their matched tracks overlap 0.83 over time, counting only the boxes people placed or changed
    And PACHA records nothing
    Given ML practitioner "Kofi" also holds the annotator role
    And the field "Nido" is restricted and kept to the coordinators
    When Kofi generates a dataset version over the same scope
    Then PACHA measures only the fields of the version, and never the restricted field "Nido"
    And PACHA hides from Kofi the sequences where people disagree and the pairs of values most often confused, on every field not yet Final
    And Kofi cannot show them
    And PACHA records the figures on the version
    And no figure of the run of Alma changes
    Given the survey "Streams 2026" holds a blind batch of station "KUY14", at a camera where every animal stands in the middle of the photo
    And there, annotators "Tobias" and "Nora" boxed the same 55 animals, and their placed boxes match on 50 at the line of 0.50
    And a box drawn without looking would match 16 animals in 55 by its position alone, judged by the other photos of that batch
    When Alma measures that blind batch
    Then at the line of 0.50 its boxes score (50 − 16) ÷ (55 − 16) = 0.87, once the free match by position is taken out
    Given a second organisation, "Upland Trust", added the value "Acicalándose" to the behaviour in July 2025
    When a coordinator of Upland Trust measures the behaviour over its survey of 2025
    Then the alpha of "Acicalándose" leaves out the answers given before July 2025, since they cast no vote on that value

  @UC-09 @flow-V1
  Scenario: A scope without a blind batch gets no box score, and only a coordinator is offered a blind batch
    Given the annotation batches of the survey "Census 2025" that showed the detector's boxes hold 344 sequences with more than one answer
    When Alma measures those batches, leaving the two blind batches of the survey out
    Then PACHA shows each field's alpha, the species at 0.88
    And in place of the box score PACHA says that only a blind batch measures how people draw boxes on their own
    And PACHA offers Alma to create a blind batch for this scope
    And the keep-or-fix alpha, 0.73, and the shares of boxes kept, 66%, and corrected, 34%, still show
    Given ML practitioner "Kofi" is identified
    When Kofi generates a dataset version over the same scope
    Then PACHA offers Kofi no blind batch
    And the version records the box score with the reason that the scope holds no blind batch, and no figure

  @UC-09 @flow-V2
  Scenario: A field where every answer agrees, and a field the batch did not ask, get no alpha
    Given every life-stage answer of batch "KUY26-0625-a71f" is "adult"
    And the batch did not ask the sex
    When Alma measures the batch for the species, the life stage and the sex
    Then PACHA shows the species's alpha
    And PACHA shows the life stage with its raw agreement of 100% and says that it has no alpha, because every answer gives the same value
    And PACHA shows the sex as not measured, because no sequence has two answers on it

  @UC-09 @flow-V3
  Scenario: A coordinator who is also an expert reveals hidden disagreements on purpose
    Given Alma also holds the expert role
    And expert "Selma" is active
    When Alma measures the survey "Census 2025" for the species and the behaviour
    Then PACHA shows the species's alpha, 0.86, its raw agreement, 91%, and the 412 sequences with more than one answer
    And in place of the sequences where people disagree and the pairs of values most often confused, PACHA says that they show what others answered on fields not yet Final
    And PACHA offers to show them one field at a time, after a warning
    When Alma asks for the species and confirms the warning
    Then PACHA lists the 37 sequences where people disagree on the species and its pairs, such as tigrillo with margay
    And PACHA records the change
    And PACHA takes the species of those 37 sequences out of the review work of Alma, for Selma
    And the species of the other sequences stays in the review work of Alma
    And the disagreeing sequences and pairs of the behaviour stay hidden
    Given Alma holds the expert role, and every behaviour answer of the survey "Streams 2025" gives "Caminando"
    When Alma measures the survey "Streams 2025" for the behaviour
    Then "Caminando" gets no alpha, and its line stays hidden, since that line tells every sequence's answer
    And PACHA offers to show the behaviour after a warning
    When Alma asks for the behaviour and confirms the warning
    Then PACHA shows the line of "Caminando" and records the change
    Given a second organisation, "Upland Trust", whose coordinator "Bruna" also holds the expert role and is its only active expert
    And people disagree on the species of 37 sequences of its survey "Census 2025"
    When Bruna measures that survey for the species, asks for the species and confirms the warning
    Then PACHA takes the species of those 37 sequences out of the review work of Bruna
    And the species of those 37 sequences joins the coordinators' list "necesita otro experto o un especialista"
    When Bruna answers the species of one of those sequences
    Then PACHA marks the answer of Bruna not blind, and the calibration learns nothing from it

  @UC-09 @flow-E1
  Scenario: A survey with one annotation answer per sequence cannot be measured, so the coordinator measures another survey
    Given one person answered each of the 640 sequences of the survey "Census 2024" in an annotation batch
    And 64 of those sequences also have an answer from a review batch, which does not count
    And no answer of the survey is discarded
    When Alma measures the survey "Census 2024"
    Then PACHA says that nothing can be measured there
    And PACHA names the 640 sequences with one answer and the 64 answers left out, with 0 discarded answers on each field
    Given the survey "Census 2025" holds 412 sequences with more than one answer on the species
    When Alma measures the survey "Census 2025" instead
    Then PACHA measures it and shows the 412 sequences with more than one answer on the species

  @UC-09 @flow-E2
  Scenario: The coordinator asks for a rank that the species list does not hold
    Given the species list of the organisation holds the species and the genus only
    When Alma asks to compare species answers at the family
    Then PACHA names the two ranks the list holds
    When Alma chooses the genus
    Then PACHA measures the species answers at the genus
