# Annotate a sequence: the canvas shows the next sequence of a batch

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The annotation canvas shows the next sequence of an annotator's batch, one photo or clip at a time, as step 2 of UC-02 describes. The screen draws the line above the media, two view tools, the controls and the fixed footer, and it hands the batch's progress to the top bar. It reads three operations and changes nothing in PACHA, because every tool changes only the view. The window shows each medium from the bytes that `get_medium` returns, so Electron serves no folder of the computer ([D-1049](../decisions.md#technology-of-the-modules)). The screen follows Figma frames 46:841, 47:2461, 368:43576, 395:689, 395:698, 462:939 and 379:78662, with the refinements listed below ([D-1117](../decisions.md#how-the-coding-runs)).

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| sequence | The photos and clips that one camera took of one passage, grouped at import; the unit that an annotator answers. | Three photos and a clip of station KUY03, taken from 14:11:12 to 14:11:15. |
| assignment | One person's hold on one batch, which the screen receives from the screen that opens it. | Nora's assignment on batch KUY26-0516-5b02. |
| blob: address | An address that the page makes for bytes it holds in memory, which no other page and no file can reach. | `blob:…/3f2a`, the first photo, freed when she moves to the second. |
| base64url | The text form of bytes in RFC 4648, section 5, which JSON can carry. | The first three bytes of a JPEG, `FF D8 FF`, travel as `_9j_`. |
| level stretch | A view filter that maps a photo's 2nd percentile of luminance to black and its 98th to white. | A night photo whose points lie between 0.10 and 0.40 spreads from 0 to 1. |

## Route and how the screen opens

The canvas has no address and no sidebar row of its own: `StartToAnnotate` shows it under the row «Anotar» (`#/anotar`) once the person presses «Empezar a anotar» on her new assignment or «Ir a mi lote» in the dialog of E1 (see [take a batch](take-a-batch.md)). That component gives the canvas the annotator, her assignment and, when the core knows them, the batch's code and size, and it moves the focus to the canvas. The component stories of the canvas replace the row with the canvas alone to show it in the frame.

## Operations and states

The screen calls the following operations of the local API:

| Operation | When | What the screen does with the answer |
| --- | --- | --- |
| `get_next_sequence` | At the start, and at «Volver a intentarlo» | Shows the sequence, or «No te quedan secuencias por responder en este lote.» when the answer is empty. |
| `count_sequences_left` | Each time a sequence shows | Writes «106 por responder» and, with the batch's size, «Secuencia 15 de 120» and the 20 paws. The count includes the sequence on the canvas, so 106 left of 120 means 14 behind her. |
| `get_medium` | Each time a photo or the clip shows | Decodes the base64url content into a blob: address and frees it when the medium leaves the stage. |

The following table lists the canvas's states, each with a story and a journey:

| State | What shows | Flow |
| --- | --- | --- |
| Sequence | The first photo, its line, the tools, the controls, the progress and the footer. | UC-02 step 2 |
| Brightness | The third photo with the card «Brillo y contraste» open. | UC-02 step 2 |
| Clip | The clip in the window's player, with play, pause and speed. | UC-02 step 2 |
| Does not open | «Esta foto no se abre.» in the photo's place, when `opens` is false or the page cannot decode it. | UC-02 E1, step 1 |
| In the bin, erased | «Esta foto está en la Papelera.» or the mark «borrado»; the screen never asks for the file. | UC-02 E14 |
| Nothing left | The batch has no sequence left for her; the end question comes with V12. | UC-02 V12 |
| Core unavailable | The cause, and «Volver a intentarlo». | |

The canvas covers step 1 of E1 only, since `get_medium` fetches the file again. Step 2, which sends the sequence to repair with `send_sequence_to_repair` and shows the next one, comes with issue #266, «annotate offline, with doubts, comments and notices».

## The top bar shows where she is in her batch

The screen hands the frame its levels through `useScreenBar`, as frame 395:689 draws the variant «Tipo=Anotación». From 1024 px the crumbs read «Anotar › Lote KUY26-0516-5b02 › Secuencia 15 de 120», with the 20 paws and «106 por responder» after them. Below 1024 px the bar names «Secuencia 15 de 120» with «106 por responder» beneath it.

## How the view tools work

Each tool changes only what she sees; the stored media stay as the camera took them. The following table names each method:

| Tool | Method | Key |
| --- | --- | --- |
| Zoom «−», «+», «Ajustar» | Steps of 100, 125, 150, 200, 300 and 400 % of the fitted view; the stage scrolls past 100 %. | |
| Lupa | A circle of 188 px shows the point under the pointer at 2.5 times; photos only. | Z |
| Brillo, Contraste | CSS filters from −50 to +50; +24 multiplies the brightness by 1.24. | C opens the card |
| Igualar las fotos de noche | The level stretch, measured on a sample of 64 by 64 points of the shown medium. | |
| Velocidad | A clip plays at 0,25× to 4×, and every clip she opens keeps her speed. | |

Each tool of the rail says what it is for in a tooltip, which opens on keyboard focus and on hover. The footer shows each act only when the opening screen gives its handler: «Listo, siguiente» (A), «Duda» (D), «No hay animal» (B), «Luego» and «Devolver el lote». Task W5 gives the first four, and the hand-back task gives the last.

The letter keys Z, C, A, D and B work only while the focus sits inside the screen, and a click anywhere on the screen puts it there. A letter pressed in the sidebar or the top bar therefore does nothing, as WCAG 2.2 criterion 2.1.4 asks of a shortcut of one letter ([D-1106](../decisions.md#rules-of-the-code)). A letter typed in a text field stays text.

## Refinements of the Figma

The following refinements keep the design system, and Claude reconciles the Figma with them at the end ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| «Secuencia 15 de 120» stands beside «106 por responder»; frame 46:841 writes «Secuencia 14 de 120». | The contract of `count_sequences_left` counts the sequence on the canvas among those left, so the frame's two numbers disagree by one. |
| The sidebar keeps its full width at 1440 px; frame 46:841 folds it to a rail. | [D-403](../decisions.md#phase-2-requirements-september-to-november-2026) shows the full sidebar from 1440 px. |
| The line names the height band, «3 000 a 3 500 m», in place of the habitat and the exact height. | Step 2 of UC-02 shows the height in a band of 500 m, and `get_next_sequence` carries no habitat. |
| The rail holds the magnifier and the brightness card only; the zoom slider and the box and track tools stay out. | Each other tool comes with the flow that uses it, and the header's zoom is the one control of the zoom. |
| «unos 45 min», «UC-02 · 35 casos» and «Guía · 2 min» stay out. | No operation gives a time estimate; the other two belong to the first-time guide and to the prototype's notes. |
| Zoom chips and controls carry a line of «Lienzo de anotación/marca». | A control's edge needs 3:1 against the canvas ([D-1106](../decisions.md#rules-of-the-code)). |
| A paragraph under «Igualar las fotos de noche» states its method. | The frame lacks it, and step 2 of UC-02 asks each tool to say what it is for and when to use it. |
| The play button is disabled on a photo; frames 46:841 and 462:939 draw it active on «Foto 1 de 3 · 1×». | UC-02 V9 plays clips only, and a button that does nothing on a photo is easy to use wrongly. |
| The controls sit at the foot of the column, right under the stage. | The frame puts the timeline of the tracks under them, which comes with issue #267, «draw boxes and shape tracks», so the stage takes its height. |
| «Salto 1 s», the jump by a chosen time of UC-02 V9, stays out, with the frame back and forward. | The jump belongs to the clip's timeline, which issue #267 builds. |

## Why the medium travels as base64url

JSON has no type for bytes, and the local API wrote them as UTF-8 text, which fails on the first byte of every JPEG. `MediaFile` therefore writes its content as base64url, and the window decodes it. A clip of 50 MB travels as about 67 MB of text; a later task may stream large clips if the measured time asks for it.
