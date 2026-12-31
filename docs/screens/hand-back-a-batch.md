# Hand back a batch: the dialog «Devolver»

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The dialog lets a person return a batch she cannot finish ([UC-05](../use-cases/UC-05.md)). The dialog has no route of its own, because it opens over the screen at the addresses `#/anotar`, `#/revisar` and `#/inicio`. There the person reads what the hand-back keeps and loses, gives a reason, hands the batch back and sees the result.

The dialog also says how an assignment that already closed was closed. Three decisions shape it: only answers that reached the cloud store count ([D-903](../decisions.md#phase-2-requirements-september-to-november-2026)), PACHA warns her of unsaved work ([D-483](../decisions.md#phase-2-requirements-september-to-november-2026)), and an expert hands back a review batch the same way ([D-484](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Background

The following table defines each term that this page relies on, with one example:

| Term | Definition | Example |
| --- | --- | --- |
| assignment | A piece of work given to one person, such as a batch to annotate or to review. The assignment is the thing that closes. | The assignment of an annotator on «KUY26-0518-3c9e». |
| hand-back | The record with which a person returns her assignment, with a reason. PACHA writes one itself at a specialist's time limit ([D-511](../decisions.md#phase-2-requirements-september-to-november-2026)). | A hand-back with the reason «No tengo tiempo». |
| set aside | A sequence or field that she left for later, with work that is not yet an answer. | Sequences 7 and 12. |
| outbox | Where records wait, in order, on a computer until they reach the cloud store. | An answer made on another computer with no connection. |
| specialist | A person invited for hard cases, with an end date; her assignment on a review batch carries a time limit ([D-413](../decisions.md#phase-2-requirements-september-to-november-2026)). | A specialist in birds with 14 days. |

## Where the dialog opens

The following table gives each way into the dialog:

| Screen | Control | What the screen hands to the dialog |
| --- | --- | --- |
| «Anotar», on the canvas (`StartToAnnotate`) | «Devolver el lote» in the footer | Her assignment, the batch code and the sequence on the canvas with its place in the batch. |
| «Inicio», on the batch of an annotator (`Home`) | «Devolver el lote» under «Seguir anotando», once the core names the open assignment. Leaving the batch opens «Anotar». | Her assignment and the batch code, and no open sequence. |
| «Revisar», on a field of her review batch (`ReviewScreen`) | «Devolver el lote» in the footer. A field escalated to her outside any batch shows none. | Her assignment, the batch code and the field on screen until her answer is saved. |

The button «Devolver mi lote» of the screen [take a batch](take-a-batch.md) waits for task W3-LINKS (#578), which renders `HandBackDialog` for the open assignment. The component is in `window/src/renderer/screens/hand-back/`.

## The dialog calls six operations

The following table gives each operation and when the dialog calls it:

| Operation | When | Use-case step |
| --- | --- | --- |
| `get_hand_back_preview` | On opening, and at «Reintentar» | main.1, V2.1 |
| `synchronise`, then `get_exchange_status` | At «Devolver el lote», before the hand-back, so that answers that wait reach the cloud store first | V1.1 |
| `hand_back_assignment` | Once the exchange reached the cloud store. The core sends the hand-back before it answers | main.3 |
| `synchronise` | After the hand-back, to receive what reached the cloud store meanwhile | E2 |
| `get_hand_back_result` | After that exchange | main.4, V5.1 |
| `get_assignment_closing` | When the preview or the hand-back says that the assignment is closed, or the result shows that another closing came first | E1.1, E2.1 |

The core runs `hand_back_overdue_assignments` itself at a specialist's time limit, so no screen calls it (V4, [D-511](../decisions.md#phase-2-requirements-september-to-november-2026)).

The dialog exchanges before the hand-back, because a hand-back needs the cloud store (V1) and this exchange tells whether the store answers now. The exchange also sends the answers that wait, so they arrive before the hand-back and count ([D-903](../decisions.md#phase-2-requirements-september-to-november-2026)). The same exchange brings in a cancellation or a replacement that reached the cloud store earlier. The core then refuses the hand-back and writes none.

The core sends the hand-back itself before its call answers, and [takes it back](../design/synchronisation-and-membership.md#pacha-takes-back-an-act-that-never-reached-the-store) when the cloud store never received it. The dialog then says that the batch stays hers. After a hand-back that the core kept, the dialog exchanges once more, so its result also shows a closing that reached the cloud store meanwhile. A closing that arrived before the hand-back leaves the hand-back in the history, not counted (E2, [D-370](../decisions.md#records-and-trust)).

A hand-back closes the assignment only when its record reaches the cloud store and carries a time stamp. The dialog therefore says that she handed the batch back only when `get_hand_back_result` gives the state «Handed back». Until that answer, the form shows «Devolviendo el lote…» and no control leaves the dialog. When the cloud store confirms no upload or no time stamp arrives, the result still gives an open assignment, and the dialog says that the hand-back waits.

## The dialog moves through nine states

The following table gives each state, what shows and how she leaves it:

| State | What shows | Ways out |
| --- | --- | --- |
| Reading | «Buscando lo que se queda y lo que se pierde…» | «Seguir con el lote» |
| Read failed | The reason that nothing was read | «Reintentar», «Seguir con el lote» |
| Form | The boxes «Se queda» and «Se pierde», the outbox warning, the reasons and the note (main.2) | «Devolver el lote», «Seguir con el lote», the link back to the work at risk (V3) |
| No reason | The form with «Devolver siempre lleva su motivo, y «Otro motivo» su nota.» (E3) | As the form |
| Offline | «Devolver necesita la nube: el lote sigue siendo tuyo.» (V1) | «Entendido» |
| Waiting | «Tu devolución quedó guardada»: PACHA does not yet confirm that it reached the cloud store. The assignment closes when it arrives. | «Entendido», back to the screen under the dialog |
| Complete | «No hay nada que devolver; volver a anotar es cosa de la coordinación.» (E1) | «Entendido» |
| Closed | How it closed, when and why (E2, V4) | «Entendido», «Ver los lotes que puedes tomar»; both leave the batch |
| Handed back | The sequences or fields she answered, the state «Devuelta», whether the batch is on offer and the room freed (main.4, V2, V5) | «Elegir otro lote», or «Entendido» for a person who takes no batch |

A refused or unanswered hand-back keeps the form, with its reason and note, and says why. A 503 reads as the offline state only when the cloud store does not answer; the form names a trusted time or a secure store that fails. Escape, the close button and a click outside leave the assignment as it was (V3). On a closed assignment, and after a hand-back, the same controls leave the batch.

## Refinements of the Figma, each with its reason

The frames are «Devolver el lote (UC-05)» [51:2697], «Lote devuelto (UC-05 paso 4)» [545:92357], «Tu asignación ya está cerrada» [737:100828] and the cards of V1, E1 and E3 in [398:88234]. The form, the result and the closed assignment take the widths of their frames: 560, 520 and 480 px. Each change below follows [D-1117](../decisions.md#how-the-coding-runs):

| Refinement | Reason |
| --- | --- |
| The box «Se pierde» counts the sequences set aside and names only the open one by number. | `get_hand_back_preview` gives identifiers, and no read gives their place in the batch. |
| The box «Se pierde» reads «Nada» when nothing is open or set aside, and shows no link. | The frame draws no such state. |
| Both steps give the number of sequences she answered, or of fields in a review batch, which the frames call «respuestas». | `get_hand_back_result` counts every counted answer, one for each field, while step 4 of UC-05 shows the sequences she answered. |
| The states that no frame draws take the form's 560 px. | Reading, the failed read, offline, waiting and Complete have no frame of their own. |
| The waiting state is new. | The record of a hand-back may not have reached the cloud store when the dialog reads the result. |
| «Entendido» and the close button of the closed state leave the batch. | The dialog stands over the canvas of a batch that she no longer holds, where PACHA would refuse her next answer. |
| The fills and lines of the boxes «Se queda» and «Se pierde» each mix two tokens. | The Figma has no variable for #F1F8F3, #D3E9DA, #FFF4F1 and #F6D3CA. |
| «Terminarlas primero» is 24 px high around the frame's line of 16 px, and keeps the frame's 13 px bold text. | A target measures at least 24 by 24 px ([D-1106](../decisions.md#rules-of-the-code)). |
| The reason chips and the note field draw a darker border than the frame's. | A control's border reaches 3 to 1 ([D-1106](../decisions.md#rules-of-the-code)). |
| The form opens with no reason chosen. | A hand-back carries a reason that she chose, and she can give none (E3). |
| The warning adds «PACHA todavía no confirma la llegada de algunas de tus respuestas.» when the preview reports one. | The preview's `outbox_warning` tells of an answer with no arrival stamp. |
| The dialog never offers «her time ran out» as a reason. | Only PACHA gives it, at a specialist's time limit ([D-511](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A review batch has its own sentences: the experts' offer, the expert's weight and the notice to the coordinators (V2). | The frames draw only an annotation batch. |
| The result adds the room freed by the media. | Step 4 of UC-05 shows the space freed. |
| The result says that a batch is off the offer, and that a second hand-back as too hard reaches the coordinators (V5). | The frame draws only the media problem, and no read says whether the hand-back was the second. |
| The sentence on an annotation batch says «si vuelves a tomarlo» where the frame words the second take another way. | A word of the frame's sentence matches the names check ([D-1082](../decisions.md#repository-release-and-documents)). |
| The closed state says the state, the date and the reason, and names nobody. | `get_assignment_closing` gives no name. |
| The frame's sentence on a month without synchronisation is left out. | No read gives the age of the last exchange to this dialog. |
| The review footer shows «Devolver el lote». | An expert hands back a review batch through this use case ([D-484](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The labels in the result's two figures and every small line take «Neutros/tinta 2». | «Neutros/tinta 3» reaches no 4.5 to 1 ([D-1106](../decisions.md#rules-of-the-code)). |
| The button «Casos · UC-05» and the chip «Decidido el 15/10» are left out. | Both belong to the prototype. |

## What stays open

The following table gives each part of UC-05 that the dialog does not cover, and who can close it:

| Gap | Who closes it |
| --- | --- |
| Frames [734:100348], [735:100480] and [736:101065] show V4 on the homes: the coordinator's before and after the time limit, and the specialist's with the notice «Se acabó tu plazo». | The [home](home.md#refinements-of-the-figma-with-their-reasons) shows each notice with the core's text and records what it leaves out. Task [#1011](https://github.com/BioDecodingLab/pacha/issues/1011) words the notice of V4, which its scenario demands. |
| The notices of V5 to the coordinators, in [398:88234], are not the dialog's. | The [home](home.md) shows each notice with the core's text. Task [#1009](https://github.com/BioDecodingLab/pacha/issues/1009) words these notices, which its scenario demands. |
| A batch handed back for a media problem stays on offer, so the result can say so above the warning that it stays off. | Task #1009, which writes the hold of a media problem. |

## Tests

Stories show every state, and `window/e2e/hand-back.spec.ts` checks them with axe in both modes, compares them at 1440, 1024 and 640 px wide, and hands a batch back with the keyboard alone. The stories of the review screen show its footer with «Devolver el lote». A reviewer compares each screenshot with its frame before it becomes a baseline. The component tests of `HandBackDialog`, `StartToAnnotate`, `ReviewScreen`, `AnnotateSequence` and `Home` run against fake cores, and cover Escape and the other ways out.
