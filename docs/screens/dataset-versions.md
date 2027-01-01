# Dataset versions: list them and generate one

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The dataset screen is the Figma screen «Conjuntos de datos», at the address `#/conjuntos` of the group «Analizar». Until version 0.2.0 the window [hides the screen](application-frame.md#the-window-hides-each-part-that-a-later-version-brings). A coordinator or an ML practitioner lists the dataset versions with their reports, generates a version from a scope, reads its preview, and saves, abandons or exports it. The screen covers [UC-38](../use-cases/UC-38.md) and the main flow of [UC-08](../use-cases/UC-08.md) with its variants V2, V3 and V5 and its exceptions E1 to E5 and E7. Extending, deleting and rebalancing a version have no screen yet.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| dataset version | A frozen list of labelled media that trains a model; each version belongs to a line and takes a number. | «selva-2026-v2». |
| scope | The surveys, deployments or period that choose the media ([D-555](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Monitoreo 2026», «feb a jun 2026». |
| target field | A field that the model learns; a version takes one or several. | «Especie». |
| carried field | A field that the version holds beside its target fields, which the split does not check. | «Comportamiento». |
| preview | What the version would hold, computed before anything is saved. | «Vista previa: 3 categorías, 1 670 fotos». |
| held-back station | A station whose media test the model and never train it ([D-556](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Prueba en 2 de 8 lugares: PAR02 y RIV03». |
| thin category | A category with under 150 training crops, for which PACHA proposes a merge, a drop or a cap. | «Margay tiene 94 recortes para entrenar». |

## The screen's states and the operations behind them

The following table gives each state of the screen and the operations it calls on the local API:

| State | What the screen shows | Operation |
| --- | --- | --- |
| The list | What changed from the parent, the sentence of a new scope and the table of versions with its filters. «Mostrar las antiguas» adds the versions no longer in use. | `get_dataset_version_listing`, `list_dataset_versions_no_longer_in_use` |
| A report | The facts of the version that [UC-38](../use-cases/UC-38.md) lists, and the export. Absent media get one sentence for each kind, with a count for each erasure day. | `get_dataset_export` |
| The preview | The categories with their counts and warnings, the carried fields with their values, the split, the agreement and the stations that share near-identical photos. | `get_dataset_preview`, `list_category_proposals` for thin categories |
| Decisions on categories | A dialog merges, drops or caps categories, or takes a decision back, and draws the preview again. A second dialog handles categories with no test station, or a search where no draw passes. | `get_dataset_preview` |
| Saving | A dialog asks for the line name, and a name that another line has stays in the dialog ([D-643](../decisions.md#phase-2-requirements-september-to-november-2026)). «Abandonar» saves nothing. | `generate_dataset_version`, `abandon_dataset_version` |
| Saved | The stored counts, parts, sampling and evidence of the new version, with its export. The export names each restricted field that it drops. | `get_last_dataset_version`, `get_dataset_export` |

The preview and the saved version carry identifiers, so the screen reads names beside them. Both roles read `list_surveys`. A coordinator reads `list_observation_fields`, `get_observation_field` and `list_deployments`, and an ML practitioner reads `list_target_fields`, `list_job_values` and `list_registered_models`. Names show only after those reads answer. A read that fails for a reason other than the role raises a warning, and its names read «nombre sin leer». When the deployments cannot be read, the sentence drops their control, and surveys and the period still work.

## What the screen says about a split

The preview says how PACHA drew the held-back stations and what each check tests ([D-627](../decisions.md#phase-2-requirements-september-to-november-2026), [D-628](../decisions.md#phase-2-requirements-september-to-november-2026)). A failed check of habitats or localities names what no held-back station has. «Ver cómo sorteó» opens the random order and the stations of each locality. When no draw passes, the card says how many draws PACHA made ([D-642](../decisions.md#phase-2-requirements-september-to-november-2026)).

A merge of a category takes the other categories of its rank with it, so that no category holds another, and only a drop keeps one out. A dropped species that the actor brings back joins the merge of its genus. A dialog names the categories that merge along, and a proposal's dialog also names the rank above.

A capped species that merges passes its cap to the category of the coarser rank, and the dialog shows it on that category's row, where the actor changes or removes it. Taking the merge back moves the cap back to the species, unless the actor removed it first; a cap that she had put on the coarser category stays there. A passed cap answers no proposal, so PACHA still proposes a fix for a thin coarser category. A cap that the actor chooses in a proposal's dialog is her own: it answers the proposal and stays on the coarser category when she takes the merge back. A species that the actor leaves as it is passes no cap, even when a merge of another species takes it along in the same dialog. Where no row can hold the cap, such as after she dropped the coarser category, the request holds no cap for that species until she takes the merge back.

A banner warns when more than one detector drew the boxes ([D-965](../decisions.md#consensus-and-review)). When too few stations allow no fair split, a warning stays above the preview, and saving confirms it ([D-659](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Refinements of the Figma

The screen follows frames 58:4244, 58:4518, 58:4906 and their dialogs, and it departs from them only where the following table says ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| The period is two date fields, «del» and «al». | A request holds one start and one end, so «feb a jun de cada año» cannot be sent. |
| The sentence adds a control for deployments, which a coordinator sees. | A scope may name deployments ([D-555](../decisions.md#phase-2-requirements-september-to-november-2026)), and no frame draws the control. An ML practitioner reads no deployment, so that role chooses surveys or a period. |
| The sentence always says «sin fotos de personas». | No operation reads the organisation's choice about media that show people. |
| The list adds the filter «Campo objetivo», and «Periodo» is two dates. | The listing filters by target field and by a whole period. |
| A report shows under the list, without the separate layout of frame 921:128763. | Frames 58:4244 and 921:128763 draw the same list in two ways, and the screen is one page. |
| «Campos Final usados» reads «Respuestas usadas», with «—» where the parent has no figure. | The listing counts the answers that a version used. The first version of a line has no such count. |
| A dialog asks for the line name before saving. | [UC-08](../use-cases/UC-08.md) asks for the name, and no frame draws the question. |
| «Unir, quitar o limitar» opens a dialog with every category, those merged, dropped or capped outside the preview included. | The actor may decide on any category and take a decision back, and the frames draw only the thin ones. |
| One cap field serves every capped category. | A version keeps one cap for its larger categories. |
| A merge above species takes only the categories that PACHA's proposal names. | No operation gives the screen the family or order of a species. |
| The split card words a failed search, and warnings show for several detectors and unread names. | No frame draws these states ([D-642](../decisions.md#phase-2-requirements-september-to-november-2026), [D-965](../decisions.md#consensus-and-review)). |
| «Ver cómo sorteó» opens a dialog with one draw, without the stepper of frame 713:97639 or the locality blocks of frame 712:97902. | The core gives one draw and no count of tracks by station. |
| The checks list habitats and localities apart, and add the check of the five groups. | The core checks the five groups, and a failed line must name what is missing. |
| The crops column reads total and test. | The preview gives no count of training crops by category. |
| The category table adds «Secuencias» and «Despliegues». | The second step of [UC-08](../use-cases/UC-08.md) shows both counts. |
| The preview leaves out the counts of carried labels, the share of small boxes and the link «Ver el acuerdo por campo». | The preview gives no such count and no unit for box sizes. No screen shows agreement by field yet. |
| A group of near-identical photos shows its stations and their total of tracks, with no number of photos. | The preview lists every medium of those stations and holds no picture to set side by side. |
| The saved page has no date, «Entrenar con esta versión» or «Borrar esta versión». | The saved version holds no date. No screen trains or deletes yet. |
| The saved page has no rows «Campos», «Personas» or «Etiquetas». | The saved version gives no carried field, no count of photos with people and no count of changed labels. |
| Under its figures, the saved page writes only the count of categories, the α of other target fields and the warning of a missing α. «Categorías y reparto» has no columns of training and test. | The saved version gives no count of sequences or of photos for the detector alone, and no split by category. |
| The saved page shows a coordinator no taxonomic rank. | Species should show their rank, but `get_observation_field` gives none. |
| The sidebar icon is a database cylinder, added to the glyph set. | The frame draws a cylinder, and the stack icon already names «Tarjetas y medios» in the icon rail. |

## What the screen does not do yet

[UC-08](../use-cases/UC-08.md) lets the actor leave the copies of a near-identical group out and keep one medium (E5.2). The screen offers no such choice. For each group, `get_dataset_preview` names every medium of the grouped stations, so the screen cannot tell which media are copies. A copy at one station forms no group, so the preview must first name each set of copies.

The texts state 150 training crops, 1 000 photos, 50 tracks and 3 stations. The organisation can change these settings, and no operation gives them to the screen.

## Names the screen cannot read yet

The core does not yet answer `list_target_fields`. Until it does, the screen of an ML practitioner who is no coordinator says that this part is not built, offers no field and generates no version. Her list of versions still shows, with its categories unnamed.

The local API also gives the screen no name for the following, so the screen uses neutral words:

- An ML practitioner reads no station code, so a station is «estación N», where N is its place in the random order.
- A coordinator reads no detector name, so the screen counts the detector's sequences and states its threshold.
- An ML practitioner reads no name for a carried field, so the field is «campo sin nombre a tu vista».

The screen finds the default target field by its name, «Especie». The preview gives no minimum of test stations, so the second check says only whether the split reaches it. The preview also gives box sizes without a unit, so the screen leaves them out.
