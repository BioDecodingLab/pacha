Feature: Annotate sequence
  An annotator answers one sequence of a batch: the annotator accepts or
  corrects the proposals, or answers unaided. Each field that the annotator is
  the first to answer becomes Open, and it becomes Final once the consensus
  rule is met. Each scenario comes from one flow of the expanded use case
  UC-02. Every person, station, survey and code is invented; every number is
  the use case's own.

  Background:
    Given an organisation with the default consensus rule
    And annotator "Nora" is identified

  @UC-02 @flow-main
  Scenario: The annotator answers first the sequence where the model is least sure
    Given Nora holds an assignment, Being worked, on batch "KUY26-0516-5b02", which carries proposals
    And the batch asks the species, the count, the behaviour, the sex and the life stage
    And the batch holds a sequence of three photos and a clip taken at night at station "KUY03"
    And the model proposes "fox" at 60 per cent and "dog" at 40 per cent for that sequence
    And the model is less sure of that sequence than of any other sequence already prepared
    When Nora asks for the next sequence of the batch
    Then PACHA shows that sequence in labelling mode
    And PACHA lists one track, "Animal 1", with its best view
    When Nora answers the species "Andean fox"
    Then PACHA counts 1 from the track
    And PACHA shows beside the behaviour "Camina" its one-line definition
    When Nora answers the behaviour "Camina", the sex "No se ve" and the life stage "adult"
    And Nora saves the answer
    Then PACHA shows the answer saved, what Nora answered and 105 sequences left
    And PACHA shows nothing of how others answered

  @UC-02 @flow-V1
  Scenario: The annotator boxes an animal that the models did not propose
    Given a sequence of three photos and a clip in which the detector found nothing
    And a tapir walks across the clip
    When Nora opens the sequence
    Then PACHA shows the sequence without proposals
    When Nora draws a box around the tapir on the first frame of the clip
    Then PACHA lists "Animal 1" and follows the tapir from the box, with its progress shown above the clip
    And the animal's last box shows as a suggestion, which PACHA does not save, until the following ends
    And the track of "Animal 1" holds a box on every frame until 0:09,9, where the tapir leaves the frame and the track ends
    When Nora moves the box at 0:05,0, which sits a little low
    Then PACHA fills again before the box at 0:05,0 and follows the tapir again after it
    When Nora answers the species "mountain tapir" for "Animal 1"
    Then PACHA shows the answer saved

  @UC-02 @flow-V2
  Scenario: The annotator cannot name a small animal and flags the species
    Given a sequence with one track of a small animal
    When Nora flags the species and writes no doubt
    Then the doubt of the flag reads "I don't know"
    And PACHA counts 1 from the track
    And PACHA saves the answers and sends the species to the experts

  @UC-02 @flow-V3
  Scenario: The annotator names only the genus of a small spotted cat
    Given the batch asks the species for small cats
    And a sequence shows a small spotted cat that is a tigrillo or a margay
    When Nora answers the genus "Leopardus"
    Then PACHA keeps "Leopardus" as the answer of Nora, which counts at the genus and at every rank above it
    And PACHA sends the species to the experts with the doubt "I don't know"
    And Nora does not flag the species
    Given "Selma", an expert who also holds the annotator role, is the only active expert of the organisation
    When Selma answers the genus "Leopardus" on another sequence
    Then PACHA does not offer Selma the species of that sequence again
    And PACHA lists that species on the coordinators' first screen under "necesita otro experto o un especialista"
    And the species stays on that list until a second expert or a specialist answers it

  @UC-02 @flow-V4
  Scenario: The annotator doubts the sex, flags it and later opens the experts' reply
    Given a sequence shows one adult white-tailed deer
    When Nora answers the species and the life stage
    And Nora flags the sex with the doubt "maybe a male"
    Then PACHA counts 1 from the track
    And PACHA saves the answers and records the sex of Nora as unknown, which is not a vote
    And the doubt "maybe a male" opens the conversation of the sex field
    And PACHA tells Nora that opening the experts' reply about the sex closes the answers of Nora on the sequence
    When expert "Petra" answers the sex "male" and replies to the doubt of Nora
    And two annotators answer the sex "male"
    Then the sex becomes Final
    And PACHA tells Nora that the doubt was answered and that opening the reply closes the answers of Nora on the sequence
    When Nora opens the reply
    Then Nora can no longer change the answers on the sequence
    And the sex answer of Nora stays unknown, since the answer of Petra never becomes the answer of Nora
    Given a second organisation, "Upland Trust", has no active expert yet
    When an annotator of Upland Trust flags the species of a sequence
    And four other annotators answer the species "mountain tapir", a sensitive species
    Then their 5.55 points clear the 4.18 points that the waiver asks of a flagged field and of a sensitive species' species
    And the species becomes Final without an expert
    And PACHA lists the field for the coordinator
    And PACHA tells the annotator who flagged it that the annotators' agreement made the field Final and that the doubt waits for the first expert
    When Selma joins Upland Trust as its first expert
    Then the species stays Final and enters the review queue of Selma until Selma answers it
    When Selma, still the only active expert of Upland Trust, flags the sex of a sequence while annotating
    Then PACHA does not offer that field to Selma again
    And PACHA lists it on the coordinators' first screen under "necesita otro experto o un especialista" until a second expert or a specialist answers it

  @UC-02 @flow-V5
  Scenario: The annotator accepts the right proposals and removes a leaf taken for an animal
    Given the detector found two animals in a clip
    And the species model proposes "mountain tapir" at 92 per cent for "Animal 1" and "deer" at 31 per cent for "Animal 2"
    And a coordinator turned on the behaviour model, which proposes "walking" for "Animal 1"
    And the models of the sex and the life stage are off
    When Nora previews "Animal 2"
    Then PACHA plays only the frames where the detector found "Animal 2", with its boxes, and hides the other animals
    When Nora removes "Animal 2", a leaf, with its track
    And Nora accepts "mountain tapir" for "Animal 1"
    Then PACHA counts 1 from the track of "Animal 1"
    When Nora accepts the behaviour "walking"
    Then "walking" joins the behaviours that Nora marked, as an answer of Nora
    And the sex and the life stage have no proposal
    When Nora answers the sex and the life stage without a proposal
    Then the answer of Nora records which values Nora accepted, and from which model

  @UC-02 @flow-V6
  Scenario: The annotator answers blank where the detector proposed an animal, and an answer of an animal keeps the blank disputed
    Given a night sequence shows grass moving in the wind
    And the detector proposed one animal in it
    When Nora clears the proposals and answers blank
    Then PACHA saves the blank answer without asking Nora to confirm it
    And the proposals stay recorded
    And the blank is disputed, because the detector found something there
    And the blank goes to the blank sweep, whatever the other annotators answer
    When annotator "Tobias" answers "deer" on the same sequence, with its sex and its life stage "No se ve"
    Then the answer of Tobias reports an animal, although some of its values are not visible
    And the blank stays disputed

  @UC-02 @flow-V7
  Scenario: The annotator gives a stretch of one track to another animal
    Given a clip shows three Andean guans that stand almost still
    And the detector followed them as "Animal 1", "Animal 2" and "Animal 3"
    And at 0:06,0 the box of "Animal 2" jumps from the front bird to the bird at the back, which "Animal 3" followed until 0:05,0
    When Nora marks "Animal 2" from 0:06,0 to the end of the clip and gives that stretch to "Animal 3"
    Then the 93 boxes of the stretch keep their place and now belong to "Animal 3"
    And PACHA asks for no confirmation
    And PACHA fills no gap by itself
    When Nora marks "Animal 3" from 0:05,0 to 0:06,0 and asks PACHA to fill it
    Then PACHA fills that stretch
    When Nora selects the three animals and answers "Andean guan" with one choice
    Then each of the three animals has the species "Andean guan"

  @UC-02 @flow-V8
  Scenario: Photos that show people stay out of every package meant for publication
    Given a sequence shows two technicians opening the camera
    And the detector proposes two tracks as "person"
    When Nora accepts the two tracks and marks camera setup
    Then PACHA counts 2 people from their tracks
    And PACHA saves the answer and marks the media not public
    And PACHA later offers the media to the coordinator as control photos for the clock
    And no package meant for publication carries these photos
    Given the organisation chose once to include media showing people
    When coordinator "Alma" makes an internal package and includes the media showing people
    Then the internal package carries the photos of the two technicians
    And PACHA locks that package with a password and marks it "interno: personas"
    When Alma makes another internal package without including them
    Then that package does not carry the photos of the two technicians
    Given a second organisation, "Upland Trust", never chose to include media showing people
    And a sequence of Upland Trust shows two technicians, marked not public
    When a coordinator of Upland Trust makes an internal package
    Then the package does not carry those photos, and PACHA offers no choice to include them
    Given the detector proposed a person on 2 photos of a tree stump at station "KUY06", in the survey "Census 2025"
    When coordinator "Alma" lifts the not-public mark of those 2 photos with a signature
    Then the lift holds against that proposal
    And only a later answer or proposal that holds a person or a vehicle sets the mark on those photos again
    When an annotator later answers "person" on one of those 2 photos
    Then PACHA sets the not-public mark on that photo again

  @UC-02 @flow-V9
  Scenario: The annotator boxes a tapir in a clip that came without photos
    Given the trigger at station "KUY09" produced only a 15-second clip of a mountain tapir
    And the detector proposed no box
    When Nora plays the clip at half speed and pauses at 0:07,5, where the tapir is clearest
    And Nora draws the box of the tapir
    Then PACHA saves that frame and follows the tapir back and forward through the clip until it leaves the frame
    When Nora checks the track and answers "mountain tapir"
    Then PACHA shows the answer saved

  @UC-02 @flow-V10
  Scenario: A revised answer returns a Final field to Open
    Given annotator "Tobias" answered the species "Andean fox" on a sequence
    And annotators "Nora" and "Iker" also answered "Andean fox" on it
    And the species became Final as "Andean fox" with those three agreeing answers
    When Tobias goes back to the sequence through the open assignment
    Then PACHA shows the current answer of Tobias
    When Tobias changes the answer to "white-tailed deer"
    Then PACHA keeps the first answer of Tobias in the history as Superseded and counts the new one
    And the species returns to Open, since only two people agree
    And PACHA tells Nora, Iker and coordinator "Alma" that the field is Open again, without showing anyone's answer
    And PACHA shows that two more answers of "Andean fox" would make the field Final again

  @UC-02 @flow-V11
  Scenario: The annotator sets a half-done sequence aside and finishes it at the end of the batch
    Given Nora is halfway through a clip with three Andean guans
    And Nora has repaired two tracks and labelled one
    When Nora sets the sequence aside
    Then PACHA keeps the two tracks and the label on the computer of Nora, without saving them as an answer
    And PACHA shows the next sequence
    And the assignment of Nora is not Complete while that sequence is left
    When Nora reaches the end of the batch
    Then the clip returns with the work of Nora as Nora left it
    When Nora finishes the clip
    Then PACHA shows the answer saved

  @UC-02 @flow-V12
  Scenario: The annotator ends the batch only once every sequence has an answer or a flag and the connection is back
    Given Nora holds 40 sequences in the assignment
    And Nora set one of them aside without an answer or a flag
    When Nora answers the last of the other 39 sequences
    Then PACHA takes Nora to the sequence set aside and does not ask whether Nora ends the batch
    When Nora answers that sequence, the last of the 40
    Then PACHA shows 37 answered, 2 flagged and 1 blank
    And PACHA asks whether Nora ends the batch
    When Nora goes back to review the answers and corrects one species
    And the connection of Nora is down
    And Nora tries to end the batch
    Then PACHA says that ending the batch needs a connection
    And PACHA ends nothing and keeps the assignment Being worked
    When the connection returns
    And Nora ends the batch
    Then the assignment of Nora is Complete
    And the photos and videos of the batch leave the computer of Nora, and the cloud store keeps them

  @UC-02 @flow-V13
  Scenario: The annotator marks a stretch where the tapir eats
    Given a 15-second clip in which the tapir walks, stops to eat from 0:05 to 0:09, and walks on
    When Nora answers "walking" for the whole track
    And Nora marks the stretch from 0:05 to 0:09 and answers "eating" for it
    Then PACHA shows along the track "walking", "eating", "walking"

  @UC-02 @flow-V14
  Scenario: The annotator repairs a run of wrong boxes and ends the track where the tapir left
    Given a clip whose track holds a box on every frame, a tenth of a second apart
    And the detector's track of a tapir, "Animal 1", is off the animal between 0:01,5 and 0:03,0
    When Nora marks the stretch from 0:01,0 to 0:03,5, where the boxes are right, and asks PACHA to fill it
    Then PACHA discards the 24 boxes inside the stretch
    And PACHA shows at once a curve between the two ends
    And PACHA then replaces the curve with boxes that follow the tapir as it turns
    When Nora moves the box at 0:02,0, which sits a little low
    Then the box at 0:02,0 becomes placed by a person
    And PACHA fills again from 0:01,0 to 0:02,0 and from 0:02,0 to 0:03,5
    When Nora says that the tapir is no longer seen from 0:10,0, where the tapir has left and the track goes on
    Then the 16 boxes from 0:10,0 on go

  @UC-02 @flow-V15
  Scenario: The annotator names an individual tapir and joins its two tracks
    Given a clip from station "KUY03" in which the tracker lost a tapir at 0:06 and picked it up as a second animal
    When Nora narrows the known tapirs to those with a torn ear edge
    And Nora looks at the reference photos and earlier sightings of "T-07" beside the animal
    And Nora picks "T-07" for the first track
    Then the first track is named "T-07"
    When Nora gives "T-07" to the second track too
    Then PACHA refuses, because one individual cannot be on two tracks of the same sequence
    When Nora joins the two tracks
    Then the joined track keeps "T-07"

  @UC-02 @flow-V16
  Scenario: The annotator asks PACHA to look again at a brighter copy with a lower threshold
    Given a night sequence shows two eyes shining
    And the detector, at the threshold of 0.2 that the expert kept as its default, proposed nothing
    When Nora asks PACHA to recompute the proposals on a brighter copy of the photos with the threshold lowered to 0.1
    Then PACHA proposes one animal and records that the proposal came from the brighter copy at 0.1
    And the first, empty result stays in the history
    And the stored media do not change
    And the new proposal shows to Nora alone
    And other people and the figures of PACHA keep the first result, made at 0.2 on the photos as taken
    When Nora accepts the animal
    Then the animal counts as the answer of Nora

  @UC-02 @flow-V17
  Scenario: The annotator draws every animal of a blind batch
    Given a sequence of a blind batch with three Andean guans
    When Nora opens the sequence
    Then PACHA proposes no box, track or species
    And PACHA says that the batch is blind
    And PACHA does not offer to recompute the proposals
    When Nora draws a box on each guan in the first photo
    Then PACHA follows each guan through the photos
    When Nora answers the species without a proposal
    Then PACHA shows the answer saved

  @UC-02 @flow-V18
  Scenario: The annotator skips the guide of a first sequence and opens it again from the help
    Given Nora opens PACHA for the first time
    When Nora asks for the first sequence
    Then PACHA shows, one at a time, the guide to the photos and the clip, the tracks, the model's proposals, the timeline and the answer
    And each part of the guide points at its place on the screen with its key
    When Nora reads three parts and skips the rest
    Then the guide does not show again
    When Nora opens the guide again from the help a week later
    Then PACHA shows the guide

  @UC-02 @flow-V19
  Scenario: Other people's answers complete the last sequences of the batch
    Given Nora has answered 78 of the 88 sequences of the batch
    When other people's answers complete the last 10 sequences before Nora reaches them
    Then PACHA marks the assignment of Nora Complete and tells Nora that nothing was left to answer
    And the 78 answers of Nora stay recorded and count

  @UC-02 @flow-V20
  Scenario: The annotator adds a comment to the answer
    When Nora answers "margay" and adds the comment "the tail looks long"
    Then PACHA shows the comment back and says who reads it
    And the coordinator reads the comment
    And an expert reads the comment only after answering the species
    And no other annotator reads the comment
    And PACHA says that the comment stays in the history and asks Nora to confirm it
    When Nora confirms the comment
    Then PACHA saves the comment with the answer
    And the comment opens no conversation, since it is not a doubt

  @UC-02 @flow-E1
  Scenario: A photo that fails to open sends its sequence to repair
    Given Nora holds a batch of 40 sequences
    And photo 2 of a sequence from station "KUY07" will not open
    When Nora opens that sequence
    Then PACHA fetches the photo again from the cloud store
    And the photo still fails to open
    And PACHA sends the sequence to repair and tells Nora and the coordinator
    And PACHA shows the next sequence
    And the sequence in repair does not count among those left
    When Nora answers the other 39 sequences and ends the batch
    Then the assignment of Nora is Complete
    When the sequence is repaired two days later
    Then the sequence stays in the batch for the next person who takes it

  @UC-02 @flow-E2
  Scenario: A power cut loses no more than the last change
    Given Nora has repaired two tracks of a clip with three Andean guans and labelled one
    When the power goes off before the answer is saved
    And Nora opens PACHA again
    Then the clip comes first, with the two tracks and the label
    And PACHA says that it recovered the unsaved work
    And the answer counts only the minutes the clip was on the screen of Nora

  @UC-02 @flow-E3
  Scenario: The annotator works offline while the photos of 12 sequences are missing, and finishes the batch once they arrive
    Given Nora holds a batch whose photos of 12 sequences have not reached the computer of Nora
    And Nora also holds batch "KUY26-0625-a71f", whose photos are already on the computer
    When the connection drops while Nora works
    Then PACHA keeps giving Nora the sequences whose photos are there
    And the answers of Nora wait in the outbox
    And the top bar counts the answers to be sent
    When Nora has been offline for an hour
    Then a line under the photo reminds Nora once that the answers count only when they arrive
    When no sequence with its photos is left
    Then PACHA says that 12 sequences wait for their photos, naming no files
    And PACHA offers to continue in batch "KUY26-0625-a71f"
    When Nora continues there
    And the connection returns
    Then the answers of Nora go out in one send, in the order Nora answered
    And the photos of the 12 sequences arrive
    When Nora answers the 12 sequences and ends the first batch
    Then the assignment of Nora on the first batch is Complete

  @UC-02 @flow-E4
  Scenario: A coordinator replaced the annotator during an afternoon offline
    Given the connection of Nora drops for an afternoon while Nora works on the batch
    And 30 answers of Nora reached the cloud store before the connection dropped
    And Nora has 6 answers in the outbox and a clip open
    When coordinator "Alma" replaces Nora with annotator "Tobias" and keeps the answers of Nora
    And the connection of Nora returns
    Then PACHA tells Nora that the assignment is closed, because Nora was replaced
    And the 30 answers that arrived before the change count
    And the 6 answers from the outbox arrive after the change and stay in the history without counting
    And the work of Nora on the open clip is lost
    And the photos and videos of the batch leave the computer of Nora

  @UC-02 @flow-E5
  Scenario: A count raised above its tracks asks for a second look
    Given a clip shows seven Andean guans crossing in a group, too many to box one by one
    When Nora boxes the three guans that Nora can follow
    Then PACHA counts 3 from the tracks
    When Nora raises the count to 7 and saves
    Then PACHA asks Nora to look again, because 7 is more than the 3 tracks
    When Nora saves again
    Then the answer keeps the count 7

  @UC-02 @flow-E6
  Scenario: Two species models disagree on two of three guans
    Given coordinator "Alma" has turned on the models of the sex and the life stage
    And a clip shows three Andean guans
    And the species model proposes "Andean guan" for "Animal 1" and "Animal 2" and "Andean bear" at 41 per cent for "Animal 3"
    And the comparison model proposes "Andean guan" for "Animal 1", "Andean fox" for "Animal 2" and "Andean guan" for "Animal 3"
    When Nora opens the sequence
    Then PACHA shows one proposal naming both models for "Animal 1"
    And PACHA shows both proposals for "Animal 2" and for "Animal 3", neither chosen
    And the sex and the life stage of "Animal 2" and "Animal 3" wait for the species of Nora
    When Nora accepts every value on which the models agree
    Then only "Animal 1" takes a value
    When Nora plays "Animal 2" and "Animal 3"
    Then PACHA plays the frames of each of the two animals
    When Nora picks the species model's "Andean guan" for "Animal 2" and the comparison model's "Andean guan" for "Animal 3"
    Then the answer of Nora records which model each value came from
    And PACHA then proposes the sex and the life stage of "Animal 2" and "Animal 3"

  @UC-02 @flow-E7
  Scenario: The annotator answers the species while PACHA still prepares the other proposals, or sets a longer clip aside and finds it ready
    Given coordinator "Alma" has turned on the models of the behaviour, the sex and the life stage
    And the batch asks the species, the behaviour, the sex and the life stage
    And PACHA has not prepared a clip yet
    When Nora opens the clip
    Then a ring above the clip reads "Preparing, 2 of 6: tracks"
    And the answer panel lists the six stages, from the detector to the model of the life stage
    And the tracks appear as the tracker ends, the species a moment later, and the behaviour, the sex and the life stage after it
    When Nora accepts the species while PACHA prepares the rest
    Then the species of Nora is accepted
    And Nora draws and saves only once every stage has ended
    Given PACHA has not prepared a longer clip of the same batch yet
    When Nora opens the longer clip and sets the sequence aside
    Then PACHA shows the next sequence and keeps preparing the longer clip in the background
    When the longer clip comes back at the end of the batch
    Then every stage of the longer clip has ended, and its proposals are ready

  @UC-02 @flow-E8
  Scenario: The annotator cannot save without the sex the batch asks
    Given the batch asks for the species, the count and the sex
    When Nora answers "tapir"
    Then PACHA counts 1 from the track
    When Nora tries to save without the sex
    Then PACHA names the missing field "sex" and saves nothing for the sequence
    When Nora answers the sex "No se ve", because the photos were taken at night, and saves
    Then PACHA shows the answer saved

  @UC-02 @flow-E9
  Scenario: The coordinator cancels the batch while the annotator answers it, online or offline
    Given Nora is answering batch "KUY26-0901-e4d8" with a clip open
    When the coordinator cancels the batch and keeps its answers, because the photos of station "KUY07" carry the wrong time
    Then PACHA tells Nora at once, with that reason
    And the answers of Nora that reached the cloud count
    And the work of Nora on the open clip is lost
    And the photos and videos of the batch leave the computer of Nora
    Given Nora is answering batch "KUY26-0902-5f1a" offline, and some answers of Nora wait in the outbox
    When the coordinator cancels that batch and keeps its answers
    Then Nora learns of the cancellation only when the connection returns
    And the answers that waited in the outbox arrive after the cancellation and are not counted
    And those answers stay in the history with the reason, on the coordinator's list grouped by batch and person

  @UC-02 @flow-E10
  Scenario: The coordinator frees the unanswered sequences while the annotator works
    Given Nora has answered 31 sequences of batch "KUY26-0518-3c9e" and has the next one open
    When coordinator "Alma", who thinks Nora is still away, frees the 57 sequences that nobody has answered in the batch
    Then PACHA tells Nora at once, with the reason of Alma
    And the work of Nora on the open sequence is lost
    And the 31 sequences that Nora answered remain in the batch
    And the assignment of Nora is Complete

  @UC-02 @flow-E11
  Scenario: Media stop arriving at the free-room floor and resume once room is freed
    Given Nora has 4 GB free on the laptop
    When Nora takes batch "KUY26-0625-a71f", whose media need 1.8 GB
    And other files take 1 GB while the media arrive
    And 1 GB of the media has arrived
    Then the free room of Nora is down to the 2 GB that PACHA keeps free
    And the other 0.8 GB do not come
    And PACHA gives Nora the 14 sequences whose media are there
    And PACHA says that 10 sequences wait for 0.8 GB more
    When Nora deletes old personal videos
    Then the missing media arrive
    When Nora answers all 24 sequences
    Then Nora can end the batch
    When Nora ends the batch
    Then the assignment of Nora is Complete

  @UC-02 @flow-E12
  Scenario: The later answer stays Current when the older one arrives last
    Given Nora answers "puma" for the species of sequence "KUY03_R1-0412" on the laptop, offline, on Monday at 23:00
    And Nora answers "Andean fox" for the same species on the desktop of the organisation on Tuesday at 09:00
    When the laptop connects at 12:00 and its answer arrives last
    Then PACHA keeps "Andean fox" Current, because it was written later
    And PACHA marks "puma" Superseded in the history, with its time marked as estimated
    And coordinator "Alma" sees the 13 hours between the time of the laptop answer and its arrival

  @UC-02 @flow-E13
  Scenario: The annotator hands the batch back from the desktop while the laptop holds answers
    Given Nora answers six sequences of batch "KUY26-0518-3c9e" on the laptop at a field station with no connection
    When Nora hands the batch back from the desktop, which lists the 31 answers the cloud store has received
    Then PACHA warns Nora that answers still waiting on another computer will not count
    When the laptop connects
    Then PACHA tells Nora on the laptop at once that the assignment is closed, because Nora handed the batch back from another computer
    And PACHA saves nothing more of the assignment
    And the photos and videos of the batch leave the laptop
    And the six answers of the laptop arrive after the hand-back and stay in the history, not counted
    And coordinator "Alma" sees them under Nora and the batch and may count them

  @UC-02 @flow-E14
  Scenario: Erased photos leave a sequence, and a sequence left without media leaves the batch
    Given a person photographed at station "KUY09" asks on 1 March to erase the 3 photos of that person
    And coordinator "Alma" sends them to the "Papelera" with the reason "solicitud de la persona fotografiada"
    And PACHA empties the "Papelera" at once, as for a legal request
    And Nora holds the batch that has those photos
    And sequence "KUY09_R2-0107" has three photos and a clip, two of them among the erased photos
    And sequence "KUY09_R2-0108" held only the third erased photo
    When Nora opens sequence "KUY09_R2-0107"
    Then PACHA shows its third photo and the clip, and the mark "borrado" in the place of each erased photo
    And PACHA does not fetch the erased photos again and does not send the sequence to repair
    And Alma receives no repair request
    When Nora answers from the photo and the clip
    Then PACHA shows the answer saved
    And sequence "KUY09_R2-0108" leaves the batch of Nora and no longer counts among those left
    And the records of the 3 photos stay, marked "borrado"
    And the laptop of Nora deletes its copies at its next update

  @UC-02 @flow-E15
  Scenario: A field becomes restricted while the annotator works on the batch, and the coordinator blanks its values that arrive late
    Given Nora works on batch "KUY26-0702-c41a", which asks the species and "Altura de la vegetación"
    And Nora has answered 20 sequences: 18 answers reached the cloud store and 2 wait in the outbox after the connection dropped
    And Nora has the next sequence open, with "Media" chosen and the species not yet chosen
    When coordinator "Alma" marks "Altura de la vegetación" as restricted and keeps it to the coordinators
    And the connection returns
    Then PACHA tells Nora that the field is no longer asked in the batch
    And PACHA removes the field from the screen and drops "Media" from the open sequence
    When Nora answers the species of the open sequence
    Then PACHA shows the answer saved
    And the 2 outbox answers arrive after the mark
    And their species answers count
    And their "Altura de la vegetación" values are not counted and stay in the history
    And Alma sees those 2 values in the list
    When Alma blanks those 2 values
    Then the 2 values of "Altura de la vegetación" read blank in the history
    And the species answers of those 2 answers keep counting
    And the species answers of the other 18 keep counting
