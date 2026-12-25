# Following the work: the report on assignments

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

A coordinator uses «Seguimiento del trabajo» to see who holds each batch, how
far each person has come and what happened to each batch
([UC-42](../use-cases/UC-42.md)). The screen lists the assignments by batch or
by person and starts the replacement, the cancellation or the discard of
[UC-07](../use-cases/UC-07.md) from a row. It records nothing by itself and saves no file,
because the list carries people's names ([D-857](../decisions.md#phase-2-requirements-september-to-november-2026)).
The screen covers the main flow, the variant V2 and the exceptions E1 and E2.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| assignment | A piece of work given to one person: a batch, or the fields that an expert escalates. | A batch of 88 sequences given to an annotator. |
| history | The hand-backs, replaced people and escalations of a batch. The report lists them whatever state or period she asked for. | «Noa Vidal (anotador) devolvió este lote el 1 oct». |
| days of the notice | The days an assignment may stay without an answer before PACHA marks it, 14 by default ([D-519](../decisions.md#phase-2-requirements-september-to-november-2026)). | A row reads «sin respuesta, desde el 6 oct». |
| time limit | The days a specialist has for an assignment ([D-270](../decisions.md#phase-2-requirements-september-to-november-2026)). | «le quedan 4 días de su tiempo límite». |

## Where the screen lives

The button «Seguimiento del trabajo» of the page «Lotes» opens `#/seguimiento`.
The sidebar has no row for it, so it keeps «Lotes» marked, and the breadcrumb
reads «Coordinar, Lotes, Seguimiento del trabajo». The screen follows the frames
`52:3857`, `934:152601` and `398:88267` of the Figma
([D-1117](../decisions.md#how-the-coding-runs)).

## Operations the screen calls

The following table lists the operations and the reason for each one:

| Operation | Why the screen calls it |
| --- | --- |
| `list_assignments` | The rows, with the filter she chose. A second call without filters fills the menus and the band. |
| `list_batch_histories` | The history under each batch, only when she reads by batch. |
| `get_people_listing` | The role under each person's name. |
| `get_last_synchronisation` | Tells whether the computer works offline (E2). |
| `get_last_synchronisation_time` | The moment the offline warning names (E2). |
| `get_batch_change_result` | The batch that a dialog of UC-07 needs. |
| `set_assignment_idle_days` | The dialog of the days of the notice. |

The dialogs that replace, cancel and discard are those of
[Giving batches to people](assign-batches.md), with their own operations.

## The states of the screen

The following table lists what the screen shows in each state:

| State | What the screen shows |
| --- | --- |
| report (main) | The band of the longest silence, the filters and ten lines a page. Each row shows the batch, the person, the kind, the state, the progress, who issued it and when, and the last answer. |
| filters | The person menu names each person with their role. The period menu offers each month back to the oldest assignment. |
| time limit | A specialist's row says the days left while some are left. Once the limit ran out, it says «se acabó su plazo» alone. |
| progress | Sequences for an annotation batch, doubts for a review batch and fields for an escalation. |
| row menu (V2) | A working assignment offers to replace or cancel, a Complete one to discard, and each menu ends with «Ver el lote». A closed assignment has no menu. |
| dialog (V2) | The dialog of UC-07 opens over the report, and nothing changes until she confirms. Closing it gives the focus back to the row's button. |
| empty list (E1) | The column names, «Ninguna fila coincide con lo que pediste.» under the filter icon and the foot «0 filas». The band of the silence stays. |
| offline (E2) | A warning with the hour, or the day and hour, of the last exchange. A computer that never synchronised says so. |
| loading, failed, signed out | A line of loading, the failure with «Reintentar», or a request to sign in. |

## Refinements of the Figma

The frames lack a state or ask for data that no operation gives, so the screen
differs as the following table says ([D-1117](../decisions.md#how-the-coding-runs)):

| Difference | Reason |
| --- | --- |
| «Por lote» and «Por persona» sit beside the search. | UC-42 asks to read by batch or by person, and the frames draw no control for it. |
| Each filter keeps one value and names it once chosen, as frame `934:152601` draws. | The filter of the core takes one value of each kind. |
| The button reads «Aviso sin respuesta», and the chip and the band name no number of days. | No operation returns the days of the notice of the organisation. |
| The batch column reads «lote de anotación», and a review batch shows its code. | `list_assignments` gives the code and no card, period or name. |
| «Cancelada» says nothing about discarded answers, and every row names its issuer. | `list_assignments` gives no discard, and it gives the issuer of every assignment. |
| A batch with history and no matching row closes the list. | `list_batch_histories` returns it, and UC-42 lists every hand-back whatever period she asked for. |
| The dialogs open over the report, not on another page. | She keeps her filters and her place. |
| A specialist with an answer and a time limit reads three lines: the date, the days left and «de su tiempo límite». | UC-42 asks for the last answer and the time left, and the frames draw only the time left. |
| The note of the row menu sits under the items, not in a dark bubble beside the menu. | A window of 640 px has no room beside the menu. |
| At 1024 px the columns take other widths and less space between them. | The frames draw only 1440 px, and their proportions would cover text at 1024 px. |
| The button of «Lotes» stays in the header of the narrow window. | The narrow frame of «Lotes» draws no way to the report. |

## Open points

Three points stay open, each with its effect:

- The core gives an escalation no batch only while this computer holds no review
  batch for its fields, for example before the records of that batch arrive. Such
  a row reads «Campos escalados» and has no menu and no band, because the dialogs
  of UC-07 need a batch.
- The replacement of an escalation offers the people who can take its review
  batch. A later task can offer the people of the escalated fields.
- `list_assignments` names the issuer and gives no identifier. An assignment that
  one person issued to another of the same name reads «De la oferta».
