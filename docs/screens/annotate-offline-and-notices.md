# Annotate offline and notices: doubts, comments, waits and changes

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The [annotation screen](annotate-a-sequence.md) also handles what reaches an annotator from outside her answer. The screen tells her when her assignment changed, keeps her working without a connection, and sends a sequence with a broken photo to repair. The screen also takes her doubt on any field and her comment on the sequence (UC-02 V4, V6, V8, V19, V20, E1, E3, E4, E9, E10, E11, E13 and E15). The screen follows the Figma frames ([D-1117](../decisions.md#how-the-coding-runs)).

## Background

The following table defines each term of this page, with an example:

| Term | Definition | Example |
|---|---|---|
| assignment | One person's hold on one batch. | Nora's assignment on batch KUY26-0516-5b02. |
| notice | What the core says about an assignment that changed. | A coordinator replaced her. |
| closing notice | A notice after which the assignment takes no more answers. | Her batch was cancelled. |
| outbox | The place on her computer where answers wait for the connection. | Two answers given on a bus. |
| doubt | The text that a flag carries: her own words, or «No lo sé» when she writes none. | «Parece macho, pero la foto es oscura». |
| repair | The state of a sequence whose medium does not open, until a coordinator restores the file. | A photo that fails twice. |

## Route

The screen has no address of its own: it is the canvas under the row «Anotar» (`#/anotar`), as [annotate a sequence](annotate-a-sequence.md) says.

## Operations it calls

The following table names each operation and when the screen calls it:

| Operation | When | What the screen does with it |
|---|---|---|
| `get_assignment_notice`, `get_assignment` | When the canvas opens, at each new sequence and at each change of the notices list | Shows the notice. The core refuses the first read while nothing changed the assignment. |
| `get_answer_counts`, `get_space_freed` | With the notice of a completed assignment | Draws the tiles of her answers and writes the space freed. |
| `get_exchange_status` | At the same moments as the notice, and for a medium that the core gives no file of | Counts her as offline only after the outcome `NotConnected`. A connected computer exchanges every few minutes, so the time since the last exchange says nothing. |
| `get_outbox_summary` | At the same moments as the notice | Counts the waiting answers. Its `reminder_due` shows the reminder of an hour offline. |
| `get_media_wait` | At the same moments as the notice, once for each other assignment below, and before `get_next_sequence` in the check of her open sequence | Counts the sequences that wait for their media and the room that they need. |
| `list_open_assignments` | When the next sequence waits for its media | Offers her first other annotation batch that has sequences left and no wait. |
| `get_current_answer` | Before the notice of a freeing or of a restricted field | A saved answer keeps the open sequence hers, so the check ends there. |
| `keep_partial_answer` | Next in that check, when her fields are read, she has saved no answer and her assignment stays open | Keeps her open work on this computer, with her comment, her camera setup mark and her time on screen. |
| `get_next_sequence` | Last in that check, without changing the canvas | No sequence means that the open one is no longer hers. Another sequence means the same only while no sequence of her batch waits for its media, since the core gives first a sequence whose photos are here. |
| `list_fields_to_answer` | Again at each change of the notices list | A field that left the list became restricted, and its name goes into the notice (UC-02 E15). |
| `get_medium` | Twice for a medium that does not open | Fetches it once more. A file that is not here waits, and is not broken, when the last exchange did not connect or the core refuses the repair with `CloudStoreUnavailable` (UC-02 E3). |
| `send_sequence_to_repair` | When the second fetch or the second decoding shows a broken medium | Sends the sequence with her unsaved answers, stretches of behaviour, raised counts and accepted values, then shows the next one. Her comment and her camera setup mark do not travel, since `UnsavedWork` has no place for them. |
| `clear_proposals` | Before a blank over proposals | Removes the tracks that she drew, then saves the blank; the proposals stay recorded. A refused removal saves nothing. |
| `get_comment_preview` | At «Revisar el comentario» | Names who will read the comment. |
| `get_people_in_sequence` | Once for each sequence | Offers the camera setup mark when a person is counted. |
| `record_sequence_answers` | At each save | Carries the doubts, `comment` and `marked_camera_setup`. |

## States

The following table names each state, with its use-case flow and its frame:

| State | What the screen shows | Source |
|---|---|---|
| Doubt | The dialog «¿Qué te hace dudar?» with the fields of her batch as chips, «Todo lo que no respondiste», a sentence of her own and «Enviar a los expertos». | UC-02 V4, frame 51:2494 |
| Doubt saved | The dialog «Guardada» adds that the experts have her doubt and that opening their reply locks her answers. | UC-02 V4, [D-717](../decisions.md#phase-2-requirements-september-to-november-2026), frame 925:138747 |
| Blank saved | The dialog «Guardada» says that she answered blank, with the row «Respuesta · vacía». Over proposals, it adds that they stay recorded and that the blank sweep may look again. | UC-02 V6, frame 513:91694 |
| Person | The checkbox «Es el equipo instalando, revisando o retirando la cámara» above the note on people. | UC-02 V8, frame 47:3888 |
| Comment | A box under the note, then the dialog «¿Guardamos este comentario?» with its readers. «Listo, siguiente», «Duda» and «No hay animal» wait while the box is open, and «Quitar» removes the comment. | UC-02 V20, frame 305:39802 |
| Completed by others | «Tu asignación quedó Completada» with a seal, the tiles of her answers, the space freed and «Tomar otro lote». | UC-02 V19, frame 305:39768 |
| Replaced | Why her assignment closed, whether her answers count, how many wait in the outbox and what leaves her computer. | UC-02 E4, frame 183:17392 |
| Cancelled | The same for a cancelled batch or assignment, with the coordinator's reason. Discarded answers stay in the history and may be counted later. | UC-02 E9, frame 511:91753 |
| Freed | «La coordinadora liberó parte de tu lote». When the screen can tell that the open sequence was freed, the notice adds that her work on it is lost, and the next sequence shows, as it does after this notice over the stage of a wait. | UC-02 E10, frame 732:99938 |
| Handed back | That she handed the batch back from another computer and what she loses. A hand back on this computer shows no such notice. | UC-02 E13, frame 925:130703 |
| Restricted | «Ya no se pide un campo en tu lote», with the field's name when the screen saw the field leave, and her unsaved value goes. The open sequence stays unless the screen can tell that nothing is left to answer on it, and then the next one shows. | UC-02 E15, frame 925:131701 |
| Offline | The top bar counts the answers that wait, in the pill of [synchronisation](synchronisation.md). After an hour offline, a line under the media reminds her once, and «Ver las 6» opens «Por enviar». | UC-02 E3, frames 183:16912, 395:703 and 545:92306 |
| Waiting media | The top bar adds «12 esperan sus fotos». When the first file of the next sequence waits for the connection and she changed nothing on the sequence, the stage says why, offers her other batch and takes no answer. | UC-02 E3, frame 183:16912 |
| Waiting file | A later file that waits, or a first one after she changed something, reads «Esta foto espera la conexión.» and her marks stay. PACHA asks for it again when the canvas learns that the connection returned, at each change of the notices list while the last exchange connected, or when she moves back to it. | UC-02 E3 |
| No room | Online, the dialog says once how much room the waiting media need and how much is free or lacking. The dialog waits for the other dialogs and the guide to close. | UC-02 E11, frame 925:130196 |
| Fetching again | The stage says «La foto 2 de 3 no abre» and what PACHA does, with a band while it fetches. | UC-02 E1, frame 183:15968 |
| Sent to repair | A band names the photo or clip, says that the coordinators restore it and that her work returns with the sequence. | UC-02 E1 |

A closing notice takes the canvas and the footer acts away as soon as it arrives, so what she had not saved is lost, as UC-02 E4 says. The dialog of a closing notice ignores Escape and offers «Tomar un lote» and «Volver al inicio» when the opening screen gives them, and «Entendido» otherwise.

With nothing left to answer, the canvas asks the end question, also when a medium of the batch never arrived (UC-02 E1 and V12). A sequence that waits for its media is still the next one for the core, so the waiting stage never replaces that question.

## Refinements of the Figma

The following table names each difference from the frames and its reason:

| Refinement | Reason |
|---|---|
| «Por enviar» gives the number of waiting answers and no list of them. | `get_outbox_summary` gives a number and a duration only. |
| The dialog of the media that do not fit has no button «Liberar espacio». | No screen or operation frees room yet. |
| The notices name «la coordinadora» or «una coordinadora» and no person or computer. | The notice of the core holds neither. |
| The notices of a replacement, a hand back and a completion by others give no count of sequences, and only the last one shows her answers. | The notice of the core holds no count. |
| The notice of a restricted field names no coordinator and no removed value, and names no field when only the core told of it. | The notice of the core names neither, and UC-02 E15 asks PACHA to tell her. |
| The notices add sentences on discarded answers, on answers that arrive late and on what she loses. | UC-02 E4, E9, E13 and V19 ask PACHA to say them. |
| The sentence on lost work of a freeing shows only when her open sequence was freed. | UC-02 E10 keeps the work on a sequence that stays in her batch. |
| The empty stage of the waiting media adds «Volver a intentarlo». | The canvas learns of the return of the connection only at a new sequence or at a change of the notices list, so she needs a way to read again. |
| A file that waits reads «Esta foto espera la conexión.» or «Este video espera la conexión.». | No frame draws such a file, and UC-02 E3 asks PACHA to say that the photos wait for the connection. |
| The stage of the wait shows only while she changed nothing on the sequence. | The frame draws no marks of hers, and UC-02 E3 keeps the sequence in her batch with her work. |
| «Todo» of frame 51:2494 reads «Todo lo que no respondiste». | The choice flags only the fields without an answer, and the longer words say so (UC-02 V4). |
| «Enviar a los expertos» saves at once when no field is missing, and only marks the doubts otherwise. | A save with a missing field would be refused (UC-02 E8). |
| The reminder to review an open comment stands under its box. | The frame draws no state with an unreviewed comment, and an unsent comment must not be lost by accident. |
| The band after a repair names the photo or clip. | No frame draws the canvas after a repair, and UC-02 E1 asks PACHA to tell her. |
| A freed assignment that stays open has «Entendido» and keeps the canvas, also with no sequence left. | The frame draws only the case where nothing is left. An open assignment may still wait for her to end the batch (UC-02 V12 and E10). |

## What stays open

The following points stay open until a later task or a decision of the planner closes them ([D-1114](../decisions.md#how-the-coding-runs)):

- The running core answers 501 to a blank and to `marked_camera_setup` until issue #1029 records both, so both end in the band «Esta parte de PACHA todavía no está construida.». Before a blank over proposals, `clear_proposals` removes the tracks that she drew, so they are gone although the core then refuses the blank.
- The notice of a freeing or of a restricted field shows again when she opens the canvas later, since no operation records that she saw it. The reminder of an hour offline and the question on room show again too.
- Ending her own batch and a completion by others share one core state. The screen tells them apart only while it stays open.
- A notice carries no identifier. A second freeing with the same reason therefore opens no new dialog while the screen stays open.
- No query of the catalog says whether her batch still holds a sequence. While a sequence of her batch waits for its media, another next sequence proves nothing, so the screen claims no loss and keeps the open one. A batch with a lost or erased file always counts a waiting sequence.
- A freed sequence that the screen keeps for that reason refuses her save with «La coordinación sacó esta secuencia de tu lote.», and she goes on after she leaves the canvas and opens it again. A restriction that leaves her nothing to answer keeps the sequence too.
- A sequence in repair, or one that others completed, counts as no longer hers.
- The core names the notices list only when it writes a notice or a read mark, such as the notice of a replacement or of a cancellation. A completion by others, her own hand back on another computer, a freeing, a restricted field, the return of the connection and the end of a wait write none. The canvas learns of them only when it opens, at each new sequence, at the next change of the notices list or after «Volver a intentarlo».
