# Card media: see a card, move its media, import an archive and sweep the blanks

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

This page describes the four tabs of «Tarjetas y medios» at `#/tarjetas`. The first tab is [the import of one card](import-a-card.md). The other three import an archive of many cards (UC-14 V9 to V11), show the media of an imported card and move them (UC-14 V3 and V12), and sweep the blank sequences (UC-16 V7). The screens follow their Figma frames ([D-1117](../decisions.md#how-the-coding-runs)) and meet WCAG 2.2 level AA ([D-1106](../decisions.md#rules-of-the-code)). Two tables below record where the screens depart from the frames and what the design left open.

## Background

The following table defines each term that this page relies on, with one example from the screens:

| Term | Definition | Example |
| --- | --- | --- |
| card view | The media of one imported card, by day. | «Tarjeta de ST03», with one tile for each photo or video. |
| archive | A folder that holds the folders of many memory cards. | `D:\Monitoreo 2025`, with `ST03_R1`, `ST03_R2` and `ST06_R1`. |
| folder name pattern | How the name of a card's folder gives its station and revision (UC-14 V9.1). | `{station}_R{revision}` reads `ST03_R2` as station ST03, revision 2. |
| move | The act that takes media from one deployment to another, because the import put them in the wrong one. | Four media of ST03 go to ST06. |
| held sequence | A sequence that an answer or an open batch holds, so it moves whole and is never regrouped ([D-681](../decisions.md#phase-2-requirements-september-to-november-2026)). | A sequence with one answer moves with all its media. |
| waiting card | A card of an archive that needs the coordinator's answer before it can enter ([D-684](../decisions.md#phase-2-requirements-september-to-november-2026)). | `ST03_R2`, whose camera clock failed. |
| sweep of blanks | The review of sequences with a Final blank answer that the detector disputes, and of a random share of the others ([D-1085](../decisions.md#design-points-fixed-before-the-code)). | The detector proposes an animal at 41 % on a blank sequence. |

## The screen has four tabs at `#/tarjetas`

The route draws `CardsScreen`, in `window/src/renderer/screens/card-media/`, with its Spanish texts in `texts.ts`. The tabs show at step 1 of the single card's import, so a change of tab never drops a reading or a copy. The arrow keys move between the tabs, and the tab in view takes the focus, also when she leaves a card. The following table lists the tabs:

| Tab | What the coordinator does | Figma frame |
| --- | --- | --- |
| «Una tarjeta» | Imports one card, as [its page](import-a-card.md) describes. | [56:3692] |
| «Un archivo de muchas tarjetas» | Reads the folder tree, confirms the deployments, follows the copy and opens a waiting card. | [791:106368] |
| «Importaciones hechas» | Picks a survey and opens the card view of one import. | [137:13475] |
| «Repaso de vacías» | Answers the next disputed or drawn blank sequence, least certain first. | [398:88292] draws its place only. |

## The screen calls twenty-eight operations

The following table lists the operations by view:

| View | Operations | Use-case step |
| --- | --- | --- |
| Archive: read | `save_folder_name_pattern`, `get_archive_proposal`, `get_folder_station`, `list_surveys`, `list_deployments` | V9.1, V9.2 |
| Archive: repair the proposal | `list_card_entries`, `list_unregistered_entries`, `register_deployment_from_entries`, `get_folder_station`, `save_folder_mapping` | V11 |
| Archive: copy | `import_archive`, `get_archive_import_result`, `get_background_task`, `cancel_task` | V9.3, V9.4, V10 |
| Waiting card | `list_files_of_other_camera`, `list_files_outside_period` | E7.1, E2.1 |
| List of imports | `list_surveys`, `list_imports`, `list_deployments` | V3.1 |
| Card view | `list_card_sequences`, `list_sequence_media`, `get_medium` | V3.1 |
| Move | `get_media_move_warning`, `move_media`, `get_media_move_result` | V3.1, V3.2, V12 |
| Sweep of blanks | `get_next_blank`, `list_observation_fields`, `get_observation_field`, `get_medium`, `list_broken_consistency_rules`, `record_answer`, `get_answered_field` | UC-16 V7 |

## The archive names its stations and keeps its last import

No operation lists the stations or the archives already imported, so the view names a new station by its folders and keeps the last import on this computer. A new station has no deployment, so its row takes the code that `get_folder_station` reads from its folders. A mapping of an unmatched folder names that code too, so it serves the camera's later cards (MI23 and MQ21 in [the Media design](../design/media.md)). The window keeps the folder of the archive, and the visit and folder of each card, so she returns to its waiting cards after she leaves the screen.

## The states of each view

Each state below has a story in `Screens/Card media` or a component test. The following table lists the states that change what the coordinator can do:

| State | What shows |
| --- | --- |
| Card view | The days, the tiles, the detail of one medium and, with a selection, the bar «Mover a otro despliegue». |
| Tile without a picture | The tile's accessible name also holds the words shown instead, as in «Ver Foto 14:12:18 Abriendo…». A name without them breaks WCAG 2.2, criterion 2.5.3 ([D-1106](../decisions.md#rules-of-the-code)). |
| Dates outside the period | A warning to correct the time with the control photo, as frame [137:13475] draws it. |
| Move, nobody answered | The dialog says that PACHA regroups the sequences in both deployments (V3). |
| Move, held sequences | The dialog counts the answered sequences and those in open batches (V12, [D-681](../decisions.md#phase-2-requirements-september-to-november-2026)), as frame [791:106769] draws it. |
| Moved | The state, counts and night share of both deployments, and the card if it moved. A station that became protected ([D-949](../decisions.md#privacy-and-storage)) and the marked dataset versions show too. |
| Archive proposal | One row for each deployment with its survey, the new stations, the cards without a visit and the unmatched folders. A folder with no new card says so. |
| Epicollect entries | The entries around the card's first photo arrive marked, and the station's other unregistered entries unmarked ([D-653](../decisions.md#phase-2-requirements-september-to-november-2026), V11.1 and V11.2). «Desde», «Hasta» and «Buscar visitas» change which unmarked entries show, and the marked ones stay. |
| Search under way | «Buscar visitas» shows busy, and the list says why a search failed. A late answer or refusal keeps what she changed, and leaves alone a closed list, the list of another row and the step she moved on to. |
| Proposal read again | After she registers a deployment or maps a folder, a line says that PACHA reads the tree and «Importar» waits. A proposal that arrives after she left that step changes nothing. |
| Surveys unread | The reason and «Volver a intentar». The import stays disabled until the surveys load. |
| Copy under way | The cards done, as the archive's task counts them, and «Cancelar la importación». After a lost answer or a fault of the core, the view follows the task until it ends. |
| Result or task unread | The reason and «Volver a leer el resultado», and never «Archivo importado». «Volver al origen» shows too, except while `import_archive` is unanswered. |
| Fault of the core | The view goes back to the proposal with the reason when no card entered. If a card entered, «La importación se detuvo» shows with its result. |
| Archive ended | The figures with their method, the result of each card, the models and the waiting cards. |
| Archive cancelled (V10) | The focus moves to the title, above the finished cards and the discarded one with the files that PACHA removed ([886:115741]). With a finished card, a note says that the next proposal leaves out its folder. |
| Waiting card | «Decidir sobre los archivos» opens its card view with the files to decide on and their times ([D-684](../decisions.md#phase-2-requirements-september-to-november-2026)). A failed clock shows a line and no button. |
| Waiting card, folder being read | A line says that PACHA reads, until the files show. |
| Blank | The sequence on the annotation canvas, the detector's proposals, «Está vacía», the species search and «No sé» ([D-735](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Blank answered | The earlier answers, the proposals, the state of the field, the conversation and the sequences left (V7.4). A line replaces them if their read fails, and «Siguiente vacía» takes the next one. |
| No blank left | «No quedan vacías por repasar». |

## Where the screens depart from the Figma

The following table records each departure and its reason ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| The card view is titled «Tarjeta de» and the station, and names each medium by kind and camera time. | No read that the view calls gives the card's label or the file names. |
| The filters «Con animal», «Vacías» and «Sin verificar» are left out, and a band counts the unverified media. The mark «Verificada» is left out too. | No read says which medium shows an animal, passed its check or waits for it. |
| The header gives no split between photos and videos. | The list of sequences counts media only. |
| «Corregir la hora», «Abrir la secuencia» and the rows «Cámara» and «Reloj» are left out. | No operation of this screen corrects a time or gives a camera. The screen of sequences is another task's. |
| The dark floating bar of the selection, with its ×, is the light action bar at the foot of the screen, with «Quitar la selección». | The action bar is the design system's component. |
| A tile shows «Ahora en» and the station after a partial move. | The card view still lists a moved medium, because the list is by card. |
| The tiles load twelve sequences at a time, and a video shows a mark in place of a frame. | A card holds thousands of files, and `get_medium` gives a whole file. |
| The move dialog names no species and no figures before the move. | `get_media_move_warning` gives two counts only, so the figures show after the move. |
| With held sequences, the dialog says that only they move whole and that PACHA regroups the others. | Frame [791:106769] says that none is regrouped, but [D-681](../decisions.md#phase-2-requirements-september-to-november-2026) keeps only held sequences whole. |
| The list of imports has a select of the survey and no columns «Tarjeta», «Medios» and «Respuestas». | `list_imports` asks for a survey and gives no label, count of media or count of answers. |
| The rows of the list have no «Reagrupar» and no «Mover medios», and the note on a card imported by mistake is left out. | She moves media from the card view. Regrouping and the removal of a card belong to other tasks. |
| The archive offers a folder of this computer only, and has a field for the folder name pattern. | The core reads local folders only, and `get_archive_proposal` needs a saved pattern. |
| The four step chips and the table of the folder tree are left out. | The view shows one step at a time under its own heading, and no operation returns the tree. |
| The column «Despliegue propuesto» names the station and period, and the survey has its own column. | Each survey needs its own select (V9.3). |
| The «Estado» columns, «Confirmada» and «Deshacer» are one checkbox, or for an unmatched folder one select. | A checkbox says the state and undoes it. |
| The copy counts cards, with no table of their states and no bar for each file. | The archive's task counts whole cards ([D-574](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A card that waits for files outside the period shows no advice to correct the clock. | The core judges those files by confirmed times (UC-14 E2.1), and a doubtful clock is E4. |
| The result's two banners are left out, and a table of cards and the list of models are added. | V9.4 asks for the result of step 4 of the main flow, which the table gives. |
| The caption of «Secuencias» gives no grouping interval. | No read of an archive's result gives the interval. |
| The waiting cards have no «Estado» column, and a failed clock shows a line in place of «Corregir la hora». | Every row waits, and no screen corrects a clock. |
| While PACHA reads, the proposal and a waiting card show a line, and «Buscar visitas» shows busy. | The frames draw no such state, and each read can take long. |
| The sweep of blanks is a tab with the annotation canvas, the species search and the cards of the review screen. | The Figma draws no screen for it, only the panel [398:88292]. |
| A cancelled archive shows its title under the tabs, where 886:115741 draws it as the page's title. | The import of an archive is one tab of «Tarjetas y medios». |
| The card of the removed files draws the `x-circle` glyph, where 886:115741 draws a crossed-out cloud. | The icon set has no crossed-out cloud. |
| The screen names the discarded card, where the frame writes «la tarjeta 31 de 40». | The result also lists the cards of earlier runs, so it gives no position. |
| The screen names no storage, such as Drive, in what PACHA removed. | The screen reads an archive of a local folder alone. |
| «puedes mostrarlas de nuevo» is left out. | The proposal lists no hidden folder. |
| The result of each card and the waiting cards stay below the frame's cards. | A waiting card still needs her answer. |

## What the design left open

The following table records each gap and what the screen does about it:

| Gap | What the screen does |
| --- | --- |
| No code of the core reads the `survey_choices` of `import_archive`, so no survey that she picks is recorded. | The screen sends each choice as the contract asks. The core must record it in a later task. |
| No screen calls `correct_clock`, which [task #484](https://github.com/BioDecodingLab/pacha/issues/484) builds a screen for. | A card that waits for a failed clock stays in the list. |
| `get_archive_import_result` reads and hashes every file of every imported card on one thread of the core. | The view reads it only while its tab shows, and each time the background work changes. |
| `list_files_of_other_camera` gives no serial of the other camera, which frame [791:106368] draws. | The waiting card lists the files with their times. |
| No operation lists the stations. | A new station takes the code of its folders. A folder maps only to a station with a deployment or to a new one of the proposal. |
| The result of an archive names no card of an earlier import by its label. | The row of such a waiting card sends her to «Importaciones hechas». |
| No read says which deployment holds one medium. | The card view remembers its own moves until it closes. A held sequence that moved whole marks only the chosen media. |
| `get_media_move_result` answers an error until [task #505](https://github.com/BioDecodingLab/pacha/issues/505) reads which dataset versions hold the moved media. | The screen says that the media moved and shows no figures. |
| `list_imports` asks for a survey. | The list shows no card of a deployment in no survey. |
| A specialist may call `get_next_blank` and may not call `list_observation_fields`. | The sweep shows the refusal, so only an expert can answer in it. |
| A move may target a deployment that holds some of the chosen media. | The dialog leaves out a deployment only when it holds every chosen medium. |
