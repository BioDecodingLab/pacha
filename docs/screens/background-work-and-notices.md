# Background work and notices: a pill and a bell on every top bar

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

This page describes how the window shows the person's background work (UC-50) and her notices (UC-51 V2). A pill at the end of every top bar says what PACHA does and opens the dialog «Lo que PACHA está haciendo». There she filters her tasks, cancels, retries or dismisses one, and starts a cancelled photo transfer again. A bell opens the screen «Avisos», where she reads her notices and marks them read. Both lists follow the core's socket, so a new task shows within a second of its start ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

When PACHA opens, the window checks the disk's lock and recovers her work (UC-50 V3.1). PACHA keeps the computer awake while a model runs, also with the window closed (S8 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The code lives in `window/src/renderer/screens/background-work/`.

A coordinator also reads the notices of UC-10 there: the new computers and keys, what PACHA refused and what stopped. Her dialog «Avisos para coordinadoras» draws them as the Figma's bell does, and a list under the notices holds the acts that do not count.

## Background

The following table defines the terms this page uses:

| Term | Definition | Example |
|---|---|---|
| Background task | A long operation of this computer that the core lists with its state and progress. | An upload of 6 photos, 1 of 6 done, about 15 minutes left. |
| Pill | The rounded button at the end of the top bar that sums up the background work. | «Ejecutando el modelo · 66 % · 1 más». |
| Notice | A short message that PACHA leaves the person when something that concerns her changes. | «Respondieron tu duda sobre la secuencia RIV03_R1-0412». |
| Read mark | The mark that a notice was read; it stays on this computer and never becomes a record ([D-992](../decisions.md#phase-2-requirements-september-to-november-2026)). | Under «Solo sin leer», a marked notice leaves the list. |
| Network task | A task that only waits on the network, which PACHA carries on by itself after a restart ([D-571](../decisions.md#phase-2-requirements-september-to-november-2026)). | An upload, a download, an Epicollect search or a notary stamp. |
| Disk lock | The encryption of the computer's disk, which protects the data of a lost computer. | BitLocker on Windows, FileVault on a Mac. |
| Keep-awake | Electron's power-save blocker, which stops the computer from sleeping. | Held while an evaluation runs; released when it ends. |
| Unlisted route | A row of the route table that the sidebar does not show. | `#/avisos`, which only the bell opens. |
| Current person | The person whose identifier every call carries, given to the screens by `CurrentPersonProvider`. | `list_notices` names her as `member`. |
| Kind of notice | The value of `NoticeKind` that says what a notice is about. | `ComputerAdded` for a new computer. |
| Card | One entry of the coordinator's dialog: a notice, or a file that does not count, with its sentence and «Entendido». | «Computadora nueva. Tania Rosero añadió una computadora.» |
| Act that does not count | A record that PACHA keeps and never applies, such as one signed with a revoked key. | A file of 2 records from a stolen laptop. |
| Access check | The check by which a coordinator's computer finds who else can open a folder of the organisation ([D-595](../decisions.md#phase-2-requirements-september-to-november-2026)). | A link to the shared folder that anyone can open. |

## The screens and their routes

The following table gives each part, where it opens and the Figma frame it follows ([D-1117](../decisions.md#how-the-coding-runs)):

| Part | Opens from | Figma frame |
|---|---|---|
| Pill `BackgroundWorkTools` | The top bar of every screen. | «Navegación/Trabajo en segundo plano» [368:43782] |
| Dialog `BackgroundWorkDialog` | The pill. | «Trabajo en segundo plano (UC-50)» [51:2836] and the case screens [398:88275] |
| Bell | The top bar of every screen; a link to `#/avisos`. | «Navegación/Campana» [368:43793] |
| Screen `NoticesScreen` | The bell; the route `avisos`, out of the sidebar. | «Avisos: lo que te espera» [128:13338] and «Pantalla · UC-10 E28» [959:175746] |
| Dialog `CoordinatorDialog` | `NoticesScreen`, at its first lists or on «Revisar el acceso». | «Pantalla · UC-10 V6», «E12», «E15», «E18» and «E27» [959:168482, 754:103866, 959:169292, 959:170507, 959:173342] |

## The operations each part calls

Every call names the person who acts, which `CurrentPersonProvider` hands down once `get_signed_in_person` has named her:

| Operation | Called by | When |
|---|---|---|
| `list_background_tasks` | Pill and dialog, one list for both | At the start, after each act and at each `background_tasks` message of the socket. One read runs at a time, and a message heard during it asks for one more. |
| `get_cancel_warning` | Dialog | When she presses «Cancelar»; a warning asks for a second word (UC-50 V1.1). A failed read shows a band and cancels nothing. |
| `cancel_task`, `retry_task`, `dismiss_task` | Dialog | On «Cancelar», «Reintentar» and «Descartar», each shown only when the core offers it. |
| `restart_photo_transfer` | Dialog | On «Empezar otra vez», shown only when the core offers it (UC-50 V5.1). |
| `list_notices` | Notices screen | At the start, at each change of filter and at each `notices` message. |
| `mark_notices_read` | Notices screen and coordinator's dialog | On «Marcar como leído» or «Entendido» of one notice, or «Marcar todo como leído». |
| `list_refused_acts` | Notices screen, for a coordinator alone | At the start and at each `notices` or `background_tasks` message of the socket. |
| `get_person` | Notices screen, for a coordinator alone ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)) | Once for each person whom a notice or a refused act names by identifier. |

`get_background_task` stays unused, because the list already gives each task whole.

## The states the screens show

The dialog files each task under one chip, and the chips count them:

| Chip | Task states |
|---|---|
| «En curso» | Running, Queued, WaitingForDailyLimit and Stopping. Stopping reads «se detiene en el próximo punto seguro» (UC-50 E2). |
| «Terminadas» | Finished, with the time it ended, as «terminada a las 10:52 · 6 fotos». |
| «Fallidas» | Failed, Interrupted and Cancelled, each with its reason. A cancelled task that keeps nothing reads «se descartó entera», with no count and no bar, and how many days it stays. |

Three cancelled tasks keep work: a training run keeps its checkpoint, an archive import its finished cards, and a photo transfer the photos it moved (UC-50 V1.2, V5). A cancelled download therefore reads its count, as «40 de 120 · queda cinco días más en la lista», and the restart skips those photos. No task under «Terminadas» or «Fallidas» shows a time left, although the core still sends the last one it computed.

The line under a title adds what the case frames of UC-50 V3, V5 and E1 say:

| Task | What its line says |
|---|---|
| A running network task | «continúa sola» (UC-50 V3.1; [D-571](../decisions.md#phase-2-requirements-september-to-november-2026), [D-572](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Interrupted, with no reason from the core | «interrumpida porque PACHA se cerró o la computadora se apagó». |
| Failed or interrupted, with `CrashOrShutdown` | «hubo un fallo de la tarjeta gráfica o al ejecutar el modelo, PACHA se cerró o la computadora se apagó». The core records this one code for all these causes (W13 of [the Models and datasets design](../design/models-and-datasets.md), UC-29 E3). |
| Failed or interrupted, with a reason | «falló:» or, when interrupted, «interrumpida porque», then the reason. A code of the core reads in Spanish, such as «la memoria gráfica no alcanzó» for `OutOfGraphicsMemory`. |
| Failed or interrupted, with «Reintentar» | What it finished and where the retry continues, as «recibiste 40 de 120; al reintentar sigue con las otras 80» (UC-50 E1, V2.1). A training run says that the retry continues from the last checkpoint. |
| Cancelled photo transfer | The day of a cancelled download, the photos complete, as «2 de 6 completas», and for an upload «recordatorio de hoy: sus fotos aún no están en la nube» (UC-50 V5; [D-936](../decisions.md#phase-2-requirements-september-to-november-2026)). «Empezar otra vez» starts it again. |
| Cancelled photo transfer whose restart the core accepted | «sigue con la próxima sincronización» and the photos complete, with no «Empezar otra vez» until the list gives the task another state (UC-50 V5.1). The window keeps the accepted restart in memory, so PACHA opened again offers it once more. |

The pill tells work from waiting, since a volunteer must tell them apart at a glance (QA-1):

| The list holds | Pill text | Ring |
|---|---|---|
| A task running or stopping | What it does, its share and how many more run or wait, as «Importando · 62 % · 1 más». | Turns. |
| Active tasks that all wait | «En cola» or «Espera el límite diario», and how many more. | Dashed and still. |
| No task running or waiting | «Nada en segundo plano». | Whole and still. |

A task behind another person's shows only «Espera una tarea de otra persona en esta computadora» ([D-936](../decisions.md#phase-2-requirements-september-to-november-2026)). Before the core answers, both parts say that PACHA does not respond yet. Before a person enters, the pill hides and the notices screen asks her to enter. The pill also hides while PACHA checks the computer at its opening. After a failed act, a band says that the core refused it or that no answer came, and names no other cause.

## The coordinators' notices of UC-10

A notice carries one text, so the window words each kind from it (`notice-kinds.ts`), on «Avisos» and on the card of [the home](home.md). A kind without a row in that table, or a text that does not read as its kind's, keeps the plain row with the core's text. The following table gives each kind that this part words:

| Kind | Flow of UC-10 | What it says | Act | In the dialog |
|---|---|---|---|---|
| `ComputerAdded` | V6, E12 | The member who added a computer, or whose restored computer made a new key. The command in the text tells the two apart. | «Entendido» | Yes |
| `KeyRegistrationRefused` | E15 | A coordinator's computer did not sign a registration, so nobody trusts the key ([D-954](../decisions.md#records-and-trust)). The core does not raise this notice yet; the card will then name the person record, the account and the computer (E15.2). | «Entendido» | Yes |
| `RecordFileRejected` | E15 | A file's signature is false, or nobody registered its key; each cause has its own words and the first 8 characters of the key (E15.1). A file rejected for another cause keeps the plain row. | «Entendido» | Yes |
| `RecordsKeptNotCounted` | E9.1 | How many acts of one author arrived too late, and whether her access or her role had ended first. The coordinators may count them, but the catalog has no operation for it. | «Entendido» | Yes |
| `ItemsRemaining` | E27 | The items left in the shared drive at 80 % of its limit ([D-890](../decisions.md#phase-2-requirements-september-to-november-2026)). The same kind carries a lost backup place (UC-15 V6.2) under the key `deployments`, worded as a row of its own. | «Entendido»; «Marcar como leído» for the backup place | Yes, the items alone |
| `FolderAccess` | E10 | Each access and folder, what PACHA removed or turned off and what it could not. The card adds who granted each access and when, where the storage reports it ([D-595](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Revisar el acceso», which opens its card; «Marcar como leído» for a member who is no coordinator | On that act |
| `MemberAwaitingRole` | E10 | Who waits for a role that no coordinator invited. | «Marcar como leído» | No |
| `FolderAccess` with a role | [UC-16](../use-cases/UC-16.md) E7.1 | That a coordinator removed one of the person's roles: «Tu rol de anotador terminó». No frame draws the row. | «Marcar como leído» | No |
| `NoCoordinatorSynchronised` | E28 | Which checks stopped, to every member ([D-908](../decisions.md#phase-2-requirements-september-to-november-2026)). | None | No |

A `FolderAccess` text may also name the folders that the storage refused to share, each with the member who lacks it. The row reads «No pudo compartir la tercera carpeta con Bruno Salas», and then asks the coordinator to share in the storage herself what PACHA could not ([UC-36](../use-cases/UC-36.md) main-create.2). A shared drive that refused a new coordinator comes without a folder, and the row reads «No pudo agregar a Bruno Salas a la unidad compartida con el acceso «Administrador»» ([D-878](../decisions.md#phase-2-requirements-september-to-november-2026)). The frame draws neither row, so the words keep the shape of the others.

On a network drive, the row speaks of «el permiso de la carpeta compartida para los demás usuarios de la unidad» and sends the coordinator to «los permisos de la unidad». A drive has no links and no cloud ([D-812](../decisions.md#phase-2-requirements-september-to-november-2026)). `useNetworkDrive` learns it from `get_storage_client`, which answers None for such an organisation.

A `FolderAccess` text may hold an access of one account without its holder and its address. The core writes it so while this computer may lack a contact, or when the storage gives the account without its address, because the account may be a coordinator's ([when a contact may be missing](../design/synchronisation-and-membership.md#the-check-removes-no-unknown-account-while-a-contact-may-be-missing)). The row then says that PACHA does not know whose the accounts are and removed none of them. The row also asks her to look in the storage whose each account is before she removes it.

A `FolderAccess` text that names only a role reads as the end of that role ([D-1114](../decisions.md#how-the-coding-runs), reopenable). A role that the window does not know keeps the plain row. The core keeps the access alerts of a person whose coordinator role ended, and no card opens for her. A person whom `get_person` gives no name reads «una persona anonimizada» once inactive ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)), and «una persona del equipo» otherwise.

Revoked keys and acts outside a role (E18, E23) raise no notice on a coordinator's computer. The window therefore reads `list_refused_acts` and shows one entry for each file, author and cause, with its count of records. The entries stand under «Actos que no cuentan», apart from the notices and from the acts that count.

The dialog opens over «Avisos» when its first lists hold an unread card or a file that she has not yet understood. It opens once on each visit, so a notice that arrives after the dialog closed shows only as a row. «Cerrar» closes the dialog, and so does «Entendido» on its last card. The dialog also closes when a new read of the list drops the notice that she reviews.

«Entendido» on a card of a file that does not count keeps a mark on this computer, as a read mark stays there ([D-992](../decisions.md#phase-2-requirements-september-to-november-2026)). The list still shows the file.

The notices of an escalation take the words of [Escalate a field](escalate-a-field.md#words-of-the-notices).

## Refinements of the Figma, with their reasons

The table covers the frames 51:2836, 368:43782, 368:43793, 128:13338 and the cases V1 to V5, E1 and E2 of 398:88275. Case V3 is the frame «UC-50 V3 · PACHA arranca tras un corte de luz» [942:153877], and the warning of an unlocked disk also follows the frame of UC-44 V7 [960:184207]. The table also covers the coordinator's frames 959:168482, 754:103866, 959:169292, 959:170507, 959:173342 and 959:175746. The following points depart from these frames, for the Figma to be reconciled at the end ([D-1117](../decisions.md#how-the-coding-runs)):

| Point | Figma | Code | Reason |
|---|---|---|---|
| Task title | Names the card or the run: «Importación de la tarjeta MPC…», the pill's «Importando MPC… · 62 %» (368:43782), «Ejecución 19», «Evaluación 14» (case V1) and «Exportación de «Monitoreo 2024»» (case V2). | Names the kind, as «Importación de una tarjeta», «Importando · 62 %», «Ejecución de entrenamiento» and «Evaluación». | The contract's task carries no subject; frame 942:154810 already names the kind alone. |
| Units of a count | «4 de 6 fotos» (51:2836), «6 de 10 ejecuciones terminadas» (case V1), «sigue con el archivo 212» (case V3), «2 de 6 fotos completas» (case V5) and «recibiste 40 fotos» (case E1). | «4 de 6», «sigue con los otros 189», «2 de 6 completas» and «recibiste 40 de 120». | The task's counts carry no unit. |
| Daily limit of an upload | «menos de un día al límite diario de 750 GB de Drive», and the footnote's «al límite diario de Drive, como 5,3 días para 4 TB» (51:2836). | «menos de un día al límite diario», and the footnote's «al límite diario del almacenamiento». | The task names no storage and no limit. |
| Speed of a copy | «55 MB a 0,5 Mbit/s» (51:2836). | Not shown; the count stands in its place, as «1 de 6». | The contract's `speed` has no unit yet; the row shows it once the design names one. |
| End of a finished task | «terminada a las 10:52» for a task of today (51:2836), and «terminada» with no time (case V2). | «terminada a las 10:52»; a task of an earlier day adds «ayer» or its date, as «terminada el 10 de noviembre a las 9:30». | One form says when a task finished. The contract's task carries no end time, so the window counts seven days back from `listed_until`. |
| Restarted export that continues | «sigue con la versión 7 de la regla de consenso y los 1 282 archivos de registro con que empezó» (case V2). | The count and the time left alone. | The task names no rule version and no record files. |
| Dismissed import | «se descartaron los 211 archivos; para importarla, empieza otra vez desde el archivo 1 · queda siete días en la lista» (case V4). | «se descartó entera · queda siete días más en la lista». | The counts carry no unit, and the task names no point to start from. Case V1 writes «se descartó entera» and «más» for the same state. |
| Dismissed upload | The line starts with «descartada:» and shows no count (case V4). | The line of a cancelled upload, as case V5 writes it. | The core lists a dismissed task as cancelled (UC-50 V4.2), and the task does not say which act ended it. |
| Cancelled archive import | Not drawn. | «se descartó la tarjeta en curso · conserva 30 tarjetas terminadas». | UC-50 V1.2 keeps the finished cards; a cancelled task that keeps nothing reads «se descartó entera». |
| Line of a cancelled training run | «se canceló en la época 10; conserva el punto de control de la época 9 siete días» (case V1). | «9 de 24 · conserva el punto de control de la época 9 siete días · queda cinco días más en la lista». | The task carries the epochs done and the checkpoint kept, not the epoch under way at the cancel. The days count down from `listed_until`, as on every cancelled task. |
| Warning before cancelling an evaluation | «Si la cancelas, se pierden las horas de las 6 ejecuciones ya terminadas (de 10).» (case V1). | «Si la cancelas, se pierden 14 horas de ejecuciones ya terminadas.» | `get_cancel_warning` returns the hours thrown away and no count of runs (UC-50 V1.1). |
| Note under the list | Each case ends on a note of its own, such as «La sincronización y los borrados, como vaciar la «Papelera», no ofrecen «Cancelar».» (case V1). | The footnote of 51:2836 at every opening. | The dialog lists every task at once and cannot tell which note applies. |
| «Cerrar» on a finished task | A text button per row. | None. | No operation removes a finished task; it stays seven days. The dialog's own «Cerrar» closes it. |
| Notices of the check of the cloud store | The bell on a photo that fails its check and on a foreign file, frames «Pantalla · UC-10 E20» [959:170910] and «Pantalla · UC-10 E24» [959:172536]. | The row's title is a Spanish sentence worded from the notice's JSON text, with the plain row's tile and no act. A notice of another cause under the same kind keeps its text. | The Figma key had expired, so the frames were not read. The window task #496 gives each kind the tile, title and act of its frame. |
| Day of a cancelled upload | «cancelada el lunes» (case V5). | No day; a cancelled download shows one. | An upload stays listed until its photos are up, so its task carries no day to count from. |
| Reason of an interruption | «interrumpida porque se apagó la computadora» (case V3). | «interrumpida porque PACHA se cerró o la computadora se apagó». A run of a model with `CrashOrShutdown` also names a failure of the graphics card or of the model's execution. | The core cannot tell a quit from a shutdown or a power cut (UC-50 V3). One code of a run covers all these causes. |
| «continúa sola» | On the tasks that outlived a restart (case V3); 51:2836 draws a running upload without it. | On every running network task. | The task does not say whether it outlived a restart. |
| Accepted restart | Not drawn. | «sigue con la próxima sincronización» in the row, and no button. | The restart counts once its record arrives, so the list keeps the task cancelled until then ([D-370](../decisions.md#records-and-trust); MA17 of [the Media design](../design/media.md)). A row that stayed as before would invite a second press ([D-1117](../decisions.md#how-the-coding-runs)). |
| The words of the core | Each case frame words its reason in Spanish. | A reason that is a sentence of the core shows in English, as «falló: the cloud store does not answer, so the media wait for it». | The core writes these reasons as free text, so the window has no code to word them by. |
| Count of a task that continues | A bar with no count (case V3). | The bar and its count. | Every task under way shows its count, as in 51:2836. |
| PACHA's own retries | «reintentó a 1, 2 y 4 minutos» (case E1). | None. | The task carries no count of retries, and PACHA's transfers do not yet retry after those waits, as MA20 of [the Media design](../design/media.md) records. |
| Where a retry continues | What the task kept, then where it goes on (cases V3 and E1). | Said on every task that offers «Reintentar». | The core names a reason to start again only once she retries (UC-50 V2.2), so the line cannot foresee it. |
| Pill of a waiting list | The frame draws only a running task (368:43782). | «En cola» beside a dashed ring. | A turning ring would say that PACHA works while it waits (QA-1). |
| «Retomar desde el punto de control» | On the cancelled training run (case V1). | None. | A new run from the checkpoint belongs to UC-29 V4, which has no operation in this task. |
| Grey lines, counts, footnote | «Neutros/tinta 3». | «Neutros/tinta 2». | Tinta 3 reaches 3.0:1 on white and never carries text ([D-1106](../decisions.md#rules-of-the-code)). |
| Pill and bell lines | «Neutros/línea». | «Neutros/tinta 2». | Línea stands 1.25:1 from white, under the 3:1 of a control. |
| Notice rows | A title, a detail, an act such as «Revisar», and a tile per kind. | The kinds of UC-10 above have their title, tile and act. Every other kind shows the core's text, «Sin leer» or «Leído», and «Marcar como leído». | The notice carries one text; the other acts open other use cases (UC-51 V1). |
| Access row of E10 | «PACHA quitó un acceso que no debería existir», with the role after each name (128:13338). | The name alone. Without a removed access the title reads «Alguien que no debería puede abrir una carpeta», or «PACHA apagó «los editores pueden compartir»» when the check only turned the setting off. | The notice names the person alone, and the frame's title would claim a removal that did not happen. |
| An account that PACHA does not know (E10) | Not drawn. | The title «Una cuenta que PACHA no reconoce puede abrir una carpeta», unless the check removed or named another access. The text names the folders and asks her to check whose the account is before she removes it. | The account may be a coordinator's whose contact this computer lacks or whose address the storage leaves out, and no notice may hold a contact ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Who granted an access (E10) | Neither the row nor a card says who granted it or when (128:13338). | The card of «Revisar el acceso» adds one sentence for each access, such as «lo dio Tania Rosero ayer a las 18:05». | UC-10 E10.1 names both where the storage reports them; the row keeps the frame's length. |
| Where the dialog opens | The five frames of the bell draw it over «Inicio»; the prototype's bell opens «Avisos». | It opens over «Avisos», where the bell leads. | One place for the bell keeps «Avisos» within reach. |
| Cards of a new computer and a new key | The member's role, the check of the Drive account, the signing time, the answers that wait and the keys' first characters (frames V6 and E12). | The member's name, what she did, that other computers wait for a signature, and the arrival. | The notice carries the person and the command alone, and the signature may come later. |
| Cards of E15 | The owner of the computer and what the file answers; the two accounts of the refused registration. | The key's first characters, and a registration without names. | The rejected file's notice names a key alone, and the core does not raise the notice of a refused registration yet. |
| Card of a key that nobody registered | Not drawn. | «Archivo de una llave sin registro», which says that PACHA checks the file again if the registration arrives. | UC-10 E15.1 names this second cause, and the file keeps waiting for its registration. |
| Cause of the kept acts (E9.1) | No frame. | The card says whether the access or the role had ended. | The notice carries the cause, and the coordinator decides on the acts by it. |
| Cards of E18 and E27 | 40 answered sequences and the time of the revocation; 400 000 of 500 000 items. | The count of records and the arrival; the items that remain alone. | The refused acts and the notice carry no other count. |
| Line under the dialog's title | «Cada aviso es un registro que reciben todas las coordinadoras.» | «Cada coordinador recibe estos avisos en la suya.» | The notices of the room and of rejected files come from each computer's own checks, not from records. PACHA records no gender, so the line also calls the person it names «coordinador», where the frame writes «coordinadora» ([D-1114](../decisions.md#how-the-coding-runs), the ruling of 31 December 2026). |
| Chips «Decidido» and the case captions | On every frame of the bell. | Left out. | The chips and captions annotate the prototype and are no part of the application. |
| Files that do not count, E23 and E9.1 | No list on «Avisos», and no frame for E23 or E9.1. | The list «Actos que no cuentan», and cards as frame E18 draws them. | UC-10 E18.1 and E23.1 ask for a list, and the flows need a card each. |
| «Entendido» on a file that does not count | «Entendido» (frame E18). | «Entendido» keeps a mark of its own in the window. | The core keeps no read mark for a refused act. |
| Read rows of the kinds above | A grey dot. | A grey ring, and «Sin leer» or «Leído» for a screen reader. | Colour never carries a meaning alone ([D-1106](../decisions.md#rules-of-the-code)). |
| Second filter of «Avisos» | «Sin leer · 5», «Todos», «Escalaciones», «Sistema». | Left out. | `list_notices` filters by Unread or All only, and no design files kinds under the other two. |
| Empty and waiting lists | None. | A plain line or an info band. | The frames lack these states. |
| A failed act or warning read | None. | An error band above the list. | The frames lack these states; without the warning, the dialog cancels nothing (UC-50 V1.1). |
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

Closing the window keeps PACHA in the system tray ([D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and no page then reports heavy work. The main process then asks the core every 30 seconds who uses PACHA and lists that person's tasks. The main process holds the blocker while a model runs and releases it when the work ends (S8 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The watch asks on a clock and does not listen to the socket `/changes`, on which the core names each changed list.

A read that fails keeps the last state, so a slow core does not let the computer sleep during a run. A core that ended, or a computer with no person, releases the blocker. The watch stops when a window opens, and the pill reports again. The code lives in `window/src/main/closed-window-watch.ts`.

## Tests

The following tests cover the part:

- `notice-kinds.test.ts` and `refused-acts.test.ts`: each reason and cause with its sentence, the variants of an access and of its grant, and one and many. A property keeps each refused record in exactly one entry, and tests keep the window's copies of the core's strings true.
- `CoordinatorNotices.test.tsx`: each card and row with its sentence, the calls of each act, when the dialog opens and closes, and what a member who is no coordinator never asks.
- Stories in `CoordinatorNotices.stories.tsx`, and Playwright in `e2e/coordinator-notices.spec.ts`: axe on each state in both modes, two keyboard-only paths and baselines at 1440, 1024 and 640 px for a reviewer to approve.
- Unit and property tests in `task-view.test.ts` and `notice-view.test.ts`: the chips split every list whole, durations read back, and one unit of time reads in the singular. A stopped task shows no time left, a task discarded whole shows no count, a cancelled download keeps its count, only a failed or interrupted task turns its bar red, and heavy work holds exactly while a model runs. Further tests cover the rows of the cases V3, V5 and E1, each stop code of the core in Spanish and the three states of the pill.
- Component tests in `BackgroundWork.test.tsx` against `FakeLocalApi`: each act calls its operation, a socket message rereads the list, one read runs at a time, an accepted restart shows while the list still says cancelled, the next person sees none of the earlier one's tasks, the warning asks twice and leaves with the second word, a failed warning read cancels nothing, a task discarded whole draws no bar, and focus returns to the pill.
- `window/src/main/keep-awake.test.ts`: one blocker while heavy work runs, and none for a foreign page.
- `Opening.test.tsx`: the order of the two calls, the warning before the recovery ends, each advice, a refusal, a silent core and its two-second wait, the closing of the band and the screens that run no check.
- `window/src/main/closed-window-watch.test.ts`: with a fake core, the blocker holds while a model runs with the window closed, stays as it was when a read fails and releases after the run ends.
- Stories in `BackgroundWork.stories.tsx`, one per state, with the accessibility add-on: the cases of UC-50, the warning, both bands, an empty filter, the top bar before a person enters, and the notices listed, empty, unanswered, before a person enters and after a failed mark.
- Playwright in `e2e/background-work.spec.ts`: axe on each state's story in both modes, keyboard-only paths to the notices and through «Empezar otra vez», and baselines at 1440, 1024 and 640 px for a reviewer to approve.
- Stories in `Opening.stories.tsx` and Playwright in `e2e/opening.spec.ts`: the wait and the warnings with axe, the band closed with the keyboard alone, and its baselines at 1440, 1024 and 640 px in both modes.
- Playwright in `e2e/interrupted-work.spec.ts`: a real core restarts over an import left under way, and the dialog shows it interrupted, with the keyboard alone and axe.
- The core's side in `test_list_announcements.py` and in one test of the running core, which hears of a new task on `/changes` within a second ([the Desktop shell design](../design/desktop-shell.md)). The first also reads the list twice while a download moves and hears no list, and `test_core_new_version.py` hears the download's progress with no call of the window.
