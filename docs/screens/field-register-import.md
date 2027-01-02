# Field register import: bring the visits from Epicollect5 or a file

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The tab «Registro de campo» of the screen «Campañas y despliegues», at the address `#/campanas`, imports the field register that UC-13 describes. A coordinator connects the organisation's Epicollect5 project or gives an exported file, matches the form's questions, and confirms the deployments that the visits build. She also decides on entries that were changed or deleted in Epicollect. PACHA only reads Epicollect ([D-1050](../decisions.md#technology-of-the-modules)), and nothing changes before she confirms ([D-363](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| field register | The record of each visit that the field team makes to a camera. | The revision of CAM 22 at station Rio Claro on 27 February 2025. |
| Epicollect5 | The free service of web forms that the field team fills in on a phone, which PACHA connects to ([D-363](../decisions.md#phase-2-requirements-september-to-november-2026)). | The project «visitas-estaciones». |
| client ID and secret | The two values of the project's client app that let PACHA read the entries. | The person who manages the project reads them on the app's page. |
| mapping | The list that says which piece of data each question of the form carries. | The question «3_Camara» carries «Cámara». |
| preview | The deployments and visits that PACHA builds from the entries, shown before any of them is recorded. | «3 entradas · 2 despliegues». |
| doubt | A visit that cannot be true as written, or lacks what a deployment needs, with PACHA's proposed fix ([D-652](../decisions.md#phase-2-requirements-september-to-november-2026)). | A station 400 m from the listed station of its name. |
| value typed by hand | A camera, station or card that the form's lists did not hold, which PACHA proposes as new ([D-662](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Bosque Alto». |
| deleted entry | An entry that PACHA registered and Epicollect no longer holds, which PACHA finds once a day ([D-678](../decisions.md#phase-2-requirements-september-to-november-2026)). | A revision that the team entered twice and then deleted once. |
| UTC offset | The place's difference from UTC, which dates each visit. | UTC−5 for a station in Ecuador. |
| rebuild | A recorded deployment computed again from changed or deleted entries, shown before and after she confirms. | The dates and camera-nights of «D25-0001 · ST06». |

## Who sees the tab

Only a coordinator sees the tab, because the register holds coordinates and team names ([QA-5](../quality-attributes.md), [D-672](../decisions.md#phase-2-requirements-september-to-november-2026)). The tab's frames are «emparejar columnas», «Importar el registro de campo», «Entradas de Epicollect (V9)» and «UC-13 V16», which the screen follows ([D-1117](../decisions.md#how-the-coding-runs)). The mapping of questions takes a page of its own, without the tabs.

## The screen's states and the operations behind them

The following table gives each state of the tab, the flow of UC-13 it serves and the operations it calls on the local API:

| State | Flow of UC-13 | Operations |
| --- | --- | --- |
| The card of the project: the form that connects it, or its state, the last read and its acts | V8, E9 | `get_epicollect_connection`, `connect_epicollect_project` |
| «Cambiar el ID y el secreto del cliente» and «Desconectar» | V13 | `replace_epicollect_client_app`, `disconnect_epicollect_project` |
| «Buscar entradas nuevas» with a period, a time zone and surveys | V9, E15 | `list_surveys`, then the import below |
| The card of the file, with its path, time zone and surveys | V6, E10 | `list_surveys`, `get_register_file_problem` |
| The questions that differ from the saved mapping | E8 | `list_changed_questions` |
| The page that matches the questions | V6, V8, E8 | `list_form_questions`, `save_form_mapping` |
| The changed answers, one choice for each that Epicollect changed | V14 | `list_visit_answer_changes` |
| The rebuilt deployments, before and after | V14, V16 | `list_deployment_rebuilds`, `get_deployment`, `confirm_visit_changes` |
| The preview with its visits, doubts, typed values and groupings | V9, E14 | `get_import_preview`, `list_cameras`, `list_deployments`, `list_deleted_cameras`, `confirm_import` |
| Who confirmed the same entries | E11 | `list_cameras`, `list_deployments`, `get_existing_registration`, `get_person` |
| The entries that are no longer in Epicollect | V16 | `list_visits_deleted_in_epicollect`, `list_cameras`, `list_deployments`, `get_deployment`, then the rebuild above |
| The lists of cameras, stations and cards for the form | V15 | `get_form_lists` |

The flow E15 starts on the deployments tab, when she records a deployment or a visit by hand. The form of a deployment and «Añadir una visita» ask `get_existing_registration` before they save. A registered placement or visit stops the save, and PACHA says who registered it and when, or that it was typed by hand ([D-654](../decisions.md#phase-2-requirements-september-to-november-2026)). An entry that waits opens the offer of frame 870:112150 instead of the save. «Registrar la entrada» opens the search of this tab from that day, and «Corregir» gives back what she typed.

The offer has no way to save what she typed, because PACHA never saves a visit twice (UC-13 E15). When Epicollect cannot be asked, such as for an organisation without a project, PACHA saves the deployment or the visit and says that it could not look ([D-665](../decisions.md#phase-2-requirements-september-to-november-2026)). The core still refuses a placement or a visit that is already registered.

## How an import runs

An import takes the following steps, from a file or from the project:

1. `list_changed_questions` compares the form's questions with the saved mapping. On a first import, the page that matches the questions opens directly.
2. A dialog shows each new, renamed or missing question, and she leaves each one unmatched or matches it. The mapping needs the action, the date and time, and the camera. After the dialog, the page opens by itself only when the core refuses the preview, or when a renamed question carried one of those three in the computer's copy of the mapping. One renamed question is enough, even when another still carries its datum, such as the date beside the time.
3. For each answer that Epicollect changed, she takes it or keeps PACHA's. PACHA keeps her correction to any other answer. She then confirms the rebuilt deployments ([D-656](../decisions.md#phase-2-requirements-september-to-november-2026)).
4. The preview shows each deployment with its visits, each doubt with its fix, each value typed by hand and each grouping of a camera or station. She corrects any grouping and may leave a deployment out, then «Confirmar» records the rest.
5. A refusal because another computer recorded the same entries names each recorded deployment, who recorded it and when, and records none twice (E11). The page asks at every station where the register holds the camera, since the other computer may have recorded the station under another name or code. «Volver a leer» reads again with those deployments left out.

A confirmation sends the correction of a camera only for a label that its deployments carry, which is the camera as the register reads it ([D-620](../decisions.md#phase-2-requirements-september-to-november-2026)), so a deleted camera comes back only with a confirmed deployment ([D-789](../decisions.md#phase-2-requirements-september-to-november-2026)). The confirmation sends every correction of a station, because a moved camera can keep the station of a deployment that she leaves out (V9.3). A station's correction records nothing by itself ([D-363](../decisions.md#phase-2-requirements-september-to-november-2026)). Each search or file starts the import afresh, from the time zone of the last one (V6.1, V9.1).

The page offers a station's choice only where a grouping holds a name typed where a new deployment starts without a `NewStationFarFromName` doubt, and the choice sends those names alone (V9.3). Groupings that share such a name take one choice, because a correction applies to every deployment typed with it. Going back to PACHA's proposal for one of them returns each to its own.

A deployment with an open doubt waits for her answer. A missing retrieval needs a date (E14.1). A recorded deployment that holds media may end at its last photo with a confirmed time instead.

An entry without a usable camera label waits for her to name it, and so does the new deployment of a swap without the camera brought in ([D-652](../decisions.md#phase-2-requirements-september-to-november-2026)).

The preview, the changed answers and the dialog of E11 show days and hours at the offset of the import. Elsewhere a moment shows at the offset of its deployment, or at the computer's where no deployment exists. A date that she gives goes to the core at the same offset as its deployment's days.

## How the screen knows a first import

No operation reads the saved mapping back, and `save_form_mapping` replaces it whole ([D-650](../decisions.md#phase-2-requirements-september-to-november-2026)). The screen therefore takes an import for the first one only on proof: this computer keeps no mapping, and every changed question is new. The following table gives the further proof for each source:

| Source | Further proof |
| --- | --- |
| The connected project | Every question of `list_form_questions` is new. |
| A file | Its questions are numbered from 1 with no gap, and the preview holds no deployment. No recorded visit was read from an entry. |

In every other case the screen shows the changed questions. On a computer with no copy, the mapping page of a file then keeps its save closed.

## What each failure shows

The following table gives each failure and the screen's answer:

| Failure | What the screen shows |
| --- | --- |
| Epicollect refuses the client or cannot be reached (E9) | The reason and the time of the last read. |
| Who registered the entries cannot be asked (E11) | Each deployment of the refused confirmation, and that PACHA could not find who registered it. |
| The file cannot be read (E10) | The reason from `get_register_file_problem`, such as an Excel matrix, which version 1 does not read ([D-676](../decisions.md#privacy-and-storage)). |
| A missing or renamed question that the deployments need (E8) | The page of the mapping, with a note that asks her to match the question or to cancel. |
| The core stops on a confirmation that moves a recorded deployment to another camera | Nothing is recorded, and the preview says to choose its camera again or to leave the deployment out. |
| The core stops on a confirmation that ends a deployment at its last photo (E14.1) | Nothing is recorded, and the preview says to give the date of the retrieval if no photo has a confirmed time. |
| A camera that Epicollect changed has no open deployment that began before the visit (V14.3, [D-652](../decisions.md#phase-2-requirements-september-to-november-2026)) | «Confirmar» stays closed, and the dialog says why in place of the core's fix. It says that keeping PACHA's answer ends the offer, or that she chooses «Después», records that deployment and imports the same period or file again. |
| The core refuses the changed answers: PACHA may lack Epicollect's camera, or new dates make two deployments of one camera overlap ([FR7-16](../design/field-register.md)) | Nothing is recorded, and the dialog names both causes. It says that keeping PACHA's answer ends the offer, or that she chooses «Después», records what is missing or corrects the dates, and imports again. |
| The core refuses the deletions, because new dates make two deployments of one camera overlap (V16) | Nothing is recorded, and the screen asks for another date. |
| The act cannot be written to the cloud folder | A note for each state of the folder: it cannot be reached, it is full, it keeps only a reserve, or it refuses this computer's writes. |
| A role refused, or a core that does not answer | Its reason, and nothing is recorded. |

## Refinements of the Figma

Each refinement keeps the design system and waits for the Figma's reconciliation at the end ([D-1117](../decisions.md#how-the-coding-runs)). The following table lists them:

| Refinement | Reason |
| --- | --- |
| The file is given by its path, typed, where frame 61:6396 draws a file to drop and frame 789:106371 draws the recent exports. | The window's bridge offers no file picker, as the [import of a card](import-a-card.md) types its folder. |
| The mapping page draws no column «Ejemplo». | No operation gives example answers of a question. |
| The mapping page gives each question one row, where frame 128:12929 groups related questions in one row. | `save_form_mapping` takes one piece of data for each question. |
| The mapping page draws no card of what will be imported. | The preview needs the saved mapping. |
| The mapping page says that the save replaces the earlier mapping. | `save_form_mapping` replaces the mapping whole, so she checks every question. |
| The selects of the mapping page are 272 px wide, where frame 128:12929 draws them near 200 px. | The labels of PACHA's data are longer than the frame's. |
| The preview says beside the last photo that it needs a confirmed time. | The frame draws no missing retrieval, and no operation gives the times of the photos. |
| With nothing new and no copy of the mapping, the preview says that a renamed question may keep entries unread. | The screen cannot tell whether that question carries the action, the date and time, or the camera. |
| The computer keeps its own copy of the saved mapping. | No operation reads the saved mapping back. |
| A file whose questions changed, on a computer with no copy, cannot save its mapping. The page tells her to connect the project or to use the computer that matched them. | A save would drop the questions that the screen cannot know. |
| The preview lists each deployment with its visits and a box to leave it out, where frame 61:6425 gathers the clean ones in one line. | UC-13 V9 asks her to check each deployment against its visits. One registered entry refuses the whole confirmation ([open point FRC-6](../design/field-register.md)). |
| The preview's words on typed names name no question of the form. | The preview does not say which question a spelling came from. |
| «Agrupadas» counts cameras and stations only. | An entry carries no answer on its cards ([open point QFR4-3](../design/field-register.md)). |
| Each answer that Epicollect changed needs her choice, and the screen chooses none beforehand. | UC-13 V14.2 has her accept or refuse each change. |
| The screen words what can make the core refuse visit changes. A visit with no open deployment to join shows why in place of a fix. | No frame draws these states, and the core's answer names no cause. |
| A deleted camera's label typed by hand offers to restore that camera ([D-789](../decisions.md#phase-2-requirements-september-to-november-2026)). | The screen matches the label against `list_deleted_cameras`, since no operation proposes the restore. |
| The deleted entries show no time of the daily check and no line that no new entries wait. | No operation gives the time of the check or looks for new entries without a search. |
| The notes of the prototype, such as the decision marks and the «(?)» help, are not drawn. | The notes belong to the prototype, and the screen's texts carry the meaning. |
| The matrix of operations of frame 789:106371 is not drawn. | The matrix belongs to the screen of UC-22. |
| A text under 12 px takes 12 px ([D-1106](../decisions.md#rules-of-the-code)). | No text of the application is smaller. |
| The screen names the project alone, with no organisation, and uses invented data ([D-1082](../decisions.md#repository-release-and-documents)). | The software is general. |

## Open points for the next tasks

The following points wait for work outside this screen:

- **A renamed needed question.** The core refuses a preview for a missing needed question only. Without a copy of the mapping, or with an older copy, the preview can leave entries out or date them by when the phone created them. The core should refuse a renamed needed question as it does a missing one (UC-13 E8, [D-650](../decisions.md#phase-2-requirements-september-to-november-2026)).
- **The camera of a doubt.** `confirm_import` takes the camera that she names ([row FRN-3](../design/field-register.md)), but the screen offers no choice of one yet. A deployment with an entry without a label, a swap without the camera brought in or one camera at two places stays out of the confirmation.
- **A correction of her own.** `confirm_visit_changes` takes the answers that she corrects herself ([D-656](../decisions.md#phase-2-requirements-september-to-november-2026)), and no screen offers that correction yet. With it, a visit whose new camera has no open deployment could go to another camera (UC-13 E14.1, [D-652](../decisions.md#phase-2-requirements-september-to-november-2026)). Task WS6B-VISIT (issue #792) builds that correction.
- **Card identifiers.** A doubt, a deleted entry and a rebuild name a card by its identifier, so she reads identifiers and no card label ([open point QFR4-9](../design/field-register.md)).
- **The saved mapping.** An operation that reads it would let any computer save a changed mapping. Without that operation, a file cannot show a match that another computer added, so a save from an older copy drops that match.
- **A first import without proof.** When a mapping was saved but never used, and its matched questions all come after the unmatched ones, the screen takes a file for a first import. The same operation would close this gap.
- **A visit typed before its entry.** An import can register again a visit that she typed while Epicollect did not answer, or whose entry arrived later. `confirm_import` compares entries by their identifier only, so the core should also compare the camera, station, day and action of each visit (UC-13 E15, [D-654](../decisions.md#phase-2-requirements-september-to-november-2026)).
- **Two groupings of one name.** She cannot part two groupings that share a typed name, because a correction names the typed text alone (UC-13 V9.3).
- **The computer of E11.** `get_existing_registration` names who and when, and no computer.
- **Registered entries.** The screen does not call `list_registered_entries`, because it never holds an entry's identifier. `get_existing_registration` answers E11 and E15.
