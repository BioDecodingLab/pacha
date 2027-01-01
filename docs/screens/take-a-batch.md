# Take a batch: choose a batch, take it and start to annotate

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The screen «Elige tu próximo lote» follows «Inicio» in the group «Mi trabajo», at the address `#/anotar` under the sidebar entry «Anotar». An annotator sees the batches that still hold sequences she has not answered, with the one PACHA recommends and the reasons, filters them by day, night and proposals (UC-01 V3), takes one and reads her new assignment. An expert takes a review batch on the same screen ([UC-01](../use-cases/UC-01.md) V1): `TakeABatch` takes the kind of batch, and the row «Revisar» shows the review kind when no doubtful field waits for her ([review a doubtful field](review-a-doubtful-field.md)). The screen covers the main flow of UC-01, its variants V1 to V3 and the exceptions E1 to E9.

Each exception ends in a stage or a banner of its own. A take that the cloud store has not confirmed keeps the list under the banner «Aún no sabemos si tu toma de … contó» and reads again by itself ([D-901](../decisions.md#phase-2-requirements-september-to-november-2026)). The page of the new assignment offers «Empezar a anotar» or «Empezar a revisar», and the dialog of E1 offers «Ir a mi lote»; each opens the canvas of its kind. The screen follows frames 48:1817, 48:2109, 51:2738, 51:2767, 237:16511, 237:16622, 237:16733, 907:120709, 730:100216, 908:120023 and 908:120510 of the Figma, with the refinements that the table below records ([D-1117](../decisions.md#how-the-coding-runs)).

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| batch on offer | A batch that holds sequences the annotator has not answered and her roles may answer. A batch that already has the people its consensus rule needs leaves the offer ([D-541](../decisions.md#phase-2-requirements-september-to-november-2026)). | The list shows 12 batches, and a thirteenth with enough people stays out. |
| deployment | One camera at one station for one continuous period, from its placement to its retrieval. The screen calls it «despliegue», and its code joins the station, the camera and the local start date. | «RIV03 CAM 031 2025-06-20» |
| recommendation | The one batch that PACHA marks, by three criteria in order: the priority that the experts set, the kind of batch she answers best, and the shortest time ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026)). | When the priority and the kind tie, the batch of 20 minutes beats the batch of 40. |
| take | The record that issues the assignment to the annotator herself. The take counts only when it is among the first that the batch's limit allows ([D-901](../decisions.md#phase-2-requirements-september-to-november-2026)). | Two annotators take the last place within a second; the cloud store orders the records, and the later one loses. |
| room above the floor | The free space of this computer minus the 2 GB that PACHA keeps free; below that floor no media arrive ([D-593](../decisions.md#phase-2-requirements-september-to-november-2026)). | With 3.0 GB free, 1.0 GB lies above the floor, so a batch of 1.8 GB does not fit. |
| median time | The middle of the times that sequences of one kind took, with proposals or without. Her own median counts from 30 timed sequences of the kind, and the organisation's stands in before that ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026)). | Her median of 44 s makes 24 sequences with proposals about 18 minutes. |
| asked field | An observation field that the batch asks and that her roles may answer. | «Especie, cuántos y qué hace» |
| filter chip | One of five choices that narrow the list: all, day, night, with proposals and without. A batch is a night batch when more than half of its media were taken at night (UC-01 V3). | The chip «De noche 5» lists the five night batches. |
| review batch | A batch of doubtful fields, not of whole sequences, that an expert takes (UC-01 V1). | «RIV25-2001-c4d1» holds 62 doubtful fields. |
| doubtful field | A field of a sequence that needs an expert's answer. The core names it by identifier only. | A species field that two annotators answered differently. |
| answers still needed | The answers that the consensus rule still lacks before a field becomes Final. | 40 fields of a batch still need one answer, and 22 need two. |
| holder | A person with an unfinished assignment on the batch. | The batch «RIV25-2002-9e0a» has one holder. |
| current person | The person whose identifier every call carries, given to the screens by `CurrentPersonProvider`. | The take names her as `holder`. |
| media that has arrived | The bytes of the assignment's media already on this computer: the media size of the assignment minus the room that the missing media need (`get_media_wait`). | A batch of 0.6 GB with 0.2 GB still to come shows 0.4 of 0.6 GB. |
| background work | The tasks that PACHA runs apart from the screen, such as the copy of media; the core announces each change of the list over its socket ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A copy that finishes another file announces a change, and the page reads the media again. |

## The screen opens at `#/anotar` and calls thirteen operations

The route table holds one row for the screen, in the group «Mi trabajo», and the row opens `StartToAnnotate` (`window/src/renderer/screens/start-to-annotate/`). That component shows this screen until the person starts to annotate and then shows the canvas. The address `#/seguir`, which «Seguir anotando» of the [home](home.md) opens, shows the canvas at once on the annotation batch that the person holds, or this screen when the person holds none. The code of this screen lives in `window/src/renderer/screens/take-a-batch/`, with its Spanish texts in `texts.ts` and its rules in `take-flow.ts`. The following table lists the operations that the screen calls:

| Operation | When | Use-case step |
| --- | --- | --- |
| `list_offered_batches` | At the start, at each change of chip, after an exception returns her to step 1 and on «Ver lotes más pequeños» | main.1, V3.1, E2.2, E5.2, E7.1, E8.2 |
| `list_offered_review_batches` | The review kind's version of the list, with `local_media_only` false, at the start and after an exception | V1.1, V1.2, E7.2, E8.2 |
| `get_offer_counts` | With each list, for the numbers of the chips and the total | V3.1 |
| `get_room_check` | When an annotation batch is chosen, for its media size and the disk's figures; again when `take_batch` refuses with E5, for either kind | E5.1 |
| `take_batch` | When she presses «Tomar este lote» | main.3, V1.3 |
| `get_take_result` | 3 seconds after a take, and every 10 seconds while the cloud store has not confirmed it | main.4, V1.4, E8.1, E9.2 |
| `get_open_assignment` | When the list answers E1, and when the take counted, for the figures of the new assignment; the kind is `annotation` or `review` | E1.1, main.4, V1.4 |
| `get_media_wait` | When «Lote tomado» shows, and again at each change of the background work | main.4 (UC-02 E3.2, E11.1) |
| `list_fields_to_answer` | Once for the new assignment, when «Lote tomado» shows, for its chips | main.4 |
| `get_next_sequence` | When «Lote tomado» shows, and again at each change of the background work | main.4 |
| `get_medium` | For the first photo of that sequence that the page may show, and again after a change until that photo arrives | main.4 |
| `get_survey` | Once for each survey on the list, for the row's name; the roles of an annotator and of an expert allow it | main.2, V1.2 |
| `get_camera` | Once for each camera on the list, for the row's code | main.2 |

## The top bar reads «Anotar › Tomar un lote»

The screen hands the top bar its own crumb through `useScreenBar` ([application-frame.md](application-frame.md)). The list reads «Anotar › Tomar un lote», as frame 48:1817 draws it, and «Lote tomado» adds the batch's code, as frame 48:2109 draws it. A review take reads «Revisar › Tomar un lote» and the code, as frame 237:16511 draws it. The crumbs are text, because a press on «Tomar un lote» after a take would only meet the dialog of E1.

## The screen moves through twenty-three states

Each state is a Storybook story of `Screens/Take a batch`, checked by axe in both colour modes. The following table lists them:

| State | What the annotator sees | Figma frame |
| --- | --- | --- |
| Offer | The chips, the recommended batch and the others, and the detail of the recommended one with the reasons | «Tomar un lote» [48:1817], dark [249:38054] |
| Two deployments | The recommended batch when its media come from two deployments, both named in its row and in the detail | [48:1817]; see the refinements |
| Another batch chosen | The detail of the chosen batch, without reasons | [48:1817] |
| Both kinds of sequences | The line under the time adds the two products, such as «18 × tu mediana de 44 s con propuestas + 6 × tu mediana de 1 min 10 s sin propuestas» | [48:1817]; see the refinements |
| Organisation's median | The line under the time reads «24 × la mediana de la organización de 50 s con propuestas» | [48:1817]; see the refinements |
| No median yet | «Tiempo» shows «—», over the line «24 × una mediana por medir con propuestas» | None; see the refinements |
| Night batches | The list under one chip, with the recommendation drawn again among those batches and the line of V3 under the title | [48:1817], and «Filtra la lista» [237:16733] for the line |
| Nothing matches | The line «Ningún lote coincide con este filtro» under the chips | None; see the refinements |
| Taken | The assignment, Issued, the media arriving with its bar, «Empezar a anotar», the four steps that follow, the chips of its fields and the large photo | «Lote tomado» [48:2109] |
| Photo on its way | The same page with a grey tile where the large photo stands | [48:2109]; see the refinements |
| Media arrived | The same page with a full bar, «Llegaron los 0,6 GB de fotos y videos» and the second step done | None; see the refinements |
| Assignment open | The dialog «Ya tienes un lote abierto» with «Ir a mi lote», over the same words as a page (E1) | [51:2738] |
| No batch | «No hay lotes para tomar», with no chips and no list (E3) | None |
| Role lost | «Ya no puedes tomar lotes» (E4) | None |
| Some room, not enough | The dialog «No hay espacio para las fotos del lote», with the figures of the room check and «Ver lotes más pequeños» (E5) | «Queda espacio libre por encima de los 2 GB» [907:120709] |
| No room at all | The dialog «Falta espacio en esta computadora», with the two figures, the disk's line and its bar (E5) | «Falta espacio» [51:2767] |
| Room came back | A warning above the list that says there is room for the batch's photos and videos (E5) | None; see the refinements |
| Cloud down | «Tomar un lote necesita la nube», with «Volver a intentarlo» (E6) | None |
| Banner on the list | A warning above the list for E2, E7 and E8, and for a failed take; «Entendido» removes it | [728:99369] for E2, [730:100216] for E7 and [908:120023] for E8 |
| Waiting | The list under the banner «Aún no sabemos si tu toma de … contó», with the take button and the chips off and no button in the banner (E9) | [908:120510] |
| Review offer | The review batches, those that nobody holds first, and the detail of the chosen one (V1) | None; see the refinements |
| Review taken | The assignment, Issued, the fields that wait and «Empezar a revisar» (V1) | «Una experta toma un lote de revisión» [237:16511] |
| No person | «Falta saber quién eres» in place of the list, before anybody signs in | None |

A stage that replaces the page moves the focus to the page's heading, so a screen reader announces it. A banner keeps the list and the choice of chip, and «Entendido» removes it, except the banner of E9, which states what is true until the cloud store answers. The review kind shows the banners of E7, E8 and E9, the dialogs of E1 and E5 and the page of E3 with the same rules, and its stories carry the name «Review …».

## How the screen filters the list and answers a lack of room

Under a chip other than «Todos», the line below the title says how many batches match of how many and what makes a night batch and a batch with proposals. The line also says that «Todos» shows the whole list again and that PACHA records nothing (UC-01 V3, step 2). The new line replaces the subtitle and the line under the chips, as frame 237:16733 draws it.

When `take_batch` refuses for lack of room, the screen reads `get_room_check` and words its figures. With some room above the 2 GB, the free space is the disk's `free_room`, and the shortfall is the media's size minus the room. In the scene of UC-01 E5, a batch of 1.8 GB meets 3.0 GB free: 1.0 GB lies above the 2 GB, the media would stop 0.8 GB short, and a batch of up to 1.0 GB fits. The screen cuts every figure of room and of free space down and never rounds it up, so 1.06 GB of room reads «1,0 GB» and «de hasta» names a size that fits.

The chip and the detail write the disk's free space, «1,1 GB libres en esta computadora» and «De tus 1,1 GB libres». With no room above the floor, the dialog writes «Disco C: 254,9 de 256 GB usados · quedan 1,1 GB» from `disk_name`, `disk_size` and `free_room`, over a bar of the share in use. The bar reads 99 % at most while free space is left. The used figure is the size minus the free space, both as written, so the two always add up.

«Ver lotes más pequeños» closes the dialog and reads the list again under her chip, which returns her to step 1. The list keeps every size, because the filter of `list_offered_batches` has five values and none by size. The planner ruled so on 26 November 2026, and the ruling stays reopenable ([D-1114](../decisions.md#how-the-coding-runs)).

## How the page shows the media that arrive

«Lote tomado» reads `get_media_wait` for her new assignment, and the bytes that arrived are the assignment's `media_size` minus the `room_needed` that the answer gives. The line above the bar says «Descargando 0,4 de 0,6 GB» and the bar fills to two thirds. When no sequence and no byte waits, the bar is full, the line says «Llegaron los 0,6 GB de fotos y videos» and the step becomes «Fotos y videos llegaron», marked done. A `room_needed` above the size counts as the whole size, so the bar never leaves its track.

The page reads the media again at each change of the background work that the core announces, and sets no timer of its own. An answer that ends after a newer read began is dropped. When a read fails, the page shows no bar and the step gives the size alone, because a failed read says nothing of the media. The planner ruled on 26 November 2026 that the page reads `get_media_wait` for the new assignment, and the ruling stays reopenable ([D-1114](../decisions.md#how-the-coding-runs)).

«Empezar a anotar» never waits for the media, because she may start with the sequences that have arrived, as frame 48:2109 says. The button gives `StartToAnnotate` the assignment that `get_open_assignment` returned after the take, and the canvas opens on it. «Ir a mi lote» in the dialog of E1 does the same with the assignment that the same operation returned when the list answered E1. A person who leaves the canvas and returns to the row «Anotar» meets the dialog of E1 again, which leads back to her batch.

## How the page shows her batch's fields and photo

«Lote tomado» reads `list_fields_to_answer` for her new assignment and writes one chip for each field after the steps, as frame 48:2109 does. The detail of the list writes the names of `asked_fields` as one phrase, in which each name after the first takes a lower-case initial unless it opens with an acronym such as «ADN». Both name only the fields that her roles may answer ([D-955](../decisions.md#privacy-and-storage)).

The large photo is the first photo of the sequence that «Empezar a anotar» opens, leaving out, as the canvas does, a photo in «Papelera» or an erased one ([UC-02](../use-cases/UC-02.md) E14). The page reads `get_next_sequence` for the assignment, again at each change of the background work ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and `get_medium` for that photo. `get_medium` runs again after a change while the photo has not arrived, one read at a time, and whenever the first photo becomes another one. Until the photo arrives, a grey tile stands in its place, because a batch's media reach her computer only after the take counts ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026)). The tile also stays for a sequence with clips only, and for one whose photos are all in «Papelera» or erased.

## Why the screen reads the take's result by itself

`take_batch` answers when the record is on this computer, and the batch's limit is judged when the record reaches the cloud store. The screen therefore waits 3 seconds, reads `get_take_result` and acts on the three answers: `Counted` shows the assignment, `AnotherTakeCameFirst` returns her to the list under a banner (E8), and `NeverReachedCloudStore` keeps the list under the banner of E9 and reads again every 10 seconds. The core answers `NeverReachedCloudStore` both while the record waits and when it never arrives, so the page never says that the take was lost. While the banner of E9 shows, the take button and the chips are off, because no step of E9 names an act and a second take would break E1 ([D-370](../decisions.md#records-and-trust)). A choice of another row restarts no wait, and a take that counted ends the reads. When her take counted meanwhile and she returns to the row «Anotar», the list answers E1 and shows the open assignment.

## How an expert takes a review batch

The row «Revisar» gives the screen the kind `review` and a start handler, so «Empezar a revisar» and «Ir a mi lote» open the review canvas on the assignment. When the offers replace a screen that she used, the title takes the focus once the list shows (WCAG 2.2 criterion 2.4.3, [D-1106](../decisions.md#rules-of-the-code)).

With the kind `review`, the screen reads `list_offered_review_batches` with `local_media_only` false, because taking a batch is what brings its media (UC-01 V1.4). The list has no chips and no recommendation, and the batches that nobody holds come first ([D-503](../decisions.md#phase-2-requirements-september-to-november-2026)). The screen sorts them itself, so the order never depends on the core's. A row gives the code, the survey and the period, the count of doubtful fields and how many people hold the batch. The detail adds the fields grouped by the answers that each still needs, such as «40 campos piden 1 respuesta más» and «22 campos piden 2 respuestas más», and names the method in plain words.

The take, E1, E3, E5, E7, E8 and E9 follow the rules of the annotation kind, with three differences. E1 reads the unfinished assignment of kind `review`, since an annotation batch and a review batch count apart. E3 says that no review batch holds a doubtful field left for her. A batch whose code the core left empty shows the first eight characters of its identifier, so no banner writes «null». V2 needs no state of its own: frame [237:16622] draws the list unchanged beside the prototype card «No toma ningún lote», and leaving the list issues nothing.

## How the recommendation is worded

The core reports only the criterion that decided, in `recommended_by`. An earlier criterion may have kept every batch or set some aside, and the core does not say which. The reasons therefore list the criteria that PACHA consulted, in order, and end with the one that decided, labelled «Decide» as frame 48:1817 labels it. Each earlier line says only that its criterion did not decide and what it compares, and the time picks the shortest of the batches that remained. For example, a decision by time reads «1 · Prioridad: no decidió; la fijan los expertos.», «2 · Tipo: no decidió; compara si respondes mejor de día o de noche.» and «3 · Decide: es el que menos tiempo te toma de los lotes que quedaban.».

Each line sets its label in semibold «Neutros/tinta» and the rest in regular «Neutros/tinta 2», with a tick or a star in «Neutros/tinta», as the frame draws it. The star marks the line that decided, and the label «Decide» says it in words. The detail names the method of the time estimate, as the coding rules ask of every result. For each kind of sequence, the line under the time gives the sequences left times a median time, such as «24 × tu mediana de 44 s con propuestas», from `duration_terms`. A kind with no sequences left is left out ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Refinements of the Figma, each with its reason

The following table records where the screen departs from its frames ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| The photos of each row and the strip of three photos of the detail are a grey tile with a camera glyph, or left out. | A batch's media reach her computer only after her take counts ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026); UC-01 E8.1 and E9.1). Her computer therefore holds no photo of a batch on offer. |
| A row and the detail write «survey · cameras · period», such as «Monitoreo 2025 · RIV03 y RIV04 · 20–25 jun», where the frames write «Retiro de la cámara · MPC03». | A batch has no name of its own ([D-512](../decisions.md#phase-2-requirements-september-to-november-2026)). `get_survey` and `get_camera` give the names of its survey and cameras. |
| A row and the detail name the batch's deployments on a line under the origin, such as «Despliegues: RIV03 CAM 031 2025-06-20 y RIV04 CAM 044 2025-06-28», where frame [48:1817] draws none. At 1440 px a row therefore takes four lines or more where the frame draws two, and a code moves whole to the next line while the code fits the column. | UC-01 main.2 shows each batch's deployments, and `BatchOffer` carries their codes in `deployment_codes`, since an annotator may not call `get_deployment`. A code split at a hyphen would break its date in two. |
| The reasons write «1 · Prioridad: no decidió…» and «2 · Tipo: no decidió…» where the frame writes «la misma en todos» and «2 · De día: es lo que mejor respondes», and the time line ends «de los lotes que quedaban». | `recommended_by` names only the criterion that decided, so a cause given for another criterion could be false: the core also decides by time when it knows her best kind. |
| «Lote tomado» writes «A tu nombre: la anotas tú y la emitiste tú.» where the frame writes «A tu nombre, como anotadora y como quien la emitió.». | «anotadora» is a feminine noun, and the page speaks to every person who takes a batch. |
| «Lote tomado» writes «Unos 20 min a tu ritmo» where the frame writes «Unos 20 minutos a tu ritmo». | Frame 48:1817 writes the same time «Unos 20 min» in the detail, so the time she chose reads alike after the take. |
| A batch with both kinds of sequences writes the two products, joined by « + ». | Frame [48:1817] draws one kind, and the estimate takes each kind apart (UC-01 main.2). |
| The line says «la mediana de la organización» where the median is not hers. | Frame [48:1817] draws only her median, and UC-01 main.2 takes the organisation's until she has timed 30 sequences of the kind. |
| A kind that nobody has timed reads «una mediana por medir», and a batch with no median at all shows «—» for its time. | The core's duration counts nothing for such a kind, so «1 min» would promise a time that no figure supports. |
| A grey tile stands for the large photo of «Lote tomado» until that photo arrives, and for a sequence with no photo to show. | Frame [48:2109] draws the photo already there, and a batch's media arrive after the take ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Below 1024 px the large photo goes under the cards. | The frames draw no narrow window ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A chip gives the field's name alone, such as «Cuántos», where frame [48:2109] writes «Cuántos, de las pistas». | `list_fields_to_answer` gives a field's name and no words for how PACHA counts it. |
| The dialog of no room writes «no llegan más fotos ni videos» where frame [51:2767] writes «fotos». | A batch holds both, and both stop below the floor ([D-593](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The disk's line writes «Disco /:» for a disk without a drive letter. | Frame [51:2767] draws a Windows drive, and `get_room_check` gives the mount point on macOS and Linux. |
| The key tag «A» on «Tomar este lote», «Empezar a anotar», «Ir a mi lote», the buttons of the dialog of E5 and the «Entendido» of a banner is left out. | A shortcut of one character would break criterion 2.1.4 of WCAG 2.2 ([D-1106](../decisions.md#rules-of-the-code)). |
| The line above the bar reads «Descargando 0,4 de 0,6 GB» and the step reads «0,4 de 0,6 GB. Puedes empezar con las secuencias que ya llegaron.», where the frame adds «· unos 40 s» to both. | The time left stays out by the planner's ruling of 26 November 2026: a background task of the kind Download carries a time left and names no assignment ([D-1114](../decisions.md#how-the-coding-runs), reopenable). |
| Once every medium has arrived, the bar is full, the line reads «Llegaron los 0,6 GB de fotos y videos», the step reads «Fotos y videos llegaron» with a tick, and the lead says «ya están en esta computadora». | The frame draws only the arriving state, and a page that says «ya están llegando» beside a full bar would contradict itself ([D-1117](../decisions.md#how-the-coding-runs)). |
| «Empezar a anotar» shows only when the window gives a start handler and the core could read the assignment, and «Volver al inicio» and «Ver la guía» are left out. | Without the assignment the button has nothing to open. A button with no destination would mislead, so the two links wait for task W3-LINKS (#578). |
| The dialog of E1 has the single action «Ir a mi lote» in place of «Devolver mi lote» and «Ir a mi lote». Its close button, Escape and a click outside close it, and when no start handler or no assignment exists, the action reads «Entendido». | The hand-back screen (UC-05) does not exist yet, so «Devolver mi lote» waits for task W3-LINKS (#578). |
| The page behind the dialog of E1 holds «Ir a mi lote» too. | The frame draws only the dialog, and after the close button the page would hold no way to her batch. |
| Both dialogs of E5 offer «Entendido» in place of «Cómo liberar espacio». | The screen that frees space (UC-15) does not exist yet, and task W3-LINKS (#578) brings the button. |
| The chip «Decidido el 20/10» under the title of frame [907:120709] is left out. | The chip marks a decision in the prototype, which the product does not show. |
| A shortfall under 1 MB reads «1 MB». | A dialog that says the media would stop 0 MB short would contradict itself. |
| With less than 1 MB of room above the floor, the screen shows the dialog of no room at all. | A dialog that offers a batch «de hasta 0 MB» would contradict itself. |
| When the check after a refused take finds that the media fit, the screen returns to the list under a warning that says so. | Room may come free between the two reads, and a dialog would then state a shortfall that no longer exists. |
| The line of V3 names only the listed batches, and says «vuelve a mostrar todos», when the core cannot count the offer. With one batch it says «el lote». | A failed count would make the total of frame 237:16733 wrong. |
| Under a chip, a count of no batch at all shows the page «No hay lotes para tomar» (E3). | Every batch may leave the offer while she reads the list, and «0 de 0 lotes» would say nothing. |
| Once somebody is signed in, every state of the screen shows «Tomar un lote» in the top bar, where the frames draw it on the list and on «Lote tomado». | The crumb names the screen, so it stays while the screen does. |
| E2 and a failed take are warnings above the list that look like the banners of E7, E8 and E9, which the next rows describe. | Frame [728:99369] draws E2 as the same warning, and the revision of 22 October gives its words ([728:99800]). A failed take has no frame, and one kind of banner reads alike across the screen. |
| The warning of E2 names its two causes in one sentence: nothing is left, or the batch already has its people. Frame [728:99369] writes a paragraph for each and adds chips that mark the prototype's decisions. | The core refuses both cases with `BatchNothingLeftForHolder`, so the screen cannot tell them apart. The chips belong to the prototype's review layer. |
| E7, E8 and E9 are warnings above the list, built from the design system's notice, and a class of the screen sets the frames' values over it: a 1 px line in «Estados/aviso línea», a radius of 12 px, padding of 12 by 16 px, an 18 px icon and 14 px text. | The notice draws its warning with no line, a 13 px semibold text and a 16 px icon, and a notice without a button takes less padding. Frames [730:100216], [908:120023] and [908:120510] draw all three exceptions larger, so the banners follow them and keep the notice's fill, ink and live region ([D-1117](../decisions.md#how-the-coding-runs)). |
| The batch's code or the lead sentence of a banner is bold (weight 700), and the rest is regular. «Entendido» is the soft button of 109 by 40 px with a 15 px label. | The notice sets its text in semibold and its action as a 24 px chip. The three frames set the lead apart in bold and draw the button as the soft one. |
| Under the banner of E7, E8 and E9 the screen keeps the two-pane list of frame [48:1817]. The three frames draw the steps «Pedir los lotes», «Tomar uno» and «Tu asignación», the title «Lotes que puedes tomar» with its explanation, «Volver al inicio» and one-column rows that each carry «Tomar». | Frame [48:1817] draws the offer, and no other frame of the screen draws the steps or one-column rows. One list for every state returns her to the list that she just left, and «Volver al inicio» waits for task W3-LINKS (#578). |
| E7 names no coordinator and no new recommendation, where frame [730:100216] names the coordinator who cancelled the batch. The two chips that the frame draws under the text, «Decidido el 14/10» and «Decidido el 06/10», are left out. | The refusal of `take_batch` gives neither the person who acted nor the cause, and the list read again carries the new recommendation. The chips mark the prototype's decisions, which the product does not show. |
| The banner of E8 leaves out the prototype card that frame [908:120023] draws below the list, with «Volver al paso 1». | The card belongs to the prototype's review layer, and the screen returns to step 1 by itself. |
| The banner of E9 has no «Entendido», and the list under it keeps the take button and the chips off. The frame [908:120510] draws the button and an active list. | UC-01 E9 names no act of the person, so the banner states what is true until the cloud store answers. A second take while the first may count would break E1 ([D-370](../decisions.md#records-and-trust)). |
| The banner of E9 does not draw the top bar's «Sin conexión» mark of frame [908:120510]. | The mark belongs to the synchronisation pill of the application frame ([application-frame.md](application-frame.md)). |
| The list of review batches has no frame. The list takes the layout of the annotation list without the chips, the recommendation, the difficulty and the media size. | UC-01 V1.2 lists only the survey, the period, the doubtful fields, the answers needed and the holders. |
| A review batch shows its doubtful fields as counts grouped by the answers they still need, and its holders as a count, where V1.2 says «who holds each». | `ReviewBatchOffer` names fields and holders by identifier only, and the role matrix gives an expert no read of a person's name. |
| The page of a review take leaves out «Descargando…» with its bar, «Volver al inicio» and the large photo of frame [237:16511]. The page writes «A tu nombre: la revisas tú y la emitiste tú.» where the frame writes «A tu nombre, como experta y como quien la emitió.». | Only the annotator role may call `get_media_wait` and `get_next_sequence`, which give the bar and the photo of «Lote tomado», and «Volver al inicio» waits for task W3-LINKS (#578). «experta» is a feminine noun, and the page speaks to every expert. |
| «Empezar a revisar» shows only when the core could read the new assignment. | The review canvas opens on the new assignment, which the page reads once. When that read fails, the page shows no button: she leaves the row «Revisar» and returns, and the row's first read covers all her review work. |
| The review kind has no route of its own. It shows under the row «Revisar» when no doubtful field waits for an expert. | No frame draws the step from the review to the offers, though frame [237:16511] draws the trail «Revisar › Tomar un lote». The planner decided this rule, which stays reopenable ([D-1114](../decisions.md#how-the-coding-runs)). |
| E3, E4 and E6 are pages built from the design system's empty state and buttons. | No frame draws them as screens of the application. |
| The fills `#FFF8E6` of the chosen row and `#FFFBF0` of the reasons take «Estados/aviso 2». | The Figma has no variable for either, and «Estados/aviso 2» is the nearest pale amber. |
| Secondary texts take «Neutros/tinta 2» where the frames use «Neutros/tinta 3». | «Neutros/tinta 3» reaches 2.8 to 1 on the mist background and never colours a text ([D-1106](../decisions.md#rules-of-the-code)). |
| The Figma's 11 px labels take 12 px. | No text is smaller than 12 px ([D-1106](../decisions.md#rules-of-the-code)). |
| Below 1200 px the detail goes under the list. | A row needs 590 px, and the frames draw no medium window ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The marks «Variantes y excepciones · UC-01 (12)» and «Casos E1, E2…» are left out. | Both marks belong to the prototype's review layer, which the product does not show. |
| Sizes use 1024³ bytes for «GB». | The core's floor of 2 GB counts in that unit, so the figures that she compares with it agree. |

## Open points for the next tasks

The following points wait for other tasks, each named by its key and issue:

- **Waits.** UC-01 leaves the wait of «a few seconds» before the second read without a figure, to be measured on each kind of cloud store. The screen uses 3 seconds, then 10 between reads (`SETTLE_MS`, `RETRY_MS`), and both stay provisional until that measure exists.
- **A take whose assignment cannot be read.** When `get_open_assignment` fails right after a counted take, the page shows the size from the offer, no bar and no button to start. She continues an annotation batch from the row «Anotar», whose dialog of E1 leads to it. She continues a review batch from the row «Revisar», whose first read covers all her review work. No task closes this yet.
- **A lost take.** Task S-VERDICT (#558) makes `get_take_result` tell a take that never reached the cloud store from a take that still waits, and task W3-LOST (#577) then words «tu toma no llegó» as UC-01 E9.3 does.
- **Names of holders and fields.** The planner must give `ReviewBatchOffer` the holders' names and the fields' names, or let an expert read them. The role matrix lets an expert call `list_observation_fields`, never `get_person`, and a later task then names both in the row and the detail.
- **What E9 says of the connection.** Frame [908:120510] says «Se cortó tu conexión», while `NeverReachedCloudStore` does not say why the record is unconfirmed. Task W3-LOST (#577) words the case that the take never arrived.
- **The disk's name on macOS.** No run on macOS has checked the name that `get_room_check` gives. A folder on the startup disk may read «/Users» rather than «/», because macOS keeps the home folders on a data volume apart from the system. The dialog writes the name as the core gives it.
- **A batch that wins by an unknown time.** The core counts a kind of sequence that nobody has timed as zero time, so a batch without a median can be recommended for its short time. The pane then writes «Tiempo —» under the reason «es el que menos tiempo te toma», and this rule of the core waits for the planner's ruling.
- **The photo of a review take.** Frame [237:16511] draws a large photo on the page of a review take. `get_next_doubtful_field` gives the media of the sequence under review, so a later task can draw that photo.
- **Links to other screens.** «Volver al inicio», «Ver la guía (2 min)», «Devolver mi lote» and «Cómo liberar espacio» belong to task W3-LINKS (#578), once tasks WS1 (#254), WS14 (#268), WS11 (#265) and WS18 (#272) have built their screens.
- **What stays out of the frames.** The photos of a batch on offer and a batch's name stay out, as [D-414](../decisions.md#phase-2-requirements-september-to-november-2026) and [D-512](../decisions.md#phase-2-requirements-september-to-november-2026) require. The arbiter of task W3-FRAMES (#796) ruled so on 15 December 2026, and the ruling stays reopenable ([D-1114](../decisions.md#how-the-coding-runs), [D-1117](../decisions.md#how-the-coding-runs)).
