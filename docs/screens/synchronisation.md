# Synchronisation: a pill and a dialog on every top bar

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

This page describes how the window shows the person whether her computer is synchronised (UC-10). A pill at the end of every top bar says it at a glance: «Sincronizado», «Por enviar: 4», «Sin conexión · 1 h · 2 por enviar» or «Nube llena». The pill opens a dialog with the report of the last exchange, what waits in the outbox, a switch to send records now and photos later, the button «Sincronizar ahora» and the six steps of an exchange in plain words ([D-583](../decisions.md#phase-2-requirements-september-to-november-2026)). The screen covers the main flow, the variants V1 to V3 and the exceptions E1 to E3, E7, E11, E12 and E14 of UC-10. The variants V4 and V7 show only as records and changed fields. A time of an earlier day names its day and, for an earlier year, the year, and the window asks for the time offline only of the roles that the core admits to it. The code lives in `window/src/renderer/screens/synchronisation/`.

## Background

The following table defines the terms this page uses:

| Term | Definition | Example |
|---|---|---|
| Exchange | One run of the synchronisation: PACHA sends what waits, receives what others sent and applies it. | A run at 10:42 that sends 3 records and receives 41. |
| Outbox | The records that wait on this computer to go to the cloud store. | The answers of a flight. |
| Standing | Where the computer stands with the cloud store: never synchronised, synchronised, waiting, offline, full store, refused store, stopped halfway or new key needed. | «Offline» after an exchange that could not reach the store. |
| Pill | The rounded button at the top bar's end that sums up the standing and opens the dialog. | «Por enviar: 4». |
| Records only | The scope of a request that sends and receives records and leaves the photos for later ([D-583](../decisions.md#phase-2-requirements-september-to-november-2026), UC-10 V3). | A coordinator at a field station on a slow connection. |
| Full store | A cloud store that takes no more files; answers wait in the outbox and every other act says it needs the cloud ([D-594](../decisions.md#phase-2-requirements-september-to-november-2026)). | A shared drive at its storage limit. |
| Notary stamp | A signed receipt from a time-stamp authority that a record file existed at a given time (UC-10 E11). Each record file asks for two. | Two authorities stamp a file sent at 10:40. |
| Shortfall | The photos of a batch that did not fit on this computer, with the room they need and the room free above the 2 GB that PACHA keeps free ([D-593](../decisions.md#phase-2-requirements-september-to-november-2026), UC-10 E7). | A batch of 2.3 GB while 0 GB are free above the reserve. |
| Current person | The person whose identifier every call carries, given to the screens by `CurrentPersonProvider`. | `get_exchange_status` names her as `member`. |

## Where the screen opens

The screen has no route of its own. The pill sits in the top bar's `tools` of the application frame, before the pill of the background work and the bell, and the dialog opens over the page. The pill hides until a person has entered with her account, and the application hands it her roles. The following table gives each part and the Figma frame it follows ([D-1117](../decisions.md#how-the-coding-runs)):

| Part | Opens from | Figma frame |
|---|---|---|
| Pill `SynchronisationTools` | The top bar of every screen. | «Navegación/Sincronización» [395:691] and the pills of frames 62:8867, 755:103675 and 755:104740 |
| Dialog `SynchronisationDialog` | The pill. | «Sincronización (UC-10 paso 2, V1–V3)» [51:2790] and the revision of 22 October [749:101575], frames 755:103675 and 755:104740 |
| States E2, E7 and E11 of the dialog | The pill. | The cards 237:26608, 237:29488 and 237:31216, the day without stamps 756:104529 and the note 757:104871 |
| States E12 and E14 of the dialog | The pill. | The restored laptop 754:102443, the outbox after the new key 754:103150 and the missing file 754:104260 |
| Reports after V4 and V7 | The pill. | The weekly bundle 749:101576 and the report after an erasure 959:175346 |

## The operations the screen calls

Every call names the person who acts. The first four and `list_notices` run together at the start, at each `exchange` or `background_tasks` message of the socket, after each request and each time the dialog opens ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The outbox summary runs only for the roles that the core admits, and `list_notices` only for a coordinator. `list_open_assignments` follows a report that lists a shortfall. The following table gives each call:

| Operation | Gives | Used for |
|---|---|---|
| `get_exchange_status` | How the last exchange ended and the records in the outbox. A 404 says that none has ended. | The standing and the pill's count. |
| `get_last_synchronisation` | When the last exchange that succeeded ended. | The title «Sincronizado a las 10:42» and the row «Último que funcionó», with the day when the success was not today. |
| `get_outbox_summary` | How long the computer has been offline and the records in the outbox. The core admits annotators, experts and specialists only, and logs each refusal as an attempt ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)), so the window never asks a person with other roles. | The pill's «1 h», the row «Sin conexión» and the outbox of a stopped exchange (E2). |
| `get_exchange_report` | What the last completed exchange sent, received and changed. | The rows «Enviado», «Recibido», «Cambió de estado», «Fotos que esperan», «Falta» (E14) and «No cupieron» (E7). |
| `get_first_synchronisation_plan` | The computer's key, the volume to receive and the time it takes. Read only when no exchange has ended. | The rows of the first exchange (UC-10 V2.1). |
| `synchronise` | Nothing. The request sends the trigger «Request» and the scope. | «Sincronizar ahora», and the exchange that follows a new key (E12). |
| `list_notices` | The person's unread notices. | The row «Sin sellos» of a coordinator (E11). |
| `list_open_assignments` | Her open assignments, each with its batch and readable code. The core admits annotators, experts, specialists and coordinators. | The batch that each line of «No cupieron» names by its code ([D-348](../decisions.md#phase-2-requirements-september-to-november-2026), E7). |
| `make_computer_key` | Nothing. | «Crear una llave nueva», then `synchronise` with records and media ([D-601](../decisions.md#phase-2-requirements-september-to-november-2026), E12). |

The core names `exchange` on the socket when new records enter the outbox and when an exchange starts or ends ([D-1114](../decisions.md#how-the-coding-runs), reopenable). The message carries the name alone, as each list's does, so it holds no data of a person. The pill therefore counts an answer that could not leave as soon as PACHA saves it, with the dialog closed. A name that fails to leave is logged and never undoes the act.

## The states the screen shows

The following table gives the standing and what the pill and the dialog say:

| Standing | Pill | Dialog |
|---|---|---|
| Never synchronised (V2) | «Sin sincronizar» | «Primera sincronización de esta computadora» with the key, the volume and the time, and the amber button as the confirmation. |
| Synchronised, nothing waits (main, V1) | «Sincronizado» | «Sincronizado a las 10:42», the report, the switch and the amber button. The title says «ayer» or the date when the success was not today. |
| A file lost or without stamps, or photos that did not fit (E14, E11, E7) | Unchanged | The report adds «Falta», with the computer, folder and number of each missing file, or «No cupieron», with the batch, the room needed and the room free. A coordinator also reads «Sin sellos», with each file that went a day without its two stamps. |
| Synchronised, records wait | «Por enviar: 4» | The same dialog, with «Por enviar» counting the records. |
| Photos wait (V3) | Unchanged | The report adds «Fotos que esperan». With the switch on, the request sends records only. |
| Offline (E1) | «Sin conexión · 1 h · 2 por enviar» | «Sin conexión», the last time it worked with its day, how long, and the outbox. «Sincronizar ahora» is soft. |
| Full or refused store (E3) | «Nube llena · 4 por enviar» or «Nube no acepta · 4 por enviar» | The cause, its remedy, the rule of [D-594](../decisions.md#phase-2-requirements-september-to-november-2026), the last time it worked and the outbox. |
| Stopped halfway (E2) | «Intercambio cortado» | «El intercambio se cortó a la mitad», what did not apply, the last time it worked and the outbox. |
| New key needed (E12) | «Falta una llave» | «Esta computadora parece restaurada o clonada»: what PACHA saw, why it stops, what to do and the outbox. The amber button is «Crear una llave nueva», and no request shows. |
| New key made (E12) | «Por enviar: 4» until an exchange ends, then as that exchange ends | Until the core asks for another key, a line says that the new key is made and waits for a coordinator's countersignature ([D-954](../decisions.md#records-and-trust)). After the exchange, the report adds «Quitado de la bandeja». |
| New key not made (E12, E3.1) | «Falta una llave» | An error band, and no exchange runs. When the cloud store did not answer or takes no write, the band says that the key needs the cloud and that nothing was saved ([D-594](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Request under way | «Sincronizando…» | The button is busy and a line says that the exchange can take minutes. |
| Request refused or unanswered | Unchanged | An error band that names no cause; the standing says what the core logged. |
| Core silent | «Sincronización» | A line that says PACHA does not respond yet, with «Cerrar» only. |

The failure standings hide the switch, as frame 755:103675 draws none. The switch counts only where it shows, so a request after a failure sends records and media again.

«Sincronizar ahora» is amber after a plain success, before the first exchange and while the exchange of a new key is still to run. The button turns soft in a failure, as frame 755:103675 draws it. A report that shows an exception or what a new key removed also keeps it soft, as frames 756:104529, 754:103150 and 754:104260 do.

## Refinements of the Figma, with their reasons

The following points depart from the frames of this task, for the Figma to be reconciled at the end ([D-1117](../decisions.md#how-the-coding-runs)):

| Point | Figma | Code | Reason |
|---|---|---|---|
| Counts in the rows | «3 respuestas y 1 duda», «41 respuestas de otras personas y 12 fotos» (51:2790). | «3 registros», «41 registros de otras personas y 12 fotos». | The report counts records, not answers and doubts. |
| Photos that wait | «2 412 de la tarjeta…», with the card's code (51:2790). | «2 412 fotos». | The report lists media identifiers and no card. The row counts media and says «fotos» as the frame does. |
| Pill of a full store | «Por enviar: 4» for the annotator and «Sincronizado» for the coordinator (755:103675, 755:104740). | «Nube llena · 4 por enviar», or «Nube llena» with nothing waiting. | The pill must say that acts need the cloud ([D-594](../decisions.md#phase-2-requirements-september-to-november-2026)), and a green «Sincronizado» says the opposite. |
| Dialog of the coordinator's full store | The title «Sincronizado a las 10:40» with the report and a row «Nube llena» (755:104740). | The layout of frame 755:103675 for every person. | The core keeps no report for an exchange that met a full store, and the title's time is the last success, not the moment the store filled. |
| Name of the drive | «La unidad «Pacha» no acepta más archivos» (755:103675). | «La nube no acepta más archivos». | No operation names the drive, and the software names no organisation or vendor ([D-1082](../decisions.md#repository-release-and-documents)). |
| Names in the subtitles | The computer's name and the person's name (frames 755:103675, 754:102443, 754:103150, 754:104260 and 756:104529). | Left out. | No operation gives the computer's name. |
| Case and decision chips | «Casos V1, V2, V3 · UC-10», «Variantes y excepciones · UC-10 (38)» and «Decidido el 20/10 ([D-591](../decisions.md#phase-2-requirements-september-to-november-2026), [D-594](../decisions.md#phase-2-requirements-september-to-november-2026))». | Left out. | They belong to the review prototype, not to the product. |
| Link «Ver los seis pasos» | A link in frames 755:103675 and 755:104740, with no list. | A button in every standing with a report, which opens the six steps as a numbered list. | The task asks the report to say the six steps; the frames draw the link only. The steps are worded from UC-10's step 2 and [D-583](../decisions.md#phase-2-requirements-september-to-november-2026). |
| Day of the last success | A time of day only: «a las 10:42», «a las 10:35:22» (51:2790, 755:103675). | «a las 8:12» for today, «ayer a las 8:12» for yesterday, «el 14 de noviembre a las 8:12» for an earlier day and «el 14 de noviembre de 2025 a las 8:12» for a day of an earlier year, in the title and in the row «Último que funcionó». | The frames lack the state of a success that is not from today, and a time alone reads as today, as a date without its year reads as this year. UC-10 E1.1 and E3.1 say when the computer last synchronised, and a coordinator who works offline for days sees no time offline to correct it. |
| Look of «Ver los seis pasos» | A link of 13 px, weight 700, underlined, in «Marca/bosque» #12371F (text style 322:40124) in frames 755:103675 and 755:104740. | The design system's text button: 15 px, weight 800, «Estados/éxito tinta», underlined on hover. | The frame's link is the only one of its kind and has no component, states or focus ring, while every other action without a fill is a text button. The Figma should draw the link as the text button when it is reconciled. |
| Pill height | 30 px on the annotation canvas and 32 px on the home. | 32 px on every screen. | One pill serves every screen. |
| Dialog size | 560 px with 28 px of padding and medium values for the main flow (51:2790); 600 px with 24 px of padding and bold values for E3 (755:103675), and the same 600 px for the coordinator's success (755:104740). | The success standings follow 51:2790 and the failure standings follow 755:103675. | Each frame is the one of its flow. The revision of 22 October draws every dialog of UC-10 at 600 px, so the Figma should settle on one size when it is reconciled. |
| Row labels | «Neutros/tinta 3». | «Neutros/tinta 2». | Tinta 3 reaches 3.0:1 on white and never carries text ([D-1106](../decisions.md#rules-of-the-code)). |
| Neutral pill | None. | A line and an ink of «Neutros/tinta 2». | The state before the core answers lacks a frame; the line follows the work pill. |
| Icons | Phosphor's cloud-check, cloud-arrow-up and cloud-slash. | Strokes of the same names in `glyphs.tsx`. | The Phosphor package fails the twelve-month rule of [D-1051](../decisions.md#technology-of-the-modules). |
| File numbers of E12 | «El último archivo de esta llave es el 0003 … esta computadora recuerda el 0002» (754:102443). | «En la nube hay un archivo firmado con la llave de esta computadora que ella no recuerda haber enviado». | No operation gives the two numbers. |
| Records removed after a new key | A row that names the answer «Puma» that left the outbox (754:103150). | «Lo que la nube ya tenía no se envía otra vez», with no list, over the frame's grey line. | No operation lists those records, and a count taken from the size of the outbox would be wrong when new records arrive meanwhile. |
| Notice of the new key | A dark toast with the start of the key, «Llave nueva 56bf1927… registrada bajo…» (754:103150). | A line under the rows, without the start of the key. | `make_computer_key` returns nothing, so the window does not know the key. The line stays in the dialog because it also says that other computers wait for a countersignature ([D-954](../decisions.md#records-and-trust)), and a brief notice leaves after five seconds. |
| Note of a missing file | «Lo vio al mirar la nube: el número siguiente ya está. Lo demás se aplica igual.» (754:104260). | «Lo demás se aplicó igual. Una computadora que tenga ese archivo lo vuelve a subir.» | A computer also names a file that it holds and no longer finds in the store, the last file of a series included, which no next number follows (UC-10 E14.1). The report does not say which case a file is. |
| Person of a computer | «Falta el archivo 0003» followed by a person's name (754:104260). | «El archivo 0003 de la computadora 9c41ab07, en la carpeta compartida». | No operation names the person of a computer's key. UC-10 E14 names the file by its computer and number. |
| Fields without stamps | «3 campos dependen …», «Aviso enviado» and «Constancia» (756:104529). | «Sin sellos», from a coordinator's unread notices, worded in the past. | No operation gives the fields or the witness, and the core keeps a notice after the stamps arrive. |
| Files that wait now | The card «Ningún notario responde» (237:31216). | The step «Empaquetar» of the six steps says what happens to a file without its stamps. | No operation says whether a file waits for its stamps now. |
| Weekly bundle | A row «Paquetes semanales» with the files and their size (749:101576). | No row: the records show as in any exchange. | `get_exchange_report` has no field for a bundle, which the core alone packs ([D-596](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Erasures and blanked text | Erased photos, answers and messages without text, and a repacked week (959:175346). | No rows: the report counts the records and the changed fields. | `get_exchange_report` has no field for them. |
| Cards of E2, E7 and E11 | A card over the annotation canvas with «Entendido». | Their sentences in the dialog of the exchange; no card. | The cards belong to the review prototype, and the dialog holds what the core says. |
| States without a frame | None. | The first exchange (V2), the offline dialog (E1), the dialog of a stopped exchange (E2), the exchange under way, a refused request, a new key that was not made or whose exchange got no answer, and a silent core. | The frames draw the pill of E1 only; the texts come from UC-10 and the contracts. |

## Open points

The following points stay open:

- A coordinator sees no time offline, because `get_outbox_summary` admits annotators, experts and specialists only ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). The window reads it only for those roles, so no refused attempt enters the log of refused acts; the planner may widen the role matrix.
- The report has no field for the weekly bundle (V4), the erasures and blanked text (V7) or the records that left the outbox (E12). The planner may add those fields to `get_exchange_report`.
- No operation says which files wait for their stamps now (E11) or whose computer a key belongs to (E14).
- The core leaves `media_not_fitted` empty, because the design does not yet say which record tells that the photos of a batch did not fit (E7). The row «No cupieron» does not show until the core fills that field.
- A window that restarts while the core still asks for a new key offers one again, since the core asks until its next exchange ends.
- A shortfall of a batch that is not among her open assignments names no batch.
- UC-10 V2 says that only after the first exchange can she start working. The window offers no such gate yet.

## Tests

The following tests cover the part:

- Unit tests in `sync-view.test.ts`, `texts.test.ts`, `dialog-content.test.ts` and `unstamped-files.test.ts`: each outcome maps to its standing, each standing offers or hides the request and the switch, each role is admitted to the outbox summary or refused, durations read back, each row and pill reads in the singular and the plural, and the article of the hour changes at 0:30 and 1:05. A time of today reads alone, and a time of an earlier day names its day, with the year when the day is from an earlier year. A fixed present replaces the clock. The unit tests also cover the sentences of a missing file, of a shortfall and of a file without stamps, the reading of the notices, the codes of the batches, the colour of the button, and the pill and the rows before and after a new key.
- Integration tests of the running core: a saved answer names `exchange` once on the socket, a failed naming leaves the answers saved, and an exchange names it at its start and at its end, also when it breaks (`test_core_silent_store.py`, `test_core_exchange_announcements.py`). A test of the outbox checks that it calls its listener once, after the commit, only when new records entered.
- Component tests in `Synchronisation.test.tsx` against a fake core that moves from one exchange to the next: the four reads name the person, a socket message and an opening reread them, a saved answer turns «Sincronizado» into «Por enviar: 1» with the dialog closed, a status read that the core refuses with a 403 or a 500 leaves the pill at «Sincronización» and reads no plan, a coordinator's pill never asks for the outbox summary, the request sends the right scope, the switch counts only where it shows, a busy request sends once, a refusal and a silent core show a band, and the six steps open in order. No test waits on a timer: `act` flushes the pending work before each absence is asserted.
- Component tests of the exceptions in the same file. A new key calls `make_computer_key` then `synchronise`, is made once, is offered again only when the core asks again, and sends no exchange when the core refuses or does not answer. A shortfall reads her open assignments, only a coordinator is asked for notices, and the outbox of a stopped exchange comes from the summary or, for a coordinator, from the status.
- Stories in `Synchronisation.stories.tsx`, one per state, with the accessibility add-on.
- Playwright in `e2e/synchronisation.spec.ts`: axe on each state's story in both modes, keyboard-only paths from the pill to the six steps and from the restored computer to its new key, and baselines at 1440, 1024 and 640 px for a reviewer to approve against frames 51:2790, 755:103675, 62:8867, 756:104529, 754:102443, 754:103150 and 754:104260 and the cards of E2 and E7. The state after a key whose exchange got no answer has no frame.
