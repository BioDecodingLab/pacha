# Import a card: read it, confirm, follow the copy and read the result

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The screen «Tarjetas y medios» imports one card of a camera, as UC-14 describes. The screen covers the main flow, a card given again (V1), a card already imported (V2), time-lapse photos (V4), a cancel before the copy (V6), a revision (V7), visits that PACHA lacks (V11), a card that nobody will annotate (V13) and a cancelled copy (V15). Among the exceptions, it covers files outside the deployment's period (E2), a copy cut halfway (E3), a failed camera clock (E4), a full computer (E8), a refused interval (E9), a refused storage (E14) and an unreadable card (E18). The files that the import sets apart appear too: those without a readable time (E5), unreadable files (E6), files of another camera (E7), two files with one name (E10) and files already under another deployment (E11).

The coordinator gives the card's folder, picks its station once when the folder's name matches none, reads what PACHA found before anything is copied, confirms the visit or chooses another, answers the questions that stop the import, and follows the copy to its result. At step 3 the screen shows a deployment that changed meanwhile (E17), and at step 2 it asks about an arrival photo beyond the tolerance (E19, [D-1094](../decisions.md#design-points-fixed-before-the-code)). During the copy and in its result, it shows the files that another computer's import of the same card recorded meanwhile (E16). The chart of sequences shows how PACHA groups the media at each grouping interval, so the screen names its method in plain words ([D-260](../decisions.md#phase-2-requirements-september-to-november-2026)). The screen follows its Figma frames ([D-1117](../decisions.md#how-the-coding-runs)) and meets WCAG 2.2 level AA ([D-1106](../decisions.md#rules-of-the-code)). The refinements below record where it departs from the frames.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| card | The memory card of one camera, read from its folder and imported at the visit that took it out. | `E:\DCIM\ST03_R4`, whose name gives station ST03. |
| station | A place where cameras stand, named by a code of the organisation. | ST9 · Sendero del mirador. |
| folder name pattern | The organisation's rule for reading the station's code from a card folder's name, saved for archives (V9.1). | With the pattern `{station}_R{revision}`, `CAM22_R1` gives the code CAM22. |
| preview | What PACHA reads on a card before copying: files, period, visit, sequences and the suggested interval. | 2 412 files from 2 Sep 2025 08:14, with 702 sequences at 30 s. |
| grouping interval | The longest gap between two photos that PACHA still joins into one sequence. | At 30 s the card makes 702 sequences; at 60 s it makes 641. |
| widest flat stretch | The widest run of intervals, on a logarithmic axis, that all make the same number of sequences. | From 45 s to 149 s the card makes 641 sequences. |
| control photo | A photo taken at installation, at each revision and at retrieval, whose real time the field form gives. | The camera showed 09:58 while the form says 10:00. |
| background work | The list of long tasks of the Desktop shell, which the core announces over its WebSocket as it changes ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | Each step of the copy announces `{"list": "background_tasks"}`. |
| current person | The person whose identifier every call carries, given to the screens by `CurrentPersonProvider` once `get_signed_in_person` names her. | The import names her as `coordinator`. |
| set-apart file | A file of the card that step 2 lists apart, because the import needs her answer on it or tells her about it. | Six files without a readable time, which she leaves on the card. |
| arrival photo | The last file a camera recorded before a visit's control photo, which often shows the team arriving ([D-1036](../decisions.md#the-model-and-how-it-is-reviewed)). | A photo the camera stamped 06:40 at a visit typed at 11:40. |
| fingerprint | The SHA-256 digest of a file's bytes, which names its medium, so no file is recorded twice. | Two files named 06120001.JPG have two fingerprints and become two media. |
| repeated import | An import of a card that PACHA already recorded in part, which copies only what failed or is missing. | 37 files replaced and 12 added. |
| model-only card | A card that nobody annotates, read with the models' proposals alone ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)). | 200 sequences, none of whose labels counts by itself. |
| status message | A text that a screen reader reads out without moving the focus (WCAG 2.2, criterion 4.1.3). | «La misma tarjeta se importó desde otra computadora.» when the cards of E16 first show. |

## The screen opens at `#/tarjetas` and calls thirty-one operations

The route table holds one row for the screen, in the group «Coordinar», at `#/tarjetas`. This screen is the first of the four tabs that [the card media page](card-media.md) describes. The code lives in `window/src/renderer/screens/import-card/`, with its Spanish texts in `texts.ts`. The following table lists the operations that the screen calls:

| Operation | When | Use-case step |
| --- | --- | --- |
| `get_folder_station` | Once she gives the folder, before the first preview | main.1, V4.1, V11.1 |
| `list_deployments` | When the folder matches no station, to name the station of V11, and when she asks for another deployment, always with every field of the filter empty | main.1, V4.1, V11.1, E2.2 |
| `save_folder_mapping` | When she confirms a station, with the folder name that `get_folder_station` gave | main.1, V4.1 |
| `get_card_import_preview` | At step 1, and again after each change of interval, visit, placement or clock correction | main.1, main.2, V4, E2.2, E4.4 |
| `count_files_already_imported` | With a preview that counts files already recorded | V2.1 |
| `get_free_space_check` | With a preview that counts no recorded file, and after `import_card` refuses with `NoRoomForCard` | E8.1 |
| `get_storage_problem`, `get_card_reading_problem` | When the preview cannot read the card's folder | E14.1, E18.1 |
| `list_card_entries`, `list_unregistered_entries` | When she types the time of the card's first photo and proposes the deployment | V11.1, V11.2 |
| `register_deployment_from_entries` | When she confirms the proposed deployment | V11.2 |
| `get_grouping_interval_check` | When she commits an interval of 0 or less | E9.1 |
| `get_card_visit` | Once the copy ends, to tell a revision | V7.1 |
| `get_clock_check` | With each preview, to find where the times jump | E4.1 |
| `list_files_outside_period` | With a preview that counts files outside the period | E2.1 |
| `import_card` | When she confirms, with the visit she confirmed or chose; the call lasts the whole copy | main.3 |
| `get_card_import_result` | Before step 2 when every file is recorded, at each change of the background work, once the copy ends or stops, and after a cancel of a repeated import. Each call names the visit that takes the card. | V2.1, main.4, E3.1, V15 |
| `get_background_task` | After the answer of `import_card` was lost, and in the model-only view, at each change of the background work | main.4, E3.1, V13, V15 |
| `cancel_task` | To cancel the copy or the run of the models | V13, V15 |
| `list_files_without_time`, `list_same_name_files`, `list_files_in_other_deployment` | With the first preview of a card; later readings of the same card keep them, and `list_files_in_other_deployment` is asked again after a copy starts | E5.1, E10.1, E11.1, E17.3 |
| `list_files_of_other_camera` | With the first preview, and again when the deployment changes | E7.1 |
| `get_arrival_photo_question` | With a preview whose error on arrival, read from an arrival photo, is still empty | E19.1 |
| `get_deployment_status` | When `import_card` refuses with `DeploymentChangedMeanwhile` | E17.1 |
| `restore_deployment` | When she restores the deleted deployment, with no fixes | E17.2 (UC-13 V10) |
| `list_files_recorded_by_other_import` | At each change of the background work during the copy, with the result, and after a cancel of a first import, for the card in hand | E16.1, V15 |
| `list_files_to_copy_again` | With a preview of a card that holds files recorded under the deployment that takes it, and again after a copy starts | V1.1 |
| `list_changed_sequences` | With the result of a repeated import | V1.4 |
| `get_person` | With the changed sequences, for the names of their authors | V1.4 |
| `get_card_model_result` | Once the run of the models ends, in the model-only view | V13.1 |

## The page asks for the folder's station once

The page calls `get_folder_station` once she gives the folder. A station in the result goes into every later preview and question on an arrival photo as `folder_station`, so PACHA reads the visits at that station (UC-14 main.1 and main.2). Without a station, the page reads no preview yet: it offers each station once, and `save_folder_mapping` keeps her pick under the folder name of the result. A time-lapse card takes the same path (V4.1).

Each option shows the station's code, then its location name when the place gives one, in ascending order of code. The numbers inside a code compare as numbers, so ST9 precedes ST10. A failed `get_folder_station` or `list_deployments` leaves her at step 1 with her folder and the failure band, and «Leer la tarjeta» tries again. A refused save keeps her pick, and «Usar esta estación» tries again.

The arbiter, the agent that decides a point the design leaves open, decided on 16 December 2026, under [D-1114](../decisions.md#how-the-coding-runs), where the stations come from and when the page asks for one. The list is the one of `list_deployments` with an empty filter, and the page asks only when the folder's name matches no station. The project lead may reopen the decision.

## Thirty-eight stories show the screen's states

Each state is a Storybook story of `Screens/Import a card`, checked by axe in both colour modes. The following table lists them:

| State | What the coordinator sees | Figma frame |
| --- | --- | --- |
| Choose | The folder and the time-lapse switch | «Importar una tarjeta» [56:3692] |
| Station choice | The folder, the «Estación» select and «Usar esta estación», disabled until she picks a station | [887:116045] |
| No station | The folder and the sentence that PACHA has no station yet, with «Cambiar de carpeta» | None; see the refinements |
| Station saving | The select and «Cambiar de carpeta» disabled; the busy button «Guardando la estación…» keeps the focus and ignores clicks | None; see the refinements |
| Station save failed | The failure band over the card, with her folder and her pick kept | None; see the refinements |
| Review | The four figures, the visit, the chart of sequences and the confirmation | [791:107161] |
| Another visit | One tile per visit that took a card out; the chosen tile is green and says «Visita elegida» | [791:106029] |
| Time lapse | The chart replaced by «Fotos de intervalo fijo» | [791:107161] |
| Outside the period | The question «¿A qué despliegue pertenecen?» with «Este despliegue» and «Otro despliegue», which disables the import until she answers | [894:118775] |
| Clock failed | The stretches, the jumps and one real time per control photo | [791:106029] |
| Copying | One bar per stage, rereading the figures at each change of the background work | [56:3974] |
| Imported | The result, the deployment's state, the share of night media and the models | [56:3974], dark [249:41660] |
| Copy cut | The files that passed, those unchecked and the missing ones | [886:116844] |
| Cancelled | How far the copy got, what PACHA removed or kept, and «Importar otra tarjeta» (V15) | [886:115989] |
| Given again | Step 2 with «Archivos que fallaron o faltan»: how each earlier copy ended and the first five names (V1) | None; see the refinements |
| Imported again | «importada otra vez», the files replaced and added, and «Secuencias que cambiaron» with a link to each | [237:34873] |
| Models running | The run of the models, «Cancelar la ejecución» and what PACHA will show when it ends (V13) | [886:116242] |
| Models alone | «Solo modelos», the models' names, the labels that count or wait, and the sequences with nothing or no result (V13) | None; see the refinements |
| No person | «Falta saber quién eres» in place of the steps, before anybody signs in | None; see the refinements |
| Without time | The six files and the answers «Importar con la fecha del archivo» or «Dejar fuera» | [237:36392] |
| Unreadable | The result lists the file with its reason and says that PACHA keeps it as a medium | [237:36609] |
| Other camera | The files of another camera and one answer per deployment of another camera among the card's visits | [237:36826] |
| Same name | Each shared name with one line per file: its time and its size | [237:37477] |
| Other deployment | The files grouped by deployment code and survey, and «Dejarlas fuera»; files under the deployment that takes the card stay off the card | [237:37694] |
| Recorded elsewhere | Step 3 halfway through the copy: the band, «Archivos ya registrados» and «Qué hace PACHA» above the copy's figures | [886:117080] |
| Recorded elsewhere, imported | The result, which keeps the band and both cards above the copy's figures | [886:117080], [56:3974] |
| Deployment deleted | The band of the deleted deployment, «Restaurar el despliegue» and «Elegir otro despliegue» | [886:117331] |
| Dates changed | The new dates, «Volver a leer la tarjeta» and «Elegir otro despliegue» | [886:117331] |
| Arrival photo | The photo's file name, the camera's time and the visit's, with «Sí, muestra la llegada» and «No»; either answer ends the question on that photo | None; see the refinements |
| Already imported | «La tarjeta ya estaba importada», what PACHA read and «Entendido», which cancels (V2) | [237:35090] |
| Revision imported | The result, whose subtitle and card say that the visit was a revision (V7). A repeated import keeps the card, and its subtitle counts the files replaced and added. | [237:35741] |
| Visits proposed | The entries of the proposed deployment, each with its action, day and camera, with «Quitar», «Añadir otra entrada de esta estación» and «Confirmar el despliegue» (V11) | [887:116045] |
| No room for the card | The card's size, the free space and the 2 GB that stay free (E8) | [237:37043] |
| Interval refused | The field shows 0, with «El intervalo debe ser mayor que 0 segundos.» and «Escribe otro valor, como 30.» under it, and the import is disabled (E9) | [237:37260] |
| Interval unread | The field shows 45 with the amber message, and the import is disabled (E9) | None; see the refinements |
| Nothing to copy | Step 2 says that every file is recorded, and the import is disabled (V2) | None; see the refinements |
| Storage refused | Why the storage refuses the folder, and «Volver al paso 1» (E14) | [237:38345] |
| Card unreadable | That no reader reads the card, what to do if none does, and «Entendido» (E18) | [887:116368] |

Each answer on a set-apart file is a blocker of the confirmation until she gives it, because `import_card` requires every such file placed or left out and a choice for the files without a readable time (P5 and P6 of its contract). `list_files_in_other_deployment` names each file's deployment, the taking one included, as when she gives a card again after a cut copy (V1). E11 lists only the files of other deployments. Three answers belong to the deployment that takes the card: the files outside its period (E2), of another camera (E7) and under another deployment (E11). A visit of another deployment, or «Elegir otro despliegue» after E17, takes back all three through one rule, `forAnotherDeployment`. A failed `list_deployments` shows its failure while step 2 still asks where the files outside the period go. An answer to that question, another visit or a new reading from step 1 drops the failure.

Each new step, and each way back to an earlier one, moves the focus to the page's heading, so a screen reader announces it. The screen leaves the focus where it was when it opens.

A cancel that the core refuses keeps the copy at step 3 under the band «PACHA no pudo cancelar la tarea. Vuelve a intentarlo.», and the copy then ends as any other. The core refuses when it cannot save the task's change (B1 of `cancel_task`) or when the copy ended just before the cancel arrived (P3). A cancel that the core accepts after the last file discards nothing. The screen therefore reads the task's state once `import_card` answers, and only a cancelled task shows a cancelled card, whether she cancelled here or in the background work.

## What a cancelled copy says depends on what the core removed

The screen reads what the cancel left once the copy stopped, because the core removes files only then. The following table lists the three cards of V15 ([D-574](../decisions.md#phase-2-requirements-september-to-november-2026)):

| Card | When | What it says |
| --- | --- | --- |
| «PACHA descartó la tarjeta entera» | A first import, and no other computer recorded files of the card. | The files copied at the last reading, their removal, and that the next import starts again. |
| «PACHA quitó lo que copió esta computadora» | A first import, and another computer recorded files of the card (E16), or PACHA could not ask. | This computer's files go and any other computer's files stay, with no count. |
| «PACHA conserva lo importado antes» | A repeated import. | The new files that the card still holds, from `added_files`; the earlier files stay. |

A repeated import copies the new files first and then copies again the files that failed. A cancel during the first pass removes the new files, and a cancel during the second keeps everything. The card names the files copied again only when new files stayed. Without new files, PACHA may have copied nothing again, and the sentence on the earlier files covers any that it did.

## PACHA checks the card before step 2

The first reading of a card goes through the following checks in order, and the first one that applies decides the screen:

1. The folder's name matches no station. She picks the station before any preview, and `save_folder_mapping` keeps it (main.1).
2. The preview cannot read the folder. The screen asks `get_storage_problem`, then `get_card_reading_problem` when no storage answers (E14, E18).
3. No visit of the station took the card out, which the core answers with 404 ([MQ2](../design/media.md#what-the-import-screens-queries-decide-beyond-the-design)). The screen proposes the deployment from the field register (V11).
4. Every file is recorded and none is left unverified. She cancels, and nothing changes (V2).
5. No file of the card is recorded and the copy would leave less than 2 GB free. The import stops (E8).

The preview takes the folder's station, so another station's visit never takes the card ([D-683](../decisions.md#phase-2-requirements-september-to-november-2026)). A copy cut on the last file records every file and leaves one unverified, so check 4 reads `get_card_import_result` and lets such a card go on to step 2, which names that file among those to copy again (V1).

Step 2 says «Todos los archivos de esta tarjeta ya están registrados» only when check 4 does not apply although no file needs a copy. That happens when `count_files_already_imported` fails, or when the card's result still lists a file left behind while `list_files_to_copy_again` names none.

## A file that the computer cannot read counts among the missing ones

The preview counts only the files that the computer can read ([MR5](../design/media.md#what-the-reading-of-a-card-decides-beyond-the-design)), so a photo without read permission adds nothing to the figures of step 2. The import copies the others, and `get_card_import_result` names that photo among `missing_files`, without a time. The «Copy cut» card and the notes of an archive's result count it with the missing ones, but the «Imported» view does not name it yet. A later import adds the photo once it reads (V1), and until then step 2 of that import may say that every file is recorded.

## The entries of V11 must form one deployment

The screen reads `list_card_entries` for the proposal and `list_unregistered_entries` for the station's other entries. The second call covers local days, from one year before the card's first photo until today, which reaches the placement of a season's deployment and every later visit. The design leaves this period open ([D-1114](../decisions.md#how-the-coding-runs)). Each entry names its camera, since a station that held two cameras proposes one deployment for each ([D-683](../decisions.md#phase-2-requirements-september-to-november-2026)).

The core builds a deployment only from a placement and the revisions and retrieval that follow it ([D-649](../decisions.md#phase-2-requirements-september-to-november-2026), [D-652](../decisions.md#phase-2-requirements-september-to-november-2026)). «Confirmar el despliegue» therefore stays disabled, with the reason under the entries, while those she would register hold one of the following:

- entries of two cameras;
- a camera swap or a relocation;
- a second placement, or a visit after the retrieval;
- no placement to send, because she removed it, the register has none or PACHA already holds it.

When another computer registered the card's visit meanwhile, the screen returns to step 2 (V11.4). A sentence under the entries also says when none of them took the card out after the first photo.

## Step 2 and the result word the deployment by its state

A card of a retrieval leaves its deployment Ingested. For any other visit, step 2, the result's subtitle, the card «Tarjeta de una revisión» and the chip of the result follow the deployment's state: Active, Ended, Ingested or Archived ([D-679](../decisions.md#phase-2-requirements-september-to-november-2026)). A lost or stolen camera also ends a deployment, so the sentences of an Ended one promise Ingested only with the card of a retrieval.

## The confirmation and the result count what this import copies

The arbiter decided the rules of this section and of the next on 25 December 2026, reopenable ([D-1114](../decisions.md#how-the-coding-runs)). A card is given again when PACHA already holds some of its files under the deployment that takes it. The following table gives each count:

| Card | The confirmation counts | The result counts |
| --- | --- | --- |
| New | All its files, without those that she leaves out. | The files that PACHA copied and verified. |
| Given again (V1) | The files that `list_files_to_copy_again` names, without those that she leaves out. | The files that the import replaced and those that it added, as two counts from `replaced_files` and `added_files`. The added count leaves out the files that stayed unverified. |

She leaves out the files without a readable time with «Dejar fuera» (E5.2), and the files of another deployment with «Dejarlas fuera» (E11.2). When no file is left to copy, the confirmation says that every file is already recorded, or that she left out the files that remained to copy. «Importar y verificar» then stays disabled (V2), while «Cancelar la importación» and «Volver al paso 1» stay open. A card recorded in full stops before step 2, as [the checks before step 2](#pacha-checks-the-card-before-step-2) say. A copy may record files before it stops, so the first reading after a copy asks again what PACHA holds (E17.3).

`added_files` also counts a new file whose copy failed its check (main.4), so the result leaves that file out. A repeated import whose copies all fail therefore counts 0 files replaced and 0 added, lists the files as unverified and shows no «Secuencias que cambiaron». The result also leaves out such files when the screen read the card as new and another computer began to import it meanwhile (E16). The screen cannot tell them from that computer's unverified files, so it leaves out both, and the result may count too few.

A new file that PACHA cannot read, such as a cut video (E6), counts in the result of a repeated import only. `added_files` includes that file, while `media_copied`, the count of a first import, leaves it out.

## The button waits for the preview of the interval

«Importar y verificar» stays disabled while the field of the grouping interval shows a value that PACHA refuses (E9), or a value whose preview has not come back. The button then names the field's message as its description, so a screen reader says why ([D-1106](../decisions.md#rules-of-the-code)). The following table lists the three messages:

| The field shows | Message under the field |
| --- | --- |
| No number of more than 0 | «El intervalo debe ser mayor que 0 segundos.», with «Escribe otro valor, como 30.» under it. |
| An interval that PACHA has not read yet | «PACHA todavía no ha leído la tarjeta con este intervalo. Presiona Enter en el campo para leerla.» |
| An unread interval, while PACHA reads the card | «PACHA está leyendo la tarjeta.» |

When she commits 0 or less, the screen also asks `get_grouping_interval_check`, and the field words the limit that the core gives (E9.1).

## What she reads when the cloud store has not confirmed the visit

The core refuses `import_card` with 503 `CloudStoreUnavailable` while the cloud store has [not confirmed the act that made or changed the visit](../design/synchronisation-and-membership.md#pacha-takes-back-an-act-that-never-reached-the-store). The screen returns to step 2 with the text «La nube no responde o todavía no confirma tu último cambio, así que PACHA no guardó nada. Vuelve a intentarlo en unos minutos.» Restoring a deleted deployment (E17) gives the same text while the store does not answer. No frame draws this state, so the text takes the band of the other refusals ([D-1117](../decisions.md#how-the-coding-runs)).

## What she reads when the cloud store is full or refuses writes

The core then refuses `save_folder_mapping` and `import_card` with 507 and saves nothing. A refused save keeps her on «Origen y destino», and a refused copy returns to step 2. Both show «La nube no admite escrituras o está llena.», which [the archive tab](card-media.md) also shows for this refusal.

## The cards of E16 follow the last answer

The copy asks `list_files_recorded_by_other_import` at each change of the background work, and the result asks once more. Each answer replaces the cards, and an empty answer hides them, so an ordinary import reads as main.4 describes. When the other import is cancelled (V15), its files leave the answer, and the count drops with them. A failed call keeps the last cards, and an answer that arrives after a newer one is dropped. A status message says «La misma tarjeta se importó desde otra computadora.» once when the cards first show, while the band's count changes in silence ([D-1106](../decisions.md#rules-of-the-code)).

## Why the screen reads the import's task after a lost answer

`import_card` answers only when the copy ends, and the window's connection to the core gives up after 300 seconds. A card of 14 GB on a slow reader copies longer than that, so the screen treats a lost answer as a copy still under way. At each change of the background work it reads the figures and the import's task, and the task's state decides the next step: running stays at step 3, finished shows the result, and cancelled says so. A card that the core discarded answers no figures, so the screen asks about the task that an earlier reading named. A failed task shows the copy cut when a file arrived unchecked or never arrived; otherwise the screen returns to step 2 with the fault text. A fault answer (500) means the copy stopped, and the screen shows the cut whenever a file arrived unchecked or never arrived, which covers a cut on the card's last file (E3.1).

## Refinements of the Figma, each with its reason

The following table records where the screen departs from its frames ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| The tabs «Respaldar» and «Liberar espacio» are left out. | Their use cases belong to other tasks; a tab with no screen behind it would mislead. |
| The buttons «Hacer la copia de respaldo» and «Partir en lotes», the first sequences' thumbnails and the time estimates are left out. | No operation that this screen calls gives them; the result offers «Importar otra tarjeta». |
| The marks «Decidido · D-…», «(?)», «Caso n de 32» and «Prototipo v1» are left out. | The marks belong to the prototype's review layer, which the product does not show. |
| Only «Importar y verificar» is amber; «Usar 60 s», «Corregir las horas» and the placement are grey. | The coding rules keep amber for the one primary action of a screen. |
| The upload to the cloud store has no bar of its own. | The upload is a task of the background work, which the work pill follows. |
| A band says that the copy goes on in the background only while the copy runs, and neither step 2 nor the result shows it. Frame 56:3974 draws the sentence beside an upload under way, which the screen does not draw. | At step 2 of [UC-14](../use-cases/UC-14.md) PACHA has copied nothing, and at step 4 the media are copied ([D-1114](../decisions.md#how-the-coding-runs), the ruling of 31 December 2026). |
| In the result, the badge with the deployment's state stands alone, and «La visita de la tarjeta es una recogida.» or «La visita de la tarjeta es una revisión.» follows on a line of its own. | The badge and the visit are two facts, and one line read as one broken sentence. |
| The Figma's 11 px labels take 12 px. | No text is smaller than 12 px ([D-1106](../decisions.md#rules-of-the-code)). |
| «Archivos» gives the size alone, where the frames write «2 268 fotos y 144 videos · 14,2 GB»; «Fuera del periodo» says «con hora comprobada», where 791:107161 writes «el despliegue va 3 mar 2025 – 31 oct 2025». | The preview counts the files without splitting photos from videos, and it carries no dates of the deployment. |
| A visit tile shows its day, its action and whether it is chosen; 791:106029 also gives a visit code, such as R3, and the card the visit put in. | A visit candidate carries no code and no cards of its own. |
| The models card names each model without its role, «detector» or «especie». | The classification task names each model and whether it is untested, without its role. |
| The top bar's trail ends at «Tarjetas y medios», where 56:3974 adds the card's name. | The import screen does not yet hand the frame the card's name through `useScreenBar` (row «Screen's bar» of [application-frame.md](application-frame.md)). |
| The done steps keep their pills at step 3, where 56:3974 joins them with lines. | 791:107161 draws the steps as pills, and one look keeps the three steps alike through the flow. |
| The copy cut offers «Volver a dar la tarjeta» in its header, with the frame's arrows-clockwise glyph; 886:116844 draws no button there. | E3 lets her give the card again, and the frame shows no way to start it. |
| On a computer with no person, the screen shows the design system's empty state «Falta saber quién eres». | No frame draws a screen without its person. `get_signed_in_person` names none until a founding or a sign-up has happened ([D-1114](../decisions.md#how-the-coding-runs)). |
| E5, E6, E7, E10 and E11 show cards at step 2 or in the result, where 237:36609 to 237:37694 draw a dialog over the result. | The dialogs belong to the prototype's review layer; the use case shows these files before she confirms (E7.1, E10.1, E11.1). |
| The E5 card lists the files and holds both answers as pressed buttons, grey; 237:36392 draws «Dejar fuera» amber. | E5.1 lists the files, and amber stays for the one primary action. |
| E7 offers the deployments of another camera among the card's visits and no list of every deployment. | A list of every deployment would offer cameras that never held the card. |
| E16's labels take «Neutros/tinta 2», where 886:117080 paints them «Neutros/tinta 3»; the weights follow the frame, 13 px regular labels over 14 px semibold values. | «Neutros/tinta 3» falls under the 4.5:1 that text needs ([D-1106](../decisions.md#rules-of-the-code)). |
| E16 names who recorded the files as «Tú» or «Otra persona coordinadora», where the frame gives a name. | No built operation gives a person's name to this screen yet. |
| E16 draws the stack glyph, and E17 the flag glyph, where the frames draw a fingerprint and a map. | The stand-in glyph set has neither glyph. |
| E16's band and cards sit under the steps and above the copy's figures, in the copy and in the result. | 886:117080 draws the band under the header with no steps and no figures; 56:3974 places the steps and the figures. |
| E16 writes one time, such as «a las 10:02», when every file falls within one minute. | The screen shows hours and minutes alone, and no frame draws a single minute; a range would read «entre las 10:02 y las 10:02». |
| E17 offers «Corregir sus fechas» as «Volver a leer la tarjeta», shown only when the dates changed; a deleted deployment shows «Restaurar el despliegue». | Dates change in the deployments screen, which no task has built in the window yet; a deleted deployment cannot take dates before its restore. |
| E17's card names the deployment's code, where 886:117331 writes «Gestionar despliegues (UC-13)». | The product shows no use-case codes. |
| A cancelled copy shows no card «También se cancela en el trabajo en segundo plano», which 886:115989 draws. | That card offers «Cancelar» on a task that is already cancelled. |
| A cancelled copy offers «Importar otra tarjeta», which 886:115989 does not draw. | Without it the screen offers no way back to the cards. |
| The count of a cancelled copy is that of the last reading of the copy. | The core discards the card, so no later reading gives the file where the copy stopped. |
| A cancelled copy of a repeated import, or of a card that another computer shares, shows no count and no bar. | The count of copied files includes files that the cancel keeps. |
| A cancel before the copy returns to the cards, where 237:35524 draws a result under its note. | V6 copies nothing, so no result exists. |
| The note «Importa la misma tarjeta otra vez» and its «Entendido» (237:34873) are left out. | The note belongs to the prototype's review layer. |
| «Secuencias que cambiaron» links to each sequence where 237:34873 draws «Primeras secuencias» with thumbnails. | No operation of this screen gives a thumbnail, and V1 asks PACHA to name the sequences. |
| The card counts the sequences that changed and the new ones, where the frame counts 11 of 12 added files that joined existing sequences. | A changed sequence carries no count of files. |
| The result of a repeated import shows «Los modelos vuelven a clasificar las secuencias que cambiaron», which 237:34873 does not draw, with no count. | The card carries the models' names and the «sin probar» mark, and the card of the changed sequences gives the count. |
| The card writes «personas expertas» and adds the list for an organisation with no expert, where the frame writes «las expertas». | PACHA serves any organisation, and V1 names that list ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026), [D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Step 2 of a repeated import shows the files to copy again. | No frame draws that step, and V1 lists those files before she confirms. |
| With no model in use, the result shows no card of the models and no «Analizar solo con los modelos», where 56:3974 draws the card. | No run exists then, and step 4 of UC-14 speaks of the models in use. |
| The result offers «Analizar solo con los modelos», which opens the model-only view. Until version 0.2.0 the window [hides the button](application-frame.md#the-window-hides-each-part-that-a-later-version-brings). | No frame draws how she says that nobody will annotate the card, and no operation records it. |
| The run's card leaves out the time estimate and the detection threshold of 886:116242. | No operation of this screen gives them. |
| The run's card writes «702 secuencias», where 886:116242 writes «las 200 secuencias». | A run after a repeated import covers only the new sequences of the card. |
| «Seguir la ejecución» is left out. | The work pill of the top bar follows the run. |
| The view lists the proposals in tables once the run ends. | 886:116242 ends at «Cuando termine», and no frame draws the proposals. |
| «Ejecutar el modelo ahora» is left out of the sequences with no result. | No screen runs a model yet. |
| A proposed species shows its scientific name alone, with no common name or rank. | `get_card_model_result` gives the scientific name alone. |
| With no file left to copy, step 2 says so under «Confirmar la importación» and disables the button. | No frame draws step 2 in this state; 237:35090 draws the page of a card recorded in full. |
| The confirmation of a card given again names the files that are missing or failed, and gives no count of sequences. | No frame draws step 2 of a repeated import, and the sequences of the whole card are not what this import makes. |
| A valid interval whose preview has not come back shows an amber message under the field, also while PACHA reads the card. | No frame draws this state, and the disabled button needs a reason that a screen reader can say ([D-1106](../decisions.md#rules-of-the-code)). |
| E19 takes the parts of the preview's cards: a header with the clock glyph, the facts and two grey buttons. The card names the arrival photo by its file name and shows no image. | No frame draws E19, and no operation that the screen may call gives the image of a card file before the import. |
| Each station option writes the code, then the location name, where 887:116045 writes the location name alone. | Two stations can share one location name, and frame 56:3692 writes a station with its code ([D-1114](../decisions.md#how-the-coding-runs)). |
| The station choice is a step of its own before the preview, and V11 proposes the deployment on a page of its own, where 887:116045 draws both at once. | The station decides which entries PACHA proposes. |
| The card holds «Usar esta estación» and «Cambiar de carpeta», which the frame lacks. | Her pick needs one confirmation, the one amber action, and she needs a way to correct the folder. |
| The note names the folder name that PACHA keeps, in place of the frame's «Asociada una vez a la estación…». | Without a saved folder name pattern PACHA keeps the whole folder name, so a promise for every later card would be false. |
| The source switch and the green check of the folder field are left out. | The core reads a card or an archive only from a folder of this computer, so a switch to the cloud store would lead nowhere. PACHA has read no card yet, so the field shows no check. |
| The header of «Origen y destino» draws the stack glyph, where 887:116045 draws a memory card. | The stand-in glyph set has no memory card glyph. |
| With no station at all, the card says so and offers no select. | No frame draws an organisation without deployments, and PACHA creates a station only with a deployment or a visit. |
| E2's «Otro despliegue» opens a list of the other deployments under the two answers. | 894:118775 draws the two answers and no list ([D-1117](../decisions.md#how-the-coding-runs)). |
| V2 shows at step 2, with what PACHA read and without the date of the first import; 237:35090 draws a dialog over the result. | V2 lets her cancel before anything is copied, and `count_files_already_imported` gives no date. |
| V7 says the revision in the result's subtitle and in a card, and names no retrieval card. The dialog of 237:35741 and its second band are left out. | No operation names the card of the retrieval. |
| V11 asks the date and time of the card's first photo, which 887:116045 does not. | `list_card_entries` takes that time, and no operation gives it before the visits are in PACHA. |
| E9's field stays at step 2, where 237:37260 draws it at step 1. | The screen asks the interval once PACHA has read the card. |
| V11 writes the camera in each entry and in the names of «Quitar» and «Añadir», while 887:116045 names it in the card's subtitle and first sentence only. | Entries of two cameras read alike without it ([D-683](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| V11's first sentence names «esta tarjeta», where 887:116045 names the camera. | The screen knows the camera only once it has the proposal, and the card's subtitle then names it. |
| V11 says under the entries why PACHA cannot confirm them, or that none took the card out. | The core answers such a set with a fault, and no frame draws the case. |
| The card of a revision writes its own sentence for a deployment that is Ended, Ingested or Archived, where 237:35741 writes the sentence of an Active one. | The frame's sentence is false for those states ([D-679](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| E8, E14 and E18 are pages with one button, where 237:37043, 237:38345 and 887:116368 draw a dialog or a second card with the folder and a deployment list. | The dialogs belong to the prototype's review layer, and a card that cannot be read has no visit to choose. |

## Open points for the next tasks

The following points wait for other tasks:

- **What follows a repeated import.** The card says, as V1 and frame 237:34873 do, that answered sequences pass to the experts, that PACHA tells their authors and the coordinators, and that the models run again ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026)). Annotation's reaction and the authors' notices are not built. Models and datasets already runs over the sequences that a repeated import opens, but not over those that gained photos, so the acceptance scenario of V1 is pending.
- **The models' proposals.** `get_card_model_result` answers 501 today, because the views of the card's sequences and of the runs' proposals are stand-ins (`local_api/models_stand_ins.py`). The model-only view shows that PACHA could not read the proposals until Media and Annotation serve those views.
- **A station picked by mistake.** The page asks only while the folder's name matches no station, so this screen cannot change a saved choice.
- **A camera's next card without a pattern.** PACHA keeps the whole folder name until a coordinator saves the folder name pattern in the tab «Un archivo de muchas tarjetas» (`save_folder_name_pattern`, V9.1). The next card of the camera then asks again ([MQ21](../design/media.md#what-the-import-screens-queries-decide-beyond-the-design)).
- **Stations without a deployment.** No operation lists the stations, so the screen offers those of `list_deployments`. A station with no deployment cannot be picked.
- **The first photo's time (V11).** The preview refuses a card with no visit, so she types the time that `list_card_entries` takes. A refusal that carried the time would spare her the typing.
- **The storage provider (E14).** The core builds no client of a storage provider, and `get_storage_problem` answers 501. Every folder that cannot be read therefore shows E18.
- **Files that no answer can leave out.** `import_card` leaves out the files whose fingerprints `excluded_files` names, while `FileView` carries no fingerprint. E11 works, because the core never records a fingerprint twice. A file of another camera with no deployment to go to blocks the import (E7.2); the fix is a fingerprint in `FileView`.
- **The arrival photo's image (E19).** No operation that the screen may call gives the image of a card file before the import. Until one does, she opens the file from the card by the name that the question gives.
