# Giving batches to people

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

A coordinator gives the batches of the page «Lotes» to people, replaces or
cancels a person's assignment, discards a person's answers and sets the days
of the notice ([UC-07](../use-cases/UC-07.md)). She chooses batches in the
column «Elegir», names people in the dialog «Asignar personas», and reads who
gets each batch before she confirms ([D-540](../decisions.md#phase-2-requirements-september-to-november-2026)).
The menu of a row holds the assignments of one batch. PACHA proposes no
distribution, so no person starts checked.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| assignment | A piece of work given to one person, such as one batch to annotate. The assignment is the thing that closes. | Pilar Rivas holds an assignment on the batch `MON25-1002-0001`. |
| naming | The batch and the people she names on it, which the confirmation sends. | `MON25-1002-0003` for Teo Lara. |
| review batch | A batch of doubtful fields that experts or a specialist answer. | A batch of 30 flagged fields. |
| specialist | A person invited for hard cases, with an end date and a time limit. | Sara Soto, three days for each review batch. |
| held off the offer | A batch that a hand-back for a media problem took off the list of batches to take. | The videos of the batch do not open. |
| days of the notice | The days an assignment may stay without an answer before PACHA tells the coordinators. | 14 days by default. |

## Where the screen lives

The screen has no route and no sidebar row of its own: its dialogs open from
the page «Lotes» at `#/lotes` ([Batches](batches.md)). The list carries a
column «Elegir», the button «Asignar personas» as the one primary action, and
the button «Aviso sin respuesta» among the filters. «Partir en lotes» is a
secondary button, and the menu of each row ends with «Personas y respuestas».
A dialog that closes gives the keyboard focus back to the control that opened
it ([D-1106](../decisions.md#rules-of-the-code)).

«Lotes» lists only batches with open fields. For an assignment on any other
batch, a coordinator therefore starts from the report on assignments
([UC-42](../use-cases/UC-42.md) V2). The screen of that report does not exist
yet.

## What each flow does

The following table names what the screen does in each flow of the use case:

| Flow | What the screen does |
| --- | --- |
| Main, step 1 | The column «Elegir» chooses the batches, and a complete batch takes nobody. A batch that a search or a filter hides stays chosen, as the count under the table shows. |
| Main, step 2 | Each chosen batch shows the answers it lacks, the minutes that the whole batch takes, how many more people it admits and who holds it, with the state of each assignment. The batch offers the people of its kind, each with roles, open load and specialty, and a specialist also with the end of access and the time limit. |
| Main, step 3 | «Antes de confirmar» says who gets each batch, how many assignments it gains and whether it stays on the offer, and it leaves out a person whom the core refuses. «Asignar» stays off until the core has checked the names, and a lack of room is a warning that never blocks. |
| Main, step 4 | The dialog lists the assignments issued, each with its batch, person and sequences, and says so when the core does not list one yet. Only the batches given out then leave the choice, and «Abandonar» keeps it whole. |
| V1 | «Reemplazar» asks for a successor among the people who do not work the batch and warns when the person answered within the days of the notice. The act sends the reason with the fields to discard. |
| V2 | «Cancelar la asignación» sends the reason and the fields to discard. Every field stays unless she drops it. |
| V3 | A review batch counts its fields by the agreeing answers they need, and warns when the people named cannot make every field Final ([D-505](../decisions.md#phase-2-requirements-september-to-november-2026)), adding how many will wait on «necesita otro experto o un especialista» ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026)). The dialog also counts the fields already Final for the people named, and «Asignar» waits while a specialist's time limit is no whole number of days from 1. |
| V4 | «Abandonar» and the close button send nothing. |
| V5 | Each Complete assignment in the list of a batch carries «Descartar las respuestas», except an escalation, whose fields no batch asks. «Descartar sus respuestas» stays off until a field is dropped, and «Conservarlas» sends nothing. |
| V6 | The row of the list and the assignments of a batch name each person without an answer and the date. A band above the list names the longest silence and opens the replacement ([Batches](batches.md)). |
| V7 | The dialog of the notice takes a whole number from 1 and saves it for the organisation. |
| V8 | The row of the list and the dialogs say how many fields stay open after everyone answered. |
| V9 | The row of the list and the dialogs mark a batch held off, with the person and their note. «Volver a ofrecer el lote» releases it. |
| E1 | The batch whose kind nobody can take says that nobody can be assigned, and batches of the other kind keep their people. V1 says it too when it looks for a successor. |
| E2, E3, E6 and E7 | The reason of each refusal stands under the person, and E7 names those who work the batch. «Asignar» stays off until she unchecks that person. |
| E4 | The review batch leaves the distribution, and the dialog says that nothing is left to review. |
| E5 | The batch leaves the distribution with its reason. A batch being changed names the coordinator and the hour, and a deleted batch gives the day. |
| E8 | The assignments of a batch name each computer that lacks room, with the sequences that wait, the room needed and the room free. |
| E9 | A value under 1 or not whole stays in the dialog and reaches no operation. |

The dialogs of V1, V2 and V5 compare the person's answers with the others',
field by field, with a bar for the person's share and a mark for the others'.
PACHA suggests keeping or discarding, or says that it cannot judge yet, and
the coordinator decides ([D-549](../decisions.md#phase-2-requirements-september-to-november-2026), [D-967](../decisions.md#phase-2-requirements-september-to-november-2026)).
After an act, the assignments of the batch say that PACHA saved the decision,
which counts once its record arrives
([D-370](../decisions.md#records-and-trust)). A discard leaves the assignment
Completada, and the discarded answers then stop counting. Once none of the
answers counts, the row stays, and the dialog of the discard says so.

When the core shows fewer answers than the person gave, the dialog says so. In a
review batch a coordinator opens a field, whether she holds the batch or not.
The dialog offers no field that is already Final or whose answer shows. In an
annotation batch that she holds, she opens a waiting sequence, and a warning
comes first ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Operations the screen calls

The screen calls the following operations of the catalog:

| Group | Operations |
| --- | --- |
| Band of a silent assignment | `list_open_assignments` |
| Distribution | `list_assignable_people`, `list_batch_needs`, `list_batch_field_needs`, `list_excluded_batches`, `list_batches_with_open_fields`, `list_open_assignments`, `get_people_listing`, `list_refused_people`, `list_room_warnings`, `list_finality_warnings`, `assign_batch`, `list_issued_assignments` |
| Assignments of a batch | `get_batch_to_distribute`, `list_open_assignments`, `list_assignments`, `list_batches_with_open_fields`, `list_media_shortfalls`, `get_people_listing`, `release_batch` |
| Acts on a person | `get_answer_summary`, `list_person_answers`, `get_last_answer`, `list_observation_fields`, `list_assignable_people`, `list_refused_people`, `list_waiting_sequences`, `list_batch_field_needs`, `open_sequence_answers`, `open_field_answers`, `reassign_assignment`, `cancel_assignment`, `discard_assignment_answers` |
| Days of the notice | `set_assignment_idle_days` |

The list of batches itself comes from `list_batches_to_distribute`, whose
silent assignments the rows and the band name, so the screen calls no
`list_silent_assignments`.

## Refinements of the Figma

The screen follows the frames 739:100936, 739:101463, 740:101253 and
740:101773 for the assignment, which carry the review of the use case. Frames
61:6006, 61:6129, 563:92835 and 563:92883 give the other dialogs. Frame
52:3527, an earlier page of the same flow, is superseded by the frames of
that review. Each row below differs from the frames, for the reason it gives
([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| A person card shows the number of open batches, without their codes. | `list_assignable_people` returns a count. |
| The comparison of a field shows the shares without the counts, such as «15 de 17». | `get_answer_summary` returns shares only. |
| No link «Ver su acuerdo en este lote» and no link to a sequence. | The screens of UC-09 and UC-52 do not exist yet. |
| The field of the days starts empty. | No operation reads the days in force. |
| Each batch gives its minutes «en total», where frame 740:101773 reads «por persona». | The figure is the answers still needed times the median time per answer, so it is the time of the whole batch. |
| An annotation batch whose sequences come from several cards or stations reads «Varias tarjetas» in its heading. A review batch reads its species group there, or its survey when it has none. | The core gives no single card or station for a batch from several, and a review batch is cut by species group or survey. |
| The badge «Nivel: el lote entero» stands under the description. | The description of the shared dialog holds text only, while the frames put the badge on its line. |
| A time limit that is not a whole number of days from 1 shows a message under its field and keeps «Asignar» off. | No frame draws this state, and the assignment would otherwise take the usual limit without a word. |
| The answers lists, also «Las primeras que no coinciden», show each value without the station, date or field, and open no sequence. | `list_person_answers` gives identifiers that no operation names. |
| The column «Elegir» takes width from the column of the code. | The list kept the other widths of frame 52:2737. |
| The assignments of one batch have a dialog of their own, with a row for each Complete assignment. | No frame draws the assignments of one batch inside «Lotes». Frame 52:3857 «Seguimiento del trabajo» draws the menu of a report row, with the replacement and the cancellation, on the page of [UC-42](../use-cases/UC-42.md). |
| Once none of the answers counts, the dialog of the discard says so, keeps «Descartar sus respuestas» off and offers «Volver». | No frame draws this state, and «Conservarlas» would have nothing to keep. |
| No screen text carries a decision code or a mark «Decidido el». | The frames carry them as notes of the review, and a coordinator cannot read a code. |
| The warning about doubtful fields counts them without their species and says «Con estas personas». | No operation names the species of a field. |
| The description of a replacement gives the day of the last answer without the days since then. | The window takes no date from the computer's clock. |
| A recent answer shows a warning band in the replacement. | V1 of the use case asks for the warning, and frame 61:6129 draws none. |
| «Antes de confirmar» names the offer «de revisión» or «de anotación». | The words hold for specialists and for people of any gender. |
| The notes say «quien coordina» and «persona que coordine» where the frames say «coordinadora». | The words hold for people of any gender. |
| «Conservarlas» reads the same in the replacement and in the cancellation. | One term keeps one meaning. |
| Inactive people are not listed, although frame 740:101773 draws one greyed out. | `list_assignable_people` returns active people only. |
| A refused person shows the reason inside the card, without the separate dialog of frame 61:6110. | Frame 740:101773, of the later review of the use case, draws it so. |
| After an act, a band says that PACHA saved the decision. | No frame draws the wait for the record ([D-370](../decisions.md#records-and-trust)). |
| The dialog does not say how many answers a sequence has on a field, or whether they agree. The buttons number the waiting sequences. | No operation gives a coordinator these counts before she opens them ([D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)). |

## What the core does not do yet

The following table names each limit that comes from a missing operation:

| Limit | What is missing |
| --- | --- |
| A coordinator who is also an expert and does not hold an annotation batch cannot open a hidden field. | No operation lists the field identifiers of an annotation batch, which `open_field_answers` needs. |
| The warnings of V3 count every holder as a person who can still agree, also one who has answered the field. A warning can then be missing. | No operation says which fields a holder has answered. |
