# Observation fields: define what annotators record, and give the species list

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The screen «Campos y especies» lets an expert or a coordinator create, change and delete observation fields, and keep the organisation's species list ([UC-43](../use-cases/UC-43.md), [D-801](../decisions.md#phase-2-requirements-september-to-november-2026)). The screen has two pages: the field list at `#/observacion` and the species list at `#/especies`, both under «Organización». The home's step «Dar la tabla de especies» opens the species list. A coordinator alone restricts a field, changes who reads it and lifts the mark, and the window [hides those acts](application-frame.md#the-window-hides-each-part-that-a-later-version-brings) until version 0.4.0 ([D-1114](../decisions.md#how-the-coding-runs)).

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| observation field | Something an observation records about an animal, with the values it may take. | «Qué hace», with «Camina» and «Come». |
| draft | The changes of one list field that she has not saved. | «Tienes 2 cambios sin guardar en «Qué hace»». |
| preview | The field as annotators would be asked it with the draft, which the core computes without writing anything. | The chips under «Vista previa: así lo verá quien anota». |
| restricted field | A field that only the people whom a coordinator's mark admits may see ([D-360](../decisions.md#phase-2-requirements-september-to-november-2026), [D-955](../decisions.md#privacy-and-storage)). | «Lugar de la madriguera». |
| original language | The language in which a name or a text was first written, which the field keeps ([D-807](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Come» written in Spanish, with the English translation «Eats». |
| species table | A CSV file or pasted text whose first line names its columns. | «nombre;nombre científico». |

## The screen calls the field operations of the core

The code is in `window/src/renderer/screens/observation-fields/`. A person who is no expert and no coordinator sees one sentence, and the screen calls nothing. The following table lists each operation with the moment of its call:

| Operation | When | Flow of UC-43 |
| --- | --- | --- |
| `list_observation_fields`, `get_observation_field` | At the start and after each act | Retrieve, listing |
| `create_observation_field` | At «Crear campo» | Create, E1 |
| `get_observation_field_by_name` | After «Crear campo», to open the new field | Create |
| `get_field_as_asked` | At each change of a draft | Update, E1, E4, E9, E11 |
| `update_observation_field` | At «Guardar», and at once for a species | Update, E1, E4, E9, E11 |
| `list_individuals` | Before an expert takes a species off the list, to give the number of its individuals | Update |
| `count_proposals_naming` | Before a value, a species or a field is retired or deleted | E2 |
| `delete_field_value`, `delete_observation_field`, `get_removal_summary` | At «Borrar», after she confirms | Delete, E3, E11 |
| `add_field_values`, `get_value_import_result` | At «Agregar los valores» | V2, E1, E7 |
| `split_value`, `merge_values`, `get_value_change_result` | At «Confirmar» of the split or merge | V3, E1 |
| `mark_values_shown_first` | At each star | V4 |
| `get_restriction_impact`, `restrict_observation_field`, `list_backups_holding_field_answers` | In «Marcar como restringido», the backups only after she blanked the answers | V5, E8, E12 |
| `get_answers_to_move`, `change_field_readers`, `lift_field_restriction` | In «Cambiar quién lo lee o levantar la marca» | V7 |
| `get_name_holder`, `list_dependency_circle`, `list_dependent_fields` | After a refusal, to name the holder, the circle or the dependents | E1, E9, E11, E12 |

A list field keeps a draft, so nothing changes until she saves, and «Descartar» drops it (V1). Four exits ask her before they drop the draft: another field, the species list, another tab of the settings and «Abrir la regla de consenso». The sidebar drops the draft without asking, as V1 allows. Each act on a species is saved at once, because each is a signed change of its own. A value that she deletes also leaves the draft.

The card of a field shows the field's name in Spanish and in English, and the dialog of a value shows the value's name and definition in both languages. She may change any of these texts. A new field or value is written in the language of the page, and its name in the other language is optional. The core names the fields of «Depende de», so the screen turns each name into its identifier before it saves. A fixed or retired field shows «Depende de» as read-only text.

Before a retirement or a deletion, the dialog says how many proposals of the model name the value or field, and that they stay as made (E2). The split or merge of a species also says which threat category and which place on the sensitive list the new species take (V3.2).

The row of a restricted field reads «restringido» with a padlock, and its card says who reads the field. The dialog of the mark starts at one agreeing answer ([D-955](../decisions.md#privacy-and-storage)). The dialog warns that the answers already given stay readable outside PACHA unless she blanks them (E8), and the lift of the mark warns the same of the answers that would move (V7). The dialog of the mark names the folder of the new answers and says that the names stay in the signed configuration (V5). Before a change to the coordinators alone, the dialog of the readers says that the computers of those who lose access delete their copy (V7).

The table of species reaches the core as columns and rows, which the screen reads from a CSV, semicolon or tab file. A heading may write «_» or «-» for a space, as the core reads it. A file that is not UTF-8 is read as Windows-1252, in which a Spanish spreadsheet often saves a CSV file. A new list field and a split of a list value take one value per line, with its definition after «;». A file of another format, or a quote left open, adds nothing, and a refused table names its missing column (E7). The result says how many rows were added, names the rows refused for a name in use (E1), counts the rows that lacked a name and lists the proposed threat categories in Spanish.

## The screen refuses some input before it calls the core

The core answers the following input with no useful words, so the screen names the fault itself and sends nothing:

| Input | What the screen says |
| --- | --- |
| A field's name left empty | «Escribe un nombre.», and «Guardar» stays disabled. |
| A value's name left empty in its dialog | «Escribe un nombre.», and the draft takes no change. |
| «Qué registra» emptied | «Escribe qué registra el campo.», and «Guardar» stays disabled. |
| A value's definition emptied in its dialog | «Escribe la definición.», and the draft takes no change. |
| Two values with one name in a new field or a split, whatever their capitals | «Dos valores se llaman», with the name (E1). |
| A difference below zero in a new number field | The screen asks for the unit, the range and the difference again. |
| Agreeing answers outside 1 to 10 for a restricted field | «Escribe un número entero de 1 a 10.» |

## The screen departs from its frames in the following points

The following table lists each departure from the frames [53:3441], [70:6159] and [925:144851], and from the case frames of UC-43 [398:88268], with its reason ([D-1117](../decisions.md#how-the-coding-runs)):

| Departure | Reason |
| --- | --- |
| The tree groups species by genus and shows no class, order or family level. A rank badge shows for a species name of two words, a family name ending in «idae» and a genus that holds a species. | No read gives the groups of the list or the rank of an entry. |
| Neither the fields nor the values shown first can be dragged into an order. | No operation orders them. |
| «Tipo» is read-only text on a field that exists. | PACHA offers no change of a field's kind ([UC-43](../use-cases/UC-43.md), update). |
| The card of a field holds the name in both languages, and the dialog of a value holds the name and the definition in both. | [UC-43](../use-cases/UC-43.md) update renames a field or value in any of its languages, and retrieve shows both. |
| The new field asks «Qué registra» and offers an optional English name. | [UC-43](../use-cases/UC-43.md) create step 1 asks for both, and the frame draws neither input. |
| «Depende de» is a set of chips. | A field may depend on several fields ([D-805](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The value rows name no value that the model proposes and none that is always valid. | No read gives either fact. |
| The card of a field also shows «Qué registra», «Depende de», «Agregar un valor», «Retirar el campo» and «Borrar el campo». | [UC-43](../use-cases/UC-43.md) update and delete change and remove a field here, and the frame draws no control for them. |
| The card has a button that opens a dialog, where the frame draws the switch «Restringido: solo coordinadores». | The mark asks who reads and how many answers make the field Final, and the lift needs a warning (V5, V7). A switch holds none of the three. |
| A marked star is filled. | Colour never carries a meaning alone ([D-1106](../decisions.md#rules-of-the-code)). |
| The example of the split in the species list states the rule without counts. | The counts of the frame come from invented data. |
| The dialogs of the mark name no person who loses access and no count of open batches. | No read gives either. |
| The warning for a field with answers (E8) is a banner and a switch that starts off, where the frame draws two choices with «Sí» chosen. | Blanking cannot be undone, so she has to choose it herself. |
| The result of a table lists no order added to a specialty. | No read gives it. |
| A refused table keeps its message in the dialog, without the button «Elegir otro archivo». | The file and paste inputs stay in the dialog, so she can correct the table at once. |
| E3, E11 and E12 show an alert on the screen, where the frames draw a dialog with a follow-up button. E1 and E4 show as a line of text. | No operation does both acts of such a button at once, and each act stays on the card. |

## The species list marks each species identified individually

An expert or a coordinator chooses which species PACHA identifies by individual from the dialog of a species ([D-284](../decisions.md#phase-2-requirements-september-to-november-2026), [UC-43](../use-cases/UC-43.md)). No frame draws the following three points, so each is a refinement with its reason ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| The dialog of a species holds the switch «Se identifica por individuo», which saves at once with the texts that she changed in that dialog. A retired species may only leave the list. | Each act on a species is signed and saved on its own, and a switch shows whether the species is on the list. |
| The row of a listed species shows a fingerprint, whose accessible name is «Se identifica por individuo». | She sees which species are on the list without opening each one, and colour carries no meaning alone ([D-1106](../decisions.md#rules-of-the-code)). |
| Before a species with individuals leaves the list, a dialog over the species' dialog gives their number and asks her to confirm. A coordinator who is no expert is asked without the number, since only an expert reads the catalogue ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). | The individuals stop showing in the catalogue until the species returns. |

## One rule rests on an inference

No read gives the original language of a name. The screen takes a name that has a translation in the page's language as written in the other language, and any other name as written in the page's language. A name written in the other language, with no translation, therefore shows under «Nombre» as one of the page's language. A new «Qué registra» of such a field is sent as a translation, so its card still shows the earlier text after it says «Saved». The inference holds only while the core gives `name` as first written, and it ends once a read gives the original language.

## The following flows are not visible on this screen

The screen reads the fields again after each act, so a change that another computer made shows then. E10, a change that the cloud store marks not counted, has no call that tells the screen, so the screen shows the field as it is now and no message. No read gives the translations of what a field records, so «Qué registra» shows only the text first written. The export of a field as an observation tag belongs to the export, not to this screen (QA-7).

## Tests cover each flow of the screen

The following files test the screen:

- `ObservationFields.test.tsx` runs each flow against a fake core, and `ObservationFields.rules.test.tsx` checks the rules inside the flows.
- `SpeciesIndividuals.test.tsx` checks the switch, the mark, the confirmation and the refusals of the species identified individually.
- `fields-view.test.ts` checks the reading of a table and the numbers, and `calls.test.ts` the words of a failed call.
- `ObservationFields.stories.tsx` draws each state, and `e2e/observation-fields.spec.ts` runs axe on each, one keyboard-only path for V2 and the visual baselines at 1440, 1024 and 640 px.
