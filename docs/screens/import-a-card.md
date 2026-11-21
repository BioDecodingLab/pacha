# Import a card: read it, confirm, follow the copy and read the result

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The screen «Tarjetas y medios» imports one card of a camera, as UC-14 describes. The screen covers the main flow, time-lapse photos (V4), files outside the deployment's period (E2), a copy cut halfway (E3), a failed camera clock (E4) and a cancelled copy (V15). The coordinator gives the card's folder, reads what PACHA found before anything is copied, confirms the visit or chooses another, answers the questions that stop the import, and follows the copy to its result. The chart of sequences shows how PACHA groups the media at each grouping interval, so the screen names its method in plain words ([D-260](../decisions.md#phase-2-requirements-september-to-november-2026)). The screen follows its Figma frames ([D-1117](../decisions.md#how-the-coding-runs)) and meets WCAG 2.2 level AA ([D-1106](../decisions.md#rules-of-the-code)); fifteen refinements below record where it departs.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| card | The memory card of one camera, read from its folder and imported at the visit that took it out. | `E:\DCIM\ST03_R4`, whose name gives station ST03. |
| preview | What PACHA reads on a card before copying: files, period, visit, sequences and the suggested interval. | 2 412 files from 2 Sep 2025 08:14, with 702 sequences at 30 s. |
| grouping interval | The longest gap between two photos that PACHA still joins into one sequence. | At 30 s the card makes 702 sequences; at 60 s it makes 641. |
| widest flat stretch | The widest run of intervals, on a logarithmic axis, that all make the same number of sequences. | From 45 s to 149 s the card makes 641 sequences. |
| control photo | A photo taken at installation, at each revision and at retrieval, whose real time the field form gives. | The camera showed 09:58 while the form says 10:00. |
| background work | The list of long tasks of the Desktop shell, which the core announces over its WebSocket as it changes ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | Each step of the copy announces `{"list": "background_tasks"}`. |
| current person | The person whose identifier every call carries, given to the screens by `CurrentPersonProvider`. | The import names her as `coordinator`. |

## The screen opens at `#/tarjetas` and calls seven operations

The route table holds one row for the screen, in the group «Coordinar», at `#/tarjetas`. The code lives in `window/src/renderer/screens/import-card/`, with its Spanish texts in `texts.ts`. The following table lists the operations that the screen calls:

| Operation | When | Use-case step |
| --- | --- | --- |
| `get_card_import_preview` | At step 1, and again after each change of interval, visit, placement or clock correction | main.1, main.2, V4, E2.2, E4.4 |
| `get_clock_check` | With each preview, to find where the times jump | E4.1 |
| `list_files_outside_period` | With a preview that counts files outside the period | E2.1 |
| `import_card` | When she confirms, with the visit she confirmed or chose; the call lasts the whole copy | main.3 |
| `get_card_import_result` | At each change of the background work, then once the copy ends or stops, for the visit that takes the card | main.4, E3.1 |
| `get_background_task` | After the answer of `import_card` was lost, at each change of the background work | main.4, E3.1, V15 |
| `cancel_task` | To cancel the copy | V15 |

## The screen moves through eleven states

Each state is a Storybook story of `Screens/Import a card`, checked by axe in both colour modes. The following table lists them:

| State | What the coordinator sees | Figma frame |
| --- | --- | --- |
| Choose | The folder and the time-lapse switch | «Importar una tarjeta» [56:3692] |
| Review | The four figures, the visit, the chart of sequences and the confirmation | [791:107161] |
| Another visit | One tile per visit that took a card out; the chosen tile is green and says «Visita elegida» | [791:106029] |
| Time lapse | The chart replaced by «Fotos de intervalo fijo» | [791:107161] |
| Outside the period | The question «¿A qué despliegue pertenecen?», which disables the import until she answers | [894:118775] |
| Clock failed | The stretches, the jumps and one real time per control photo | [791:106029] |
| Copying | One bar per stage, rereading the figures at each change of the background work | [56:3974] |
| Imported | The result, the deployment's state, the share of night media and the models | [56:3974], dark [249:41660] |
| Copy cut | The files that passed, those unchecked and the missing ones | [886:116844] |
| Cancelled | Step 1 again, under the band «Importación de ST03_R4 cancelada…» (V15) | None; see the refinements |
| No person | «Falta saber quién eres» in place of the steps, before anybody signs in | None; see the refinements |

Each change of state moves the focus to the page's heading, so a screen reader announces the new step.

A cancel that the core refuses keeps the copy at step 3 under the band «PACHA no pudo cancelar la tarea. Vuelve a intentarlo.», and the copy then ends as any other. The core refuses when it cannot save the task's change (B1 of `cancel_task`) or when the copy ended just before the cancel arrived (P3).

## Why the screen reads the import's task after a lost answer

`import_card` answers only when the copy ends, and the window's connection to the core gives up after 300 seconds. A card of 14 GB on a slow reader copies longer than that, so the screen treats a lost answer as a copy still under way. At each change of the background work it reads the figures and the import's task, and the task's state decides the next step: running stays at step 3, finished shows the result, and cancelled says so. A failed task shows the copy cut when a file arrived unchecked or never arrived; otherwise the screen returns to step 2 with the fault text. A fault answer (500) means the copy stopped, and the screen shows the cut whenever a file arrived unchecked or never arrived, which covers a cut on the card's last file (E3.1).

## Refinements of the Figma, each with its reason

The following table records where the screen departs from its frames ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| The tabs «Respaldar», «Liberar espacio», «Un archivo de muchas tarjetas» and «Importaciones hechas» are left out. | Their use cases belong to other tasks; a tab with no screen behind it would mislead. |
| The buttons «Hacer la copia de respaldo» and «Partir en lotes», the first sequences' thumbnails and the time estimates are left out. | No operation that this screen calls gives them; the result offers «Importar otra tarjeta». |
| The marks «Decidido · D-…», «(?)», «Caso n de 32» and «Prototipo v1» are left out. | The marks belong to the prototype's review layer, which the product does not show. |
| Only «Importar y verificar» is amber; «Usar 60 s», «Corregir las horas» and the placement are grey. | The coding rules keep amber for the one primary action of a screen. |
| E2 offers «Este despliegue» only. | Another deployment needs a list of deployments and the files' fingerprints, which no operation of this screen gives. |
| The upload to the cloud store has no bar of its own; a band says the copy goes on in the background. | The upload is a task of the background work, which the work pill follows. |
| The Figma's 11 px labels take 12 px. | No text is smaller than 12 px ([D-1106](../decisions.md#rules-of-the-code)). |
| «Archivos» gives the size alone, where the frames write «2 268 fotos y 144 videos · 14,2 GB»; «Fuera del periodo» says «con hora comprobada», where 791:107161 writes «el despliegue va 3 mar 2025 – 31 oct 2025». | The preview counts the files without splitting photos from videos, and it carries no dates of the deployment. |
| A visit tile shows its day, its action and whether it is chosen; 791:106029 also gives a visit code, such as R3, and the card the visit put in. | A visit candidate carries no code and no cards of its own. |
| The models card names each model without its role, «detector» or «especie». | The classification task names each model and whether it is untested, without its role. |
| The top bar's trail ends at «Tarjetas y medios», where 56:3974 adds the card's name. | The top bar takes its trail from the route alone, and no screen can add a crumb yet. |
| The done steps keep their pills at step 3, where 56:3974 joins them with lines. | 791:107161 draws the steps as pills, and one look keeps the three steps alike through the flow. |
| The copy cut offers «Volver a dar la tarjeta» in its header, with the frame's arrows-clockwise glyph; 886:116844 draws no button there. | E3 lets her give the card again, and the frame shows no way to start it. |
| A cancelled copy returns to step 1 with a green band that names the card. | No frame draws V15; the band of the design system says the outcome, and the folder field is ready for the next card. |
| Before anybody signs in, the screen shows the design system's empty state «Falta saber quién eres». | No frame draws a screen without its person, and no operation names this computer's person yet. |

## Open points for the next tasks

The following points wait for other tasks:

- **Current person.** No operation names this computer's person, so the window shows «Falta saber quién eres» until the sign-in task wraps the frame in `CurrentPersonProvider`.
- **Folder mapping.** `save_folder_mapping` needs a list of stations to pick from, which no operation gives yet; a folder whose name matches no station gets the core's refusal.
- **Arrival photo (E19).** The preview carries the clock's error on arrival, and the question on the arrival photo arrives with its own task.
- **Another deployment (E2).** The answer «Otro despliegue» needs `list_deployments`, which issue #191 builds. Until then, a card whose files outside the period belong to another deployment imports only once she places them in this one.
