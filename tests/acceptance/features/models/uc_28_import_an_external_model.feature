# Written from the expanded use case UC-28, one scenario per flow, because the scenarios
# of the use cases are the acceptance tests (D-1047). Every person, file, lab and model of
# the organisation is invented, and every number is the use case's own (D-1082). The
# public models keep their public names and sources.
Feature: Import an external model
  The ML practitioner brings a model made elsewhere into PACHA, with its provenance, its
  licence and the mapping of its categories to the values of its job. The model is then
  Registered. A model whose licence forbids redistribution or commercial use, or is
  unknown, is registered «solo para uso local» and never leaves the organisation's
  computers.

  Background:
    Given Bruno is an identified ML practitioner

  @UC-28 @flow-main
  Scenario: The practitioner imports a public detector
    When Bruno imports MegaDetector v6 in its compact size, MDV6-mit-yolov9-c, as a public model from Microsoft AI for Good
    And Bruno gives its licence, MIT
    Then PACHA records Microsoft AI for Good as its public source and downloads its weights from there
    And PACHA proposes the mapping of its categories animal, person and vehicle to the observation types animal, person and vehicle
    When Bruno keeps the mapping and declares that the model did not learn from the organisation's photos
    Then PACHA shows MegaDetector v6 validated and Registered, with its identifier, its size and its categories as mapped
    And PACHA shows its provenance, its licence MIT, and the declaration that it did not learn from the organisation's photos
    And PACHA shows that no training run can start from it, since PACHA trains no detector in version 1
    And PACHA shows its detection threshold, 0.2, the default, which Bruno cannot change here
    # The weights take 280 MB, a figure that stays provisional until the build chooses
    # the file PACHA keeps: the 119 MB checkpoint or the 29 MB ONNX file (D-922).
    And its weights go to the organisation's shared folder
    And the current model and the threshold of every other detector do not change

  @UC-28 @flow-V1
  Scenario: The practitioner deletes a model imported by mistake
    Given Bruno imported MegaDetector v6 large, 610 MB, to try it
    And nobody evaluated it, ran it or made it current
    When a week later Bruno deletes MegaDetector v6 large
    And the cloud store accepts the deletion a second or two later
    Then PACHA shows the model removed, with its record and its 610 MB of weights
    And the other computers drop their copies at their next synchronisation

  @UC-28 @flow-V2
  Scenario: The model is a classifier that names species on crops and draws no box
    Given MegaDetector v6 is Registered
    And the organisation's species list holds 53 species
    When Bruno imports SpeciesNet v4, a public species classifier from Google under the Apache-2.0 licence
    And Bruno marks it a classifier that reads the boxes of MegaDetector v6
    Then PACHA downloads its weights from Google
    And PACHA proposes the mapping by name, in which 29 of the organisation's 53 species have a SpeciesNet label
    When Bruno keeps those lines and maps every other species label of SpeciesNet to «animal, sin especie»
    Then no category is unmapped
    And PACHA registers SpeciesNet v4
    And the classifier runs on the crops of MegaDetector v6

  @UC-28 @flow-V3
  Scenario: The model learned from the organisation's photos, or nobody knows
    Given the lab that made Lab-Valle 1.2 says that it learned from the organisation's photos of valle-2025-v2
    And ALT02 was a training station of valle-2025-v2
    When Bruno imports Lab-Valle 1.2 and declares that it learned from the training part of valle-2025-v2
    Then PACHA keeps the declaration with the model
    When Bruno later evaluates Lab-Valle 1.2 on valle-2026-v1
    Then the evaluation shows ALT02 apart, as a station the model may have seen
    And the evaluation prints EST04, EST09 and ALT06 as «no vista, según lo declarado»
    Given the declaration kept with Lab-Valle 1.2 is «no se sabe»
    When Bruno later evaluates Lab-Valle 1.2 on valle-2026-v1
    Then the evaluation shows all four test stations apart

  @UC-28 @flow-V4
  Scenario: The practitioner changes the mapping of a registered model
    Given Lab-Valle 1.2 maps its category Pudu mephistophiles to «animal, sin especie»
    And Lab-Valle 1.2 has already proposed Pudu mephistophiles at some stations
    And the expert Elisa Montero added the northern pudú to the organisation's species list
    When Bruno opens Lab-Valle 1.2 and maps Pudu mephistophiles to the northern pudú
    Then PACHA records the change, signed by Bruno and dated, and shows the new mapping
    And the pudús that Lab-Valle 1.2 proposes from then on carry the species
    And its earlier proposals stay «animal, sin especie»
    And PACHA keeps the model's own category, Pudu mephistophiles, beside the value of each earlier proposal
    Given Lab-Valle 1.2 maps its category Pudu mephistophiles to «animal, sin especie»
    And the northern pudú is a sensitive species
    And none of the stations where Lab-Valle 1.2 had already proposed Pudu mephistophiles counts as protected
    When Bruno maps Pudu mephistophiles to the northern pudú
    Then the stations where Lab-Valle 1.2 had already proposed Pudu mephistophiles count as protected at once

  @UC-28 @flow-E1
  Scenario: The file is not a model PACHA can run, or a category is unmapped
    When Bruno chooses the file fotos_ladera_2023.zip, which a colleague sent as a model
    Then PACHA shows that the file is a compressed folder of photos, with no weights and no description of its input and output
    And PACHA shows that the file is not a model it can run
    When Bruno chooses lab_valle_1.2.onnx instead
    Then the import goes on with lab_valle_1.2.onnx

  @UC-28 @flow-E2
  Scenario: That model, version and size is already registered
    Given SpeciesNet v4 is registered since 28 September and is Accepted
    And MegaDetector v6 is registered
    When on a second laptop Bruno imports SpeciesNet v4 again
    Then PACHA says that SpeciesNet v4 is already registered, since 28 September, and is Accepted
    And nothing is imported
    And the use case fails
    When Bruno imports MegaDetector v6 large
    Then PACHA does not treat it as a duplicate, since each size is a model of its own

  @UC-28 @flow-E3
  Scenario: The licence forbids redistribution or commercial use, or is unknown
    When Bruno imports lab_valle_1.2.onnx, a classifier that a university lab shared under CC BY-NC 4.0
    Then PACHA warns that the model may not travel with PACHA or with any export, nor run on an HPC
    And PACHA shows its licence, CC BY-NC 4.0
    And PACHA adds that every member of the organisation can open the file
    When Bruno registers it «solo para uso local»
    Then PACHA registers the model with its licence recorded
    And the model works only on the organisation's computers
    When Bruno later asks for a job kit to run it on a university's HPC
    Then PACHA refuses the kit and shows the model's licence, CC BY-NC 4.0

  @UC-28 @flow-E4
  Scenario: The model needs hardware this computer lacks
    Given Bruno's laptop has no GPU
    And on the laptop MegaDetector v6 large took about 0.29 s per photo, against about 0.1 s for the compact size
    When Bruno imports MegaDetector v6 large, the extra-large size of MegaDetector v6
    Then PACHA says that the model is meant for a GPU, which his laptop lacks
    And PACHA adds that on the laptop's processor the model would take about three times as long per 1,000 media as MegaDetector v6
    When Bruno confirms
    Then PACHA shows MegaDetector v6 large validated and Registered

  @UC-28 @flow-E5
  Scenario: The mapping names a species or value the organisation lacks
    Given the organisation's species list lacks the northern pudú
    When Bruno imports Lab-Valle 1.2, which names Pudu mephistophiles, the northern pudú
    Then PACHA lists Pudu mephistophiles
    When Bruno maps it to «animal, sin especie» until an expert adds the species, and imports again
    Then PACHA shows Lab-Valle 1.2 validated and Registered

  @UC-28 @flow-E6
  Scenario: The local store lacks room for the weights
    Given Bruno's laptop has 150 MB free
    When Bruno imports SpeciesNet v4, which needs 224 MB
    Then PACHA says the model's size, 224 MB, and the free space, 150 MB
    And nothing is registered
    And the use case fails

  @UC-28 @flow-E7
  Scenario: The download of a public model fails, or the file arrives damaged
    When Bruno imports SpeciesNet v4
    And the download stops at 140 MB of 224 MB when the organisation's connection drops, and PACHA's retries fail
    Then PACHA says that the download failed and that 140 MB of 224 MB arrived
    And nothing is registered
    And the use case fails
    When Bruno imports SpeciesNet v4 again in the afternoon
    Then PACHA starts the download again

  @UC-28 @flow-E9
  Scenario: The model was evaluated, run or accepted, it is the current model of a job, a registered classifier reads its boxes, or a configured training run takes it as its base
    Given last week Bruno evaluated Lab-Valle 1.2 on valle-2026-v1
    And the expert Elisa Montero made MegaDetector v6 the current detector before any test
    And nobody has evaluated, run or accepted MegaDetector v6 yet
    And SpeciesNet v4 names MegaDetector v6 as the detector whose boxes it reads
    When Bruno asks to delete Lab-Valle 1.2
    Then PACHA says that the model was evaluated, so it is kept
    And PACHA says that its weights may go once it is Rejected
    When the same day Bruno asks to delete MegaDetector v6
    Then PACHA says that MegaDetector v6 is the current detector and that SpeciesNet v4 reads its boxes, so it is kept
    And both models keep their records and their weights on every computer
    And the use case fails

  @UC-28 @flow-E10
  Scenario: The cloud store refuses the deletion on arrival, since another computer meanwhile evaluated the model, ran it, made it current or configured a training run on it
    Given MegaDetector v6 large, 610 MB, is Registered, and nobody has evaluated it, run it or made it current
    When at 10:01 the expert Elisa Montero makes MegaDetector v6 large the current detector on her own laptop
    And at 10:02 Bruno deletes MegaDetector v6 large on his laptop
    And Elisa's act reaches the cloud store first
    Then the cloud store refuses Bruno's deletion on arrival
    And PACHA tells Bruno that MegaDetector v6 large has been the current detector since 10:01
    And its record and its 610 MB of weights stay on every computer
    And the use case fails

  @UC-28 @flow-E11
  Scenario: The practitioner declines the licence warning or the hardware warning
    Given Bruno's laptop has no GPU
    When Bruno imports MegaDetector v6 large
    Then PACHA warns that his laptop lacks a GPU
    And PACHA adds that on the laptop's processor the model would take about three times as long per 1,000 media as MegaDetector v6
    When Bruno declines
    Then PACHA registers nothing, and the list of models does not change
    And no weights of MegaDetector v6 large stay on his laptop or in the shared folder
    And the use case fails
