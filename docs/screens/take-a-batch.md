# Take a batch: choose a batch, take it and start to annotate

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The screen «Elige tu próximo lote» is the first screen of the group «Mi trabajo», at the address `#/anotar` under the sidebar entry «Anotar». An annotator sees the batches that still hold sequences she has not answered, with the one PACHA recommends and the reasons, filters them by day, night and proposals (UC-01 V3), takes one and reads her new assignment. The screen covers the main flow of UC-01 and its exceptions E1 to E9; the review batches of V1 belong to another task. Each exception ends in a stage or a banner of its own, and a take that the cloud store has not confirmed shows «PACHA aún no sabe si tu toma contó» and reads again by itself ([D-901](../decisions.md#phase-2-requirements-september-to-november-2026)). The page of the new assignment shows how much of its media has arrived and offers «Empezar a anotar», and the dialog of E1 offers «Ir a mi lote»; both open the [annotation canvas](annotate-a-sequence.md). The screen follows frames 48:1817, 48:2109, 51:2738 and 51:2767 of the Figma, with the refinements that the table below records ([D-1117](../decisions.md#how-the-coding-runs)). Four case frames draw the filter, missing room, E8 and E9 differently; the screen keeps those states as first built until tasks W3b and W3c bring them to their frames ([D-1114](../decisions.md#how-the-coding-runs)).

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| batch on offer | A batch that holds sequences the annotator has not answered and her roles may answer. A batch that already has the people its consensus rule needs leaves the offer ([D-541](../decisions.md#phase-2-requirements-september-to-november-2026)). | The list shows 12 batches, and a thirteenth with enough people stays out. |
| recommendation | The one batch that PACHA marks, by three criteria in order: the priority that the experts set, the kind of batch she answers best, and the shortest time ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026)). | When the priority and the kind tie, the batch of 20 minutes beats the batch of 40. |
| take | The record that issues the assignment to the annotator herself. The take counts only when it is among the first that the batch's limit allows ([D-901](../decisions.md#phase-2-requirements-september-to-november-2026)). | Two annotators take the last place within a second; the cloud store orders the records, and the later one loses. |
| room above the floor | The free space of this computer minus the 2 GB that PACHA keeps free; below that floor no media arrive ([D-593](../decisions.md#phase-2-requirements-september-to-november-2026)). | With 3.0 GB free, 1.0 GB lies above the floor, so a batch of 1.8 GB does not fit. |
| filter chip | One of five choices that narrow the list: all, day, night, with proposals and without. A batch is a night batch when more than half of its media were taken at night (UC-01 V3). | The chip «De noche 5» lists the five night batches. |
| current person | The person whose identifier every call carries, given to the screens by `CurrentPersonProvider`. | The take names her as `holder`. |
| media that has arrived | The bytes of the assignment's media already on this computer: the media size of the assignment minus the room that the missing media need (`get_media_wait`). | A batch of 0.6 GB with 0.2 GB still to come shows 0.4 of 0.6 GB. |
| background work | The tasks that PACHA runs apart from the screen, such as the copy of media; the core announces each change of the list over its socket ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A copy that finishes another file announces a change, and the page reads the media again. |

## The screen opens at `#/anotar` and calls nine operations

The route table holds one row for the screen, in the group «Mi trabajo», and the row opens `StartToAnnotate` (`window/src/renderer/screens/start-to-annotate/`). That component shows this screen until the person starts to annotate and then shows the canvas, so the canvas has no address of its own. The code of this screen lives in `window/src/renderer/screens/take-a-batch/`, with its Spanish texts in `texts.ts` and its rules in `take-flow.ts`. Because the group comes first and no «Inicio» screen exists yet, this screen becomes the start screen. The following table lists the operations that the screen calls:

| Operation | When | Use-case step |
| --- | --- | --- |
| `list_offered_batches` | At the start and at each change of chip, and again after an exception returns her to step 1 | main.1, V3.1, E2.2, E7.1, E8.2 |
| `get_offer_counts` | With each list, for the numbers of the chips and the total | V3.1 |
| `get_room_check` | When a batch is chosen, for its media size and the room above the floor; again when `take_batch` refuses with E5 | E5.1 |
| `take_batch` | When she presses «Tomar este lote» | main.3 |
| `get_take_result` | 3 seconds after a take, and every 10 seconds while the cloud store has not confirmed it | main.4, E8.1, E9.2 |
| `get_open_assignment` | When the list answers E1, and when the take counted, for the figures of the new assignment | E1.1, main.4 |
| `get_media_wait` | When «Lote tomado» shows, and again at each change of the background work | main.4 (UC-02 E3.2, E11.1) |
| `get_survey` | Once for each survey on the list, for the row's name; the roles of an annotator allow it | main.2 |
| `get_camera` | Once for each camera on the list, for the row's code | main.2 |

## The screen moves through fourteen states

Each state is a Storybook story of `Screens/Take a batch`, checked by axe in both colour modes. The following table lists them:

| State | What the annotator sees | Figma frame |
| --- | --- | --- |
| Offer | The chips, the recommended batch and the others, and the detail of the recommended one with the reasons | «Tomar un lote» [48:1817], dark [249:38054] |
| Another batch chosen | The detail of the chosen batch, without reasons | [48:1817] |
| Night batches | The list under one chip, with the recommendation drawn again among those batches (V3) | [48:1817], and «Filtra la lista» [237:16733] for the filter |
| Nothing matches | The line «Ningún lote coincide con este filtro» under the chips | None; see the refinements |
| Taken | The assignment, Issued, the media arriving with its bar, «Empezar a anotar» and the four steps that follow | «Lote tomado» [48:2109] |
| Media arrived | The same page with a full bar, «Llegaron los 0,6 GB de fotos y videos» and the second step done | None; see the refinements |
| Assignment open | The dialog «Ya tienes un lote abierto» with «Ir a mi lote», over the same words as a page (E1) | [51:2738] |
| No batch | «No hay lotes para tomar», with no chips and no list (E3) | None |
| Role lost | «Ya no puedes tomar lotes» (E4) | None |
| No room | The dialog «Falta espacio en esta computadora», with the two figures and a bar (E5) | «Falta espacio» [51:2767], and «Queda espacio libre por encima de los 2 GB» [907:120709] |
| Cloud down | «Tomar un lote necesita la nube», with «Volver a intentarlo» (E6) | None |
| Banner on the list | A warning above the list for E2, E7 and E8, and for a failed take | [728:99369] for E2 and E7, and «Otra persona tomó el último lugar» [908:120023] for E8 |
| Waiting | «PACHA aún no sabe si tu toma contó», with «Revisar ahora» and «Volver a la lista» (E9) | «Aún no sabemos si tu toma contó» [908:120510], which draws E9 as a warning above the list |
| No person | «Falta saber quién eres» in place of the list, before anybody signs in | None |

A stage that replaces the page moves the focus to the page's heading, so a screen reader announces it. A banner keeps the list and the choice of chip, and «Entendido» removes it.

## How the page shows the media that arrive

«Lote tomado» reads `get_media_wait` for her new assignment, and the bytes that arrived are the assignment's `media_size` minus the `room_needed` that the answer gives. The line above the bar says «Descargando 0,4 de 0,6 GB» and the bar fills to two thirds. When no sequence and no byte waits, the bar is full, the line says «Llegaron los 0,6 GB de fotos y videos» and the step becomes «Fotos y videos llegaron», marked done. A `room_needed` above the size counts as the whole size, so the bar never leaves its track.

The page reads the media again at each change of the background work that the core announces, and sets no timer of its own. An answer that ends after a newer read began is dropped. When a read fails, the page shows no bar and the step gives the size alone, because a failed read says nothing of the media. The planner ruled on 26 November 2026 that the page reads `get_media_wait` for the new assignment, and the ruling stays reopenable ([D-1114](../decisions.md#how-the-coding-runs)).

«Empezar a anotar» never waits for the media, because she may start with the sequences that have arrived, as frame 48:2109 says. The button gives `StartToAnnotate` the assignment that `get_open_assignment` returned after the take, and the canvas opens on it. «Ir a mi lote» in the dialog of E1 does the same with the assignment that the same operation returned when the list answered E1. A person who leaves the canvas and returns to the row «Anotar» meets the dialog of E1 again, which leads back to her batch.

## Why the screen reads the take's result by itself

`take_batch` answers when the record is on this computer, and the batch's limit is judged when the record reaches the cloud store. The screen therefore waits 3 seconds, reads `get_take_result` and acts on the three answers: `Counted` shows the assignment, `AnotherTakeCameFirst` returns her to the list under a banner (E8), and `NeverReachedCloudStore` shows the waiting page and reads again every 10 seconds. The core answers `NeverReachedCloudStore` both while the record waits and when it never arrives, so the page never says that the take was lost. When her take counted meanwhile and she presses «Volver a la lista», the list answers E1 and shows the open assignment.

## How the recommendation is worded

The core reports only the criterion that decided, in `recommended_by`. An earlier criterion may have kept every batch or set some aside, and the core does not say which. The reasons therefore list the criteria that PACHA consulted, in order, and end with the one that decided, labelled «Decide» as frame 48:1817 labels it. Each earlier line says only that its criterion did not decide and what it compares, and the time picks the shortest of the batches that remained. For example, a decision by time reads «1 · Prioridad: no decidió; la fijan los expertos.», «2 · Tipo: no decidió; compara si respondes mejor de día o de noche.» and «3 · Decide: es el que menos tiempo te toma de los lotes que quedaban.».

Each line sets its label in semibold «Neutros/tinta» and the rest in regular «Neutros/tinta 2», with a tick or a star in «Neutros/tinta», as the frame draws it. The star marks the line that decided, and the label «Decide» says it in words. The detail names the method of the time estimate, as the coding rules ask of every result: the sequences left times her median per sequence, and the organisation's median until she has answered 30 sequences of each kind.

## Refinements of the Figma, each with its reason

The following table records where the screen departs from its frames ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| The photos of each row, the strip of three photos of the detail and the large photo of «Lote tomado» are a grey tile with a camera glyph, or left out. | No operation of this screen gives a photo of a batch. |
| A row and the detail write «survey · cameras · period», such as «Monitoreo 2025 · RIV03 y RIV04 · 20–25 jun», where the frames write «Retiro de la cámara · MPC03». | `BatchOffer` carries a survey and cameras as identifiers and no description; `get_survey` and `get_camera` give their names. |
| A row and the detail name no deployment, although UC-01 main.2 shows each batch's deployments. | The frames draw none, and the role matrix lets only an expert, a specialist or a coordinator call `get_deployment`, so an annotator's window cannot read a deployment's code. |
| The reasons write «1 · Prioridad: no decidió…» and «2 · Tipo: no decidió…» where the frame writes «la misma en todos» and «2 · De día: es lo que mejor respondes», and the time line ends «de los lotes que quedaban». | `recommended_by` names only the criterion that decided, so a cause given for another criterion could be false: the core also decides by time when it knows her best kind. |
| «En el orden de la recomendación» is left out. | The core ranks only the first batch, and the others keep its order. |
| «Este lote te pide», in the detail and in «Lote tomado», is left out. | No operation lists the fields that a batch asks. |
| «Lote tomado» writes «A tu nombre: la anotas tú y la emitiste tú.» where the frame writes «A tu nombre, como anotadora y como quien la emitió.». | «anotadora» is a feminine noun, and the page speaks to every person who takes a batch. |
| «Lote tomado» writes «Unos 20 min a tu ritmo» where the frame writes «Unos 20 minutos a tu ritmo». | Frame 48:1817 writes the same time «Unos 20 min» in the detail, so the time she chose reads alike after the take. |
| The chip «1,1 GB libres en esta computadora» reads «1,1 GB libres sobre los 2 GB reservados», and the detail adds the same figure under the media size. | `get_room_check` returns the room above the floor, never below zero, so the free space of the disk is unknown. |
| The key tag «A» on «Tomar este lote», «Empezar a anotar» and «Ir a mi lote» is left out. | A shortcut of one character would break criterion 2.1.4 of WCAG 2.2 ([D-1106](../decisions.md#rules-of-the-code)). |
| «24 × tu mediana de 44 s con propuestas» reads «Las secuencias que te quedan × tu mediana por secuencia…». | The core returns the duration and not the medians. |
| The line above the bar reads «Descargando 0,4 de 0,6 GB» and the step reads «0,4 de 0,6 GB. Puedes empezar con las secuencias que ya llegaron.», where the frame adds «· unos 40 s» to both. | The time left stays out by the planner's ruling of 26 November 2026: a background task of the kind Download carries a time left and names no assignment ([D-1114](../decisions.md#how-the-coding-runs), reopenable). |
| Once every medium has arrived, the bar is full, the line reads «Llegaron los 0,6 GB de fotos y videos», the step reads «Fotos y videos llegaron» with a tick, and the lead says «ya están en esta computadora». | The frame draws only the arriving state, and a page that says «ya están llegando» beside a full bar would contradict itself ([D-1117](../decisions.md#how-the-coding-runs)). |
| «Empezar a anotar» shows only when the window gives a start handler and the core could read the assignment, and «Volver al inicio» and «Ver la guía» are left out. | Without the assignment the button has nothing to open. The home and the guide do not exist yet, and a button with no destination would mislead. |
| The dialog of E1 has the single action «Ir a mi lote» in place of «Devolver mi lote» and «Ir a mi lote». Its close button, Escape and a click outside close it, and when no start handler or no assignment exists, the action reads «Entendido». | The hand-back screen (UC-05) does not exist yet, so «Devolver mi lote» waits for task W3-LINKS (#578). |
| The page behind the dialog of E1 holds «Ir a mi lote» too. | The frame draws only the dialog, and after the close button the page would hold no way to her batch. |
| The dialog of E5 writes the two cases of UC-01 E5, draws a bar of the room above the floor against the media's size, and offers «Entendido» in place of «Cómo liberar espacio». | The frame's disk line («Disco C: …») needs the disk's size, and the screen that frees space (UC-15) does not exist yet. |
| E2 and E7 are warnings above the list, built from the design system's notice with the button «Entendido» in its chip style. | The frames draw E2 and E7 only as prototype cards; the revision of 22 October gives their words ([728:99800], [730:100646]). Amber stays with the one primary action. |
| The warning of E2 names two causes: nothing is left, or the batch already has its people. | The core refuses both cases with `BatchNothingLeftForHolder`. |
| E8 is a warning above the list with the button «Entendido», and the list is the same one under it. | Frame [908:120023] draws the same warning, with the batch's code and the line «Esta es la lista otra vez», above the full list and a prototype card below it. Task W3b (#486) brings E8 to that frame. |
| E9 is a page built from the design system's empty state, with «Revisar ahora» and «Volver a la lista». | Frame [908:120510] draws E9 as a warning above the list, with the top bar's «Sin conexión» mark, where the screen shows a page that reads again by itself. Task W3b (#486) brings E9 to that frame. |
| E3, E4 and E6 are pages built from the design system's empty state and buttons. | No frame draws them as screens of the application. |
| The fills `#FFF8E6` of the chosen row and `#FFFBF0` of the reasons take «Estados/aviso 2». | The Figma has no variable for either, and «Estados/aviso 2» is the nearest pale amber. |
| Secondary texts take «Neutros/tinta 2» where the frames use «Neutros/tinta 3». | «Neutros/tinta 3» reaches 2.8 to 1 on the mist background and never colours a text ([D-1106](../decisions.md#rules-of-the-code)). |
| The Figma's 11 px labels take 12 px. | No text is smaller than 12 px ([D-1106](../decisions.md#rules-of-the-code)). |
| The top bar's trail ends at «Anotar», where the frames add «Tomar un lote» and the batch's code. | The take-a-batch screen does not yet hand the frame its crumbs through `useScreenBar` (row «Screen's bar» of [application-frame.md](application-frame.md)). Task W3c (#576) adds them. |
| Below 1200 px the detail goes under the list. | A row needs 590 px, and the frames draw no medium window ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The marks «Variantes y excepciones · UC-01 (12)» and «Casos E1, E2…» are left out. | Both marks belong to the prototype's review layer, which the product does not show. |
| Sizes use 1024³ bytes for «GB». | The core's floor of 2 GB counts in that unit, so the figures that she compares with it agree. |

## Open points for the next tasks

The following points wait for other tasks, each named by its key and issue:

- **Current person.** The screen was built before any operation named this computer's person, so it shows «Falta saber quién eres» until the window gives it one. Task S-WHO-LAND (#550) adds `get_signed_in_person`, and task W-WHO (#542) wraps the frame in `CurrentPersonProvider` with it; this point closes with task W-WHO.
- **Waits.** UC-01 leaves the wait of «a few seconds» before the second read without a figure, to be measured on each kind of cloud store. The screen uses 3 seconds, then 10 between reads (`SETTLE_MS`, `RETRY_MS`), and both stay provisional until that measure exists.
- **A take whose assignment cannot be read.** When `get_open_assignment` fails right after a counted take, the page shows the size from the offer, no bar and no «Empezar a anotar». She continues from the row «Anotar», whose dialog of E1 leads to the batch. No task closes this yet.
- **A lost take.** Task S-VERDICT (#558) makes `get_take_result` tell a take that never reached the cloud store from a take that still waits, and task W3-LOST (#577) then words «tu toma no llegó» as UC-01 E9.3 does.
- **E8 and E9.** Task W3b (#486) brings both states to frames [908:120023] and [908:120510], which draw warnings above the list.
- **Review batches.** UC-01 V1 needs `list_offered_review_batches` and its own page of the same screen; task W3b (#486) builds them.
- **Links to other screens.** «Volver al inicio», «Ver la guía (2 min)», «Devolver mi lote» and «Cómo liberar espacio» belong to task W3-LINKS (#578), once tasks WS1 (#254), WS14 (#268), WS11 (#265) and WS18 (#272) have built their screens.
- **The filter, the room dialog and the trail.** Task W3c (#576) brings the filter to frame [237:16733], the dialog of missing room to [907:120709] and the top bar's trail to «Anotar > Tomar un lote».
- **Deployments of a batch.** UC-01 main.2 shows each batch's deployments, but an annotator may not call `get_deployment`, and `BatchOffer` carries the deployments as identifiers only. No task closes this yet: the planner must either give `BatchOffer` the deployments' codes or let an annotator read them, and a later task then adds them to the row and the detail.
- **What no operation returns.** The photos of a batch, «Este lote te pide», a batch's name, the order of the other batches, her medians and the disk's used space come from no operation of the catalog. The table of refinements keeps them until the Figma is reconciled ([D-1117](../decisions.md#how-the-coding-runs)).
