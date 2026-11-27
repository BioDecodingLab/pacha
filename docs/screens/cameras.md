# Cameras: register, correct, delete, restore and record events

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The cameras screen is the Figma screen «Cámaras», at the address `#/camaras` of the group «Coordinar». A coordinator lists the cameras, opens one camera's history, registers one camera or many from a pasted list, corrects a camera's details, records its events, undoes its last event, changes a retrieval's result, and deletes and restores it, as UC-12 describes. Every other role sees the list and a camera's history read-only, without the owner, the comment or a typed reason ([D-354](../decisions.md#privacy-and-storage), [D-635](../decisions.md#phase-2-requirements-september-to-november-2026)). The core decides every state and date; the screen words its answers. The screen follows its Figma frames ([D-1117](../decisions.md#how-the-coding-runs)), and twenty-two refinements below record where it departs.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| camera state | Where a camera stands in its life: Registered, Deployed, Faulty, Lost or Retired; the screen writes them «Registrada», «Desplegada», «Dañada», «Perdida» and «De baja». | A camera retrieved with a failure is Faulty until someone records «Reparada». |
| camera event | A dated fact that changes a camera's state, such as a repair; the registration and a correction are events that PACHA records itself. | «Reparada» on 19 October 2026 turns a Faulty camera into a Registered one. |
| allowed dates | The days that the core accepts for the next event: from the camera's last event, or the start of its current deployment when later, to today ([D-622](../decisions.md#phase-2-requirements-september-to-november-2026)). | A camera whose last event dates from 2 June 2026 accepts 2 June to 19 October 2026. |
| event that stands | An event that is no correction and that no correction undid; `get_camera` marks each one, and the undo and the change of result act on the last one ([D-612](../decisions.md#phase-2-requirements-september-to-november-2026)). | After «Reparada» and its undo, the event that stands is the retrieval of 2 June, and the correction's row reads «Deshizo "Reparada" del …». |
| undo of the last event | A correcting event that returns the camera to its previous state and keeps both events in its history ([D-624](../decisions.md#phase-2-requirements-september-to-november-2026)). | Undoing «Retiro con falla» reopens the deployment, and 9 nights return to the effort. |
| restore conflict | A change recorded since the deletion that blocks the camera's plain return, with the fix that PACHA proposes ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026)). | A new camera took «RIV 211», and PACHA proposes «RIV 211-b». |
| close name | A new make, model or owner that resembles a recorded one, which PACHA names before the list grows ([D-623](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Reconix» beside the recorded «Reconyx». |

## The screen's states and the operations behind them

The following table gives each state of the screen, the flow of UC-12 it serves and the operations it calls on the local API:

| State | Flow of UC-12 | Operations |
| --- | --- | --- |
| The list with its state bar, search, filters and pages, and the first camera's history, whose acts follow the event that stands | Listing, Retrieve, V8 | `list_cameras`, `get_camera`, `get_undo_preview`, `get_undo_refusal` |
| What a card's photos say: a proposal for an empty make or model, or a warning when they differ | V6, E7 | `get_make_model_proposal`, `get_make_model_mismatch`, `update_camera` |
| The form of a new camera, or of corrected details, with the lists of makes, models and owners | Create, Update, V2, E1, E5, E6 | `get_camera_holding_identifier`, `get_close_recorded_name`, `create_camera`, `update_camera`, `get_camera` |
| «Registrar un evento», with the events that fit the state and the allowed dates | Update, V1, E2, E4, E10 | `get_allowed_event_dates`, `list_possible_camera_events`, `record_camera_event` |
| «Deshacer el último evento», or its refusal | V5, V7, E5, E8, E9 | `get_undo_preview`, `get_undo_refusal`, `undo_last_camera_event` |
| «Cambiar el resultado del retiro», or its refusal | V8, E5, E9 | `get_result_change_preview`, `get_undo_refusal`, `change_retrieval_result` |
| «Borrar», with the deployments that name the camera | Delete, E3 | `list_deployments_naming_camera`, `delete_camera` |
| The deleted cameras, «Restaurar» with its fixes, and the undo of a restore | V4 | `list_deleted_cameras`, `list_camera_restore_conflicts`, `restore_camera`, `get_restore_undo_preview`, `undo_camera_restore` |
| «Registrar varias desde una lista», with what PACHA will do with each row | V3, E1, E6 | `list_registration_outcomes`, `get_close_recorded_name`, `create_cameras`, `restore_camera` |
| «Corregir la agrupación del registro» | V9 | `correct_register_camera_grouping` |

## How the dialogs answer the core's refusals

Another computer can change a camera between a dialog's read and the act, and the core then refuses the act. The following table gives each refusal and the dialog's answer:

| Refusal | Operation | What the dialog does |
| --- | --- | --- |
| `CameraIdentifierInUse` | `create_camera`, `update_camera` | Names the camera that holds the identifier under the field (E1). |
| `CameraEditedMeanwhile` | `update_camera`, `record_camera_event` | Shows the camera as it is now and asks for the change again (E5). |
| `CameraEventNotAllowedFromState` | `record_camera_event` | Reads the events that fit again and asks for another (E2). |
| `EventDateOutsideAllowedDates`, `LastVerifiedWorkingTooEarly` | `record_camera_event` | Reads the allowed dates again and marks the date (E4, E10). |
| `CameraHasLaterDeployment`, `NewerDeploymentHoldsMedia` | `get_undo_preview`, `get_result_change_preview`, `undo_last_camera_event`, `change_retrieval_result` | Shows the refusal from `get_undo_refusal`, which names the later or newer deployment, with the offer to change the result when it fits (E8, E9). |
| `LastEventChanged` | `undo_last_camera_event`, `change_retrieval_result` | Says that nothing changed and reads the history again (E5). |
| `RestoreConflictUnresolved` | `restore_camera` | Says that a conflict stayed without a fix. |

## Refinements of the Figma

Each refinement keeps the design system and waits for the Figma's reconciliation at the end ([D-1117](../decisions.md#how-the-coding-runs)). The following table lists them:

| Refinement | Reason |
| --- | --- |
| The header drops frame 54:4113's «Ir a Registro de campo». | The review frames of 22 October drop it, and no field-register screen exists yet. |
| The lists of makes, models and owners offer the names of the listed cameras. | No operation lists the recorded names; a new name goes through the check of E6. |
| The form adds «Número de serie», optional. | UC-12 Create names it, and no frame draws it. |
| The event dialog shows «Perdida» and «Robada» as cards of their own, and drops the frame's «Comentario». | The core records three kinds of loss, and an event carries only a reason. |
| An event that does not fit the state stays visible and disabled, under a sentence that names the events that fit. | E2 asks the screen to say the state and its events; frame 694:95711 draws no state. |
| A retrieval card opens a panel that leads to «Campañas y despliegues». | The visits form of UC-13 V11 has no screen yet, and «Cámaras» saves no retrieval ([D-665](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The history panel adds «Registrar un evento» and «Corregir la agrupación del registro». | The frames open an event only from a row, and V9 has no frame. |
| The window filters the list by text, state and owner. | A change of filter then costs no call; `list_cameras` filters by an owner's identifier, which no answer gives. |
| Below 1440 px the history goes under the list. | The medium and narrow layouts keep one column ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| «Registrar varias desde una lista» takes the rows pasted from a spreadsheet. | V3 has no frame, and the frames' Epicollect steps were a proposal. |
| The bar's deployed segment takes «Marca/hoja». | «Estados/éxito» is a pale fill that the bar's white card hides. |
| The list keeps the «Dueño» column and filter, and drops the frame's «Marca» filter. | UC-12 Listing filters by state and, for a coordinator, by owner, and shows the owner to a coordinator ([D-616](../decisions.md#phase-2-requirements-september-to-november-2026)); the search finds a make. |
| The list's «Dónde» shows the station's code, «lista para desplegar» or «sin despliegue», without the place or the day. | `CameraSummary` gives only `station`; the history's «Dónde» writes the place and the day. |
| The history's deployments drop the survey, such as «Monitoreo 2026». | `DeploymentSummary` names no survey. |
| The history's events drop the person who recorded each one. | `CameraEventView` gives no recorder. |
| A retrieval's row drops the frames' «· reemplazada por …». | `get_camera` lists only the camera's own deployments, so no answer names the camera that took its station. |
| The history's «Dónde» writes the day with its year, such as «retiro con falla el 2 jun 2026». | «Estado» above it writes the year, and a camera can stay faulty or lost for more than a year. |
| Events that no frame draws take the glyph of the result they share, such as a ticked circle for «Reparada». | The frames draw only the glyphs of the two retrievals, a loss and a write-off. |
| The refusal names the newer deployment by its place and start, without its camera or its count of photos and cards. | `UndoRefusal` gives neither the camera's identifier nor the counts. |
| The refusal's button reads «Ir a Campañas y despliegues» in place of «Ver los despliegues de la estación». | No address opens one station's deployments, so the button opens the screen where they are corrected. |
| The offer to change the result names the retrieval and its day, without the states, such as «pasa de Registrada a Dañada». | The undo's answers give no states; the change of result's own dialog names them. |
| The review chips «Decidido el …» and the case navigation are left out. | They mark the frames' review, and no screen part. |

## Open points for the planner

The following points wait for a task outside this screen:

- No operation gives the person's roles, so the route offers a coordinator's acts, and the core's one enforcement point refuses another role ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A refusal names the newer deployment by its station's code and place: `DeploymentSummary.camera` gives an identifier only, so the dialog cannot name that deployment's camera.
- A row of V3 that the coordinator restores goes through `restore_camera` without fixes; a restore that meets a conflict waits in the deleted cameras.

The tests live in `window/src/renderer/screens/cameras/` and `window/e2e/cameras.spec.ts`; the stories are `Screens/Cameras` in Storybook.
