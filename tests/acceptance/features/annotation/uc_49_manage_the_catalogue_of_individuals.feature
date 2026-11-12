Feature: UC-49 Manage the catalogue of individuals
  Experts keep the catalogue of known individuals: code, marks, reference photos of each flank,
  sightings, and merges when two records prove to be one animal.
  Every change is a record, and nothing earlier is lost.
  Every person, station and figure named here is invented.

  @UC-49 @flow-main-create
  Scenario: An expert adds an individual to the catalogue
    Given the Andean bear is on the organisation's list of species identified individually
    And an expert added spectacle marks to the Andean bear's list of characteristics
    And no individual has had the code «Oso andino 4»
    And the threshold of MegaDetector v6 is 0.2
    When Beatriz Lozano, an expert, gives an individual: the species Andean bear, the code «Oso andino 4», the characteristic spectacle marks, a description of a pale band on its chest, and one reference photo of each flank taken from earlier files kept outside PACHA
    Then PACHA shows the individual saved with its code «Oso andino 4»
    And PACHA keeps the two photos without their metadata, their GPS position included
    And the detector checks both photos at the threshold of 0.2 as they are saved and finds no person

  @UC-49 @flow-main-retrieve
  Scenario: An expert opens an individual
    Given «Oso andino 1» has four sightings, one of them at station EST07 in the height band of 3,000 to 3,500 m
    And a sequence at EST13 holds an answer that names «Oso andino 1» while its individual field is not yet Final
    When Irene Vásquez, an expert, opens «Oso andino 1»
    Then PACHA shows its species, code, characteristics and marks, and its reference photos of each flank
    And PACHA shows its four sightings, each with its station, its place as an expert may see it, its date and time, and its media
    And the place of the sighting at EST07 is the station code and the height band of 500 m, 3,000 to 3,500 m, without the locality's name, the habitat or the coordinates
    And PACHA says, apart, that one sequence holds an answer that names «Oso andino 1» while its field is not yet Final
    And PACHA names neither that sequence at EST13, nor the answer, nor its author

  @UC-49 @flow-main-update
  Scenario: An expert changes an individual
    Given «Oso andino 1» has a left-flank and a right-flank reference photo, and a sighting at EST13
    When Beatriz Lozano, an expert, replaces the left-flank reference photo with a sharper one from the sighting at EST13
    And Beatriz Lozano marks the right-flank photo as the one the catalogue's list shows
    And Beatriz Lozano corrects the description
    Then PACHA shows the individual changed, as its second version
    And the first version stays
    And the catalogue's list shows the right-flank photo of «Oso andino 1», although the left-flank photo is newer
    And the detector checks the new photo at the threshold of 0.2 of MegaDetector v6 and finds no person

  @UC-49 @flow-main-delete
  Scenario: An expert deletes an individual saved by mistake
    Given Irene Vásquez, an expert, saved «Oso andino 5» by mistake yesterday as a copy of «Oso andino 3»
    And «Oso andino 5» has no sighting and no answer names it
    When Irene Vásquez deletes «Oso andino 5»
    Then PACHA shows «Oso andino 5» removed
    And «Oso andino 5» leaves the catalogue's list while its record stays
    And the code «Oso andino 5» is never given again
    Given in a second case «Oso andino 6» had one sighting, a sequence at EST16 whose species was later corrected from Andean bear to mountain tapir
    And that sighting is gone and the two answers that named «Oso andino 6» stopped counting
    When Irene Vásquez deletes «Oso andino 6»
    Then PACHA shows «Oso andino 6» removed, with a note that the species was corrected
    And the corrected sequence and its two answers are unchanged
    And the code «Oso andino 6» is never given again

  @UC-49 @flow-V1
  Scenario: Two individuals are one animal
    Given «Oso andino 2» is known by its left flank and has two sightings
    And «Oso andino 3» is known by its right flank and has one sighting
    And in a sequence at EST13, not yet Final, Lorena Castillo and Samuel, annotators, answer «Oso andino 2» with 1.39 points each
    And Irene Vásquez, an expert, answers «Oso andino 3» on that sequence with 3.48 points
    And no code leads by 2.94 points
    And a clip at EST16 shows one bear turning, with both flanks in view
    When Beatriz Lozano, an expert, merges the two individuals, keeping the code «Oso andino 2» and the description of «Oso andino 3»
    Then PACHA records the merge
    And the answer of Irene Vásquez counts for «Oso andino 2»
    And the field at EST13 holds three agreeing people, an expert among them, with a lead of 6.25 points
    And the field becomes Final, the lead being above the 4.18 points that even a sensitive species needs
    And PACHA shows «Oso andino 2» with both flanks and four sightings, the one at EST13 included
    And a search for «Oso andino 3» leads to «Oso andino 2»
    And the three answers themselves are unchanged

  @UC-49 @flow-V2
  Scenario: The expert withdraws before the individual is recorded
    Given Irene Vásquez, an expert, starts adding a bear
    And Irene Vásquez adds a torn left ear to the Andean bear's list of characteristics
    When Irene Vásquez sees in the catalogue that the bear is «Oso andino 1» and withdraws
    Then PACHA records no new individual and uses no code
    And the torn left ear stays on the Andean bear's list, signed by Irene Vásquez

  @UC-49 @flow-V3
  Scenario: A reference photo or a sighting's medium is in «Papelera», marked «retener» or erased
    Given «Oso andino 1» has two versions, since Beatriz Lozano corrected its description once
    And its right-flank reference photo also showed the face of a park ranger, who asked for the photo to be erased
    And a coordinator sent the photo to «Papelera» with that reason, and it was emptied at once as a legal request
    When Irene Vásquez, an expert, opens «Oso andino 1»
    Then PACHA shows its species, code, characteristics and marks, its left-flank photo and its four sightings
    And in place of the right-flank photo, PACHA shows the record marked «borrado» with the coordinator's reason, in the current version and in the earlier one
    And PACHA says that the right flank has no reference photo left that Irene Vásquez can open
    And the photo cannot be opened from any version
    And the code, the left-flank photo, the four sightings and every version's other content are unchanged
    Given in a second case Valeria Montes, a coordinator, sends the left-flank photo of «Oso andino 3» to «Papelera» as a blurred copy, with no legal request
    When Irene Vásquez opens «Oso andino 3» during the photo's 30 days in «Papelera»
    Then PACHA shows in its place that the photo is in «Papelera»
    When Valeria Montes restores the photo
    Then PACHA shows the photo again
    Given in a third case Valeria Montes marks a medium of a sighting of «Oso andino 2» «retener», since the law requires keeping it
    When Irene Vásquez opens «Oso andino 2»
    Then PACHA shows in place of the medium that the coordinators keep it
    And Irene Vásquez cannot open the medium
    And Valeria Montes can open the medium

  @UC-49 @flow-V4
  Scenario: The expert adds a characteristic to the list kept for a species
    Given the list of characteristics kept for the Andean bear is empty, since the organisation's own list has not arrived
    When Beatriz Lozano, an expert, adds spectacle marks to the Andean bear's list while adding «Oso andino 4»
    Then PACHA records the change, signed by Beatriz Lozano
    And PACHA offers spectacle marks for every Andean bear from then on
    When Beatriz Lozano gives spectacle marks to «Oso andino 4»
    And a week later Irene Vásquez, an expert, corrects the wording to pale spectacle marks while correcting «Oso andino 1»
    Then PACHA records the correction, signed by Irene Vásquez
    And «Oso andino 1» and «Oso andino 4» both show pale spectacle marks
    And the list's history shows the earlier wording, signed by Beatriz Lozano
    When Irene Vásquez enters the organisation's own list of six characteristics, pale spectacle marks among them
    Then PACHA adds the five new characteristics, each signed by Irene Vásquez
    And PACHA says that pale spectacle marks is already on the list

  @UC-49 @flow-V5
  Scenario: An expert undoes a merge made by mistake
    Given Beatriz Lozano, an expert, merged «Oso andino 1» and «Oso andino 2» last week, keeping «Oso andino 1»
    And new photos at EST13 show two different bears side by side
    When Irene Vásquez, an expert, undoes the merge
    Then both codes return with the sightings, photos, characteristics and descriptions they had before the merge
    And PACHA records the undo, and the merge stays in the history
    And every answer counts again for the code it names
    And a sighting that became Final on «Oso andino 1» since the merge stays with «Oso andino 1»
    And PACHA judges again the individual fields that the merge judged again
    And the authors and the coordinators of each field that leaves Final are told

  @UC-49 @flow-E1
  Scenario: The code already exists
    Given the catalogue has used only the codes «Oso andino 1» to «Oso andino 3», all three belonging to individuals of the catalogue
    When Beatriz Lozano, an expert, gives the code «Oso andino 2» to a new bear
    Then PACHA says that the code is taken by an individual of the catalogue
    And PACHA proposes «Oso andino 4», the next code never used
    When Beatriz Lozano accepts «Oso andino 4»
    Then the new bear takes the code «Oso andino 4»

  @UC-49 @flow-E2
  Scenario: Sightings or answers that still count name the individual
    Given «Oso andino 1» has four sightings
    And one answer that still counts names «Oso andino 1», in a sequence at EST13 whose field is not yet Final
    When Irene Vásquez, an expert, tries to delete «Oso andino 1»
    Then PACHA says that «Oso andino 1» cannot be deleted, since four sightings and one answer name it
    And PACHA offers to merge it with another individual instead
    And «Oso andino 1» stays in the catalogue

  @UC-49 @flow-E3
  Scenario: Someone else changed the individual meanwhile
    Given Irene Vásquez, an expert, corrects the description of «Oso andino 1»
    When Beatriz Lozano, an expert, changes its characteristics at 11:02 and that change arrives first
    Then PACHA shows «Oso andino 1» as it is now, with the change of Beatriz Lozano
    And Irene Vásquez makes the correction again

  @UC-49 @flow-E4
  Scenario: The two individuals appear together on two tracks of one sequence
    Given a clip at EST07 shows «Oso andino 1» and «Oso andino 2» together, on two tracks at the same moment, as two sightings whose individual fields are Final
    When Irene Vásquez, an expert, asks to merge «Oso andino 1» and «Oso andino 2»
    Then PACHA refuses the merge
    And PACHA names that sequence and says that two animals seen at once cannot be one
    Given in a second case the clip's fields are not yet Final, and only answers that still count name «Oso andino 1» on one track and «Oso andino 2» on the other
    When Irene Vásquez asks to merge «Oso andino 1» and «Oso andino 2»
    Then PACHA refuses the merge in the same way
    And neither individual changes

  @UC-49 @flow-E5
  Scenario: A photo given for a new individual cannot be read
    Given Beatriz Lozano, an expert, adds a new bear
    When Beatriz Lozano gives a damaged file copied from an old disk as the right-flank photo
    Then PACHA names the file and says that it cannot be read as an image
    And nothing is saved from the file
    And Beatriz Lozano can give another photo

  @UC-49 @flow-E6
  Scenario: Media of its sightings are not on this computer and the cloud store is unreachable
    Given «Oso andino 1» has four sightings
    And two of them are sequences of the review batch that Irene Vásquez, an expert, still holds, whose individual fields became Final with the answers of Irene Vásquez, so their media are on the computer of Irene Vásquez
    And the other two come from batches Irene Vásquez never worked, so their media are not on that computer
    And the connection is down
    When Irene Vásquez opens «Oso andino 1»
    Then PACHA shows the four sightings and the media of the two in the batch of Irene Vásquez
    And PACHA names the two sightings whose media it cannot show
    When the connection returns
    Then the media of those two sightings come from the cloud store

  @UC-49 @flow-E7
  Scenario: A photo added to an individual cannot be read
    Given Beatriz Lozano, an expert, changes «Oso andino 2»
    When Beatriz Lozano adds a left-flank photo from a file sent by e-mail, which is cut short
    Then PACHA names the file and says that it cannot be read as an image
    And nothing is saved from the file
    And «Oso andino 2» is unchanged
