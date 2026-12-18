# Models: list the organisation's models

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The models screen is the Figma screen «Modelos», at the address `#/modelos` of the group «Modelos». An expert or an ML practitioner sees every model of the organisation with its kind, state, origin and weights, narrows the list by a search and two filters, and chooses one model ([UC-27](../use-cases/UC-27.md) main step 1, [UC-28](../use-cases/UC-28.md) V1.1 and V4.1). The core lists and orders the models, and the screen words and filters them. The screen follows its Figma frames ([D-1117](../decisions.md#how-the-coding-runs)), and the refinements below record where it departs. The card of the current model, the import of a model and the removal of weights are tasks of their own.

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

## Refinements of the Figma

Each refinement keeps the design system and waits for the Figma's reconciliation at the end ([D-1117](../decisions.md#how-the-coding-runs)). The following table lists them:

| Refinement | Reason |
| --- | --- |
| The header draws no «Importar un modelo externo», and the empty card no «Importar un modelo», «Qué modelo usar» or «Requisitos de la computadora». | The import of a model is a task of its own, and a button without an act would break the rule that a screen is hard to use incorrectly. |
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

## Open points for the planner

The following points wait for a task outside this screen:

- Frame 249:42604, the dark mode, and the layout data of frames 60:4739 and 136:13650 could not be read from the Figma: its key had expired. The sizes come from the renders that the cache holds, and the dark mode follows the design tokens; the baseline `screens-models--list-oscuro-1440` waits for a comparison with the frame ([D-1117](../decisions.md#how-the-coding-runs)).
- The `Models` component keeps the chosen model in its own state. The tasks of the current model, the import and the removal of weights lift it or add a prop when they need it.
- `RegisteredModelRow.jobs` gives identifiers of observation fields, and no operation names them for an ML practitioner, so the list does not show a model's jobs. `local_use_only` has no frame, so the list does not show it.

The tests live in `window/src/renderer/screens/models/` and `window/e2e/models.spec.ts`; the stories are `Screens/Models` in Storybook. The invented models carry no real name ([D-1082](../decisions.md#repository-release-and-documents)), and the screen's texts and colours meet the accessibility rules of [D-1106](../decisions.md#rules-of-the-code).
