Feature: Converse on a sequence
  Experts, specialists and coordinators discuss a hard sequence in its conversation of dated, signed messages (UC-45).
  A flag's doubt or an escalation starts it, and its messages travel with each synchronisation.
  An annotator reads only the messages on the field she flagged, once that field is Final, so her answers stay blind (D-717).
  An author never changes or deletes a sent message; only a coordinator erases a message's text, with her reason (D-957).
  Every person, place, station and sequence name below is invented; the figures are those of the use case.

  @UC-45 @flow-main
  Scenario: A coordinator writes about a field, and an expert reads only the fields she has answered
    Given Celia, a coordinator who holds no expert role, is identified
    And sequence RIO03_R1-0412 was taken at station RIO03, in the locality "Loma Verde"
    And its conversation holds messages about the species and about the count
    And Irene, an expert, has answered the species of RIO03_R1-0412 but not its count
    When Celia opens the conversation of RIO03_R1-0412
    Then PACHA shows the messages about every field, oldest first, each with its author, role, date and the field it concerns
    And PACHA shows the sequence as RIO03, with its date, its time and the name of its locality, "Loma Verde"
    When Celia writes about the species "the trunk in photo 2 is a tapir's, not a peccary's"
    Then PACHA shows the message saved, signed by Celia and dated
    And the message reaches the other computers at the next synchronisation
    And no answer changes, Irene's answer on the species among them, and no state changes
    When Irene opens the same conversation
    Then PACHA shows Irene Celia's message and the other messages about the species
    And PACHA hides the messages about the count
    And PACHA keeps Irene's answer on the species locked
    When Irene replies to Celia's message
    Then the reply takes the species as its field

  @UC-45 @flow-V1
  Scenario: A message that names a person comes first among her unread messages, or waits until she has answered
    Given Irene, an expert, has answered the count of sequence RIO04_R2-0087
    And Nuria, an expert, has not answered that count yet
    When Celia, a coordinator, writes about the count "Can you look at photo 2? Alba Ferrer asks whether there are two guans or three" and names Irene
    Then PACHA shows the message saved and marked for Irene
    And the message comes first among Irene's unread messages, and PACHA tells her
    When Celia names Nuria on a second message about the count
    Then PACHA saves it and tells Celia that Nuria reads it once she has answered the count
    And Nuria's notice says the same

  @UC-45 @flow-V2
  Scenario: The doubt of a flag opens the conversation as its first message
    Given Alba Ferrer, an annotator, flagged the count of sequence RIO04_R2-0087 with the doubt "two or three guans?"
    When Celia, a coordinator, opens the conversation of RIO04_R2-0087
    Then PACHA shows that doubt as the conversation's first message
    When Celia writes the first reply, about the count, "I see two guans in photo 2"
    Then PACHA shows the reply saved after the doubt, signed by Celia and dated

  @UC-45 @flow-V3
  Scenario: The annotator reads the answer to her doubt once the field is Final, and her answers close
    Given Alba Ferrer, an annotator, flagged a doubt on the species of sequence RIO03_R1-0412
    And Celia, a coordinator, wrote about the species "the trunk in photo 2 is a tapir's and not a peccary's"
    And Irene, an expert, wrote a message about the behaviour, a field still Open
    And the conversation holds a message about the count, a field already Final that Alba did not flag
    When the species becomes Final as mountain tapir
    Then PACHA tells Alba that her doubt was answered and that opening the reply closes her answers on that sequence
    When Alba opens the conversation
    Then PACHA shows her, read-only, Celia's message about the species
    And PACHA records when Alba opened it and closes her answers on the sequence
    And the messages about the behaviour and about the count stay hidden from Alba
    When a calibration later reopens the species
    Then Alba's answers stay closed
    And Celia's message and every new message about the species stay hidden from Alba
    When the species becomes Final again
    Then PACHA tells Alba again

  @UC-45 @flow-V4
  Scenario: Discarding an unsent message records nothing
    Given Celia, a coordinator, begins a message in the conversation of sequence RIO03_R1-0412: "I think it is a bear: the head looks round and"
    When Celia decides to wait for the clip and discards the message
    Then PACHA records nothing
    And the conversation does not change

  @UC-45 @flow-V5
  Scenario: A message that points to a moment opens the sequence there
    Given Irene, an expert, has answered the species of sequence RIO03_R1-0412
    When Celia, a coordinator, writes "look at the trunk here" about the species and cites photo 2 of RIO03_R1-0412
    Then PACHA adds the reference to her message
    When Irene opens the reference
    Then the sequence opens at photo 2

  @UC-45 @flow-V6
  Scenario: A short ready reply can be edited before it is sent
    Given PACHA offers short replies in the conversation of sequence RIO03_R1-0412, such as "I need to see the clip"
    When Celia, a coordinator, picks "I need to see the clip", adds "from 0:05 to 0:09", names the species as its field and sends it
    Then PACHA shows the message "I need to see the clip from 0:05 to 0:09" saved, signed by Celia and dated

  @UC-45 @flow-V7
  Scenario: A coordinator erases a message's text, and the mark "mensaje eliminado" keeps its place
    Given Alba Ferrer, an annotator, flagged the count of sequence RIO04_R2-0087 with a doubt, the conversation's first message
    And Irene, an expert, wrote a message about the count that holds a landowner's phone number in a form the check of E6 does not recognise
    And Celia, a coordinator, wrote a message of her own in that conversation
    And Irene reviews the count of RIO04_R2-0087, and her review screen shows Alba's doubt
    When Celia erases the text of Irene's message with the reason "a landowner's phone number"
    Then PACHA shows "mensaje eliminado" in its place, still by Irene, dated and about the count
    And PACHA records the erasure, signed by Celia, dated and with her reason
    And Celia's computer drops the text at once
    And the other computers drop it at their next update, and each backup at its next run
    And PACHA lists for Celia the backups not yet cleaned of the text until each backup runs
    And Irene's signature and the rest of her record file still check
    And the other messages, every answer and the state of the count do not change
    When Celia erases the text of Alba's doubt
    Then PACHA shows "mensaje eliminado" as the conversation's first message
    And the doubt's text also leaves Irene's review screen
    When Celia erases the text of a message of her own
    Then PACHA shows "mensaje eliminado" in its place

  @UC-45 @flow-V8
  Scenario: A coordinator who is also an expert shows an open field's messages only on purpose, and the field leaves her review work
    Given Irene holds the coordinator and the expert roles
    And the species of sequence RIO04_R2-0087 is Final and its count is Open
    And the count holds three messages
    When Irene opens the conversation of RIO04_R2-0087
    Then PACHA shows the messages about the species and hides the messages about the count
    And PACHA says that the count holds three messages
    When Irene chooses to show the messages about the count
    Then PACHA warns her that the count then leaves her review work for another expert
    When Irene confirms
    Then PACHA shows the three messages
    And PACHA takes the count out of her review work, so that another expert, such as Nuria, reviews it
    And the answers on the count, its state and the other messages do not change

  @UC-45 @flow-V9
  Scenario: A message about a restricted field lives with that field's values and reaches only its readers
    Given the coordinators marked "Collar" restricted and let experts and specialists see it
    And Irene, an expert, has answered "Collar" on sequence RIO04_R2-0087
    When Celia, a coordinator, writes about "Collar" on RIO04_R2-0087 "the collar in photo 2 reads 17"
    Then PACHA keeps the message in the third folder, and the shared folder holds no copy of its text
    When Irene opens the conversation of RIO04_R2-0087
    Then PACHA shows Irene the message about "Collar"
    When Celia tries to name Iker, an annotator, on the message
    Then PACHA says that Iker cannot read it

  @UC-45 @flow-E1
  Scenario: An expert who has answered no field of the sequence reads none of its messages
    Given Nuria, an expert, has answered no field of sequence RIO03_R1-0412
    When Nuria opens the conversation of RIO03_R1-0412
    Then PACHA says that an expert or a specialist reads the messages about a field only after answering that field herself
    And PACHA shows none of its messages and opens nothing

  @UC-45 @flow-E2
  Scenario: A message written offline waits in the outbox and is checked on arrival
    Given Celia, a coordinator, writes in the conversation of sequence RIO03_R1-0412 about the count
    When the connection drops while Celia writes "do we have the whole clip? I want to see whether another one moves behind"
    Then PACHA shows the message "por enviar"
    When the connection returns
    Then the message goes out, and PACHA checks it on arrival
    When Irene, an expert, writes offline at 09:50 about the count of sequence RIO04_R2-0087
    And Celia removes Irene's expert role at 10:00
    And Irene's message arrives at 10:20
    Then PACHA keeps the message in the history, marked not counted with its reason and out of the conversation
    And PACHA tells Irene and lists the message for the coordinators
    When Celia counts the message from that list
    Then the message joins the conversation

  @UC-45 @flow-E3
  Scenario: Naming a person who cannot read the conversation is refused, with the reason
    Given no expert has escalated the species of sequence RIO03_R1-0412 to Sara, a specialist
    And no coordinator has named Sara on a review batch
    And Irene, an expert, has answered the species of RIO03_R1-0412
    When Celia, a coordinator, names Sara in a message about the species of RIO03_R1-0412
    Then PACHA says that Sara cannot read the message
    And PACHA adds that an expert may escalate the field to her or a coordinator may name her on a review batch
    When Celia names Irene instead
    Then PACHA accepts Irene as the person the message is for

  @UC-45 @flow-E4
  Scenario: A moment outside the sequence is refused, with the media it holds
    Given sequence RIO03_R1-0412 holds three photos and a clip that lasts 15 seconds
    When Celia, a coordinator, cites the clip of RIO03_R1-0412 at 0:21
    Then PACHA says that the sequence holds three photos and a clip of 15 seconds, so the moment must lie between 0:00 and 0:15
    When Celia cites 0:07
    Then PACHA adds the reference to her message

  @UC-45 @flow-E5
  Scenario: A flagged field that becomes Final without a reply leaves the annotator's answers open
    Given Hugo, an annotator, flagged a doubt on the sex of sequence RIO04_R2-0087: "male or female?"
    When Irene, an expert, answers the sex as female without writing a message
    And the sex becomes Final
    Then PACHA tells Hugo that the sex is Final and that nobody has replied to his doubt
    And PACHA shows no message and records nothing
    And Hugo's answers on the sequence stay open
    When Irene later writes a message about the sex
    Then PACHA tells Hugo that his doubt was answered

  @UC-45 @flow-E6
  Scenario: A message that carries coordinates is not saved until they are removed
    Given Irene, an expert, once saw a bear at a spot whose coordinates she knows
    When Irene starts a message on sequence RIO04_R2-0087 with the coordinates of that spot, to suggest that it is the same animal
    Then PACHA says that it found a pair of coordinates and that every member reads a message in the shared folder
    And PACHA saves nothing
    When Irene names station RIO16 instead
    Then PACHA saves the message
