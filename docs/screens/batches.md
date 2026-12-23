# Cut sequences into batches: a sentence, a proposal, one acceptance

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

A coordinator builds a sentence that says which sequences she wants in batches.
PACHA proposes the batches, she adjusts them, and one button creates them
([UC-06](../use-cases/UC-06.md)). The screen covers the main flow, the variants
V1, V4 and V7, and the exceptions E1 to E6 of the use case. The screen also words
the sentence of V3, the prioritised set, which the core does not cut yet.

The screen cannot start against today's core. The core has not built
`list_observation_fields`, which gives the names of the fields, so the page
«Partir en lotes» shows that reason and a retry button.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| batch | A group of sequences that one person annotates or reviews together. | «Lote 1» holds 40 sequences of card `RIV03_R1`. |
| sentence | The request of the partition, built from menus. | «Quiero lotes de Monitoreo 2025 en RIV03 y RIV04 de cualquier periodo, por tarjeta de 40 secuencias». |
| level | The part of the data that a sentence names: a survey, some stations or some deployments. | The stations `RIV03` and `RIV04`. |
| reservation | The lock that keeps a whole level for one coordinator while she partitions ([D-535](../decisions.md#phase-2-requirements-september-to-november-2026)). | «RIV03 y RIV04 quedan reservadas para ti … quedan 9:12». |
| heartbeat | The call that marks the reservation alive. A reservation with no mark lapses after 10 minutes ([D-904](../decisions.md#phase-2-requirements-september-to-november-2026)). | Every 5 seconds the screen calls `lock_partition` with the same identifier. |
| blind batch | A batch whose annotators see no proposal of the models. | «Lote 3» shows «Ocultas» in the column «Propuestas». |
| difficulty class | «Fácil», «Media» or «Difícil», each one third of the difficulty scale ([D-328](../decisions.md#phase-2-requirements-september-to-november-2026)). | A difficulty of 0.8 reads «Difícil». |

## Where the screen lives

The row «Lotes» of the sidebar, in the group «Coordinar», opens `#/lotes`. The
page first says how many batches wait, or that no batch exists yet. The button
«Partir en lotes» opens the sentence, and the breadcrumb then reads «Coordinar,
Lotes, Partir en lotes».

The following table lists what the screen shows in each state:

| State | What the screen shows |
| --- | --- |
| loading, no member or core unavailable | A skeleton of the table, a request to sign in, or a message with a retry button. |
| no batch yet | An explanation with the buttons «Partir en lotes» and «Importar una tarjeta». |
| open batches | The number of batches that wait, and the button «Partir en lotes». |
| sentence | The menus, the filters, the fields to ask and the panel «Entran», which counts what enters and what stays out. |
| proposal | The table of batches, the reservation with its countdown, and the buttons «Abandonar» and «Aceptar la partición». |
| sequences held elsewhere (E2) | A dialog that names the open batches that hold them. |
| move or split (V1) | A dialog that lists the sequences of the marked batch, narrowed by day or night, or by camera when the batch has two. A move across dates asks for a second confirmation. |
| level taken (E3) | A banner that names the other coordinator, the level that coordinator asked for, the shared levels and the hour, beside the counts in «Entran». The banner offers «Pedir solo …» for the deployments that stay free, and «Esperar». |
| nothing can enter (E1) | A card «Ninguna secuencia entra» beside the count of each cause, with «Quitar los filtros» when a filter is set. The screen reserves no level. |
| size out of range (E4) | The size menu in red, the count with «corrige el tamaño» and a card that asks to correct it. The screen reserves no level. |
| lapsed reservation (E6) | A banner that says that nothing changed, or what changed in the new proposal. When another coordinator took the level, the banner names that coordinator and offers «Esperar» and «Cambiar el alcance», which opens the menu of the levels. |
| created | A table with each figure of UC-06 main.4, and a note when an acceptance counted no batch. «Ver lo que falta» lists the waiting sequences of each field and who holds the batch. |

## How the screen keeps the reservation

The screen asks for the reservation as soon as the sentence is whole, and then
for the proposal. A change of level releases the old reservation before the
screen takes a new one, while a change of size or of fields keeps it. The screen
releases the reservation when the coordinator leaves the page and when nothing
can enter (E1). A size above what the level holds reserves nothing, and
`get_batch_size_range` gives the range that fits (E4).

A level where nothing can enter offers no field, so no proposal exists. The
screen then reads the counts from `list_left_out_groups`, as it does for a size
out of range. The counts do not depend on the size, so the screen asks for them
with the smallest size, 1.

A reservation lapses when 10 minutes pass with no mark, for example while the
computer sleeps ([D-904](../decisions.md#phase-2-requirements-september-to-november-2026)).
The screen then creates no batch, takes a new reservation and proposes again. The
screen says that nothing changed, or how the sequences and batches differ from the
first proposal. The screen does not apply her changes again, since they name
batches of the old proposal, and the banner says that they are lost.

The screen keeps the old proposal until a new one arrives, so the banner also
says what changed after «Esperar». The title of the banner claims only what
happened, as the following table shows:

| How the coordinator lost the old proposal | Title of the banner |
| --- | --- |
| The reservation lapsed, and the screen saw no other coordinator on the level. | «Tu reserva venció, pero nadie tocó» and the level, or «Tu reserva venció y la propuesta cambió». |
| The reservation lapsed, and another coordinator held the level. | «Tu reserva venció y la propuesta es la misma», or «Tu reserva venció y la propuesta cambió». |
| Another coordinator held the level while the reservation was alive (main.2 of UC-06). | «Otra coordinadora tuvo reservada parte de lo que pides». |

When nothing can enter any more, the banner says that the screen reserved
nothing. A banner about the old proposal leaves when another coordinator takes
the level. The banner of a lapse then stays only when the core cannot say who
holds the level. A new proposal closes the move dialog, because the core numbers
the batches again.

The calls run one after another, so an older sentence never releases the
reservation of a newer one. Each change of the proposal starts from the result of
the change before it, and the acceptance sends that result. A change or an
acceptance that waits while the sentence changes is dropped.

## Operations the screen calls

The following table groups the operations by what the screen does with them:

| Act | Operations |
| --- | --- |
| fill the menus | `list_surveys`, `list_deployments`, `list_cameras`, `list_observation_fields`, `list_askable_fields`, `get_last_batch_size`, `get_batch_size_range`, `get_latest_prioritised_set`, `get_people_listing` |
| reserve and propose | `lock_partition`, `list_scope_locks`, `get_lock_conflict`, `get_partition_proposal`, `list_left_out_groups`, `get_held_sequences`, `list_unverified_sequences` |
| adjust | `get_adjusted_proposal`, `get_sequence_listing` |
| accept or leave | `accept_partition`, `get_partition_result`, `list_created_batches`, `abandon_partition` |
| show what still waits | `list_waiting_sequences`, `get_sequence_listing` |
| count the waiting batches | `list_batches_to_distribute` |

## Refinements of the Figma

The screen follows the frames 52:3183, 136:13449, 143:14309, 61:5977 and
603:92891, and the case screens 237:23356 (E1), 237:23659 (E3), 237:23962 (E4),
925:142754 and 925:143103 (E6). The sentence of V3 takes its words from frame
237:22447, whose whole screen has no baseline because the core cuts no prioritised
set yet. Each row below differs from these frames, for the reason it gives
([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| The screen proposes once the sentence is whole. | The frames draw no button that asks for the proposal. |
| «Volver a intentar» follows a failed call, and a lock that the core cannot describe. | The frames draw neither state. |
| When more than three deployments stay free, the banner of E3 names two and counts the rest. The sentence does the same with more than three chosen codes. | The frame draws one free deployment, and a survey can hold dozens. |
| The panel «Entran» of E3 and of E6 with the level taken counts no batches. | Only a proposal says how many batches the core would cut, and a level that another coordinator holds has none. |
| The footer of those two cases has no line on unverified sequences. | The screen reads those sequences along with a proposal, which these cases lack. |
| The banner of E6 says when nothing can enter any more, and claims no reservation then. | The frames draw no empty proposal after a lapse. |
| The move dialog drops the tabs of day and night when the core cannot list either. | The frame draws no failed read. |
| Below 1024 px the box that marks every batch stands above the cards. | The frames draw no narrow layout, and the cards have no header row ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The dialogs and code labels of the case screens are absent. | Those parts explain the prototype to its reader. |
| The banner of E3 names the levels that both requests share. | UC-06 E3.1 asks for them, and two requests may share only part of each. |
| The line under the sentence also names what the other coordinator asked for. | UC-06 E3.1 asks for it wherever the lock is named. |
| «Esperar» asks for the reservation again. | The frame does not say what follows the button. |
| The banner of E6 adds that her changes are lost when she had made any. | The frames draw no changed proposal. |
| The page of the created batches has its own table and «Ver lo que falta». | No frame draws this page, and UC-06 main.4 lists what it shows. |
| The sentence words a period by its days or years when whole months of one year do not. | The frame draws whole months only. |
| A line under the fields says why a restricted field cannot be asked. | The frame gives the reason behind a help icon, which this screen lacks (UC-06 main.1). |
| Each batch reads «pide» and its fields under its name. | Batches may ask different fields, and only those with the same fields merge ([D-513](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| «Marca al menos un campo.» and «Marca un lote para cambiarlo» say what to do next. | The frames draw neither the sentence with no field nor the table with no batch marked. |
| «De revisión» is disabled, with a line that says why. | This screen does not cut review batches yet (flow V5). |
| The move dialog shows no difficulty of each sequence. | No operation gives the difficulty of one sequence. |
| The panel «Entran» has no line on sequences that enter for one field only, and the difficulty words give no share of videos. | No operation gives either number. |
| The frame's help icons are absent. | In the Figma each icon holds a tip with its own text, and this screen has no tips yet. The tip on confidence, which names the method, is therefore missing too. |
| The dialog of E2 has no «Ver ese lote». | PACHA has no page of one batch yet. |
| A footer lists the sequences with a medium that is unverified or unreadable. | E5 covers both cases, and the coordinator needs the codes to repair the media. |
| The buttons of the marked batch have a darker border than the frame draws. | A control border needs a contrast of 3:1 ([D-1106](../decisions.md#rules-of-the-code)). |
| The loading text says «organización» where the frame names one. | The software names no organisation ([D-1082](../decisions.md#repository-release-and-documents)). |

## What the core does not do yet

The following points stay open, and each one is reopenable ([D-1114](../decisions.md#how-the-coding-runs)):

- The core cuts no prioritised set. The screen offers the set only when
  `get_latest_prioritised_set` answers, which today it does for experts only.
- The core has not built `list_observation_fields` yet, so the screen cannot
  name the fields to ask.
- The core applies no filter by species or type, by field state or by
  difficulty. The screen then shows the core's refusal in plain words.
- `list_askable_fields` answers `Restricted` both for a restricted field and for
  a field kept to the coordinators. The screen disables both, so a coordinator
  cannot ask the second in a batch of its own, which UC-06 main.1 and
  [D-1021](../decisions.md#phase-2-requirements-september-to-november-2026) allow.
- The page «Lotes» shows only a count of the open batches, and a page with only
  complete batches reads «Todavía no hay lotes». The list of batches and their
  figures belongs to issue #263 (frame 52:2737).
