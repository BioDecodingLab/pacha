# One scenario per flow of UC-37, written from the flow's own scenario (D-1047).
# Every person, batch, sequence and station is invented; every number comes from the use case (D-1082).

Feature: Configure the consensus rule
  A coordinator sets the organisation's single consensus rule. Before she
  confirms, PACHA shows what makes a field Final at the new values and the
  effect of the change on the fields, batches and assignments. A confirmed
  rule is a signed version that every computer applies at its next exchange.

  @UC-37 @flow-main
  Scenario: A coordinator raises the target confidence and lowers the minimum of agreeing people
    Given Greta is a coordinator who holds no expert role
    And version 7 of the consensus rule is in force with the target confidence 0.95 and a minimum of 3 agreeing people
    And the species of sequences CAM03_R1-0418 and CAM03_R1-0437, both mountain tapirs, are not Final
    And the count of sequence CAM06_R1-0035 is Final
    And calibration cal-3 counts Wilma's counts at 0.66
    And in a white-tailed deer sequence, Iker and Nadia, annotators, answer «Venado»
    And calibration cal-3 counts Iker's answers on large mammals at 0.84 and Nadia's at 0.90
    And held batch CAM06-1014-2c7d holds sequence CAM06_R1-0035
    And Iker, Nadia and Oskar V. hold batch CAM12-1020-9b3e for the deer sequence
    And the deer sequence is the only sequence left for Oskar V. in CAM12-1020-9b3e
    When Greta raises the target confidence from 0.95 to 0.975
    And Greta lowers the minimum of agreeing people from 3 to 2
    Then PACHA shows what makes a field Final at those values, each role at its starting reliability:
      | case                                         | makes the field Final                                                                         |
      | ordinary species                             | three annotators, or one expert or specialist and one annotator                               |
      | sensitive species' species                   | two experts, or one expert beside two annotators                                              |
      | sensitive species' species, no active expert | four annotators                                                                               |
      | sensitive species' count, sex or life stage  | four annotators, or one expert and one annotator                                              |
      | blank                                        | four annotators who answer blank, the detector finding nothing and nobody reporting an animal |
    And PACHA shows that two annotators reach only 94.1% and one expert alone 97.0% on an ordinary species
    And PACHA shows that three annotators reach only 98.46% of the 98.5% a sensitive species asks
    And PACHA shows what one disagreeing annotator adds:
      | case                                        | one disagreeing annotator adds                                                                |
      | ordinary species                            | one more agreeing annotator, since four against one reach 98.46%                              |
      | sensitive species' species                  | nothing, since one expert and two annotators against one annotator lead by 4.86 points, 99.2% |
      | sensitive species' count, sex or life stage | one expert, since four annotators against one reach only 98.46%                               |
      | blank                                       | the blank stops and goes to the blank review                                                  |
    And PACHA shows that four annotators' blanks give 4 × 0.69 = 2.77 points
    And PACHA shows that MegaDetector v6, finding nothing at its threshold of 0.2, adds its fixed vote of 1.39 points
    And PACHA shows that the blank reaches 4.16 points, 98.46% sure, above the 3.66 points that 0.975 asks, so the blank becomes Final
    And PACHA shows the effect counting each person at the reliability that calibration cal-3 learned
    And the effect shows that the species of CAM03_R1-0418 and CAM03_R1-0437 would not move
    And the effect shows that each tapir field goes to the experts with the reason «Especie sensible» once two annotators agree
    And the effect shows that the count of CAM06_R1-0035 would stop being Final, 96.9% sure where the rule would ask 97.5%
    And the effect shows that the deer's species would become Final, 97.9% sure
    And at the starting reliability of 0.80, Iker's and Nadia's answers would reach only 94.1%
    And the species program's guesses add nothing to these figures
    And the effect lists held batch CAM06-1014-2c7d as needing one more annotator for the count of CAM06_R1-0035
    And the effect lists held batch CAM12-1020-9b3e as holding one more person than it needs
    And the effect lists Oskar V.'s assignment on CAM12-1020-9b3e as becoming Complete
    And the effect shows the deer's box appearing on the sequence's 14 frames
    And the effect shows no other box or span appearing, disappearing or moving
    And every percent is rounded down, so three annotators show 98.46%, never 98.5%
    When Ilse, a coordinator who also holds the expert role, sets the same two values on her own computer
    Then PACHA lists the tapirs' and the deer's fields, not yet Final, without «Tapir de montaña», «Venado» or who answered
    When Ilse shows the answers of one of those fields on purpose, after a warning
    Then PACHA shows that field's answers and their authors
    And that field leaves Ilse's review work for another expert
    When Greta confirms
    Then PACHA sends version 8 of the rule to the cloud store at once
    And once the store has stamped version 8 and no earlier change over version 7 is found, PACHA shows version 8 in force
    And version 8 is signed by Greta with the values it replaced
    And PACHA tells every coordinator of the change
    And the count of CAM06_R1-0035 goes back for more answers
    And PACHA tells Wilma and the other authors of that count
    And no answer changes
    And version 7 stays in the history
    Given «Altura del nido» is a number field whose range is 0–20 m
    And 3 answers to «Altura del nido» lie above 10 m
    When Greta narrows the range of «Altura del nido» to 0–10 m
    Then the effect shows that the 3 answers above 10 m would stop counting and stay in the history
    And the effect lists the 2 fields that would stop being Final
    When Greta confirms
    Then the 2 fields go back for more answers
    And PACHA tells the authors of their answers

  @UC-37 @flow-V1
  Scenario: A coordinator withdraws after she sees the effect
    Given version 7 of the consensus rule is in force with a minimum of 3 agreeing people
    When Greta, a coordinator, raises the minimum of agreeing people from 3 to 4
    Then PACHA shows that seven fields, each with three people agreeing, would stop being Final
    And PACHA names the two held batches whose sequences would need more people
    When Greta keeps the rule in force
    Then version 7 stays in force
    And nothing changes

  @UC-37 @flow-V2
  Scenario: A coordinator accepts a threat category that an expert proposed
    Given Taczanowski's paca (Cuniculus taczanowskii) is not a sensitive species
    And paca sequences were answered at stations CAM06 and CAM25
    And only the species program guessed the paca at station CAM11
    And the species fields of three paca sequences are Final on three annotators' answers
    And the count of one of those sequences is Final on three annotators at 98.46%
    When Olga, an expert, records in the species table that the national list gives the paca as Vulnerable
    Then PACHA tells every coordinator of the proposal and lists it on the rule page
    And while the proposal waits, the paca stays not sensitive
    And inside PACHA, the paca's stations stay shown at about 1 km to members other than coordinators
    When Greta, a coordinator, opens the rule and accepts Olga's proposal beside the paca's categories
    Then PACHA holds the category as entered and counts the paca as sensitive in the preview
    And the preview shows that stations CAM06, CAM25 and CAM11 would be shown inside PACHA at about 11 km instead of about 1 km
    And the preview shows that the species fields of the three paca sequences would stop being Final and go to the experts with the reason «Especie sensible»
    And the preview shows that the count at 98.46% would stop being Final below the 98.5% a sensitive species asks and would wait for a fourth annotator or an expert
    When Greta confirms
    Then version 8 of the rule holds the new category, signed by Greta with the category it replaced
    And PACHA tells the authors of the four reopened fields
    And no other parameter of the rule changes
    And every file that leaves PACHA shows every station at about 11 km before and after the change
    When Greta lowers both of the Andean bear's categories below vulnerable
    Then the preview counts the Andean bear as still sensitive
    And PACHA says that the bear leaves the sensitive species only when a coordinator removes it by hand
    When Olga adds to the species table Leopardus pardinoides, a tigrillo described in 2024 that the IUCN has not evaluated and that the national list gives as Data Deficient
    And Greta accepts Olga's proposal
    Then the preview counts the tigrillo as not sensitive
    And inside PACHA, stations CAM06 and CAM25, where its sequences come from, stay at about 1 km for members other than coordinators
    And two annotators can make the tigrillo's species Final unless Greta adds the tigrillo to the sensitive species by hand

  @UC-37 @flow-V3
  Scenario: A coordinator rejects a threat category that an expert proposed
    Given Olga, an expert, proposes in the species table that the national list gives Taczanowski's paca as Critically Endangered
    And PACHA told every coordinator, and the proposal waits on the rule page
    When Greta, a coordinator, rejects the proposal with the reason that the national list gives Vulnerable
    Then PACHA records the rejection, signed by Greta with her reason
    And PACHA removes the proposal from the list
    And PACHA tells Olga
    And the paca's categories, the sensitive species, the stations' generalised positions and the version of the rule do not change

  @UC-37 @flow-E1
  Scenario: A coordinator types values outside their parameters' ranges
    Given the target confidence 0.95 is in force
    When Greta, a coordinator, types 1.2 as the target confidence, 0 as the minimum of agreeing people and 2 as the cap on the detector's vote
    Then PACHA says that the target must lie between 0.51 and 0.995
    And PACHA says that the minimum must lie between 1 and 10 people
    And PACHA says that the detector's cap must lie between 0 and 1.47, half the target's points at 0.95, so that the detector never makes a blank Final on its own
    And PACHA marks the three values and keeps the other values Greta entered
    And PACHA offers no cap for the species program, which has no vote
    When Greta types 0.95, 3 and 1.39
    And Greta lowers the target to 0.94 and leaves the cap at 1.39
    Then PACHA names both the target and the cap
    And PACHA says that at 0.94, 2.75 points, the cap must lie between 0 and 1.37
    And PACHA keeps both values until Greta changes one of them
    When Greta sets the target back to 0.95
    And Greta gives «Altura del nido», a number field, the range 20 to 10 m and a tolerance of 15 m
    Then PACHA says that the lower end must lie below the upper end
    And PACHA says that the tolerance must lie between 0 and the range's width
    When Greta types the range 0 to 20 m and the tolerance 2 m
    Then the rule in force does not change until Greta confirms

  @UC-37 @flow-E2
  Scenario: Another coordinator changes the rule while a coordinator looks at the effect
    Given version 7 of the consensus rule is in force
    And Greta, a coordinator, looks at the effect of lowering the minimum of agreeing people to 2
    And Ilse, the organisation's second coordinator, confirms version 8 at 09:12
    And version 8 sends a field to the experts after six annotators' answers instead of five
    And version 8 raises the audit share of blanks to 15%
    And version 8 reaches Greta's computer
    When Greta confirms
    Then PACHA shows version 8, set by Ilse at 09:12
    And Greta's minimum of 2 stays entered over version 8
    And the minimum of 2 passes its range check, since six answers before the experts are no fewer than two agreeing people
    And PACHA shows Greta the effect of her values over version 8
    When Greta confirms again
    Then version 9 is in force and holds both changes

  @UC-37 @flow-E3
  Scenario: Two changes replace the same version and the other reached the cloud first
    Given version 7 of the consensus rule is in force on Greta's laptop and on her desktop
    When at 10:47:05 Greta saves on her laptop version 8, which raises the minimum of agreeing people from 3 to 4
    And at 10:47:20 Greta's desktop, which has not received version 8, saves a change over version 7 that sends a field to the experts after six annotators' answers instead of five
    And version 8 reaches the cloud first
    Then version 8 counts
    And the desktop's change stays in the history marked not counted
    And PACHA tells Greta on her desktop that the other change reached the cloud first and counts
    And PACHA shows version 8 on the desktop, over which Greta makes her change again

  @UC-37 @flow-E4
  Scenario: The organisation's active people can no longer meet the rule
    Given the organisation has four active annotators, Nadia, Iker, Wilma and Oskar V.
    When Greta, a coordinator, raises the minimum of agreeing people to 5
    Then PACHA warns, without blocking, that annotators alone can no longer make a field Final
    And PACHA says that 37 fields would wait for an expert
    When Greta sets the minimum back to 3
    Given in the rainy season, Greta is the only active expert and the four annotators are active
    When Greta sets the annotators beside one expert to 5
    Then PACHA warns, without blocking, that no species field of a sensitive species can become Final, since it would need two experts, or one expert and five annotators
    And PACHA says that 12 fields would wait on the coordinators' list «necesita otro experto o un especialista»
    When Greta sets the annotators beside one expert back to 2
    Then the rule in force does not change

  @UC-37 @flow-E5
  Scenario: A coordinator tries to remove a listed species from the sensitive species
    Given the species table lists the Andean bear as vulnerable on the IUCN list
    And the Andean bear is a sensitive species
    When Greta, a coordinator, tries to remove the Andean bear from the sensitive species
    Then PACHA keeps the Andean bear sensitive and says why
    And PACHA says that the bear's stations already protected stay protected
    And PACHA says that a station where the bear is answered or guessed from now on would be shown inside PACHA at about 1 km instead of about 11 km to members other than coordinators
    And PACHA says that a position that has leaked cannot be recalled
    And every file that leaves PACHA shows every station at about 11 km
    And the sensitive species do not change
