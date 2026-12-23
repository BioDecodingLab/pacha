# Export a package: scope, metadata, a check before writing, and the package written

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The export screen is the Figma screen «Exportar», at the address `#/exportar` of the group «Analizar». A coordinator chooses the scope of a Camtrap DP package, reads what it will hold and what stays out, confirms, and sees the package written or the problems that stopped it ([UC-11](../use-cases/UC-11.md) main flow, V4, E3 and E4). The core judges every rule of the package, and the screen words its answers ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The screen follows its Figma frames ([D-1117](../decisions.md#how-the-coding-runs)), and the refinements below record where it departs. The package for publication, the new version of a published one, and the analysis inputs for R are tasks of their own.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| Camtrap DP | The published data standard for camera-trap data, which the package follows. | A package of `deployments.csv`, `media.csv` and `observations.csv`. |
| evidence level | What the observations of the package must reach to go in. | «Final» keeps only fields that became Final. |
| internal package | A package that is not for publication. It may hold exact places and the files of people, and then PACHA locks it. | The package with the files of people that an ML practitioner opens with the password to train a model ([UC-11](../use-cases/UC-11.md) E2). |
| lock | The password that encrypts a package with the exact places or the files of people ([D-951](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1005](../decisions.md#phase-2-requirements-september-to-november-2026)). | The mark «interno: coordenadas exactas». |
| default licences | The two licences that every export starts with, one for the data and one for the photos. | Data under «CC BY 4.0», photos under «CC BY-NC 4.0». |
| background task | The work that the Desktop shell lists and the core runs apart from the window ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The export of a package, with its share done. |
| left out | What the core counts and keeps out of the package, with its reason. | «Los campos por debajo del nivel elegido, en 318 secuencias». |

## The route

The sidebar lists «Exportar» in the group «Analizar», and the top bar shows «Analizar › Exportar». The page «Paquete listo» adds its own level to the top bar, as frame 58:5621 draws it. The core's one enforcement point refuses every operation of the screen to a person who is not a coordinator, and the screen words that refusal ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)).

## The screen's states and the operations behind them

The following table gives each state of the screen, the flow of UC-11 it serves and the operations it calls on the local API:

| State | Flow of UC-11 | Operations |
| --- | --- | --- |
| The form, with the data licence of the organisation filled in, the authors and the design of the chosen surveys, and the password field once a switch locks the package | Main step 1 | `list_surveys`, `get_default_licences`, `get_survey` |
| The form with a message under each field that holds an error | E4 | `list_export_problems` |
| The dialog «Antes de escribir el paquete», with what goes in and what stays out | Main steps 2 and 3 | `get_export_preview` |
| «PACHA está escribiendo el paquete», with the share of the task done | Main step 4 | `export_package`, `list_exported_packages`, `list_background_tasks` |
| «Paquete listo», with the figures, the names of the packages and what to know about them | Main step 4 | `list_exported_packages` |
| The form with the band «El paquete no se escribió» and each error of the core | E3 | `list_export_problems` |
| «Usar estas licencias por defecto» and its brief notice | V4 | `set_default_licences`, `get_default_licences` |

## How the screen decides

The following table gives the points that the use case leaves to the screen, with the reason of each:

| Point | What the screen does | Why |
| --- | --- | --- |
| What stops a request | The screen asks `list_export_problems` first, and only the problems of the metadata (`MetadataIncomplete`, `LicenceNotAccepted`) stop it. It also asks for the scope and the destination, which the core cannot judge. | The core keeps the problems of the last run until a run ends, so a retry after a full disk would meet the old problem for ever. |
| Where an error goes | For a problem of the metadata, the screen maps the core's «title», «data licence», «media licence», «password», «people files», «sampling design» and «contributors» to their fields. Every other problem goes to the band with the core's own message, even when its field bears one of those names. | The scan names a coordinate in the descriptor by its path, such as «title», and UC-11 E8 asks for the file and the field. |
| The focus after an error | The focus moves to the first field in error. When every problem went to the band, it moves to the band. | A keyboard keeps its place ([D-1106](../decisions.md#rules-of-the-code)). |
| The authors and the design | The screen reads each chosen survey with `get_survey` and shows its contributors with their roles and the design as «El de Monitoreo 2025», read-only. A coordinator sets both in the survey. | The request has no field for them, and the package carries what the survey holds ([D-762](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The scope | The field lists the surveys with a tick each, and «Todas las campañas» ticks them all. Several surveys of different designs give one package for each design. | The request names the surveys, and a package holds one design ([D-766](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The password | The field appears while «Incluir fotos con personas» or «Incluir las coordenadas exactas» is on, and the request carries the password only then. | A package with either goes out locked, and a password typed before the switch went off must not travel. |
| The reading order | The button «Producir el paquete» follows both cards in the reading order, and the grid puts it under the first card from 1024 px. | A keyboard asks for the package only after the metadata, and Enter in a field asks for it too. |
| The write | `export_package` returns once the core lists the work. The screen notes the export tasks and the packages that exist, calls, and follows the one new export task. | The core runs one export at a time and the call does not name the task ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| The dialog's scope | The dialog names the surveys of the request that the core checked. | The form can change while the core checks, and she confirms that request ([UC-11](../use-cases/UC-11.md) step 3). |
| References only | With the files switched off, the dialog and the result count references and say that the files stay out. | The core lists no file as left out for such a request, and UC-11 step 2 asks the screen to state it. |
| The packages shown | The page shows the packages whose names are new since before the call. When it finds none, or cannot read the folder, it says so and names no package. | `list_exported_packages` lists every package of the folder, and the core never writes a name that the folder already holds. |
| A read that fails while PACHA writes | The page keeps the last state of the task and offers «Volver a intentarlo». Once a read answers, the error and the button go, and the focus that the button held moves to the page's heading. | After its last announcement the core sends no other, so the page would wait for ever. A keyboard keeps its place ([D-1106](../decisions.md#rules-of-the-code)). |
| A task that ends | A finished task shows the page «Paquete listo», and a failed one reads the problems of the last run and shows the band. A cancelled or interrupted task says that nothing reached the destination. | The task's state is the core's word on how the work ended. |

## What each refusal says

The following table gives the refusal of each call and the text that the screen shows:

| Refusal | Operation | What the screen does |
| --- | --- | --- |
| 403, 404, 501, 503, 500 | Every operation | Shows one text for each status: the role, an unknown person or survey, a part not built, the core unavailable, an error. |
| 422 | `export_package` | Says that PACHA did not accept the request and that another export may be running. |
| 409 `PackageFailsValidation` or `ExactCoordinateFound` | `export_package` | Reads `list_export_problems` and shows its problems in the band, as E3 asks. |
| The call fails before the core answers | Every operation | Says that the core does not answer, or that the window did not send the call. |

## Refinements of the Figma

The following table lists where the screen departs from the Figma, with each reason ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| No tabs «Paquete Camtrap DP · Entradas para R», no switch «Es para publicar» and no field «Nueva versión de». The line under the title says «Un paquete Camtrap DP para compartir.». | The tasks W7b and W7c build the package for publication, the new version and the inputs for R. A tab of one option offers no choice. |
| The level of evidence starts at «Final», where frame 58:5368 shows «+ expertas» chosen. | «Final» is the strictest level, and nothing leaves PACHA at a looser level that she did not choose ([UC-11](../use-cases/UC-11.md) rules). |
| The scope names surveys only, with the legend «una o varias campañas». | The request offers surveys, deployments and a period, and the frame draws one field. The screen offers the surveys. |
| The field «Alcance» is a list with a tick for each survey. | Frame 58:5368 draws the closed field alone, and the scope may hold several surveys. |
| «Autores» and «Diseño de muestreo» are read-only. | A coordinator sets them in the survey ([UC-35](../use-cases/UC-35.md)), and the request has no field for them. |
| «Destino» keeps its folder icon before the text, and the window offers no folder chooser. | The bridge of the window has no call that opens a native chooser, and an icon at the end would look like a button. |
| «Contraseña del paquete» appears under the note on the lock. | The frame names the password in a sentence and draws no field. |
| A button «Usar estas licencias por defecto» sits under the two licences. | UC-11 V4 sets the defaults, and the frame draws no control for it. The button stays off until both licences are chosen and one differs from the default. |
| The licence of the photos shows an error line, a warning icon and the message under it. | The select of the design system had no error state, and the frame draws one. |
| The dialog and the result say «individuos identificados», where the frames say «tapires identificados». | The preview counts the identified individuals of every species. |
| The lists name what stays out by its count, where the frames name «las notas de los despliegues» and «una tarjeta personal de un técnico». | `get_export_preview` gives a count for each reason and no name. |
| With references only, the dialog counts «referencias de fotos y videos», the figure of the result takes that name, and both lists say that the files stay out. | The frames draw a package with its files, and UC-11 step 2 asks the screen to state what stays out. |
| The row «Especies» words each evidence level, where frame 58:5621 writes «al rango en que son Final». A package with no species says «Ninguna va en el paquete.». | At the other three levels a species need not be Final: it takes the answer that the rule puts ahead ([D-530](../decisions.md#phase-2-requirements-september-to-november-2026)) or a model names it. |
| The note on the lock appears only when the preview names a mark, and it names the marks that apply. | The frame writes both marks, and a package with neither is not locked. |
| The result has no button «Abrir la carpeta» and no size in the line under the title. | The bridge of the window has no call that opens a folder, and `list_exported_packages` gives no size. |
| The row «Especies» counts the species without their rank, the row «Como etiquetas» gives a count, and the row «Despliegues» is absent. | `get_export_preview` gives the species as names, the tags as identifiers and no rank, and no operation of the screen names the nights that were not recoverable. |
| The figure «identificados» takes the eye icon, and «Fotos y videos» takes the film icon. | The stand-in glyph set has no fingerprint and no icon of several images. |
| The result states the method as sentences: the level, how that level settled the species, the scan, and the signed record. | CODING_RULES §3 asks every screen that shows a result to say which method produced it, and the core gives no version or count for the record. |
| States that the Figma lacks: the form with errors under its fields, the band of problems (E3) and the page that waits for the task. | The frames draw the form, the dialog and the result, and the cases of some exceptions. |
| When nothing reaches the level, a band over the form writes «Nada alcanza el nivel de evidencia» and «El paquete quedaría vacío», and says what to change. The frame «Pantalla · UC-11 E1» [237:31792] writes those words in a dialog with the button «Volver al paso 1». | Task W7c builds E1, and until then the form is already the step 1 that the button returns to. |
| The notes «Neutros/tinta 3» of the frames take «Neutros/tinta 2». | The colour «Neutros/tinta 3» never colours text ([D-1106](../decisions.md#rules-of-the-code)). |
| Below 1024 px the two cards stack, the lists of the first card stand in one column and the figures stand in two. | The narrow layout keeps one column ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The screen's fixtures, stories and baselines use invented names such as «Monitoreo 2025» and «Nora Salcedo». | The software names no organisation and no person of the documents ([D-1082](../decisions.md#repository-release-and-documents)). |

## Open points for the next tasks

The following points wait for work outside this screen:

- **The count of the files that show people ([UC-11](../use-cases/UC-11.md) E2).** `get_export_preview` gives no count of the files that a package with people will hold. The dialog names the mark «interno: personas» and leaves the number out, so the contract of the preview needs that count.
- **The names of the fields written as tags.** [UC-11](../use-cases/UC-11.md) step 2 and frame 58:5621 name them, and the preview gives only their identifiers. `list_observation_fields` gives each name, and the screen does not call it yet.
- **The package for publication, the version and the inputs for R.** W7b adds the switch «Es para publicar», the species list, the version and the lift of the mark not public. W7c adds the tab «Entradas para R», E1, E5 and E6.
- **A folder chooser and «Abrir la carpeta».** The bridge of the window needs two calls, one that opens a native chooser and one that shows a folder in the system's file manager.
- **The words of the core.** The core writes the cause of each problem in English, and the screen shows it as given beside the kind in Spanish. A task of the core may give each problem a key that the window words, as the surveys do.
- **Leaving the screen.** The screen forgets its stage when the person moves to another one, and the export goes on as background work. The work list shows it until a task of the window follows an export across screens.
- **Deployments and a period.** The request holds deployments and a period, and no operation of this task lists the deployments of a scope.
