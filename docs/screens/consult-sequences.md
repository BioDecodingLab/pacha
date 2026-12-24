# The screen «Secuencias»

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The screen «Secuencias» lets a coordinator find sequences, read one with its answers, and move to its batch or its conversation ([UC-52](../use-cases/UC-52.md)). The list has three tabs: all sequences, the review queue and the imports. Answers stay hidden where [D-744](../decisions.md#phase-2-requirements-september-to-november-2026) and [D-1018](../decisions.md#phase-2-requirements-september-to-november-2026) hide them, and the coordinator shows them only after a warning. The screen follows its Figma frames ([D-1117](../decisions.md#how-the-coding-runs)), and each difference appears below with its reason.

## Background

The following table defines the terms the page relies on:

| Term | Definition | Example |
| --- | --- | --- |
| sequence | One firing of the camera: the photos or clips it produced, grouped by time. | Three photos of one animal passing. |
| field | One question answered on a sequence, such as its species. Its state is Unannotated, Open or Final. | The species stays Open while two answers disagree. |
| doubtful field | A field that waits for an expert, with the reason that sent it. | A species on which two answers disagree. |
| review queue | The pool of doubtful fields. Experts answer them only in review batches ([D-343](../decisions.md#phase-2-requirements-september-to-november-2026)). | A Final field drawn for the random check. |
| proposal | An observation by a model that no person has judged yet, with its confidence. | A model proposes a species at 0.18. |
| partition | Cutting a set of sequences into batches ([UC-06](../use-cases/UC-06.md)). | A coordinator cuts one station's unsure sequences into annotation batches. |

## Addresses

The following addresses open the screen, which only a coordinator sees in the sidebar:

| Address | What it shows |
| --- | --- |
| `#/secuencias` | The list, on the latest survey of the organisation. |
| `#/secuencias/<sequence>` | One sequence, with the way back to the list. |

## Operations the screen calls

The following operations of the local API feed the screen:

| Operation | What the screen takes from it |
| --- | --- |
| `get_sequence_listing` | The lines of the list, their counts, and the filter that leaves out the most (E1). |
| `get_review_queue` | The doubtful fields of the review queue (V2). |
| `get_sequence_view` | One sequence. The screen also asks for it to find which sequence a line of the queue or of a person's answers belongs to. |
| `list_sequence_media`, `get_medium` | The photos and clips of a sequence. |
| `list_imports` | The imported cards (V1). |
| `list_uncarried_filters` | The filters that a partition cannot carry (V3). |
| `list_person_answers` | One person's answers beside the leading answer and the Final value (V8). |
| `list_conversation_messages` | The conversation of a doubtful field (V7). |
| `open_field_answers`, `open_sequence_answers` | Showing hidden answers on purpose. |
| `get_batch_change_result` | A batch's code, holders and share complete. |
| `list_surveys`, `list_deployments`, `list_cameras`, `get_people_listing`, `list_observation_fields` | The names behind the identifiers. |

The screen does not call `get_batch_progress`. The progress of a batch by field belongs to the list of batches in «Lotes», which V6 opens.

## The scope of the list

The list reads one survey, and the coordinator may narrow that survey to some stations or to some deployments, never both ([UC-52](../use-cases/UC-52.md) step 1). Choosing one kind clears the other, because the core would add the two together. A period narrows either one, shows on its chip and stands in the scope of the partition dialog. The review queue offers a button that drops the period or the deployments chosen on the first tab. «Ver» on a card takes that card as the whole scope and drops the other filters ([UC-52](../use-cases/UC-52.md) V1).

## Times and missing media

A capture time shows on the camera's clock, as the core sends it with the deployment's offset. The time of an act, such as an import or an answer, shows in the computer's time. An evening photo therefore keeps its day, although its day in UTC is the next one.

A lost medium, and one in «Papelera» that this computer cannot open, each say why they have no file. Neither counts as a failing medium ([UC-52](../use-cases/UC-52.md) E2). The notice of E2 names every medium that does fail.

## States

The following table lists the states of the screen, each a story in Storybook with a clean accessibility scan ([D-1106](../decisions.md#rules-of-the-code)):

| Story | State | Flow |
| --- | --- | --- |
| List, Queue, Imports | The three tabs. | main, V1, V2, V4 |
| NothingMatches | Nothing matches, and the screen offers to remove the filter that leaves out the most. A search of the queue or of the cards is named in the same way. | E1 |
| SetFilters | Set filters, each dark with its value. | main step 1 |
| PartitionDialog | What the partition takes, and what it cannot carry. | V3 |
| Sequence | One sequence, with its media, deployment, proposals, fields, batches, doubtful fields and history. | main, V5, V6 |
| Conversation, PersonAnswers | A doubt's messages, and one person's answers. | V7, V8 |
| NoProposal | No model has run on the sequence. | V9 |
| UnreadableMedium, CloudAway | A file fails to open, or waits for the cloud store. | E2, E3 |
| HiddenAnswers, ShowWarning | Hidden answers, and the warning before they show. | main step 4 |
| ReadFailed | A read that fails. | none |

## Moving to other screens

The screen hands its work over to other screens, as follows:

- «Partir estas secuencias» opens «Lotes» in its partition page, with the scope and the partition's filters filled in (V3).
- «Hacer lotes de revisión con estos campos» opens the review partition with the scope, the reason and the field (V3, [D-507](../decisions.md#phase-2-requirements-september-to-november-2026)). Both dialogs name each filter that the partition cannot carry, such as the code.
- «Ver en «Lotes»» opens `#/lotes/<batch>`, and «Lotes» searches that batch's code (V6). A batch that is no longer open shows a notice, because the list holds only open batches.
- «Abrir en Conversaciones» opens the conversation of the sequence (V7).
- «Ir a Importar medios» opens the import screen for a file that fails to open (E2).

## Where the screen differs from the Figma

The Figma frames draw data that no read gives a coordinator. The screen leaves such data out, as follows ([D-1117](../decisions.md#how-the-coding-runs)):

| The frame shows | The screen shows | Reason |
| --- | --- | --- |
| «de noche», «vídeo» and day or night on a line of the list, in the header and in the history. | The number of media. | No read of the screen carries the hour class, and a line of the list carries no kind of medium. |
| The detector's boxes drawn over the photo. | The count of boxes and tracks. | `get_medium` gives box identifiers without their place, and `list_tracks` refuses a coordinator. |
| Rows for the detector, the species, the confidence and the origin of the proposals, with each model's name. | One line for each proposal with its confidence, and «sin probar» for an untested model ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)). | `list_registered_models` refuses a coordinator. |
| A button to run a model. | Who may run one (V9). | No screen runs a model yet. |
| The reason of each doubt on a line of the list. | The doubtful fields by name. | A line carries the fields without their reasons. |
| «Ver en «Lotes»» at the top of the «Lotes» card. | The link under each batch. | A sequence may have been in several batches. |
| The day since which a doubt has waited, on «Dudas». | The field and the reason. | `get_sequence_view` gives a doubt no date. |
| The conversation inside the «Dudas» card. | «Leer la conversación», which reads it when she asks. | Each doubtful field takes its own read of the conversation. |
| In the history, the species entering the review queue, a photo's failed check or new fetch, and who created the batch. | The other events. | The history holds no such event, and a batch summary names no creator. |
| No choice of deployments. | «Despliegues» under «Más filtros». | [UC-52](../use-cases/UC-52.md) step 1 asks for a scope of deployments. |
| A filter by species group in the review queue. | Filters by reason, field, station and code. | `get_review_queue` takes no species group. |
| Every filter in a row of chips. | Three chips, the period, and «Más filtros» for the rest. A set filter outside those chips shows as a dark chip that removes it. | The row holds too many filters for a window 640 px wide ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| «Partir estas secuencias» on the imports tab. | No button there. | The tab lists cards. «Ver» opens the sequences of a card, where the partition starts. |
| The counts beside the leading answer, such as «(2 de 2)». | The leading answer alone. | `list_person_answers` gives no count. |
| The comparison inside «Campos y respuestas». | A card of its own above the fields. | The comparison of every field reads first, and the fields card stays as in the other states. |
| The survey in the header of a sequence. | The station, the locality, the camera and the time. | The view of a sequence names no survey. |
| «Campaña» on the imports tab as a dark chip. | The select of the design system. | A survey is always chosen, so a dark fill would tell no state apart. |
| That a sequence with a failing photo cannot enter a batch, in the «Lotes» card (E2). | The note under the media. | The note says it once, with the repair. |
| «Su lote no los pide» on the fields without answers. | The names and «Sin respuestas». | The view does not say which fields a batch asks for. |
| The fields that each person answered, and the computer of the import, in the history. | The person, and the card of the import. | A history entry carries no field, and the view of a sequence names no computer. |

A coordinator who also holds the expert role sees no answers on a Final field until she opens them, because PACHA records that opening ([D-782](../decisions.md#phase-2-requirements-september-to-november-2026)). The comparison of V8 and the conversation of that field wait in the same way.

One line gathers the fields with no answer and no mark of their own. A field whose only answers are discarded keeps its own row, so those answers stay visible with their reason ([D-967](../decisions.md#phase-2-requirements-september-to-november-2026)). A field whose answers are hidden keeps its own row too, because it may hold such an answer. When no answer counts, the row of a hidden field or of an unopened Final field begins «Ninguna respuesta que cuente», because the core sends the same count for no answer and for discarded ones.

The review queue draws one line for each waiting entry, as `get_review_queue` sends them. A doubtful field may have several entries, even for one reason: each doubt that an expert raises in an analysis is an entry of its own ([D-1014](../decisions.md#phase-2-requirements-september-to-november-2026)). The title, the footer and the E1 sentence count entries, so such a field counts more than once. «Lotes» counts that field once ([UC-06](../use-cases/UC-06.md) V5).

## What stays open

The following parts of [UC-52](../use-cases/UC-52.md) wait for another task:

- V8 reads one person's answers in all their assignments only, from the filter «Quién respondió». No read gives a coordinator the identifier of one assignment.
- The return to Assign batch (V8) waits for the screen of [UC-07](../use-cases/UC-07.md).
- The list has no filter by one species, because no read gives a coordinator the names of the species.
- The filter «Lote» offers only the open batches of the lines on the list, while [UC-52](../use-cases/UC-52.md) step 1 filters by any batch.
- The review queue and V8 read the view of each sequence, eight at a time, because no line of theirs names its sequence. A season with 1,000 doubtful sequences takes 1,000 reads.
- Each key typed in «Buscar por código» on the first tab reads the listing again.
- The scope takes no released prioritised set, because `get_latest_prioritised_set` answers only an expert.
- A coordinator who also holds the expert role and an annotation batch with the sequence gets the act for the whole sequence, even after answering it. `get_sequence_view` does not say whether the coordinator still has to answer, so the screen takes the act that keeps answers independent ([D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)).
