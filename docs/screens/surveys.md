# Surveys: list, consult, change, delete and restore the campaigns of deployments

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The surveys screen is the «Campañas» part of the Figma screen «Campañas y despliegues», at the address `#/campanas` of the group «Coordinar», beside its «Despliegues» tab. A coordinator lists the surveys, opens one, creates, changes, deletes and restores it, and adds deployments to it by dates or from a list, as UC-35 describes. On a survey's page, the coordinator also adds and removes its contributors. The screen offers each act by the person's roles: an expert changes only a survey's design, and an annotator consults it without its area or deployments ([D-606, D-791](../decisions.md#phase-2-requirements-september-to-november-2026)). Every figure comes from the core, which counts a survey's camera-nights inside its own period ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026)); the screen only words the core's answers. The screen follows its Figma frames ([D-1117](../decisions.md#how-the-coding-runs)), and twenty-five refinements below record where it departs.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| survey | A campaign of deployments run together over one period with one design; the unit over which effort is summed. | «Monitoreo 2025», code MON25, from 3 March to 31 October 2025. |
| contributor | A person or an institution that a survey credits, with a role: a member of the organisation or a name typed by hand ([D-607](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Nora Salcedo · Investigadora principal», a member, and «Instituto Bosque Alto · Socio», a typed name. |
| camera-night | One night of one camera that worked inside a survey's period; the screen and the Figma call them «noches-cámara». | A deployment of 20 October 2025 to 20 January 2026 counts 12 camera-nights in a survey that ends on 31 October 2025. |
| sampling design | How the stations of a survey were chosen, one of the six values of Camtrap DP. | «Aleatorio sistemático» for `systematicRandom`. |
| restore conflict | A change recorded since a survey's deletion that blocks its plain return, with the fix that PACHA proposes ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026)). | A newer survey took the name «Piloto 2024», and PACHA proposes «Piloto 2024 (restaurada)». |
| key of an answer | A word that the core answers in place of a screen text, with an optional value after a colon. | `name_returns:Piloto 2024` becomes «Recupera su nombre de antes, Piloto 2024.». |
| brief notice | The short message at the foot of the window that confirms an act and may offer one action. | «Piloto 2024 vuelve a las listas.», with the action «Deshacer». |

## The screen's states and the operations behind them

The following table gives each state of the screen, the flow of UC-35 it serves and the operations it calls on the local API:

| State | Flow of UC-35 | Operations |
| --- | --- | --- |
| The list, with each survey's period, deployments and state | Listing | `list_surveys` |
| The list with the deleted surveys, each with «Restaurar» | V2 | `list_deleted_surveys` |
| One survey: period, design, area, contributors, effort, deployments and species | Retrieve | `get_survey` |
| The form of a new survey, with each contributor picked among the members or typed by hand | Create, V1, E1, E4 | `get_people_listing`, `create_survey`, `get_survey_by_name` |
| The members that match what the coordinator types in «Persona o institución» | Create, Update | `get_people_listing` |
| The members not read, with the reason and «Volver a intentarlo» | Create, Update | `get_people_listing` |
| The card «Colaboradores» of one survey, where a coordinator adds and removes contributors; the other roles see the chips alone | Update, V1, E5 | `get_survey`, `get_people_listing`, `update_survey` |
| The form of a change; the expert's form allows the design alone | Update, E3, E5 | `get_trap_nights_change`, `update_survey`, `get_survey` |
| «Añadir despliegues», by dates or ticked from a list narrowed by survey, state and period | V3, V3.1, E3 | `list_surveys`, `list_deployments_to_add`, `get_trap_nights_change`, `update_survey` |
| «Quitar de la campaña» of one deployment | Update, E3 | `get_trap_nights_change`, `update_survey` |
| «Borrar la campaña», with the warning of the deployments it groups | Delete, E2 | `get_survey_deletion_warning`, `delete_survey`, `get_survey_state` |
| «Restaurar», with the name that fixes a conflict, and its undo | V2 | `list_survey_restore_conflicts`, `restore_survey`, `get_survey_restore_undo_preview`, `undo_survey_restore` |

## How the form and the card offer the members

The form of a new survey and the card «Colaboradores» of a survey's page share one editor. Each reads the members with `get_people_listing` once, when it opens, with no role and no status. A contributor only has to be a member of the organisation, so inactive members are offered too, by the planner's ruling of 25 November 2026 under [D-1114](../decisions.md#how-the-coding-runs), reopenable. While the coordinator types, the field offers the members whose full name holds the text, without regard to case or accents. A member who is already a contributor is not offered again. «Volver a intentarlo» gives the focus back to the name field.

The coordinator picks a member with a press, or with the arrow keys and Enter, and then gives the role. A name typed without a pick stays a typed name, marked «Persona» or «Institución» ([D-928](../decisions.md#phase-2-requirements-september-to-november-2026)). Enter in the name field or in «Rol» never creates the survey, which would leave out the contributor that the fields still hold. In «Rol», Enter adds the contributor. Over the open list, Escape closes the list alone ([D-1106](../decisions.md#rules-of-the-code)).

## How the card saves a change of the contributors

`update_survey` takes the whole new list of contributors, by the arbiter's ruling of 15 December 2026, reopenable under [D-1114](../decisions.md#how-the-coding-runs). The card builds the list from what `get_survey` gave: an account goes back by its member, and a typed name with its mark and role. Each addition or removal saves that list at once, with `warning_confirmed` false, since a contributor moves no camera-night. The dialog «Editar» sends `contributors` as null, so its save keeps every contributor. When `get_survey` withholds the member of an account, the page draws the chips alone, because the core takes the person for no coordinator and may leave out typed names ([D-928](../decisions.md#phase-2-requirements-september-to-november-2026)).

The card takes no second act until the page has read the survey again. The core counts a person's own save as seen, so it would accept the older list and undo the first act. What the coordinator typed and did not add is discarded on leaving the page (UC-35 V1).

A refusal of E5 gives the focus to the name field, because the new list may remove or turn off the button that held it ([D-1106](../decisions.md#rules-of-the-code)). A later save in a dialog, such as «Editar», clears the card's last refusal or failure. A save that fails or is refused after the coordinator left the survey's page says so in a brief notice.

## How the screen saves and handles refusals

A save that changes the period or the deployments first asks the core for the camera-nights before and after. The screen warns once, and only when the survey already counts some, as UC-35 E3 asks. A save or a deletion confirms a warning only when the dialog showed one. Another computer can change the survey between the dialog's read and the act, and the core then refuses the act. The dialogs and the card answer each refusal as the following table shows:

| Refusal | Operation | What the screen does |
| --- | --- | --- |
| `WarningNotConfirmed` (UC-35 E2.1) | `delete_survey` | Reads `get_survey_deletion_warning` and `get_survey` again, shows the deployments and camera-nights of now, and the page behind the dialog reads the survey too. |
| `WarningNotConfirmed` (UC-35 E3.1) | `update_survey` | Reads `get_trap_nights_change` again and warns with the camera-nights of now. |
| `SurveyEditedMeanwhile` (UC-35 E5) | `update_survey` | Reads `get_survey` again, shows the survey as it is now, and the page behind the dialog reads it too. The remove dialog takes the deployment's camera-nights and state from that read. |
| `SurveyEditedMeanwhile` (UC-35 E5) | `update_survey` from the card | Saves nothing, reads `get_survey` again and shows the banner over the contributors of now. What the coordinator typed stays in the fields, unless that read fails and the page shows the failure in place of the survey. |
| `RestoreConflictUnresolved` (UC-35 V2) | `restore_survey` | Reads `list_survey_restore_conflicts` again and shows the conflicts of now; «Restaurar» stays off while no fix resolves one. |
| `RestoreUndoBlocked` (UC-35 V2.4) | `undo_survey_restore` | Reads `get_survey_restore_undo_preview` again and says which act blocks the undo. |

After `delete_survey`, the dialog closes only when `get_survey_state` answers `Deleted`. Every other failed call shows its reason in words: a refused role, an unknown survey, a part not built yet or a core that does not answer.

## Refinements of the Figma

The following table lists where the screen departs from the Figma, with each reason ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| The screen has no Epicollect band, no button «Ver estos despliegues en «Despliegues»» under a survey's deployments, and the list to add does not say «filtrados como en «Despliegues»». | The Epicollect project has its own tab, which the [import page](field-register-import.md) describes. No operation filters the deployments by a survey from a survey's page yet. |
| The list has no column of camera-nights, no total across surveys and no row of the version or author. | `list_surveys` and `get_survey` give none of them; the survey's own page shows its camera-nights. |
| The deployments show their code, state and camera-nights, without station, period or media, and the list to add has no column «Ya está en». The remove dialog's subtitle shows the deployment's state alone, where frame 704:96643 shows its station and period; the survey's period there would read as the deployment's own. | `SurveyDeployment` carries the code, the state and the nights, and `DeploymentToAdd` the code and the nights; neither names a station or a period. |
| The list of deployments to add narrows by survey, state and period, without camera or purpose, and each filter's label reads «opcional». | No operation of the screen lists the cameras or the purposes of the visits. The design system's select writes «opcional» beside a field that the person may leave empty, and each filter sends no condition at «Todas», «Todos» or «Cualquiera». |
| The list's filter «Periodo» offers «Cualquiera» and «Entre dos fechas», and the second shows the fields «Desde» and «Hasta», which open on the survey's period. | Frame 701:96832 draws the filter with «Cualquiera» alone, and `list_deployments_to_add` takes any period, so two dates offer every period that the filter allows. |
| The area reads as its two corners and its precision, without a map or altitude. | `SurveyArea` carries two corners and a precision in kilometres. |
| The design shows one of Camtrap DP's six values, such as «Dirigido», where frames 699:96285 and 704:97954 write a sentence, such as «Una cámara por estación, sin cebo, revisión cada 6 a 8 semanas.». | `SurveyData`, `SurveyChanges` and `SurveyDetail` give `design` the enumeration `SamplingDesign` of Camtrap DP, and a package holds one design ([D-766](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Each contributor's chip adds the role after the name, as in «Nora Salcedo · Investigadora principal». The chip of a typed name in the form and on the coordinator's card also adds «Persona» or «Institución». | UC-35 Retrieve shows each contributor with the role ([D-762](../decisions.md#phase-2-requirements-september-to-november-2026)), while frame 699:96285 shows the names alone. The mark decides who sees a typed name, so the coordinator checks it before saving ([D-928](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| On the card, «Añadir» and «Quitar» save at once, without «Guardar» or a confirmation, and a brief notice confirms the act. | Frame 699:96285 draws «Añadir» as the card's only button. The fields of the card bring back a contributor removed by mistake. |
| A contributor's role changes only by removing the contributor and adding them again with the new role. | `update_survey` takes the whole list, and the frame draws no control that edits a chip. |
| While a save runs, and until the page has read the survey again, «Añadir» and «Quitar» ignore presses and the fields take no typing. The card reads «Guardando los colaboradores…» during the save. | The Figma draws no state for a save, and a second act from the older list would undo the first. |
| A change refused by E5 shows the dialogs' banner above the chips, and a failed save shows its reason under the legend. Both keep what the coordinator typed while the survey can be read. | The Figma draws neither state. |
| A picked member who became a contributor meanwhile shows the line «… ya está entre los colaboradores.», and an account without a name reads «Cuenta sin nombre». | The Figma draws neither case. `get_survey` gives an empty name for a member who has not signed up or whom a coordinator deleted. |
| The form and the card add the fields «Es» and «Rol» to «Persona o institución», so «Añadir» sits beside «Rol» on a second row. Each chip also has a button, «Quitar», that takes the contributor off. | UC-35 step 1 gives each contributor a role ([D-762](../decisions.md#phase-2-requirements-september-to-november-2026)) and marks a typed name ([D-928](../decisions.md#phase-2-requirements-september-to-november-2026)), and the coordinator must correct mistakes. Frame 699:96285 draws neither. |
| «Persona o institución» is a label above its field, where the frame writes it inside the box. «Rol» adds «necesario para añadir». | A label stays in sight while the coordinator types ([D-1106](../decisions.md#rules-of-the-code)). UC-35 step 1 gives each contributor a role, so «Añadir» waits for one. |
| The suggestions take the look of the design system's menu, and after a pick the mark «cuenta de PACHA» takes the place of «Es». | Frame 699:96285 draws no list and no picked member. |
| A failed read of the members shows its reason under the legend, with «Volver a intentarlo», and the field still takes typed names. | The Figma draws no state for this failure. |
| The species seen show their names, without the count of sequences beside each. | `SurveyDetail.species` carries the names only. |
| The effort, the warning of E2 and the remove dialog name the camera-nights without the count of media. The remove dialog says «Si también está en otra campaña, sigue contando allí.» where frame 704:96643 names the other survey and its nights, and it leaves out the frame's note on a save that changes the period and the deployments together. | `SurveyDetail`, `SurveyDeletionWarning` and `TrapNightsChange` carry no count of media, and `TrapNightsChange` and `SurveyDeployment` name no other survey. No save of the window changes the period and the deployments together. |
| The expert's banner opens with «Tienes el rol de experto:», where frame 704:97954 opens with her name. | `useSignedInPerson()` gives the person's display name, and the screen does not read it yet; see the open points. |
| The dates are the system's date fields, which write the date in the order of the computer's language, with the calendar at the end; the Figma writes «1 jul 2026» after a calendar icon. | The design system holds no date picker, and Radix Primitives offers none; the fields keep the keyboard and the screen reader's behaviour of the system. |
| After a refusal of E2.1, E3.1 or E5, the dialog shows a blue banner that says what changed meanwhile, above the new warning or the survey as it is now. | The Figma draws no state for an act that the core refuses after the dialog read its figures. |
| The form of a survey, absent from the Figma, uses the design system's fields in a dialog. | The Figma's frames of V1, E1, E4 and E5 show the prototype's explanation cards only. |
| No chip «Decidido el …», no buttons of the prototype's cases and no footnote «Datos de ejemplo». | They served the review of the use case, not the product. |
| The subtitle says «la organización». | The software names no organisation ([D-1082](../decisions.md#repository-release-and-documents)). |

## Open points for the next tasks

The following points wait for work outside this screen:

- **The person's name.** `useSignedInPerson()` of `api/sign-in.tsx` gives the person's display name, but the expert's banner does not open with it yet. A later task can read it there.
- **A typed name that has not arrived.** `get_survey` leaves out a typed name whose record for coordinators has not reached this computer yet. A change of the contributors from that computer sends the list without the name, and `update_survey` replaces the whole list, so the survey loses the contributor. A core task must let the change keep what the window cannot see.
