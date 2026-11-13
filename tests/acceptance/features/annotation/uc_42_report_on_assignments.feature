Feature: Report on assignments
  A coordinator sees the state of everyone's work: the assignments by batch and by person, with their history (UC-42).
  On screen the report is "Seguimiento del trabajo", on the page "Asignar y seguir" (D-859).
  The list records nothing and stays on screen, because it carries people's names (D-857).
  Every person, place and batch name below is invented; the figures are those of the use case.

  @UC-42 @flow-main
  Scenario: The report shows each assignment with its kind, state, progress, issuer and last answer
    Given Celia, a coordinator, is identified
    And Alba, an annotator, took batch RIO26-0518-3c9e from the offer on 3 October and has answered 31 of its 88 sequences
    And Alba's last answer came on 20 October
    And Celia issued batch RIO26-0625-a71f to Hugo, an annotator, on 2 October, and Hugo's last answer came on 6 October
    And the notice for an assignment without answers is 14 days
    And today is 28 October 2026, 8 days after Alba's last answer and 22 days after Hugo's
    And Sara, a specialist, holds the birds review batch, has answered 5 of its 24 doubtful fields and has 4 days left of her time limit
    And Irene, an expert, escalated 2 fields of the mammals review batch to Sara on 27 October, and Sara has answered 1 of the 2
    And Noa, an annotator, handed batch RIO26-0518-3c9e back on 1 October, because it was too hard for her, with the note "me cuesta distinguir las especies de noche"
    When Celia opens "Seguimiento del trabajo" and asks for the assignments Being worked, read by person
    Then PACHA shows that Alba holds batch RIO26-0518-3c9e, issued by herself from the offer on 3 October, with 31 of 88 sequences answered and her last answer on 20 October
    And PACHA shows that Hugo holds batch RIO26-0625-a71f, issued by Celia on 2 October, with his last answer on 6 October
    And PACHA marks Hugo's assignment past the notice of 14 days
    And PACHA leaves Alba's assignment unmarked, 8 days after her last answer
    And PACHA shows that Sara holds the birds review batch, with 5 of 24 doubtful fields answered and 4 days left of her time limit
    And PACHA shows the escalation by Irene on 27 October, with the mammals review batch that its 2 fields left and 1 of the 2 answered
    When Celia asks for the same assignments read by batch
    Then batch RIO26-0518-3c9e also shows that Noa handed it back on 1 October, with the reason that it was too hard for her and her note "me cuesta distinguir las especies de noche"
    And Noa's hand-back appears although her assignment is Handed back and Celia asked for Being worked
    And PACHA records nothing and offers no way to save the list as a file

  @UC-42 @flow-V2
  Scenario: From the report the coordinator starts a replacement or a discard in Assign batch
    Given Celia, a coordinator, is identified
    And Hugo, an annotator, has not answered batch RIO26-0625-a71f for 16 days, past the notice of 14, and his assignment is Being worked
    And Iker, an annotator, completed his assignment on batch RIO25-0915-77e0 and counted from the wrong photos
    When Celia asks for the assignments in every state, read by person
    And Celia asks to replace Hugo on his assignment
    Then PACHA starts the replacement in Assign batch
    When Celia asks to discard Iker's answers from his Complete assignment
    Then PACHA starts the discard in Assign batch
    When Celia chooses there to keep Iker's species answers and discard his counts
    Then the report itself records nothing
    And Hugo's assignment stays Being worked until Celia confirms in Assign batch
    And Iker's assignment stays Complete, with his species answers and his counts still counting, until Celia confirms in Assign batch

  @UC-42 @flow-E1
  Scenario: No assignment matches the person, state and period asked for
    Given the only Complete assignment of Nuria, an expert, was issued on 25 September and became Complete on 3 October
    When Celia, a coordinator, asks for the assignments of Nuria that became Complete in September
    Then PACHA shows an empty list

  @UC-42 @flow-E2
  Scenario: Offline, the report shows the assignments as this computer last received them
    Given Celia, a coordinator, works at a field station without internet
    And her computer last synchronised at 07:40
    When Celia asks for the assignments Being worked
    Then PACHA shows them as her computer last received them, at 07:40
    And PACHA says that their states and progress may have changed since
