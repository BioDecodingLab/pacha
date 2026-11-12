Feature: UC-48 Identify an individual
  An expert or a specialist confirms the individual that annotators proposed for an animal:
  an individual of the catalogue, a new individual, or not identifiable.
  The consensus rule decides the individual field like any other field, only once the species field is Final.
  Every person, station and figure named here is invented.

  @UC-48 @flow-main
  Scenario: An expert matches an animal to an individual of the catalogue
    Given the Andean bear is on the organisation's list of species identified individually and on its sensitive list, as vulnerable on the IUCN list
    And an individual field of a sensitive species needs a lead of 4.18 points to become Final
    And an Andean bear filmed at station EST07 has its species field Final
    And Lorena Castillo, an annotator, answered «Oso andino 1» on its individual, and Martín, an annotator, answered «Oso andino 2»
    And the bear is the next animal of the review batch of Irene Vásquez, an expert
    When Irene Vásquez asks for the next animal whose individual waits for an expert
    Then PACHA shows the bear's five photos, each flank marked, beside the catalogue's bears with their reference photos and characteristics, those seen at EST07 first
    And PACHA hides the earlier answers
    When Irene Vásquez compares the marks on the chest and chooses «Oso andino 1»
    Then PACHA shows the answer of Irene Vásquez saved
    And PACHA then shows the answers of Lorena Castillo and Martín
    And «Oso andino 1» holds 4.86 points, the 3.48 of Irene Vásquez and the 1.39 of Lorena Castillo, against the 1.39 of Martín
    And the lead of 3.48 points keeps the individual field Open, one more annotator's «Oso andino 1» being enough to make it Final
    And the answers of Lorena Castillo and Martín do not change

  @UC-48 @flow-V1
  Scenario: The animal matches no individual in the catalogue
    Given an Andean bear filmed at station EST09 has its species field Final
    And Lorena Castillo, an annotator, answered «Oso andino 2» on its individual, and Martín, an annotator, answered «Oso andino 3»
    And «Oso andino 4» is the last code the catalogue gave
    When Irene Vásquez, an expert, finds that no bear of the catalogue matches its chest marks
    And Irene Vásquez proposes a new individual and picks the two views that show its chest best
    Then PACHA shows the proposal saved with the two views
    And PACHA then shows the answers of Lorena Castillo and Martín
    And the 3.48 points of Irene Vásquez lead each annotator's 1.39 by 2.09, below the 4.18 that the Andean bear needs, so the individual field stays Open
    And the bear does not enter the catalogue while the individual field is not Final on it
    When the consensus rule makes the individual field Final on the new individual
    Then PACHA gives the bear the next code never used, «Oso andino 5»
    And the two views of Irene Vásquez become its first reference photos

  @UC-48 @flow-V2
  Scenario: The marks cannot be seen well enough
    Given an Andean bear filmed at EST09 walks through fog
    And Lorena Castillo answered «Oso andino 1» and Martín answered «Oso andino 2», each with a comment on a blurred mark
    When Beatriz Lozano, an expert, answers not identifiable
    Then PACHA shows the answer of Beatriz Lozano saved
    And PACHA then shows the earlier answers with their comments
    And the 3.48 points for not identifiable lead each annotator's 1.39 by 2.09, below the 4.18 that the Andean bear needs, so the individual field stays Open
    And the annotators' answers do not change

  @UC-48 @flow-V3
  Scenario: Only one flank is visible
    Given only the right flank of an Andean bear filmed at EST16 shows
    And Lorena Castillo answered «Oso andino 1» and Samuel, an annotator, answered not identifiable
    And no bear known by its right flank matches
    When Irene Vásquez, an expert, proposes a new individual known by the right flank only
    Then PACHA shows the proposal saved
    And PACHA then shows the earlier answers with their comments
    And the 3.48 points of Irene Vásquez lead each annotator's 1.39 by 2.09, below the 4.18 that the Andean bear needs, so the individual field stays Open

  @UC-48 @flow-V4
  Scenario: The expert cannot decide and escalates the animal
    Given Beatriz Lozano and Irene Vásquez are active experts
    And Daniela Cevallos is a specialist in mammals
    And Beatriz Lozano cannot choose between «Oso andino 1» and «Oso andino 2» for the bear filmed at EST07
    When Beatriz Lozano escalates the bear to Daniela Cevallos before answering, with the doubt that the chest marks fit both bears
    Then PACHA shows the bear gone from the review batch of Beatriz Lozano and waiting in the work of Daniela Cevallos
    When Daniela Cevallos gives the bear back with the reason that the marks fit both bears
    Then PACHA counts no vote of Daniela Cevallos
    And the bear returns to the review queue for the coordinator's next review batch, not to the coordinators' list «necesita otro experto o un especialista»
    And PACHA tells Beatriz Lozano
    Given Irene Vásquez cannot decide the bear filmed at EST13 on the same day
    When Irene Vásquez escalates the bear to nobody
    Then PACHA removes the bear from the review batch of Irene Vásquez and returns it to the review queue, since Beatriz Lozano is also an active expert
    And neither bear's earlier answers change

  @UC-48 @flow-V5
  Scenario: The expert sets the animal aside
    Given the review batch of Beatriz Lozano, an expert, holds 12 animals
    And Beatriz Lozano has chosen «Oso andino 2» for the bear filmed at EST13, the 3rd animal, without saving
    When Beatriz Lozano sets the bear aside and asks for the next animal
    Then PACHA keeps the unsaved choice of «Oso andino 2» on the computer of Beatriz Lozano
    And PACHA saves no answer of Beatriz Lozano on the bear
    And PACHA shows the views of the 4th animal
    When Beatriz Lozano finishes the 12th animal
    Then the bear comes back with «Oso andino 2» still chosen and unsaved

  @UC-48 @flow-V6
  Scenario: Having seen the earlier answers, the expert wants to change the answer
    Given Irene Vásquez, an expert, answered «Oso andino 1»
    And PACHA has shown the earlier answers: «Oso andino 1» by Lorena Castillo and «Oso andino 2» by Martín, with a comment on a mark on the chest
    When Irene Vásquez asks to change the answer to «Oso andino 2»
    Then PACHA says that the answer is locked, since Irene Vásquez has seen the earlier answers and a changed answer could copy them
    And PACHA offers to add a comment or to escalate the bear to another expert
    When Irene Vásquez adds the comment that the chest mark may be the one Martín saw
    Then the answer of Irene Vásquez stays «Oso andino 1», counted as before

  @UC-48 @flow-V7
  Scenario: The only active expert cannot decide
    Given Valeria Montes, a coordinator, has set Beatriz Lozano inactive for three months (UC-36)
    And Irene Vásquez is the organisation's only active expert, and no specialist was named on the review batch
    And Irene Vásquez cannot choose between «Oso andino 1» and «Oso andino 2» for the bear filmed at EST13
    When Irene Vásquez passes the bear to nobody
    Then PACHA records no answer of Irene Vásquez
    And PACHA does not offer the bear again in the batches of Irene Vásquez
    And PACHA lists the bear on the coordinators' first screen under «necesita otro experto o un especialista»
    And the bear's individual field stays Open and its earlier answers do not change
    When a second expert or a specialist answers the bear
    Then the bear leaves the list

  @UC-48 @flow-E1
  Scenario: The catalogue has no individual of the species yet
    Given a coordinator added the tigrillo to the species identified individually last week
    And the catalogue holds no tigrillo
    When Irene Vásquez, an expert, opens the first tigrillo of the review batch
    Then PACHA shows the tigrillo without candidates
    And Irene Vásquez can answer only a new individual or not identifiable
    When Irene Vásquez proposes a new individual
    Then PACHA shows the proposal saved

  @UC-48 @flow-E2
  Scenario: The species of the animal later becomes Final on another species
    Given Beatriz Lozano, an expert, matched the Andean bear of a sequence at EST07 to «Oso andino 2» while its species field was Final
    And a coordinator has put the puma on the list of species identified individually
    When Irene Vásquez, an expert, corrects the species to puma two days later (UC-18 V4)
    Then the species field returns to Open
    When Valeria Montes, a coordinator who also holds the expert role, answers puma
    Then the species field becomes Final as puma
    And PACHA tells Beatriz Lozano that the answer on the individual no longer counts, since it names an individual of another species, and that the answer stays in the history
    And PACHA asks for the animal's individual again for the puma
    And PACHA does not ask again for the other fields that depend on the species
    And the answer «Oso andino 2» stays in the history, unchanged

  @UC-48 @flow-E3
  Scenario: The individual field becomes Final while the expert works on it
    Given Irene Vásquez and Beatriz Lozano are the only active experts
    And Irene Vásquez compares the bear filmed at EST07 with the catalogue
    When Beatriz Lozano and two annotators, Lorena Castillo and Samuel, agree on «Oso andino 1», and the individual field becomes Final
    And Irene Vásquez answers «Oso andino 2»
    Then PACHA says that the field is already Final
    And PACHA saves and counts the answer of Irene Vásquez
    And «Oso andino 1» holds 6.25 points, the 3.48 of Beatriz Lozano and 1.39 from each annotator
    And the 3.48 points of Irene Vásquez leave a lead of 2.77 points, too few to keep the field Final, so the field reopens
    And the field joins the coordinators' list «necesita otro experto o un especialista», since both active experts have answered it
    And PACHA tells Beatriz Lozano, Lorena Castillo, Samuel and the coordinators that the field is Open again, so that they check their answers
    And PACHA shows what the field still needs
    And the answers of Beatriz Lozano and the annotators stay as they were and still count

  @UC-48 @flow-E4
  Scenario: The chosen individual already names another track of the same sequence
    Given a clip at EST03 shows two bears walking together, each on its own track
    And Beatriz Lozano, an expert, gave «Oso andino 1» to the first bear's track
    When Beatriz Lozano gives «Oso andino 1» to the second bear's track
    Then PACHA refuses and names the first track, since one individual cannot be on two tracks of a sequence
    And PACHA checks only the answers of Beatriz Lozano and shows none of the earlier answers
    When Beatriz Lozano chooses «Oso andino 2» for the second bear
    Then PACHA shows the answer saved

  @UC-48 @flow-E5
  Scenario: The chosen individual was merged into another or deleted meanwhile
    Given Beatriz Lozano, an expert, merged «Oso andino 3» into «Oso andino 2» a minute ago (UC-49 V1)
    When Irene Vásquez, an expert, chooses «Oso andino 3»
    Then PACHA shows that «Oso andino 3» is now «Oso andino 2»
    And Irene Vásquez can choose «Oso andino 2»
    Given Beatriz Lozano deleted «Oso andino 4», created by mistake and with no sighting, a minute ago (UC-49)
    When Irene Vásquez chooses «Oso andino 4» on another bear
    Then PACHA shows «Oso andino 4» as deleted
    When Irene Vásquez chooses «Oso andino 1» instead
    Then no answer names «Oso andino 4»

  @UC-48 @flow-E7
  Scenario: A view of the animal fails to open
    Given a photo of the bear filmed at EST07 is damaged on the computer of Irene Vásquez, an expert
    When Irene Vásquez opens the bear
    Then PACHA fetches the photo again from the cloud store and shows it
    And Irene Vásquez goes on comparing that bear
    Given a photo of the bear filmed at EST13 still fails after PACHA fetches it again
    When Irene Vásquez opens that bear
    Then PACHA sends the bear to repair
    And PACHA tells Valeria Montes, a coordinator
    And PACHA shows Irene Vásquez the next animal of the review batch
    When Valeria Montes restores the file from the verified backup (UC-14 V5)
    Then the bear filmed at EST13 returns to the review batch of Irene Vásquez
    And the answers already given on both bears do not change

  @UC-48 @flow-E8
  Scenario: A reference photo or a view is in «Papelera» or was erased
    Given a reference photo of «Oso andino 1» also showed a ranger's face
    And a coordinator sent the photo to «Papelera» with a reason, and PACHA erased the file 30 days later, its record staying marked «borrado»
    When Irene Vásquez, an expert, opens the bear filmed at EST07
    Then PACHA shows «Oso andino 1» with its other reference photos and the mark «borrado» in place of the erased photo
    And PACHA does not fetch the file from the cloud store
    And PACHA does not send the bear to repair and sends the coordinator no repair notice
    When Irene Vásquez compares the chest marks on the other photos and chooses «Oso andino 1»
    Then PACHA shows the answer saved
    And the record of the erased photo and the bear's own views do not change
    Given in a second case a view of the bear filmed at EST10 is in «Papelera»
    When Irene Vásquez opens the bear filmed at EST10
    Then PACHA shows a mark in place of the view, never the file
    And PACHA sets the bear aside in repair and tells Valeria Montes, a coordinator
    When Valeria Montes chooses, while the batch of Irene Vásquez is open, to have the bear answered from its remaining views, marked incomplete
    Then the bear comes back at the end of the batch with the work of Irene Vásquez

  @UC-48 @flow-E9
  Scenario: The species field later returns to Open
    Given the individual field of the bear filmed at EST13 is Final at «Oso andino 1»
    And Beatriz Lozano, an expert, and Lorena Castillo, an annotator, gave it 4.86 points with nobody against, above the 4.18 that the Andean bear needs
    When Irene Vásquez, an expert, corrects the species to tapir (UC-18 V4)
    Then the species field returns to Open
    And PACHA tells Beatriz Lozano and Lorena Castillo that their answers on the individual stop counting while the species is Open and stay in the history
    And the individual field is no longer Final
    When Valeria Montes, a coordinator who also holds the expert role, answers Andean bear
    Then the species field becomes Final again as Andean bear
    And the answers of Beatriz Lozano and Lorena Castillo count again, unchanged
    And the individual field is Final again at «Oso andino 1»
    And the catalogue does not change

  @UC-48 @flow-E10
  Scenario: The specialist's time limit passes during the comparison
    Given Irene Vásquez, an expert, escalated the bear filmed at EST16 to Daniela Cevallos, a specialist in mammals, on 14 October with a time limit of 5 days
    And Daniela Cevallos compares its marks offline on 19 October
    When the 5 days pass
    Then PACHA returns the bear to the review queue
    And PACHA tells Daniela Cevallos and Irene Vásquez
    When Daniela Cevallos saves the answer «Oso andino 2» after the limit and the laptop comes back online
    Then PACHA says that the time limit has passed
    And the answer «Oso andino 2» stays in the history, not counted
    And Valeria Montes, a coordinator, may count the answer
    And until Valeria Montes counts it, the bear's individual field and its earlier answers do not change
