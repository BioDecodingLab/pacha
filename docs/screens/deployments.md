# Deployments: the placements of cameras, from their creation to their restore

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The deployments screen is the «Despliegues» tab of the Figma screen «Campañas y despliegues», at the address `#/campanas` of the group «Coordinar», beside the «Campañas» tab of the [surveys page](surveys.md). A coordinator lists deployments, reads one deployment's page and records a new one, as UC-13 describes. She also ends, corrects, deletes and restores a deployment, and records its habitat, its periods without work, a visit by hand and a lost card. An expert or a specialist reads the same list and pages at the station's generalised position, with no act ([D-672](../decisions.md#phase-2-requirements-september-to-november-2026), [D-355](../decisions.md#privacy-and-storage)). The core derives every state, date and night, and the screen words its answers. The screen follows its Figma frames ([D-1117](../decisions.md#how-the-coding-runs)), and fifty-one refinements below record where it departs.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| deployment | One camera at one station for one continuous period, from its placement to its retrieval. | RIV 201 at station ST03 from 15 May 2026. |
| trap-night (camera-night) | One night of one camera at a station; the screen and the Figma call it «noche-cámara». | A deployment of 2 February to 30 April 2026 counts 87. |
| generalised position | The station's position rounded so that it names an area and no point; only a coordinator reads the exact one ([D-354](../decisions.md#privacy-and-storage), [D-949](../decisions.md#privacy-and-storage)). | The exact position −0,4501 · −78,5502 reads as ≈ −0,45 · −78,55. |
| deployment group | The deployments of one station, whose recording time adds up and whose pauses between them count in no effort. | RIV 207's deployment and RIV 201's, 244 nights together and a pause of 15 days. |
| previous deployment | The deployment of the station that ended last before the new one started; the new deployment joins its group ([D-669](../decisions.md#phase-2-requirements-september-to-november-2026), [D-979](../decisions.md#phase-2-requirements-september-to-november-2026)). | RIV 212's deployment, stolen on 27 August, before RIV 205's at the same station. |
| entry of Epicollect | The form that the field team fills in on a phone at a visit, which PACHA imports ([D-649](../decisions.md#phase-2-requirements-september-to-november-2026)). | The revision of 17 March 2026 at station ST03. |
| standard answer | An answer of an entry that fills a field of the visit, which every role reads. | «Encendida: sí». |
| answer kept as written | An answer of an entry that no field of PACHA reads, stored as the team typed it, for coordinators only ([D-650](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Observaciones: Huellas frente a la cámara». |
| warning | A finding that the person confirms before the deployment saves, as the core's `acknowledged_warnings` list. | «Hay noches fuera de sus campañas» when a start falls before the survey's period. |
| UTC offset | The place's difference from UTC, saved with the deployment so that its media times export right (QA-7). | UTC−5 for a station in Ecuador. |
| period without work | Days inside a deployment when the camera did not work, which the effort leaves out ([D-667](../decisions.md#phase-2-requirements-september-to-november-2026)). | 6 to 13 July 2026, when the camera had fallen. |
| visit by hand | A visit that never reached Epicollect, which the coordinator types with the form's own answers ([D-665](../decisions.md#phase-2-requirements-september-to-november-2026)). | The revision of 16 June 2026. |
| restore | The act that brings a deleted deployment back, after a fix for each conflict ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026)). | An end before the camera went out again. |

## The screen's states and the operations behind them

The following table gives each state of the screen, the flow of UC-13 it serves and the operations it calls on the local API:

| State | Flow of UC-13 | Operations |
| --- | --- | --- |
| The figures, the four filters and the table of eight deployments a page; the first deployment's page opens under it | main-list | `list_deployments`, `list_cameras`, `list_surveys` |
| One deployment's page: place, dates, surveys with their nights, settings, group, media, sequences and visits with what their entries say | main-retrieve | `get_deployment`, `get_survey_period_check` |
| The form of a new deployment, and the page of the deployment it saved | main-create | `list_cameras`, `list_surveys`, `list_deployments`, `create_deployment`, `get_active_deployment` |
| «Cancelar» before saving | V3 | none |
| «Ir a Cámaras» and «Registrarla aquí» beside the camera | V4 | `list_cameras` again after the registration; the dialog itself is the cameras screen's |
| The note under a camera that is not Registered | E1 | `get_camera_status` |
| The dialog «Las fechas chocan» | E2 | `list_date_conflicts` |
| The message of a registered placement or visit, or the offer of its Epicollect entry (frame 870:112150) | E15 | `get_existing_registration` |
| The longitude's message, or the warning of a far coordinate | E4 | `list_coordinate_problems` |
| The warning «Hay noches fuera de sus campañas» | E5 | `get_survey_period_check` |
| The dialog «Despliegue anterior», and the notice that names the group | V1 | `get_proposed_previous_deployment`, `join_deployment_group`, `get_deployment_group` |
| «Terminar»: «Tarjeta retirada» with its end and result, checked against the imported media, and the banner of what changed | main-update, E6 | `update_deployment`, `get_media_time_bounds`, `get_deployment`, `get_camera_status` |
| «Terminar»: «Tarjeta perdida o ilegible», with the reason why no media exist | V5 | `update_deployment`, `record_deployment_without_media` |
| «Anotar por qué no hay medios», on an ended deployment with no media and no reason | V5 | `record_deployment_without_media` |
| «Terminar» or «Se perdió o la robaron»: the last date verified working | V2 | `record_camera_event`, `get_media_time_bounds`, `get_deployment`, `get_camera_status` |
| «Corregir»: every field, the camera, station, result and detection geometry included | main-update, E1, E2, E4, E6, E7 | `list_deployments`, `update_deployment`, `get_camera_status`, `list_date_conflicts`, `get_media_time_bounds`, `get_deployment` |
| «Cambiar sus campañas» | main-update, E7 | `update_deployment` |
| The warnings before a correction or an end saves, with their figures | E4, E5, UC-35 E3 | `list_coordinate_problems`, `get_survey_period_check`, `get_trap_nights_change` |
| «Periodo sin trabajar»: the period, its reason and the habitat of the station | V7, E12 | `get_period_without_work_check`, `record_period_without_work`, `record_habitat` |
| «Añadir una visita», which takes only a missed revision on an ended deployment | V11, E1, E2, E15 | `get_existing_registration`, `add_visit_by_hand`, `get_camera_status`, `list_date_conflicts` |
| «Tarjeta perdida o ilegible», for one card that a visit took out | V12 | `record_card_problem` |
| «Borrar», with what stops counting and the offer to reopen | main-delete, E3, V17 | `get_deployment_deletion_warning`, `get_reopen_offer`, `delete_deployment` |
| «Ver borrados», «Restaurar» and the fixes of each conflict | V10, E13 | `list_deleted_deployments`, `get_deployment`, `get_media_time_bounds`, `list_deployment_restore_conflicts`, `restore_deployment`, `get_restore_outcome`, `get_camera_status` |
| «Deshacer» and «Deshacer la restauración», or what blocks the undo | V10, E13 | `get_restore_outcome`, `undo_deployment_restore` |

A save asks the following queries, then creates the deployment. Each query stops the save and shows its finding:

1. `get_existing_registration` runs for a listed station only. A registered placement ends the save with a message that says who registered it and when, and an entry of Epicollect that waits opens the offer «Registrar la entrada» or «Corregir» (E15, [D-654](../decisions.md#phase-2-requirements-september-to-november-2026)). When Epicollect cannot be asked, the save goes on and says that PACHA could not look ([D-665](../decisions.md#phase-2-requirements-september-to-november-2026)).
2. `list_date_conflicts` names a clash of dates, and the dialog gives the form back (E2). The call leaves beside the first one, and its answer is read second.
3. `list_coordinate_problems` runs for a new station only. The form stops an empty coordinate before any call, so any other problem that the core names, except a far value, stops the save at the longitude; a far value joins the warnings (E4).
4. `get_survey_period_check` adds a warning when nights fall outside every survey (E5).
5. `create_deployment` runs once the person confirmed each warning with «Guardar así», and sends the confirmed warnings as `acknowledged_warnings`.

After the save, `get_active_deployment` names the camera's current deployment, and the page opens on it. A listed station that holds a deployment that ended before the start also asks for the previous deployment, because `get_proposed_previous_deployment` needs the saved deployment ([FRQ3-12 of the field register's design](../design/field-register.md)).

«Añadir una visita» asks `get_existing_registration` before `add_visit_by_hand`, with the deployment's camera and station, the action and the day as typed (E15). A relocation is asked at the station that she chose, where its entry starts a deployment (V9). A new station holds no visit, so the dialog asks nothing for it. A registered visit, a waiting entry and an Epicollect that cannot be asked get the answers of the form.

## What each role reads

The route reads the roles of the signed-in person and gives the broadest access that any of them grants. The following table gives each access and what the screen shows:

| Roles | What the screen shows |
| --- | --- |
| Coordinator | The list, the pages, the form and every act; the exact position, the place's name and the habitat. Under each visit, its standard answers and the answers kept as written ([D-672](../decisions.md#phase-2-requirements-september-to-november-2026), [D-650](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Expert or specialist | The same list and pages, read-only, at the station's code and generalised position, with no place name, no habitat and no button of an act. Under each visit, its standard answers and no answer kept as written ([D-650](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Annotator or ML practitioner | A note that their role lists no deployments; the screen calls nothing ([D-675](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| No account | A note that asks the person to sign in; the screen calls nothing. |

## How the form answers the core's refusals

Another computer can change what a query read between the check and the act, and the core then refuses the act. The following table gives each refusal of `create_deployment` and the form's answer:

| Refusal | What the form does |
| --- | --- |
| `CameraNotAvailable` (E1) | Says that the camera is no longer Registered, under the camera field, and sends nothing more until she picks another camera. |
| `DatesConflict`, `CoordinatesInvalid`, `WarningNotConfirmed` | Asks the queries of steps 1 to 4 once more, which show the clash, the field or the warning of now, and drops the confirmations that she gave. A refusal that stays says its reason in a banner and creates nothing. |
| `DeploymentAlreadyRegistered` (E15) | Says that the same camera, station and start are registered, in a banner. |
| 403, 404, 422, 501, 503 and a core that does not answer | Says its reason in a banner, keeps the form and creates nothing. |

The form sends nothing while the chosen camera is not Registered, since the core must refuse it (E1). The fields that fail their own check, such as an empty camera or a delay that is no number, name their problem before any call. A save under way ends first, so a second click or a second Enter sends no second act.

The acts on a deployment word each refusal in the dialog, which stays open with what she typed. The following table gives the refusals that ask for something else:

| Refusal | What the dialog does |
| --- | --- |
| `DeploymentEditedMeanwhile` (E7) | Reads the deployment again, fills the fields with what it holds now and asks her to repeat her change. |
| `DatesExcludeImportedMedia`, `LastVerifiedWorkingTooEarly` (E6) | Reads the media times, and states the first one and the last confirmed one with its card. |
| `WarningNotConfirmed` of a change or an end | Shows each warning with its figures and offers «Guardar así», which confirms only the warnings shown ([D-792](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `CameraNotAvailable` of a correction or a visit (E1) | States the camera's state and since when, with its station when it is deployed. |
| `DatesConflict` of an end, a correction or a visit (E2) | Names each clash of dates, as `list_date_conflicts` answers it. |
| `RestoreConflictUnresolved` (E13) | Reads the conflicts again and offers the fix of each one. |
| `WarningNotConfirmed` of a deletion | Reads the warning again, since media arrived after the first read. |

The dialog of a period refuses a period of one day, which covers no night. The dialog records the period before the habitat, so a refused period saves nothing, and a second try after a failed habitat sends the habitat only. When a period covers media, the dialog warns first and then asks for the reason ([D-667](../decisions.md#phase-2-requirements-september-to-november-2026)). When the end of V5 is recorded and its reason is not, the dialog offers no other way to end, and a second try sends the reason only.

«Corregir» sends the fields that changed. A change of «Zona horaria» also sends the start and the end that the fields show, at the new offset, because the core would otherwise keep the instant. A new result of the retrieval moves nights in or out of the effort, so the screen then states the camera-nights ([D-784](../decisions.md#phase-2-requirements-september-to-november-2026)). An emptied «Fin» of an ended deployment saves nothing, because the core would keep the end that it holds. When the stations cannot be read, the dialog of a correction or of a visit says why.

## Refinements of the Figma

Each refinement keeps the design system and waits for the Figma's reconciliation at the end ([D-1117](../decisions.md#how-the-coding-runs)). The following table lists them:

| Refinement | Reason |
| --- | --- |
| The deployments tab draws no Epicollect band. | The Epicollect project has its own tab, «Registro de campo», which the [import page](field-register-import.md) describes. |
| The form takes the header of frame 54:3587, with «Cancelar» and the amber «Guardar el despliegue», and the fields of frame 718:98682; the tabs give way while it shows. | The frames differ: 54:3587 predates [D-609](../decisions.md#phase-2-requirements-september-to-november-2026), and 718:98682 draws the form under the tabs. |
| The survey field is a list of ticked rows with each period, not the select «Campaña». | A deployment may belong to several surveys, each counting its own nights ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The coordinator's page shows under the list, as the expert's frame 718:100093 draws it, and not alone as frame 718:99632 does. | One layout serves both roles, as the cameras history does. |
| The screen draws no map and no station cards, which frame 54:3303 shows. | No operation gives a map or a station's deployments by station; the table names each station. |
| The figures are «Activos», «Noches-cámara» and «Estaciones», without «Medios», and «Noches-cámara» sums the deployments' own nights. | `DeploymentSummary` carries no count of media, and its `trap_nights` counts the whole deployment, not the nights inside one survey. |
| The button «Nuevo despliegue» sits in the table's tools, not in the page header. | The header sits above the tabs and is the same for both parts. |
| An expert reads the station's code only, never the place's name that frame 718:100093 shows. | The expert never sees the location name ([D-672](../decisions.md#phase-2-requirements-september-to-november-2026), [D-874](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The generalised position reads «≈ −0,45 · −78,55», without «(≈ 1 km)» or «(≈ 11 km)». | No answer gives the radius; a station becomes protected at its first sensitive species ([D-949](../decisions.md#privacy-and-storage)). |
| The page shows «N medios» and the sequences by state, «completas», «abiertas» and «sin anotar», where the frames write photos, videos and «Final». | `DeploymentDetail` gives one count of media and the three states of `SequenceState`. |
| The page leaves out «Último medio importado» and the expert's «localidad» and «hábitat» numbers. | `get_deployment` gives neither. |
| The form leaves out «Hábitat», and its fields «Altura», «Inclinación», «Rumbo» and «Distancia» take metres and degrees, as Camtrap DP does, where the frames draw «45 cm», «Ángulo» and «Distancia». | `NewDeployment` carries no habitat, and the core keeps a geometry whole, with its four measures or none; its types give no unit. |
| «Captura» is a text field, not a select. | No operation lists the capture settings. |
| «Zona horaria» offers offsets such as «UTC−5», without a zone's name. | The contract takes an offset ([QA-7](../quality-attributes.md)), and the screen defaults it to this computer's. |
| After «Registrarla aquí» saves a camera, the form reads the cameras again and does not choose the new one. | `create_camera` answers no identifier, so the screen cannot tell which camera the dialog created. |
| The stations of the form are those of the deployments that exist, and a listed station shows its coordinates, which the person cannot change. | No operation lists stations; `create_deployment` takes a station or a new one, never a change of its position. |
| «Despliegue anterior» is a dialog after the save, not a field of the form as frame 867:111323 draws it. | `get_proposed_previous_deployment` needs the saved deployment. The dialog opens only when a deployment of the station ended before the start. |
| The dialog of E2 ends with «Volver al formulario», where frame 237:34117 writes «Volver al paso 1». | The use case's step numbers mean nothing on screen. |
| The core names no wrong value for E4, so the longitude carries the message, as frame 54:3587 draws it, and the latitude says «Revisa también este valor.» A far value is a warning with «Guardar así» and «Corregir», as frame 718:99199 draws E5. | UC-13 E4 lets her confirm a far value, which a red field cannot offer. |
| The start is the system's date-time field, which writes the date in the order of the computer's language. | The design system holds no date picker, and Radix Primitives offers none, as the surveys page records. |
| The four filters read «opcional», which frame 718:100093 does not draw. | The design system's select writes «opcional» beside a field that the person may leave empty, as the [surveys page](surveys.md) records for its own filters. |
| The table shows eight rows a page, with «Mostrando 5 de 5» and a pager, where the frame lists its twelve rows at once. | With eight rows a page, the page of the chosen deployment stays within reach of the list. |
| The table carries the count «5 despliegues» above its title. | The count tells the person how many deployments the filters leave. |
| The three figure cards carry icon tiles, which the frame's cards lack. | The design system's figure card always draws its tile, and the label carries the meaning, so the tile adds none. |
| The expert's page leaves out «Instalada por», which the frame draws as «el equipo de campo». | The core gives an expert no names of the field team, and the screen writes no stand-in for them ([D-672](../decisions.md#phase-2-requirements-september-to-november-2026), [D-874](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The chosen row of the list is underlined, not filled in light green as frame 718:100093 draws it. | Colour never carries a meaning alone, so the underline and `aria-pressed` mark the row ([D-1106](../decisions.md#rules-of-the-code)); the design system's data table offers no filled row. |
| The page writes each survey with its nights only, and the nights outside every survey without their dates, where frame 718:99632 adds «(20 oct 2025 – 31 oct 2025)» and «(1 nov 2025 – 20 ene 2026)». | No operation gives the dates of those nights, and the window would repeat the core's rule if it derived them from the deployment and the survey's period ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The warning of E5 names each survey's period and the number of nights outside them, without the dates of those nights that frame 718:99199 adds. | The reason is the same: `get_survey_period_check` gives the count and the periods, and no dates of the nights. |
| Each line of the history names the visit's camera, as the cameras list gives it, and writes the visit's time. | UC-13 Retrieve asks for each visit's action, date and camera. The frames name the camera on the installation only, and write a plain revision's date without its time. |
| The installation line has no «, por …» with the team's names. | `VisitView` carries no names, and the coordinator's line «Instalada por» gives them. |
| Under a visit that holds them, the history writes «Encendida», the two answers about the clock and the camera that the team brought. A coordinator also reads each answer kept as written, beside its question. | UC-13 Retrieve asks for the entry of an Epicollect visit, question by question, and the frames draw none ([D-649](../decisions.md#phase-2-requirements-september-to-november-2026), [D-650](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| «Hora» reads «UTC−5» and «Grupo» lists the deployments' codes, where the frames add «(Ecuador continental) · QA-7» and «Grupo de» with the station's code. | The contract gives an offset and no zone's name, and the label «Grupo» already says what the codes are. «QA-7» served the review of the use case. |
| The buttons of the acts sit under the page, as frames 786:104945 and 786:105435 draw them, with no timeline and no photo of frame 54:3887. | The later frames put the acts under the page, and no operation returns a photo for a deployment. |
| Every button of an act is soft, «Terminar» included, although the frames draw it amber. | The design system keeps amber for the one primary action of a screen, which is «Nuevo despliegue». |
| «Añadir una visita» stays on an ended deployment, for a missed revision only, where frame 786:105435 draws no such button. | A revision can surface after the retrieval, and UC-13 E2 names a visit dated after the end. |
| An ended deployment with no media offers «Anotar por qué no hay medios», which no frame draws. | UC-13 V5.1 lets her select a deployment that a retrieval visit already ended. |
| «Corregir» is a wide dialog with every field of the deployment, the camera, station and detection geometry included, which no frame draws. | UC-13 Update, step 1, allows a correction of any field. |
| The banner after an end lists only what this end added, and writes a period without its times. | A period of the effort carries two days and no times. |
| The subtitle says «la organización», and the screen has no chip «Decidido el …», no case navigator and no footnote «Datos de ejemplo». | The software names no organisation ([D-1082](../decisions.md#repository-release-and-documents)); the chips and notes served the review of the use case. |
| A text under 12 px takes 12 px, and the grey notes under the figures take «Neutros/tinta 2». | No text is smaller than 12 px, and «Neutros/tinta 3» never colours text ([D-1106](../decisions.md#rules-of-the-code)). |
| «Empezar otro despliegue en esta estación» and «Ver en la matriz de operación» are not drawn, and «Corregir desde la ficha de campo» reads «Corregir». | The first belongs to a new deployment and the second to the report of effort, which other tasks build. |
| The three ways to end are one control with one choice, where frame 61:6494 draws chips. | The design system's chips take several choices, and a deployment ends in one way. |
| The note of a lost card or camera gives no count of nights and no dates. | No operation gives those nights before the act, and the window would repeat the core's rule. |
| The habitat and the reason of a period are text fields, where frame 788:105279 draws selects, and the warning appears after «Registrar». | No operation lists habitats or reasons, and only the check of the typed period counts its media. |
| While an entry of Epicollect holds the visit that she types, «Añadir una visita» gives way to the offer of frame 870:112150, which then reads «Esta visita ya está en Epicollect». «Corregir» brings back what she typed. | The frame draws the offer over the form of a new deployment only, and UC-13 E15 covers a visit too. |
| «Añadir una visita» takes each card by its label, and asks the two answers on the clock with a choice «Sin respuesta». | Both answers are optional ([D-1036](../decisions.md#the-model-and-how-it-is-reviewed)). |
| The warning before a deletion offers the reopening as a box to tick, or says the replaced camera's state. | Frame 61:6466 lacks both states of V17 ([D-670](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The deleted deployments show in a list under the table, without their page and without who deleted them. | No operation gives who deleted a deployment or when, which the page of frame 789:105484 states first. The restore starts from the row of the list, so it needs no page. |
| The restore dialog names no deletion date and draws no preview of the result, which frame 789:105484 shows. | No operation gives either before the restore. |
| The banner after a restore names neither the retrieval result nor the next deployment, and gives the station without its place name. | She chose the result and read the conflict in the dialog, and `get_camera_status` answers the station's code alone. |
| The banner of a result has «Cerrar el resultado», and the history shows no line of who ended or restored. | The banner stays until she closes it or acts again, and no operation lists those acts. |

## Open points for the next tasks

The following points wait for work outside this screen:

- **Reference distances (V7).** `record_reference_distance` takes a photo's identifier, and no operation lists the photos of a deployment. The screen therefore offers no reference distance until a task of the core adds that list.
- **Cards by label.** `add_visit_by_hand` takes a card's identifier, and no operation derives the identifier from a label. The window derives it by the rule of `shared_kernel.records.card_named`, and a test pins one value of the core.
- **A card that already has a problem, or was imported.** The page names no card that was imported or recorded as lost, so the list of V12 offers every card taken out. The core refuses such a card, and the dialog shows a general fault.
- **Nights of a lost card (V5).** The end dialog says that those nights count as worked without data. `record_deployment_without_media` only keeps the reason, so the note holds once the card's problem is recorded too (V12).
- **The camera's version (E7).** A correction of the camera can meet `CameraEditedMeanwhile`, and only `get_camera` renews the version that she saw. The dialog sends her to the camera's page in «Cámaras».
- **Names of questions and cards.** `get_deployment` gives an imported answer's question as Epicollect's column key, such as «3_Observaciones», and a visit's card as its identifier, although the operations catalog gives the card's label. The screen shows both as they arrive, until a task of the core gives the form's question and the label.
- **Stations.** An operation that lists the stations would let the form offer a station that holds no deployment, and would give the map of frame 54:3303 its markers.
