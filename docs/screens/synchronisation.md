# Synchronisation: a pill and a dialog on every top bar

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

This page describes how the window shows the person whether her computer is synchronised (UC-10). A pill at the end of every top bar says it at a glance: «Sincronizado», «Por enviar: 4», «Sin conexión · 1 h · 2 por enviar» or «Nube llena». The pill opens a dialog with the report of the last exchange, what waits in the outbox, a switch to send records now and photos later, the button «Sincronizar ahora» and the six steps of an exchange in plain words ([D-583](../decisions.md#phase-2-requirements-september-to-november-2026)). The screen covers the main flow, the variants V1 to V3 and the exceptions E1 and E3; the other exceptions of UC-10 belong to later screens. A time of an earlier day names its day, and also the year when the day is from an earlier year. The window asks for the time offline only of the roles that the core admits to it. The code lives in `window/src/renderer/screens/synchronisation/`.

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
| Current person | The person whose identifier every call carries, given to the screens by `CurrentPersonProvider`. | `get_exchange_status` names her as `member`. |

## Where the screen opens

The screen has no route of its own. The pill sits in the top bar's `tools` of the application frame, before the pill of the background work and the bell, and the dialog opens over the page. The pill hides until a person has entered with her account, and the application hands it her roles. The following table gives each part and the Figma frame it follows ([D-1117](../decisions.md#how-the-coding-runs)):

| Part | Opens from | Figma frame |
|---|---|---|
| Pill `SynchronisationTools` | The top bar of every screen. | «Navegación/Sincronización» [395:691] and the pills of frames 62:8867, 755:103675 and 755:104740 |
| Dialog `SynchronisationDialog` | The pill. | «Sincronización (UC-10 paso 2, V1–V3)» [51:2790] and the revision of 22 October [749:101575], frames 755:103675 and 755:104740 |

## The operations the screen calls

Every call names the person who acts. The first four run together at the start, at each `background_tasks` message of the socket, after each request and each time the dialog opens ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)); the third runs only for the roles that the core admits:

| Operation | Gives | Used for |
|---|---|---|
| `get_exchange_status` | How the last exchange ended and the records in the outbox. A 404 says that none has ended. | The standing and the pill's count. |
| `get_last_synchronisation` | When the last exchange that succeeded ended. | The title «Sincronizado a las 10:42» and the row «Último que funcionó», with the day when the success was not today. |
| `get_outbox_summary` | How long the computer has been offline. The core admits annotators, experts and specialists only, and logs each refusal as an attempt ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)), so the window never asks a person with other roles. | The pill's «1 h» and the row «Sin conexión». |
| `get_exchange_report` | What the last completed exchange sent, received and changed. | The rows «Enviado», «Recibido», «Cambió de estado» and «Fotos que esperan». |
| `get_first_synchronisation_plan` | The computer's key, the volume to receive and the time it takes. Read only when no exchange has ended. | The rows of the first exchange (UC-10 V2.1). |
| `synchronise` | Nothing. The request sends the trigger «Request» and the scope. | «Sincronizar ahora». |

## The states the screen shows

The following table gives the standing and what the pill and the dialog say:

| Standing | Pill | Dialog |
|---|---|---|
| Never synchronised (V2) | «Sin sincronizar» | «Primera sincronización de esta computadora» with the key, the volume and the time, and the amber button as the confirmation. |
| Synchronised, nothing waits (main, V1) | «Sincronizado» | «Sincronizado a las 10:42», the report, the switch and the amber button. The title says «ayer» or the date when the success was not today. |
| Synchronised, records wait | «Por enviar: 4» | The same dialog, with «Por enviar» counting the records. |
| Photos wait (V3) | Unchanged | The report adds «Fotos que esperan». With the switch on, the request sends records only. |
| Offline (E1) | «Sin conexión · 1 h · 2 por enviar» | «Sin conexión», the last time it worked with its day, how long, and the outbox. «Sincronizar ahora» is soft. |
| Full or refused store (E3) | «Nube llena · 4 por enviar» or «Nube no acepta · 4 por enviar» | The cause, its remedy, the rule of [D-594](../decisions.md#phase-2-requirements-september-to-november-2026), the last time it worked and the outbox. |
| Stopped halfway (E2), new key needed (E12) | «Intercambio cortado» or «Falta una llave» | A short text. A computer that waits for a new key offers no request. |
| Request under way | «Sincronizando…» | The button is busy and a line says that the exchange can take minutes. |
| Request refused or unanswered | Unchanged | An error band that names no cause; the standing says what the core logged. |
| Core silent | «Sincronización» | A line that says PACHA does not respond yet, with «Cerrar» only. |

The failure standings hide the switch, as frame 755:103675 draws none. The switch counts only where it shows, so a request after a failure sends records and media again.

## Refinements of the Figma, with their reasons

The following points depart from the frames of this task, for the Figma to be reconciled at the end ([D-1117](../decisions.md#how-the-coding-runs)):

| Point | Figma | Code | Reason |
|---|---|---|---|
| Counts in the rows | «3 respuestas y 1 duda», «41 respuestas de otras personas y 12 fotos» (51:2790). | «3 registros», «41 registros de otras personas y 12 fotos». | The report counts records, not answers and doubts. |
| Photos that wait | «2 412 de la tarjeta MPC…» (51:2790). | «2 412 fotos». | The report lists media identifiers and no card. The row counts media and says «fotos» as the frame does. |
| Pill of a full store | «Por enviar: 4» for the annotator and «Sincronizado» for the coordinator (755:103675, 755:104740). | «Nube llena · 4 por enviar», or «Nube llena» with nothing waiting. | The pill must say that acts need the cloud ([D-594](../decisions.md#phase-2-requirements-september-to-november-2026)), and a green «Sincronizado» says the opposite. |
| Dialog of the coordinator's full store | The title «Sincronizado a las 10:40» with the report and a row «Nube llena» (755:104740). | The layout of frame 755:103675 for every person. | The core keeps no report for an exchange that met a full store, and the title's time is the last success, not the moment the store filled. |
| Name of the drive | «La unidad «Pacha» no acepta más archivos» (755:103675). | «La nube no acepta más archivos». | No operation names the drive, and the software names no organisation or vendor ([D-1082](../decisions.md#repository-release-and-documents)). |
| Subtitle of E3 | The computer's name and the person's name (755:103675). | Left out. | No operation gives the computer's name. |
| Case and decision chips | «Casos V1, V2, V3 · UC-10», «Variantes y excepciones · UC-10 (38)» and «Decidido el 20/10 ([D-591](../decisions.md#phase-2-requirements-september-to-november-2026), [D-594](../decisions.md#phase-2-requirements-september-to-november-2026))». | Left out. | They belong to the review prototype, not to the product. |
| Link «Ver los seis pasos» | A link in frames 755:103675 and 755:104740, with no list. | A button in every standing with a report, which opens the six steps as a numbered list. | The task asks the report to say the six steps; the frames draw the link only. The steps are worded from UC-10's step 2 and [D-583](../decisions.md#phase-2-requirements-september-to-november-2026). |
| Day of the last success | A time of day only: «a las 10:42», «a las 10:35:22» (51:2790, 755:103675). | «a las 8:12» for today, «ayer a las 8:12» for yesterday, «el 14 de noviembre a las 8:12» for an earlier day and «el 14 de noviembre de 2025 a las 8:12» for a day of an earlier year, in the title and in the row «Último que funcionó». | The frames lack the state of a success that is not from today, and a time alone reads as today, as a date without its year reads as this year. UC-10 E1.1 and E3.1 say when the computer last synchronised, and a coordinator who works offline for days sees no time offline to correct it. |
| Look of «Ver los seis pasos» | A link of 13 px, weight 700, underlined, in «Marca/bosque» #12371F (text style 322:40124) in frames 755:103675 and 755:104740. | The design system's text button: 15 px, weight 800, «Estados/éxito tinta», underlined on hover. | The frame's link is the only one of its kind and has no component, states or focus ring, while every other action without a fill is a text button. The Figma should draw the link as the text button when it is reconciled. |
| Pill height | 30 px on the annotation canvas and 32 px on the home. | 32 px on every screen. | One pill serves every screen. |
| Dialog size | 560 px with 28 px of padding and medium values for the main flow (51:2790); 600 px with 24 px of padding and bold values for E3 (755:103675), and the same 600 px for the coordinator's success (755:104740). | The success standings follow 51:2790 and the failure standings follow 755:103675. | Each frame is the one of its flow. The revision of 22 October draws every dialog of UC-10 at 600 px, so the Figma should settle on one size when it is reconciled. |
| Row labels | «Neutros/tinta 3». | «Neutros/tinta 2». | Tinta 3 reaches 3.0:1 on white and never carries text ([D-1106](../decisions.md#rules-of-the-code)). |
| Neutral pill | None. | A line and an ink of «Neutros/tinta 2». | The state before the core answers lacks a frame; the line follows the work pill. |
| Icons | Phosphor's cloud-check, cloud-arrow-up and cloud-slash. | Strokes of the same names in `glyphs.tsx`. | The Phosphor package fails the twelve-month rule of [D-1051](../decisions.md#technology-of-the-modules). |
| States without a frame | None. | The first exchange (V2), the offline dialog (E1), the stopped exchange (E2), the new key (E12), the exchange under way, a refused request and a silent core. | The frames draw the pill of E1 only; the texts come from UC-10 and the contracts. |

## Open points

The following points stay open:

- A coordinator sees no time offline, because `get_outbox_summary` admits annotators, experts and specialists only ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). The window reads it only for those roles, so no refused attempt enters the log of refused acts; the planner may widen the role matrix.
- The texts of E2 and E12 are short stand-ins. Issue #493 gives those exceptions their own frames and acts.
- UC-10 V2 says that only after the first exchange can she start working. The window offers no such gate yet.
- The core announces no list for exchanges. The pill reads again at each `background_tasks` message and each time the dialog opens, so an exchange that adds no task shows at the next opening.
- The banner of the canvas, «1 hora sin conexión», belongs to UC-02 E3 and to issue #266.

## Tests

The following tests cover the part:

- Unit tests in `sync-view.test.ts`, `texts.test.ts` and `dialog-content.test.ts`: each outcome maps to its standing, each standing offers or hides the request and the switch, each role is admitted to the outbox summary or refused, durations read back, each row and pill reads in the singular and the plural, and the article of the hour changes at 0:30 and 1:05. A time of today reads alone, and a time of an earlier day names its day, with the year when the day is from an earlier year. A fixed present replaces the clock.
- Component tests in `Synchronisation.test.tsx` against a fake core that moves from one exchange to the next: the four reads name the person, a socket message and an opening reread them, a status read that the core refuses with a 403 or a 500 leaves the pill at «Sincronización» and reads no plan, a coordinator's pill never asks for the outbox summary, the request sends the right scope, the switch counts only where it shows, a busy request sends once, a refusal and a silent core show a band, and the six steps open in order. No test waits on a timer: `act` flushes the pending work before each absence is asserted.
- Stories in `Synchronisation.stories.tsx`, one per state, with the accessibility add-on.
- Playwright in `e2e/synchronisation.spec.ts`: axe on each state's story in both modes, one keyboard-only path from the pill to the six steps, and baselines at 1440, 1024 and 640 px for a reviewer to approve against frames 51:2790, 755:103675 and 62:8867.
