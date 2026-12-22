# Models: list the organisation's models and import an external one

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The models screen is the Figma screen «Modelos», at the address `#/modelos` of the group «Modelos». An expert or an ML practitioner sees every model of the organisation with its kind, state, origin and weights, narrows the list by a search and two filters, and chooses one model ([UC-27](../use-cases/UC-27.md) main step 1, [UC-28](../use-cases/UC-28.md) V1.1 and V4.1). The core lists and orders the models, and the screen words and filters them. The card of the current model and the removal of weights are tasks of their own.

An ML practitioner also imports an external model from the same screen ([UC-28](../use-cases/UC-28.md) main flow, V2, V3, E1 to E7 and E11). A dialog takes a public model or a weights file, maps each category of the model to a value of a field, records what the model learned from the organisation's photos, and shows the registered model. The dialog warns before it sends a model that stays local or that needs other hardware, and says why an import stops. The screen follows its Figma frames ([D-1117](../decisions.md#how-the-coding-runs)), and the refinements below record where it departs.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| model | A detector or a classifier that produces proposals; each size of a model is a model of its own ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Selvanet v3» is a classifier, and «MegaDetector v6» in the compact size is a detector. |
| model kind | What the model does: a detector draws boxes, and a classifier names the values of a field. | The second line of «Selvanet v3» reads «Clasificador». |
| model state | Where a model stands in its life: Registered, Accepted, Current, Superseded or Rejected; the screen writes them «Registrado», «Aceptado», «Actual», «Reemplazado» and «Rechazado». | A model that another one replaced as the current model is «Reemplazado». |
| origin | How the model came to the organisation: trained here, from a public source, or imported from a file ([D-920](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Público · Google» for a model imported from the source «Google». |
| retired weights | The weight file of a Rejected or Superseded model, removed to free space while its record stays. | «Pesos retirados» in the column «Pesos». |
| «sin probar» | The mark of a model that has no finished evaluation on the organisation's answered photos ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)); a model of any origin carries it until an evaluation ends. | The state «Registrado» with «Sin probar» under it. |
| chosen model | The model whose button is pressed in the list, which the screen keeps as its chosen model. | Pressing «SpeciesNet v4 Clasificador» underlines its name. |
| public model | A model of the table that ships with PACHA, which PACHA downloads from its named public source. A weights file is never one ([D-920](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Google · SpeciesNet v4 · estándar». |
| field of the model | The observation field whose values the model's categories map to; the contract calls it the job. | A detector fills «Tipo de observación». |
| mapping | One line for each category of the model, which names the value of the field that stands for it. | The category «person» maps to the value «persona». |
| local-use-only model | A model whose licence forbids redistribution or commercial use, or is unknown. The model never travels with PACHA or its exports ([D-849](../decisions.md#phase-2-requirements-september-to-november-2026)). | A model under «CC BY-NC 4.0». |
| declared training | What the practitioner says about the organisation's photos: the model learned from them, did not, or nobody knows ([D-922](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Sí», with the version «valle-2025-v2». |

## The screen's states and the operations behind them

The following table gives each state of the screen and the operation it calls on the local API:

| State | What the screen shows | Operation |
| --- | --- | --- |
| The list | The card «Todos los modelos» with its search, its filters «Tipo» and «Estado», its four columns and its pages (frames 60:4739 and 249:42604). | `list_registered_models` |
| No model yet | The card «Todavía no hay modelos» and the line «Los modelos proponen cajas y especies; las personas deciden.» (frame 136:13650). | `list_registered_models`, answered with no row |
| No match | «Ningún modelo coincide» in the table, and the count «0 de 0». | None: the window filters the rows it holds. |
| A failed read | An alert with the reason, and the button «Volver a intentarlo». | `list_registered_models`, refused or unanswered |
| Nobody has entered | «Entra con tu cuenta para ver los modelos.» | None |

The core's one enforcement point admits experts and ML practitioners to `list_registered_models` and refuses every other role with 403 ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). The screen words that refusal and the other statuses, one text each.

## What each column shows

The following table gives each column of a row and the field of `RegisteredModelRow` that it reads:

| Column | What it shows | Field |
| --- | --- | --- |
| Modelo | The name and version on the first line, and the kind on the second, with the size after it when the model has one. | `model_name`, `model_version`, `model_kind`, `model_size` |
| Estado | The state as a badge, and «Sin probar» under it for an untested model. | `state`, `untested` |
| Origen | «Entrenado aquí» with the dataset version when a run made the model, «Público» with the source, or «Importado de un archivo». | `trained_here`, `dataset_version_name`, `public_source` |
| Pesos | «Pesos retirados» when the weights were retired, «Disponibles» otherwise. | `weights_retired` |

A model that a run made wins over a public source, because an imported model never has a run of its own. Rows keep the core's order: Current first, then Accepted, Registered, Superseded and Rejected. Within a state they come by name, version and size compared without capitals or accents, and a model without a size comes first ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026)). Below 1024 px wide the table becomes one card per row ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)).

## The import of a model

The button opens one dialog that changes its content: the form of frame 61:6711, then the registered model of frame 885:114890, or a notice that says why the import stops. The following table gives each part of the form and the operation behind it:

| Part | What the dialog shows | Operation |
| --- | --- | --- |
| Opening | The form reads the fields that a model may fill and the public models, once per opening. | `list_target_fields`, `list_public_models` |
| Source | «Público» offers «Fuente pública»; «Archivo» takes the path of a weights file. | `list_public_models` |
| Field | The select «Campo que llena el modelo», taken by itself when the organisation offers one field. | `list_target_fields` |
| Categories | One line for each category, with a select of the current values; a species reads as common name, scientific name and rank. A category that matches no value has an empty line. | `list_proposed_category_mappings`, `list_unmatched_categories`, `list_job_values` |
| Classifier (V2) | «Tipo de modelo» and, for a classifier, the detector whose boxes it reads. | None: the detectors come from `list_registered_models`. |
| Photos (V3) | «Sí» reads the dataset versions and offers the version, and says that the declaration covers all its stations. | `get_dataset_version_listing` |
| Warnings (E3, E4) | The first press reads the licence's restrictions and the hardware need. A warning then shows above the buttons, and the button names what she confirms. | `get_licence_restriction`, `get_hardware_need` |
| Send | The declaration goes with the warnings that she confirmed, or with none. | `import_external_model` |
| Registered | The rows of step 2 of UC-28, read back from the core. | `get_model_summary` |
| Registered already (E2) | The model, the day it was registered and its state. | `get_model_summary` |

The dialog follows six rules:

- The send names what is missing and sends nothing until the dialog is complete; the core judges the rest.
- A file never carries a public source ([D-920](../decisions.md#phase-2-requirements-september-to-november-2026)), and a public model's name, version and size are the table's, since the core finds the row by them.
- A select offers only current values. A proposal that names a retired value leaves its line empty, so she maps it again.
- Only «Sí» carries a dataset version. The declaration names no station, which the core reads as every station of the version.
- While a call runs, the dialog cannot close, so the core's answer reaches her.
- The dialog keeps what she typed while a notice shows, so «Volver al paso 1» loses nothing.

The registered model shows what the core keeps, never what she typed. A detector shows its threshold, which an expert sets ([D-965](../decisions.md#consensus-and-review)), and a model that no training run can start from says why ([D-922](../decisions.md#phase-2-requirements-september-to-november-2026), [D-848](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Why an import waits or stops

The following table gives each exception of [UC-28](../use-cases/UC-28.md), what the dialog shows and the operations behind it:

| Exception | What the dialog shows | Operation |
| --- | --- | --- |
| E1 | The notice says that the file is no model that PACHA can run, or lists the categories without a value, and «Volver al paso 1» returns to the form (frame 237:60348). When the list cannot be read or names nothing, the notice takes the cause from the core's refusal; a failed check of a model without categories shows its reason in the form. | `list_validation_failures`, after the core refuses or when the model gives no category |
| E3 | The licence field says what the licence forbids, or that PACHA does not know it. A band says that the model never travels nor runs on an HPC and that every member can open the file, and «Registrar solo para uso local» confirms (frame 881:114357). | `get_licence_restriction` |
| E4 | A band says what hardware the model needs and how slowly it would run here. «Confirmar e importar» confirms. | `get_hardware_need` |
| E5 | The notice lists the categories that match no value and that she has not mapped (frame 237:60616). An expert or a coordinator adds a new value in [UC-43](../use-cases/UC-43.md). | `list_unmatched_categories` |
| E6 | The notice gives the size of the weights and the free room in MB, and «Entendido» ends the import (frame 237:60750). | `get_weights_room`, after the core refuses |
| E7 | The dialog says that the download failed or arrived damaged and how much arrived (frame 881:114704). «Importar otra vez» sends the same declaration. | `get_download_outcome`, after the core answers `ModelSourceUnavailable` |
| E11 | «Cancelar», the cross or the Escape key at a warning closes the dialog. Nothing was sent, so nothing is registered and no weights are kept. | None |

The following rules govern the warnings:

- The core takes `warning_confirmed` and asks nothing itself, so the dialog reads both warnings before the first call of the import. A read that fails stops the import, because she cannot confirm a warning that she never saw.
- A warning belongs to one licence and one model. A change of either withdraws it, even one typed while PACHA reads it.
- The model needs hardware that this computer lacks when `get_hardware_need` gives a slowdown above 1. The core gives 1 when the computer has the hardware. The band rounds the slowdown up to one decimal, so it never reads «1 veces».

## Refinements of the Figma

Each refinement keeps the design system and waits for the Figma's reconciliation at the end ([D-1117](../decisions.md#how-the-coding-runs)). The following table lists them:

| Refinement | Reason |
| --- | --- |
| The empty card draws no chips «Qué modelo usar» and «Requisitos de la computadora». | No act stands behind them, and a button without an act would break the rule that a screen is hard to use incorrectly. |
| The header shows «Importar un modelo externo» only while the list holds models, and the empty card shows «Importar un modelo» instead. | Frame 60:4739 draws the first and frame 136:13650 the second, and each frame draws one button. |
| The card of the current model and its steps are left out. | The task of the current model draws them. |
| The column «Pesos» shows «Disponibles» or «Pesos retirados», with no size in MB and no «Borrar pesos». | No query gives the size of a model's weights, and the removal of weights is a task of its own. |
| A model imported from a file reads «Importado de un archivo» in the column «Origen». | The frame draws only models trained here and public ones, and UC-28 separates a file from a public model ([D-920](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The second line of «Modelo» adds the size after the kind, as «Detector · tamaño compacto». | Each size is a model of its own ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026)), so two rows of one name and version would read alike. |
| The state adds «Sin probar» under the badge of a model that has no finished evaluation. | A model may be in use before any evaluation ends ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)), and the frame draws no mark. |
| «Registrado» takes the amber badge. | The frame draws no Registered row, and amber is the tone of what waits for an expert's judgement. |
| A model's name and kind form one button, pressed once chosen, and the chosen name is underlined. | The frame draws no choice, and UC-27 and UC-28 start from a selected model; the pattern is the one of the cameras list. |
| The search finds the name, the version, the size, the source and the dataset version, without capitals or accents, and the window filters the rows it holds. | A change of search or filter then costs no call, and `list_registered_models` takes no filter. |
| The table shows ten rows a page, with the design system's foot. | Frame 60:4739 stops at 960 px, so its foot is not drawn. |
| The rows are 54 px high, where the design system's table has 62 px. | The frame measures 54 px for a row with two lines. |
| The top bar reads «Modelos › Registro» in every state, the empty card included. | Frame 60:4739 writes «Modelos › Registro» and frame 136:13650 writes «Modelos» alone, so the two frames conflict. The top bar names the route, which does not change when the first model arrives, so the screen keeps one trail; a route row sets it through its optional `crumb`. |
| Below 1024 px the top bar reads «Registro» alone. | No frame draws the narrow screen, and the narrow top bar names every screen by its last crumb. The sidebar entry, the page title and the window's title keep «Modelos». |
| The empty card draws its three tiles through the `illustration` of `EmptyState`, and its picture starts 72 px below the card's top edge. | The frame draws a picture of three overlapping tiles, not the green circle of the design system. |
| The empty card's explanation takes a column of 520 px, and each tile's glyph a box of 32 px. | The frame's first line of the explanation ends at «lleguen con» and measures 513 px, which the design system's column of 460 px wraps. The stand-in strokes fill 20 of the 24 units of their box, so 32 px gives the chip the 27 px of ink that the frame draws. |
| The glyphs `brain`, `cpu` and `bounding-box` are plain strokes of the stand-in set. | The Phosphor package is older than twelve months ([D-1051](../decisions.md#technology-of-the-modules)), as the page on the design system explains. |
| The states «Ningún modelo coincide» and a failed read have texts and a layout of their own. | The frames draw neither. |
| The form adds the select «Campo que llena el modelo». | Frame 61:6711 draws no choice of the job, and the proposals and the values depend on it. |
| Each option of «Fuente pública» names the source, the model, the version and the size, and the three fields below it are read-only. | A source holds several models, each size is a model of its own ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026)), and the core finds the table's row by those four texts. |
| The form adds «Tipo de modelo» and, for a classifier, the select «Detector cuyas cajas lee». | UC-28 V2 asks for both. Frame 237:60080 draws the case's card and no control, so the card's sentence becomes the note under the choice; its button «Seguir en el paso 2» and the marks «UC-28 V2» and «Caso 2 de 14» belong to the prototype's review layer and stay out. |
| «Archivo» takes a typed path and the button «Leer categorías». | The frame draws only «Público», the window has no file chooser, and the import of a card takes its folder the same way. |
| The field «Licencia» draws no green check and no «se puede redistribuir» for a free licence. | The core reads the licence when she presses the button, so a field that she is typing has no verdict yet. |
| A restriction shows as a message under the licence field, where frame 881:114357 writes it inside the field. | The field holds what she typed, and the declaration sends that text. |
| The warnings show after the first press of «Importar y validar», and they take the focus. | The reads need the whole declaration, and a second Enter must not confirm a warning that she has not read. The second click of a double click is ignored for the same reason. |
| «Confirmar e importar» is the button of a hardware warning alone. | No frame draws E4 in the dialog, and «Importar y validar» would not say that the press confirms. |
| The notices of E1, E5 and E6 have no tag «UC-28», and they list what the frames only announce. | The tag belongs to the prototype's review layer. The frames' one line gives no category, size or free room. |
| The notice of E1 reads «Falta emparejar una categoría» or «Faltan categorías por emparejar» when the file runs. | Frame 237:60348 has one title for both causes, and the title must say which one stopped the import. |
| The notice of E5 reads «Nombra un valor que la organización no tiene» for a field without species. | A model may fill a field of observation types, which holds no species ([D-852](../decisions.md#consensus-and-review)). |
| «Entendido» of the notice of E6 carries the check glyph, where frame 237:60750 draws a turning arrow. | The notice retries nothing. |
| Each notice gives the focus to its main button, the notice of E2 included. | The control that held the focus is gone, and Enter then does what the notice offers. |
| After «Sí», the form adds «Versión del conjunto» and a note that the declaration covers all the version's stations. | UC-28 V3 names the version, and the frame's help line only points to it. `get_dataset_version_listing` is the one operation that names a version, so the screen calls it beside the six that the task names. |
| The help line under the three answers reads «Si respondes Sí, indica de qué versión del conjunto aprendió.» | The frame's line also asks for the part, and the dialog cannot offer the part until an operation gives the identifiers of the stations (see the open points). |
| Every select of «Valor de PACHA» carries a label that only assistive tools read. | The frame draws a column header and no label per line, and each select needs the name of its category. |
| The registered model's «Tamaño» shows the size without «280 MB de pesos». | No query gives the size of the weights. |
| The registered model's «Identificador» reads name, version and size, such as «MegaDetector v6 · compacto». | The frame adds a file code that no operation gives, and `ModelSummary.model` is a UUID that nobody reads. Name, version and size identify a model ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The row «Fotos de la organización» says «de la organización», where the frame names the foundation. | The software names no organisation ([D-1082](../decisions.md#repository-release-and-documents)). |
| The registered model adds «solo para uso local» to the licence when the core marks the model, and says «Ninguno por ahora» for a detector with no threshold. | The frame draws neither state, and both come from fields of `ModelSummary`. |
| The «Entrenamiento» row of a classifier without a shipped architecture says «PACHA no trae su arquitectura». | The frame's sentence holds for a detector only ([D-922](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The form shows a label «Tipo de modelo» over the choice between detector and classifier. | The choice has no frame, and two unlabelled options would not say what they choose. |
| The notice of a model registered already has no close cross and no tag «UC-28 E2», and it takes the case card's measures: 22 px of padding, an amber line, a 17 px title and a tile of 36 px. | Frame 237:60482 draws the prototype's case card, whose tag belongs to the review layer; its button and the Escape key close it. |
| The notice names the model with its size, such as «SpeciesNet v4 · estándar», where the frame writes name and version. | Each size is a model of its own ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026)), so the size says which one is registered. |
| «Entendido» of the notice carries the check glyph of the registered model's button, where frame 237:60482 draws a turning arrow. | A turning arrow says «volver a intentar», and the notice retries nothing. |
| One dialog holds the form, the registered model and the notice, and swaps its content. | The focus stays inside the dialog from the first control to the last button, and the frames draw each step as a card of its own. |
| A banner under the form lists the missing items on a send, and an alert says why a refused import left the form open. | The frames draw no error state. |
| The dialog scrolls inside its veil, and a click on the veil does not close it. | The form is 923 px high in the frame, taller than a short window, and a stray click would discard it. |

## Open points for the planner

The following points wait for a task outside this screen:

- `get_hardware_need` answers 501 in the running core until its adapter lands, so the import stops there before it sends anything.
- For a file that does not run, `list_validation_failures` gives the reason `NotRunnableModel` and nothing else, so the notice of E1 cannot say what the file is instead of a model.
- In the running core, `list_target_fields`, `list_proposed_category_mappings`, `list_unmatched_categories` and `list_validation_failures` answer 501 until their tasks land. The dialog words a failed read of the fields or of the categories as «Esta parte de PACHA todavía no está construida.», and its journeys use a fake core.
- Frame 249:42604, the dark mode, and the layout data of frames 60:4739 and 136:13650 could not be read from the Figma: its key had expired. The sizes come from the renders that the cache holds, and the dark mode follows the design tokens; the baseline `screens-models--list-oscuro-1440` waits for a comparison with the frame ([D-1117](../decisions.md#how-the-coding-runs)).
- UC-28 V3.1 asks which part of the version the model learned from, and the declaration names the stations of that part by identifier (`DeclaredTraining.stations`, checked by P2 of `import_external_model`). `StationPart.station` of `get_dataset_version_listing` is typed `str`, where the design types a station identifier `StationId`, and no decision makes it one, so the dialog sends no station and the control «Parte de la versión» stays out. The planner needs an operation that gives each station's identifier with its part; the dialog then restores the choice «Estaciones de entrenamiento».
- `get_dataset_version_listing` leaves out the versions no longer in use ([D-561](../decisions.md#phase-2-requirements-september-to-november-2026)), while P2 of `import_external_model` accepts any version that exists. A model that learned from an abandoned version can be declared only as «no se sabe» until the task of the versions gives the dialog a read that includes them.
- The header and the empty card offer the import to every member, while P1 of `import_external_model` admits the ML practitioner only. An expert who presses the button meets a form that ends in a refusal, which the core's one enforcement point gives ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). A task that reads the signed-in person's roles hides the buttons from the others.
- The `Models` component keeps the chosen model in its own state. The tasks of the current model, the import and the removal of weights lift it or add a prop when they need it.
- `RegisteredModelRow.jobs` gives identifiers of observation fields, and no operation names them for an ML practitioner, so the list does not show a model's jobs. `local_use_only` has no frame, so the list does not show it.

The tests live in `window/src/renderer/screens/models/`, `window/e2e/models.spec.ts` and `window/e2e/import-model.spec.ts`; the component tests of E1 to E11 are in `ImportChecks.test.tsx`; the stories are `Screens/Models` and `Screens/Models/Import` in Storybook. The invented models carry no real name ([D-1082](../decisions.md#repository-release-and-documents)), and the screen's texts and colours meet the accessibility rules of [D-1106](../decisions.md#rules-of-the-code).
