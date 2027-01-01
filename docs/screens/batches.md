# Batches: cut them, follow them, change them

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

A coordinator uses the page «Lotes» to cut sequences into batches and to follow
each batch ([UC-06](../use-cases/UC-06.md)). She builds a sentence, PACHA
proposes the batches, and one button creates them. The list then shows the
progress of each open batch, and the menu of a row deletes, cancels, frees or
changes the batch. The screen covers the main flow, the variants V1, V2 and V4
to V11, and the exceptions E1 to E6. The screen also words the sentence of V3,
the prioritised set, and offers it only to a coordinator who released the set as
an expert.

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
| review batch | A batch of doubtful fields that a coordinator or an expert decides (V5). Its size counts doubtful fields. | A review batch of 30 doubts, badged «Revisión». |
| holder | A person who has an assignment of the batch. | «Pilar Rivas» under «Quién lo tiene». |
| silent assignment | An assignment with no answer for the days that the organisation set. | «Pilar Rivas sin responder desde el 28 sep 2025». |
| waiting act | An act whose record has no time stamp yet, so no row has changed ([D-370](../decisions.md#records-and-trust)). | «PACHA envió el cambio de MON25-1002-0003. Contará cuando tenga su sello de tiempo». |

## Where the screen lives

The row «Lotes» of the sidebar, in the group «Coordinar», opens `#/lotes`. With
at least one open batch, the page shows the reminders and the list. With none,
the page says that no batch exists yet. The button «Partir en lotes» opens the
sentence, and the breadcrumb then reads «Coordinar, Lotes, Partir en lotes».
With batches on the list, «Asignar personas» is the primary button and the
column «Elegir» chooses the batches to give out
([Giving batches to people](assign-batches.md)). The button «Seguimiento del
trabajo» of the list opens the
[report on assignments](assignments-report.md), in every width of the window.

The screen «Secuencias» opens «Lotes» in two more ways
([UC-52](../use-cases/UC-52.md) V3 and V6). A partition that «Secuencias» hands
over opens the sentence with its scope and filters filled in. The address
`#/lotes/<batch>` opens the list with that batch's code in the search. A batch
that is no longer open shows the notice «Ese lote ya no está abierto, y la lista
solo tiene los abiertos.».

The following table lists what the screen shows in each state:

| State | What the screen shows |
| --- | --- |
| loading, no member or core unavailable | A skeleton of the table, a request to sign in, or a message with a retry button. |
| no batch yet | An explanation with the buttons «Partir en lotes» and «Importar una tarjeta», under any reminder. |
| list | One row per open batch with its figures, ten rows a page, with a search and four filters. A banner counts the batches whose summary failed to load, and another says when the reminders failed. |
| reminder of doubtful fields (V5) | The count, and the age of the oldest field once it waited more than 3 days. «Hacer lotes de revisión» opens a review sentence by species group, which repeats the count and adds «más de 50» above 50. |
| reminder of reopened fields (V11) | The count, the surveys and the cause. «Partir estos campos» opens the sentence on the first of those surveys. |
| menu of a row | «Ver el avance», «Cambiar», «Borrar», «Cancelar…» and «Personas y respuestas», each with its icon. A complete batch offers «Ver el avance», «Descartar las respuestas…» and «Personas y respuestas», and a greyed item says why. |
| silent assignment (UC-07 V6) | Each row names its silent people with the date, and a band above the list names the longest silence. «Reemplazar a …» on the band opens the replacement. |
| held off the offer (UC-07 V9) | The row names the person who handed the batch back for a media problem, with their note. |
| delete (V2) | A dialog that says how many sequences become free. |
| cancel or free (V6, V8) | A dialog that asks what to free, what to do with the answers and why. The freeing warns of a late answer only when somebody answered within the notice days, and a review batch is cancelled whole. |
| discard (V10) | A dialog that lists the effects and asks for a reason. |
| change (V9) | A dialog that holds the batches and splits, merges or moves sequences, with «Así quedan» as the preview. A move warns first when it makes the dates of two batches cross (V9.1). |
| after an act | A banner says that the act waits, then what changed, or what arrived first. A refused call stays in its dialog with the reason. |
| sentence | The menus, the filters, the fields to ask and the panel «Entran», which counts what enters and what stays out. A review sentence names the survey, the level, the period, the criterion and the size, and filters by reason and field. |
| proposal | The table of batches, the reservation with its countdown, and the buttons «Abandonar» and «Aceptar la partición». A review proposal shows species group, doubts, sequences, fields and reasons. |
| sequences held elsewhere (E2) | A dialog that names the open batches that hold them. |
| move or split (V1) | A dialog that lists the sequences of the marked batch, narrowed by day or night, or by camera when the batch has two. A move across dates asks for a second confirmation. |
| level taken (E3) | A banner that names the other coordinator, the level that coordinator asked for, the shared levels and the hour, beside the counts in «Entran». The banner offers «Pedir solo …» for the deployments that stay free, and «Esperar». |
| nothing can enter (E1) | A card «Ninguna secuencia entra», or «Ninguna duda entra» for a review request, beside the count of each cause. «Quitar los filtros» shows when a filter is set, which for a review request is a reason or a field, and the screen reserves no level. |
| size out of range (E4) | The size menu in red, the count with «corrige el tamaño» and a card that asks to correct it. The screen reserves no level. |
| lapsed reservation (E6) | A banner that says that nothing changed, or what changed in the new proposal. When another coordinator took the level, the banner names that coordinator and offers «Esperar» and «Cambiar el alcance», which opens the menu of the levels. |
| created | A table with each figure of UC-06 main.4, and a note when an acceptance counted no batch. A review batch shows its species group or survey and its doubts by field and reason, and «Ver lo que falta» lists the waiting sequences. |

## How the list reads and changes a batch

The list joins three reads. `list_batches_to_distribute` gives the figures of
each open batch, `get_batch_change_result` gives its code and summary, and
`list_assignments` gives the state and progress of each assignment. Under «Quién
lo tiene», one working assignment reads its person with the answered sequences,
and several read the state of each. The reminder of doubtful fields compares the
whole wait with 3 days, so 3 days and one hour already shows the age (V5.1).

An act changes nothing until its record has a time stamp ([D-370](../decisions.md#records-and-trust)). The read
`get_batch_change_result` takes a coordinator and a batch, so its answer never
says which act it judges. The screen makes that read before it sends an act, and
sends nothing when the read fails. At each heartbeat, even while the coordinator
partitions, the screen compares a new answer with that first one, for as long as
the banner of the act is open.

The following table gives the verdict on an act, and the first rule that fits
decides:

| Verdict and words | Rule |
|---|---|
| done | The core counts the act, and the answer shows what that kind of act does. |
| refused, «antes llegó …» with the earlier act | The answer names an earlier act that the first answer did not name. |
| refused, «el lote ya no está abierto» | The batch is cancelled, deleted or replaced, unlike in the first answer. |
| refused, «una respuesta o una asignación» | Somebody holds or answered the batch before a deletion or a change (V2.2, V9.4). |
| waiting | No other rule fits. |

The following table gives what each kind of act shows once it counts:

| Act | What the answer shows |
|---|---|
| deletion | The batch as deleted. |
| cancellation | The batch as cancelled. |
| split | Two batches in the place of the batch. |
| merge | One batch in the place of the batch. |
| freeing, move, take-out | More freed sequences than in the first answer. |
| discard of answers | More discarded answers than in the first answer. |

The third rule refuses an act before the core names a reason, because the core
does not always name one. A cancelled, deleted or replaced batch can take no
later act, while a complete batch can still take a discard. The cost is a wrong
refusal of a split or a merge that counted, when another act ends one of its new
batches before the next read.

The answer cannot tell apart two acts of the same kind, such as two
cancellations, so another coordinator's act can show as done for a while. A later
answer can therefore replace a verdict. A refusal takes the place of an act shown
as done only when the refusal names the earlier act. A count takes the place of a
refusal, and a named refusal takes the place of an unnamed one.

A cancellation ends no membership, so its banner counts the sequences that the
batch held. A freeing counts what it added to the freed sequences, and a discard
gives no count of them.

The menu greys «Cambiar» and «Borrar» while somebody holds the batch, or when a
figure or an assignment shows an answer. «Cancelar…» stays available on every
open batch. Merge and move offer only open batches of the same kind, fields and
kind of proposals, that nobody holds or answered
([D-513](../decisions.md#phase-2-requirements-september-to-november-2026)).

Before it frees the unanswered sequences, the dialog reads the assignments of the
batch. A working assignment that answered within its notice shows the warning of
V8.1, and «Liberar» then confirms it. When only a closed assignment answered, the
dialog cannot date the answer; it sends no confirmation, and shows the warning if
the core refuses.

A move between two batches without priority compares their periods with those
that `list_batches_after_change` previews. When the periods did not cross before
and cross after, the dialog warns, and applying the move confirms the warning
(V9.1).

The dialog of a change locks the batches as soon as it opens and releases
the lock when it closes ([D-535](../decisions.md#phase-2-requirements-september-to-november-2026), [D-904](../decisions.md#phase-2-requirements-september-to-november-2026)). When another coordinator
holds them, the dialog names that coordinator, the request, the shared levels and
the hour; when the lock lapsed, it says that nothing changed.

## How the screen keeps the reservation

The screen asks for the reservation as soon as the sentence is whole, and then
for the proposal. A change of level releases the old reservation before the
screen takes a new one, while a change of size or of fields keeps it. The screen
releases the reservation when the coordinator leaves the page and when nothing
can enter (E1). A size above what the level holds reserves nothing, and
`get_batch_size_range` gives the range that fits (E4).

The window makes the identifier of each reservation, both for a partition and
for the dialog of a change. The identifier is a UUID version 7, which starts with
the time of its making. The core writes the reservation as a record under that
identifier and refuses any other version, because
[D-580](../decisions.md#records-and-trust) asks version 7 of every record
identifier. The time in the identifier comes from the coordinator's computer and
decides nothing, because the core judges two reservations by their arrival
([D-371](../decisions.md#records-and-trust)).

A level where nothing can enter offers no field, so no proposal exists. The
screen then reads the counts from `list_left_out_groups`, as it does for a size
out of range. The counts do not depend on the size, so the screen asks for them
with the smallest size, 1.

In a review request the field is a filter
([UC-06](../use-cases/UC-06.md) V5), so a request without one means every field.
The screen therefore asks for the counts of such a level once, with the chosen
fields or with none. A request with a field that the coordinator did not choose
would count a doubt of another field under «Fuera por tus filtros», although no
filter is set. An annotation request must name a field, and every
field that it may ask gives the same counts, so the screen tries the
organisation's fields until the core takes one.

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
| follow the batches | `list_batches_to_distribute`, `get_batch_change_result`, `list_assignments`, `list_open_assignments`, `get_review_reminder`, `get_reopened_fields_reminder` |
| delete, cancel, free and discard | `delete_batch`, `cancel_batch`, `free_unanswered_sequences`, `discard_batch_answers` |
| change a batch | `lock_partition`, `get_lock_conflict`, `get_sequence_listing`, `list_batches_after_change`, `change_batch`, `abandon_partition` |

## Refinements of the Figma

The screen follows the frames 52:3183, 52:2737, 136:13449, 143:14309, 61:5977,
61:6046, 61:6076, 573:93083, 578:92755, 578:93289, 603:92891 and 603:93057, and
the case screens 237:23053 (V5), 237:23356 (E1), 237:23659 (E3), 237:23962 (E4),
925:141288 (V11), 925:142754 and 925:143103 (E6). The list follows frame
153:15151 at 1024 px and frame 157:15150 at 640 px, and frame 249:41226 draws
its dark mode. The sentence of V3 takes its words from frame 237:22447, whose
whole screen has no baseline yet. Each row below differs from these frames, for
the reason it gives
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
| Below 1024 px the box that marks every proposed batch stands above the cards of the proposal. | No frame draws the proposal in the narrow layout, and the cards have no header row ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The narrow list draws the card of frame 157:15150, keeps the search and filters of the wide list and drops the tabs of state. | No operation lists a complete or a cancelled batch, and the filters are the only way to narrow the list there. |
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
| The review sentence adds the level and the period to the survey that frame 237:23053 draws. | UC-06 V5.2 gives the scope as a survey, stations or deployments, narrowed by a period. |
| The line on the doubts that wait in «necesita otro experto o un especialista» names no expert. | The proposal counts those doubts and names nobody. |
| The column «Grupo de especies» reads «Varios grupos o ninguno» when the core leaves the group empty. A created review batch with no group shows its survey. | A batch whose doubts span several groups has no single group, and UC-06 main.4 asks for the survey. |
| The dialog of a change greys «Mover secuencias» and «Sacar secuencias» for a review batch. | The core moves and takes out sequences of annotation batches only, so a review batch only splits or merges. |
| The list has no tabs of open, complete and cancelled batches, and no state filter. | No operation lists a complete or a cancelled batch. |
| The list omits «Seguimiento del trabajo». | It opens the screen of [UC-42](../use-cases/UC-42.md), which another task builds. |
| The band of a silent assignment names the longest silence only, with no count of days. | Each row names its own silent people, and the window takes no date from the computer's clock. |
| The band says «reemplazar a la persona», where frame 52:2737 uses a pronoun for one gender. | The words hold for people of any gender. |
| The share of the night reads in violet above one half. | The frames draw violet at 91 % and name no threshold. |
| The table of the list carries the title «Todos los lotes». | The shared table of the design system needs a title, which also names the table for a screen reader ([D-1106](../decisions.md#rules-of-the-code)). |
| The menus and dialogs omit the number of answers, the sequences without an answer and the people who answered. The banner gives the counts after the act. | No operation gives those numbers before the act. |
| The button of the dialog of V8 reads «Liberar», without the count of sequences. | No operation counts the unanswered sequences before the act. |
| The list of sequences of a change shows no difficulty. | The listing of sequences gives none. |
| «Elegir las secuencias» leads from the choice «Sacar secuencias» to the list of frame 603:93057. | The frames do not say how one leads to the other, and a choice that changed the view would disorient a keyboard user ([D-1106](../decisions.md#rules-of-the-code)). |
| The list of a take-out asks for a reason. | The core keeps a reason with every freeing, and the frame draws no field for it. |
| The list of a take-out has no line that counts the rows below. | How many rows fit depends on the window. |
| The delete dialog says that the batch has no answer that shows, and drops «no hay ninguna». | An answer that still waits for its time stamp shows in no read. |
| «Partir estos campos» chooses only the survey. | The reminder of V11 names no field, and the core applies no filter by field state. |
| The reminder of V11 names no card. | The reminder gives each card as an identifier without a code. |
| The move dialog shows no difficulty of each sequence. | No operation gives the difficulty of one sequence. |
| The panel «Entran» has no line on sequences that enter for one field only, and the difficulty words give no share of videos. | No operation gives either number. |
| The frame's help icons are absent. | In the Figma each icon holds a tip with its own text, and this screen has no tips yet. The tip on confidence, which names the method, is therefore missing too. |
| The dialog of E2 has no «Ver ese lote». | PACHA has no page of one batch yet. |
| A footer lists the sequences with a medium that is unverified or unreadable. | E5 covers both cases, and the coordinator needs the codes to repair the media. |
| The buttons of the marked batch have a darker border than the frame draws. | A control border needs a contrast of 3:1 ([D-1106](../decisions.md#rules-of-the-code)). |
| Below 1024 px the search box and «Necesitan atención» take a darker border than in the wide list. | The cards of frame 157:15150 leave these controls on the page's mist, where the lighter border falls under 3:1 ([D-1106](../decisions.md#rules-of-the-code)). |
| The loading text says «organización» where the frame names one. | The software names no organisation ([D-1082](../decisions.md#repository-release-and-documents)). |

## What the core does not do yet

The following points stay open, and each one is reopenable ([D-1114](../decisions.md#how-the-coding-runs)):

- No query gives a coordinator a set that another person released. The screen
  offers a set only when `get_latest_prioritised_set` answers, and it answers
  only with a set that the coordinator released as an expert.
- The core applies no filter by species or type or by field state. The screen
  then shows the core's refusal in plain words.
- `list_askable_fields` answers `Restricted` both for a restricted field and for
  a field kept to the coordinators. The screen disables both, so a coordinator
  cannot ask the second in a batch of its own, which UC-06 main.1 and
  [D-1021](../decisions.md#phase-2-requirements-september-to-november-2026) allow.
- No operation lists a complete or a cancelled batch. A page with only such
  batches therefore reads «Todavía no hay lotes», and the coordinator cannot
  reach the discard of V10 against today's core.
- The screen learns of answers from complete sequences, Final fields and the
  progress of assignments. The core refuses an act on a batch with other answers,
  and the dialog shows the refusal.
- `get_batch_change_result` answers for the last judged act of the coordinator
  on a batch. After a first act of the coordinator lost, a second one that loses
  to the same earlier act therefore stays waiting, unless the batch is over.
- The core keeps the verdict of a split, a merge or a move without its author,
  so the read counts such a change of another coordinator as an act of the
  coordinator who asks.
  Another coordinator's split, merge or move can therefore read as the same
  change sent from this screen, or keep a deletion waiting.
- For the same reason, a change of another coordinator that arrives late and
  loses can turn an act that counted into one refused for «un cambio».
- A cancellation or a freeing that loses to an assignment or an answer that the
  screen had not shown stays waiting for good, because the core answers it like
  an act that still waits.
- `get_batch_change_result` names as the earlier act the first act on the batch
  that counted. After a counted act of her own, a refusal can name that act.
- No operation says whether a closed assignment answered within its notice, so
  the freeing of V8 learns it when the core refuses the act. The refusal names no
  cause, so any unmet precondition of such a freeing raises the warning.
- `list_batches_after_change` previews a move or a take-out of a review batch,
  which `change_batch` cannot apply. The dialog offers neither on a review batch.
- No operation says whether a batch is blind. A batch without proposals stands
  for a blind one, and the core refuses a mix that this rule misses.
