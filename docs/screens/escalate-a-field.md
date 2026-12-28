# Escalate a field

<!-- markdownlint-disable MD013 -- table rows cannot wrap -->

## Overview

This page describes how an expert hands doubtful fields to another person and how a specialist answers a field given to her by name. The screen follows [UC-19](../use-cases/UC-19.md) and flow V9 of [UC-16](../use-cases/UC-16.md). Both flows add a dialog and a card to [the review screen](review-a-doubtful-field.md), so this page has no route of its own. A specialist cannot yet name a value, because the core gives her no field names ([points left open](#points-the-design-leaves-open)).

## Background

The following table defines the terms of this page:

| Term | Definition | Example |
| --- | --- | --- |
| escalation | Fields that an expert hands to an expert, a specialist or nobody, with her doubt. | A doubtful cat handed to a specialist in cats. |
| specialist | A person invited for hard cases, who answers or gives back and never escalates ([D-270](../decisions.md#phase-2-requirements-september-to-november-2026)). | A guest who knows birds well. |
| time limit | The day after which an escalated field leaves a specialist and returns to the review queue ([D-270](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Tiempo límite: 30 nov 2025.» |
| doubt | The message that travels with an escalation and joins the conversation of the field ([D-370](../decisions.md#records-and-trust)). | «La cola parece larga.» |

## Where the screen opens

The row «Revisar» (`#/revisar`) gives an expert the button «Escalar a otra experta» and the chip «Escalar», which open the same dialog. After her answer the button stays and the chip leaves, and both leave once the field is Final. A person with the specialist role and without the expert role gets neither. On a field escalated to her by name, the specialist gets the card «Devolver el campo» until she answers.

## Operations

The following table lists the calls, each naming the person on screen:

| Operation | When the screen calls it |
| --- | --- |
| `list_escalation_candidates` | Once for each field in the dialog, when it opens and when she turns the switch ([V2](../use-cases/UC-19.md)). A call for several fields would leave out a person who can take only some of them. |
| `list_refused_fields` | When she chooses a person, and again when the core refuses that person ([E1 and E6](../use-cases/UC-19.md)). If this read fails, the dialog says so. |
| `get_observation_field` | When the dialog opens, to name each doubtful field of the sequence. |
| `get_signed_in_person` | Before sending to a named person, to find her own name in the histories. |
| `list_escalation_history` | Then, for each field that the person can receive, to warn that it would go back ([D-973](../decisions.md#phase-2-requirements-september-to-november-2026)). If this read or the one above fails, nothing is sent. |
| `escalate_fields` | On «Escalar», with a holder of `null` for «A nadie». |
| `get_escalation_outcome` | After the escalation, to say where each field went. |
| `get_field_holding` | When the core says that she no longer holds the field (E4). |
| `list_review_assignments` | On a specialist's field, for who assigned it and its time limit. A failed read says so on the card. |
| `record_answer` | On «Listo, siguiente», as for any reviewer. |
| `give_back_field` | On «Devolver el campo», with the specialist's reason (E8). |
| `list_notices` | By [«Avisos»](background-work-and-notices.md), which shows what E5, E7, E8 and E10 tell. |

The window never calls `hand_back_overdue_assignments`. The core runs it on its own beat (E5), and a call from the window would pass the computer's clock, which decides nothing.

## States

The following table lists the states, each a story of `Screens/Escalation`:

| State | What it shows | Flow |
| --- | --- | --- |
| Form | The person, the message, «Cancelar» and «Escalar». «Cancelar» records nothing, and the dialog cannot be closed while PACHA sends. | Main, V3 |
| Chosen | Both doubtful fields of the sequence in one escalation. | V2 |
| Refused | Why the chosen person cannot receive the field, and who can. With several fields, it names each field that stays, and the others go. | V2, E1, E6 |
| Nobody can | Only «A nadie» is offered, and the dialog says that the field then waits on the coordinators' list. It offers her own answer only for a field that she has not answered. | E2, V4 |
| Sender | A warning that names each field that would go back to its sender, with the history of each. | E3, V2 |
| Done | Where each field went: a person's work, the review queue or the coordinators' list. | Main, V1, V2, V4 |
| Offline | Nothing was saved, and her message stays in the box. | E9 |
| Lost | Why she no longer holds the field and who holds it. | E4 |
| Specialist | Who assigned the field, the time limit, the pager «Escalada 1 de 2» and «Devolver el campo». A field of a review batch shows no sender, since nobody escalated it ([D-504](../decisions.md#phase-2-requirements-september-to-november-2026)). | UC-16 V9, E8 |
| Nameless | The specialist's panel while the core refuses her role the names: «Tampoco sé» and «Devolver el campo». Any other failed read keeps its own words and «Reintentar». | UC-16 V9 |

The list of V4, «necesita otro experto o un especialista», shows on the coordinators' [home](home.md).

## Words of the notices

The core gives these notices no Spanish sentence, so «Avisos» and the home words them. A reason that a person wrote stays inside the sentence, as the following table shows:

| Notice | What the row says | Flow |
| --- | --- | --- |
| `TimeLimitPassed`, with a field | The time limit of an escalated field passed, and the field returned to the review queue. | E5 |
| `TimeLimitPassed`, with no field | The time limit of a review batch passed, and the batch was handed back. | [UC-05 V4](../use-cases/UC-05.md) |
| `Completed`, with no text | An assignment was completed and nothing is left to answer. | E7 |
| `HandedBackElsewhere`, with a field | A field that she escalated was given back, with the reason. | E8 |
| `Replaced` and `AssignmentCancelled` | The coordination replaced the person or cancelled the assignment. The row of a cancellation names no destination of the work, since the notice does not tell a batch from escalated fields. | E10 |
| `BatchAssigned`, with a field | The coordination assigned an escalated field to the new person. | E10 |

## Refinements of the Figma

The frames are 50:2908, 193:16005, 249:40454, 398:88246, 398:88294, 944:154696, 944:155238 and 947:157078. The following table gives each difference and its reason ([D-1117](../decisions.md#how-the-coding-runs)):

| Difference | Reason |
| --- | --- |
| The switch offers the other doubtful fields of the sequence, where the frame names fields «con la misma duda». | No read lists the other fields of the batch that share a doubt. |
| «Escalar» stays disabled until she chooses a person and writes a message. | Step 1 of [UC-19](../use-cases/UC-19.md) asks for both. |
| The dialog ends in a result, «Escalado», that says where each field went. | Step 2 and V2 ask PACHA to show it, and no frame draws it in the dialog. |
| The warning of E3 is a second view of the dialog, with the history. | No frame draws it. The history gives names only, so a namesake of the sender is warned too. |
| «Por qué llegó aquí» gives the time limit and leaves out «hace 2 h». | V9 asks for the time limit, and `list_review_assignments` carries no time of the escalation. |
| The rows of «Avisos» name no person and no field. | A notice carries identifiers only. |
| A specialist sees no «Escalar» and no «Escalar a otra experta», though frame 193:16005 draws both. | A specialist never escalates ([D-270](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The options of «Para quién» give each person's roles and no specialty, and the box draws no person icon. | `list_escalation_candidates` gives no specialty, and the shared select field has no icon. |
| The buttons «Variantes y excepciones» and «Caso 1 de 14» stay out. | Both buttons move through the prototype and are no part of PACHA. |
| «Escalar» keeps its name after a lost connection, where frame 944:155238 draws «Entendido». | Her words stay in the box, so the same button sends them once the connection returns. |
| The band of a lost connection draws a Wi-Fi icon, where the frame draws a cloud. | The stand-in glyph set holds no cloud. |
| The bands say «el campo sigue contigo», where the frame says «sigue en tu lote». | A field can also reach her by name, outside any batch. |
| A refusal gives its reason and no batch, where frame 944:154696 names the batch of the person's answer. | `list_refused_fields` gives a reason alone. |
| «Por qué llegó aquí» says «te asignó este campo», where frame 947:157078 says «te la escaló por nombre». | After a replacement, the coordinator is the person who assigned the field ([E10](../use-cases/UC-19.md)). |

## Points the design leaves open

The planner decides each point ([D-1114](../decisions.md#how-the-coding-runs)), and until then the screen handles it as follows:

| Point | What the screen does |
| --- | --- |
| `get_observation_field` admits experts and coordinators only, yet V9 has a specialist answer. | She can say «Tampoco sé» or give the field back, and «Reintentar» reads the field again. The panel is complete once the core admits her. |
| V2 lets her escalate several fields of a batch, and no read lists them. | The screen offers the fields of the sequence on screen. |
| Two animals of a sequence have fields of the same name ([UC-16 V4](../use-cases/UC-16.md)), and the screen names no animal yet. | The dialog names each field by its observation field alone, until the review screen names the animal. |

## Tests

The component and rule tests are in `screens/escalation/`, against a fake core. The journey `e2e/escalation.spec.ts` checks each state with axe in both modes, walks the escalation and the hand-back with the keyboard alone, and keeps baselines at 1440, 1024 and 640 px ([D-1106](../decisions.md#rules-of-the-code)). The service-layer scenarios of UC-19 and UC-16 run apart from the window ([D-1047](../decisions.md#rules-of-the-code)).
