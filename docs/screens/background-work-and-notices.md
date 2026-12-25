# Background work and notices: a pill and a bell on every top bar

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

This page describes how the window shows the person's background work (UC-50) and her notices (UC-51 V2). A pill at the end of every top bar says what PACHA does and opens the dialog «Lo que PACHA está haciendo». There she filters her tasks and cancels, retries or dismisses one. A bell opens the screen «Avisos», where she reads her notices and marks them read. Both lists reread at each message of the core's socket ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), which the core does not send yet.

When PACHA opens, the window checks the disk's lock and recovers her work (UC-50 V3.1). PACHA keeps the computer awake while a model runs, also with the window closed (S8 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The code lives in `window/src/renderer/screens/background-work/`.

## Background

The following table defines the terms this page uses:

| Term | Definition | Example |
|---|---|---|
| Background task | A long operation of this computer that the core lists with its state and progress. | An upload of 6 photos, 1 of 6 done, about 15 minutes left. |
| Pill | The rounded button at the end of the top bar that sums up the background work. | «Ejecutando el modelo · 66 % · 1 más». |
| Notice | A short message that PACHA leaves the person when something that concerns her changes. | «Respondieron tu duda sobre la secuencia RIV03_R1-0412». |
| Read mark | The mark that a notice was read; it stays on this computer and never becomes a record ([D-992](../decisions.md#phase-2-requirements-september-to-november-2026)). | Under «Solo sin leer», a marked notice leaves the list. |
| Disk lock | The encryption of the computer's disk, which protects the data of a lost computer. | BitLocker on Windows, FileVault on a Mac. |
| Keep-awake | Electron's power-save blocker, which stops the computer from sleeping. | Held while an evaluation runs; released when it ends. |
| Unlisted route | A row of the route table that the sidebar does not show. | `#/avisos`, which only the bell opens. |
| Current person | The person whose identifier every call carries, given to the screens by `CurrentPersonProvider`. | `list_notices` names her as `member`. |

## The screens and their routes

The following table gives each part, where it opens and the Figma frame it follows ([D-1117](../decisions.md#how-the-coding-runs)):

| Part | Opens from | Figma frame |
|---|---|---|
| Pill `BackgroundWorkTools` | The top bar of every screen. | «Navegación/Trabajo en segundo plano» [368:43782] |
| Dialog `BackgroundWorkDialog` | The pill. | «Trabajo en segundo plano (UC-50)» [51:2836] and the case screens [398:88275] |
| Bell | The top bar of every screen; a link to `#/avisos`. | «Navegación/Campana» [368:43793] |
| Screen `NoticesScreen` | The bell; the route `avisos`, out of the sidebar. | «Avisos: lo que te espera» [128:13338] |

## The operations each part calls

Every call names the person who acts, which `CurrentPersonProvider` hands down once `get_signed_in_person` has named her:

| Operation | Called by | When |
|---|---|---|
| `list_background_tasks` | Pill and dialog, one list for both | At the start and at each `background_tasks` message of the socket. |
| `get_cancel_warning` | Dialog | When she presses «Cancelar»; a warning asks for a second word (UC-50 V1.1). A failed read shows a band and cancels nothing. |
| `cancel_task`, `retry_task`, `dismiss_task` | Dialog | On «Cancelar», «Reintentar» and «Descartar», each shown only when the core offers it. |
| `list_notices` | Notices screen | At the start, at each change of filter and at each `notices` message. |
| `mark_notices_read` | Notices screen | On «Marcar como leído» of one notice, or «Marcar todo como leído». |

`get_background_task` stays unused, because the list already gives each task whole.

## The states the screens show

The dialog files each task under one chip, and the chips count them:

| Chip | Task states |
|---|---|
| «En curso» | Running, Queued, WaitingForDailyLimit and Stopping. Stopping reads «se detiene en el próximo punto seguro» (UC-50 E2). |
| «Terminadas» | Finished, with the time it ended, as «terminada a las 10:52 · 6 fotos». |
| «Fallidas» | Failed, Interrupted and Cancelled, each with its reason. A cancelled task that keeps nothing reads «se descartó entera», with no count and no bar, and how many days it stays. |

Three cancelled tasks keep work: a training run keeps its checkpoint, an archive import its finished cards, and a photo transfer the photos it moved (UC-50 V1.2, V5). A cancelled download therefore reads its count, as «40 de 120 · queda cinco días más en la lista», and the restart skips those photos. No task under «Terminadas» or «Fallidas» shows a time left, although the core still sends the last one it computed.

A task behind another person's shows only «Espera una tarea de otra persona en esta computadora» ([D-936](../decisions.md#phase-2-requirements-september-to-november-2026)). Before the core answers, both parts say that PACHA does not respond yet. Before a person enters, the pill hides and the notices screen asks her to enter. The pill also hides while PACHA checks the computer at its opening. After a failed act, a band says that the core refused it or that no answer came, and names no other cause.

## Refinements of the Figma, with their reasons

The table covers the frames of this task: 51:2836, 368:43782, 368:43793, 128:13338 and the cases V1, V2, V3, V4 and E2 of 398:88275. Case V3 is the frame «UC-50 V3 · PACHA arranca tras un corte de luz» [942:153877], and the warning of an unlocked disk also follows the frame of UC-44 V7 [960:184207]. The cases V5 and E1 of 398:88275 arrive with a later task. The following points depart from these frames, for the Figma to be reconciled at the end ([D-1117](../decisions.md#how-the-coding-runs)):

| Point | Figma | Code | Reason |
|---|---|---|---|
| Task title | Names the card or the run: «Importación de la tarjeta MPC…», the pill's «Importando MPC… · 62 %» (368:43782), «Ejecución 19», «Evaluación 14» (case V1) and «Exportación de «Monitoreo 2024»» (case V2). | Names the kind, as «Importación de una tarjeta», «Importando · 62 %», «Ejecución de entrenamiento» and «Evaluación». | The contract's task carries no subject; frame 942:154810 already names the kind alone. |
| Units of a count | «4 de 6 fotos» (51:2836) and «6 de 10 ejecuciones terminadas» (case V1). | «4 de 6» and «6 de 10». | The task's counts carry no unit. |
| Daily limit of an upload | «menos de un día al límite diario de 750 GB de Drive», and the footnote's «al límite diario de Drive, como 5,3 días para 4 TB» (51:2836). | «menos de un día al límite diario», and the footnote's «al límite diario del almacenamiento». | The task names no storage and no limit. |
| Speed of a copy | «55 MB a 0,5 Mbit/s» (51:2836). | Not shown; the count stands in its place, as «1 de 6». | The contract's `speed` has no unit yet; the row shows it once the design names one. |
| End of a finished task | «terminada a las 10:52» for a task of today (51:2836), and «terminada» with no time (case V2). | «terminada a las 10:52»; a task of an earlier day adds «ayer» or its date, as «terminada el 10 de noviembre a las 9:30». | One form says when a task finished. The contract's task carries no end time, so the window counts seven days back from `listed_until`. |
| Restarted export that continues | «sigue con la versión 7 de la regla de consenso y los 1 282 archivos de registro con que empezó» (case V2). | The count and the time left alone. | The task names no rule version and no record files. |
| Dismissed import | «se descartaron los 211 archivos; para importarla, empieza otra vez desde el archivo 1 · queda siete días en la lista» (case V4). | «se descartó entera · queda siete días más en la lista». | The counts carry no unit, and the task names no point to start from. Case V1 writes «se descartó entera» and «más» for the same state. |
| Dismissed upload | The line starts with «descartada:» and shows no count (case V4). | The line starts with «sigue detenida» and ends with the count, as «2 de 6». | The core lists a dismissed task as cancelled (UC-50 V4.2), and the task does not say which act ended it. The count tells how many photos the restart skips (V5). |
| Cancelled archive import | Not drawn. | «se descartó la tarjeta en curso · conserva 30 tarjetas terminadas». | UC-50 V1.2 keeps the finished cards; a cancelled task that keeps nothing reads «se descartó entera». |
| Line of a cancelled training run | «se canceló en la época 10; conserva el punto de control de la época 9 siete días» (case V1). | «9 de 24 · conserva el punto de control de la época 9 siete días · queda cinco días más en la lista». | The task carries the epochs done and the checkpoint kept, not the epoch under way at the cancel. The days count down from `listed_until`, as on every cancelled task. |
| Warning before cancelling an evaluation | «Si la cancelas, se pierden las horas de las 6 ejecuciones ya terminadas (de 10).» (case V1). | «Si la cancelas, se pierden 14 horas de ejecuciones ya terminadas.» | `get_cancel_warning` returns the hours thrown away and no count of runs (UC-50 V1.1). |
| Note under the list | Each case ends on a note of its own, such as «La sincronización y los borrados, como vaciar la «Papelera», no ofrecen «Cancelar».» (cases V1, V2 and V4). | The footnote of 51:2836 at every opening. | The dialog lists every task at once and cannot tell which note applies. |
| «Cerrar» on a finished task | A text button per row. | None. | No operation removes a finished task; it stays seven days. The dialog's own «Cerrar» closes it. |
| Notices of the check of the cloud store | The bell on a photo that fails its check and on a foreign file, frames «Pantalla · UC-10 E20» [959:170910] and «Pantalla · UC-10 E24» [959:172536]. | The row's title is a Spanish sentence worded from the notice's JSON text, with the plain row's tile and no act. A notice of another cause under the same kind keeps its text. | The Figma key had expired, so the frames were not read. The window task #496 gives each kind the tile, title and act of its frame. |
| «Empezar otra vez» | On a cancelled upload (case V4). | None. | UC-50 V5 has no operation in this task. |
| «Retomar desde el punto de control» | On the cancelled training run (case V1). | None. | A new run from the checkpoint belongs to UC-29 V4, which has no operation in this task. |
| Grey lines, counts, footnote | «Neutros/tinta 3». | «Neutros/tinta 2». | Tinta 3 reaches 3.0:1 on white and never carries text ([D-1106](../decisions.md#rules-of-the-code)). |
| Pill and bell lines | «Neutros/línea». | «Neutros/tinta 2». | Línea stands 1.25:1 from white, under the 3:1 of a control. |
| Notice rows | A title, a detail, an act such as «Revisar», and a tile per kind. | The core's text, «Sin leer» or «Leído», and «Marcar como leído». | The notice carries one text; the acts open other use cases (UC-51 V1). |
| Second filter of «Avisos» | «Sin leer · 5», «Todos», «Escalaciones», «Sistema». | Left out. | `list_notices` filters by Unread or All only, and no design files kinds under the other two. |
| Empty and waiting lists | None. | A plain line or an info band. | The frames lack these states. |
| A failed act or warning read | None. | An error band above the list. | The frames lack these states; without the warning, the dialog cancels nothing (UC-50 V1.1). |
| Cause of an interruption | «interrumpida porque se apagó la computadora», under the import and the backup copy (case V3). | No cause beside the chip «Interrumpida». | The recovery gives the task no cause, and it marks a task interrupted after a quit as after a power cut (UC-50 V3.1). |
| Next file of an interrupted import | «211 de 400 archivos terminados; al reintentar sigue con el archivo 212» (case V3). | «211 de 400». | The counts carry no unit, and the task names no point to continue from. |
| A task that continues by itself | «continúa sola», under the upload and the Epicollect fetch (case V3). | No such words. | The task does not say that the recovery continued it, and its chip already reads «En curso». |
| Band of the start after a power cut | «PACHA reconstruyó el archivo de registro que quedó a medias y sincronizó lo que faltaba.» (case V3). | Not shown. | No operation says that PACHA rebuilt a record file, and PACHA does not yet run the missed synchronisation first ([Desktop shell](../design/desktop-shell.md)). |
| Warning of an unlocked disk at a later opening | Drawn inside the sign-up (UC-44 V7). | A band of the same colours above the wait and every screen, in the notice's «Con acción» [395:703], with «Entendido». | UC-50 V3.1 warns at each opening, and no frame gives that warning a place. Without the button, the band would take room on every screen until she locks the disk. |
| Lock that the warning names | BitLocker, «Cifrado de dispositivo» and FileVault (UC-44 V7). | The one lock of this computer's system. | `get_disk_lock_advice` answers that lock alone, as on the sign-up. |
| Wait while PACHA checks the computer | None. | «PACHA revisa esta computadora» holds the screens. | UC-50 V3.1 checks before she asks anything. |
| A check that fails | None. | The band says that PACHA could not check the disk or recover the work. | The frames lack these states, and a failed check must not stop her work. |

## What happens when PACHA opens

Once the window knows the person, it checks the computer before it shows any screen ([D-577](../decisions.md#records-and-trust), [D-959](../decisions.md#phase-2-requirements-september-to-november-2026)). The window runs the following steps once for each opening:

1. `get_disk_lock_advice` asks whether the disk of this computer is locked (UC-50 V3.1). When the disk is not locked or PACHA cannot read it, an amber band says so at once, above the wait.
2. `recover_background_work` then sets the person's network tasks under way to run again and marks the others interrupted ([D-571](../decisions.md#phase-2-requirements-september-to-november-2026), [D-572](../decisions.md#phase-2-requirements-september-to-november-2026)). A task of the current launch keeps its state.
3. The screens show, and the band also says when the core refused the recovery.

While the two calls run, «PACHA revisa esta computadora» holds the screens. A core that does not answer holds them too, and the window asks again every two seconds for what the core has not answered. A refused call does not hold the screens, since the band says what PACHA could not do. «Entendido» closes the lines that the band shows until the next opening, and a line that arrives later still shows.

The founding, the sign-up and the screen that replaces the client run no check, since they show no background work. The code lives in `window/src/renderer/shell/`, in `opening-checks.ts` and `OpeningNotice.tsx`.

## What keeps the computer awake with the window closed

Closing the window keeps PACHA in the system tray ([D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and no page then reports heavy work. The main process then asks the core every 30 seconds who uses PACHA and lists that person's tasks. The main process holds the blocker while a model runs and releases it when the work ends (S8 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The clock stands in for the socket, on which the core sends no message yet.

A read that fails keeps the last state, so a slow core does not let the computer sleep during a run. A core that ended, or a computer with no person, releases the blocker. The watch stops when a window opens, and the pill reports again. The code lives in `window/src/main/closed-window-watch.ts`.

## Tests

The following tests cover the part:

- Unit and property tests in `task-view.test.ts` and `notice-view.test.ts`: the chips split every list whole, durations read back, and one unit of time reads in the singular. A stopped task shows no time left, a task discarded whole shows no count, a cancelled download keeps its count, only a failed or interrupted task turns its bar red, and heavy work holds exactly while a model runs.
- Component tests in `BackgroundWork.test.tsx` against `FakeLocalApi`: each act calls its operation, a socket message rereads the list, the warning asks twice and leaves with the second word, a failed warning read cancels nothing, a task discarded whole draws no bar, and focus returns to the pill.
- `window/src/main/keep-awake.test.ts`: one blocker while heavy work runs, and none for a foreign page.
- `Opening.test.tsx`: the order of the two calls, the warning before the recovery ends, each advice, a refusal, a silent core and its two-second wait, the closing of the band and the screens that run no check.
- `window/src/main/closed-window-watch.test.ts`: with a fake core, the blocker holds while a model runs with the window closed, stays as it was when a read fails and releases after the run ends.
- Stories in `BackgroundWork.stories.tsx`, one per state, with the accessibility add-on: the cases of UC-50, the warning, both bands, an empty filter, the top bar before a person enters, and the notices listed, empty, unanswered, before a person enters and after a failed mark.
- Playwright in `e2e/background-work.spec.ts`: axe on each state's story in both modes, one keyboard-only path from the pill to the notices, and baselines at 1440, 1024 and 640 px for a reviewer to approve.
- Stories in `Opening.stories.tsx` and Playwright in `e2e/opening.spec.ts`: the wait and the warnings with axe, the band closed with the keyboard alone, and its baselines at 1440, 1024 and 640 px in both modes.
- Playwright in `e2e/interrupted-work.spec.ts`: a real core restarts over an import left under way, and the dialog shows it interrupted, with the keyboard alone and axe.
