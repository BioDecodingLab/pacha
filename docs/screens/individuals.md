# Catalogue of individuals: keep the known animals

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The screen «Catálogo de individuos» lets an expert create, consult, change and delete the individuals that PACHA tells apart, with their photos, characteristics and sightings ([UC-49](../use-cases/UC-49.md)). The screen opens at `#/individuos`, from the sidebar row «Catálogo de individuos» under «Organización». The page holds the main flow and the flows V2, V3, V4, E1, E2, E3, E5, E6 and E7; merging and its undo are [another task](https://github.com/BioDecodingLab/pacha/issues/310). Where no read of the core gives what a frame draws, the screen leaves it out or says so ([D-1117](../decisions.md#how-the-coding-runs)).

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| individual | One animal recognised by its natural marks, with a code and reference photos of each flank. | «Oso andino 4». |
| flank | A side of the animal that a reference photo shows. | «Lado izquierdo». |
| characteristic | One entry of the list that experts keep for a species, which an individual may carry ([D-983](../decisions.md#phase-2-requirements-september-to-november-2026)). | «mancha en la oreja». |
| sighting | A sequence whose individual field is Final on this individual, shown with its station and a height band of 500 m ([D-874](../decisions.md#phase-2-requirements-september-to-november-2026)). | «EST07 · 3 000 – 3 500 m». |
| identified individually | A species whose animals the organisation tells apart ([D-284](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Oso andino», while «Venado» is not. |

## The screen finds its species through the species field

No operation lists the species identified individually, so the screen takes them from the species field. From `list_observation_fields` and `get_observation_field` it keeps each current value that the field marks `identified_individually` ([D-284](../decisions.md#phase-2-requirements-september-to-november-2026)). It then asks `list_characteristics` only for those species.

The following table lists each operation with the moment of its call:

| Operation | When | Use-case step |
| --- | --- | --- |
| `list_observation_fields`, `get_observation_field` | With the list, for the species | main.create.1 |
| `list_characteristics`, `list_individuals` | With the list, after each filter and each act. `list_characteristics` also runs with each dialog and detail page. | main.retrieve, main.update.1, V4 |
| `get_code_proposal` | When she chooses a species that has individuals, and when her code is taken | main.create.1, E1 |
| `create_individual`, `get_individual_by_code` | At «Guardar» of a new individual, then to open it | main.create.1, main.create.2 |
| `create_characteristic`, `update_characteristic` | When she adds or corrects a characteristic, at once | V4 |
| `get_individual_detail`, `get_medium` | When she opens an individual, and for each photo | main.retrieve.1, V3, E6 |
| `get_individual`, `update_individual` | At «Editar», then at «Guardar» | main.update, E3 |
| `get_individual_use`, `delete_individual`, `get_individual_removal` | At «Borrar el individuo», at the confirmation and after it | main.delete, E2 |

The window gives the core the path of each chosen photo, since `PhotoUpload` carries a path. The bridge's `pathOfFile` asks Electron for it, because a page cannot read a file's path. The window tries to decode each file first and refuses one that Chromium cannot read. Media also reads HEIC and TIFF photos, which Chromium cannot decode, so the window passes those on unjudged. The core checks each of them before it saves, and for a photo that does not open, such as x.heic, the window says `«x.heic» no se puede leer como imagen. No se guardó nada.` (E5, E7).

## The filter narrows each species by its own list

Each chip is a wording, and a wording that two species share has one chip. A species is narrowed by the pressed words that its own list holds, and it is hidden when its list holds none of them. With two words of one list pressed, an individual must carry both. The filter keeps the identifiers of the characteristics, so a wording that an expert corrects stays pressed under its new words (V4).

## Each flow of UC-49 ends in a state of the page

The following table lists each state:

| State | What the screen shows | Flow |
| --- | --- | --- |
| List | A group per species with the count, a card per individual and the filter by characteristics. A person without the expert's role sees one sentence, and the screen calls nothing. | main.retrieve |
| New | The dialog with species, code, characteristics, description and a photo of each flank. A species with individuals gets the next code never used, which a change of species drops. | main.create |
| Saved | «quedó guardado», over the page of the new individual. When the screen cannot read it back, the list says it. | main.create |
| Code taken | Who holds the code, whether listed, merged or deleted, and «Usar «…»» with the next code. | E1 |
| Withdrawn | No individual is recorded, and an added characteristic stays on the species' list. | V2 |
| Characteristics | «Añadir una característica» and «Corregir la lista» act at once and say when a wording is already listed. A list that is being read or that failed says so, with «Volver a intentar». | V4 |
| Unreadable file | A dashed red box with «Elegir otro archivo», then the file's name and «No se puede leer como imagen. No se guardó nada de este archivo.». | E5, E7 |
| Detail | Every photo of each flank with the one of the list marked, the characteristics, description, version and the sightings, newest first. Pending answers show apart and name no sequence. | main.retrieve |
| Marked file | A dashed box stands in place of an erased file, with «borrado» and the coordinator's reason, or of a file in «Papelera» or marked «retener», with who may open it. A flank is named when it has photos and the page shows none of them. | V3 |
| Lost or unreadable file | The screen asks for the file, and writes «Perdida» or «No se puede leer» when the core cannot give it. A sighting's row draws such a file only when the sighting has no other file that can come. | main.retrieve |
| Coordinator | An expert who also coordinates opens a file in «Papelera» or marked «retener» and reads where it is. | V3 |
| Media elsewhere | A sighting's row says that its media are not on this computer when a connection can bring the file that the row draws. «Volver a intentar», or the connection's return, reads the media again. | E6 |
| Edit | The individual's characteristics, description and photos, with «Conservar también las fotos anteriores» and «Mostrar en la lista». | main.update |
| Changed meanwhile | A notice, and the individual as it is now. | E3 |
| Cannot delete | The count of sightings and answers, and the offer to merge in words. | E2 |
| Removed | The list without the individual, with a note when its species was corrected. | main.delete |

## Refinements of the Figma

The frames are «Catálogo de individuos» (53:4013), «Un individuo» (959:168063), «Nuevo individuo» (959:171354) and the case screens of UC-49 (398:88274). Each refinement below keeps the design system, and the Figma is reconciled at the end ([D-1117](../decisions.md#how-the-coding-runs)). The following table gives each one with its reason:

| Refinement | Reason |
| --- | --- |
| No «Unir dos individuos» or «Unir con otro individuo» button. | Another task builds the merge and its undo, V1, V5 and E4. |
| No «Campañas» table under the list. | The surveys screen draws the campaigns of UC-35. |
| A card shows the individual's characteristics, not a name, a description or the last sighting's date. | `list_individuals` gives code, characteristics, best photo and count only. |
| A species heading adds the scientific name and no rank. | Species show as text with their names, and no read gives a species' rank here. |
| «Versiones» shows the current version alone. | No operation reads an earlier version or who made it. |
| A sighting counts its «archivos». | The detail names no kind of medium. |
| «Volver al catálogo» stands over the detail, and the crumbs read «Organización › Ajustes › Individuos». | The top bar's crumbs are not links, so the page needs its own way back. |
| The new dialog names no detector threshold. | No operation gives the screen the threshold. |
| The edit and confirmation dialogs follow «Nuevo individuo» and the design system. | The frames draw no state for them. |
| «Corregir la lista» opens in the dialog, with no history of earlier wording. | The side panel of V4 needs a history that no operation reads. |
| The hint of a field stands beside its label, and an optional field says «opcional». | The dialogs use the field of the design system. |
| An erased photo says «se muestra en cada versión que tiene este archivo», not «está en la versión actual y en la anterior». | No read says which versions hold the file. |
| The «Papelera» sentence names no coordinator who can restore the file. | No read gives that person. |
| No line «De tu lote de revisión» under a sighting. | No read says which sighting belongs to her review batch. |
| «Volver a intentar» stands under a sighting whose media are away. | A cloud store can stop answering while the computer stays online, and then no `online` event comes. |
| A card and a sighting's row draw a mark with no sentence. | Their boxes hold an icon and a few words; the detail page and the opened sighting say the rest. |
| A coordinator reads under a file that it is in «Papelera» or retained. | The frames draw the view of a person who cannot open it. |
| A HEIC or TIFF photo shows «Sin vista previa». | Chromium decodes neither. |
| A chooser shows «Leyendo la foto…», and «Guardar» waits. | A save during the decoding would leave the photo out. |
| The characteristics show «Leyendo la lista…», or the reason with «Volver a intentar». | No frame draws these states, and a list that was not read is not an empty one. |
| With no species on the list, the page links to the species list under its sentence. | No frame draws the link, and she reaches the switch from there ([D-1117](../decisions.md#how-the-coding-runs)). |

## Tests

`Individuals.test.tsx` walks each flow of the table above against `FakeCatalogue`, a fake core that keeps an invented catalogue and orders and answers as the core does. `catalogue-view.test.ts` checks the pure rules, such as what an edit sends and which medium a sighting's row draws; `calls.test.ts` and `photo-tools.test.ts` check the words of a failed call and the decoding of a file. The stories of `Individuals.stories.tsx` show the states, and `window/e2e/individuals.spec.ts` runs axe on each one, compares the three frames at 1440, 1024 and 640 px, and creates and deletes with the keyboard alone ([D-1106](../decisions.md#rules-of-the-code)). The service-layer scenarios of UC-49 are bound in `tests/scenario_bindings/annotation/uc_49.py`, where E5 and E7 stay pending until the core reads a given photo.
