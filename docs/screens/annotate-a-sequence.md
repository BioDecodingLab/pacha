# Annotate a sequence: the canvas and the answer panel

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The annotation screen shows the next sequence of an annotator's batch and takes her answer, field by field. The canvas shows one photo or clip at a time, as step 2 of UC-02 describes: it draws the line above the media, two view tools, the controls and the fixed footer, and hands the batch's progress to the top bar. The answer panel at the right, tab «Etiquetar», follows step 3 without proposals: she selects one animal or several, answers each field that her batch asks, and sees what PACHA would save. The screen reads four operations and changes nothing in PACHA, because every tool changes only the view and the panel keeps her marks in the window until the task that saves them sends them to the core. The window shows each medium from the bytes that `get_medium` returns, so Electron serves no folder of the computer ([D-1049](../decisions.md#technology-of-the-modules)). The screen follows Figma frames 46:841, 47:2461, 368:43576, 395:689, 395:698, 462:939, 379:78662, 490:948 and 368:43721, with the refinements listed below ([D-1117](../decisions.md#how-the-coding-runs)).

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| sequence | The photos and clips that one camera took of one passage, grouped at import; the unit that an annotator answers. | Three photos and a clip of station KUY03, taken from 14:11:12 to 14:11:15. |
| assignment | One person's hold on one batch, which the screen receives from the screen that opens it. | Nora's assignment on batch KUY26-0516-5b02. |
| blob: address | An address that the page makes for bytes it holds in memory, which no other page and no file can reach. | `blob:…/3f2a`, the first photo, freed when she moves to the second. |
| base64url | The text form of bytes in RFC 4648, section 5, which JSON can carry. | The first three bytes of a JPEG, `FF D8 FF`, travel as `_9j_`. |
| track | One animal, person or vehicle that the detector followed across the photos and the clip. | «Animal 2» is the tapir at the back of the sequence. |
| answer draft | What she marked on each animal, which the window keeps until the task that saves the answer sends it to the core. | Three tapirs marked «Camina» wait in the draft, and PACHA saves nothing yet. |
| field dependency | A field that PACHA asks together with another while that field is not Final ([D-805](../decisions.md#phase-2-requirements-september-to-november-2026)). | The sex comes with the species until the species becomes Final. |
| rank | The level of a value of the species list in the classification of living things: species, genus, family, order or class. | «Felinos pequeños» stands at the genus rank, as «Leopardus». |
| level stretch | A view filter that maps a photo's 2nd percentile of luminance to black and its 98th to white. | A night photo whose points lie between 0.10 and 0.40 spreads from 0 to 1. |

## Route and how the screen opens

The canvas has no address and no sidebar row of its own: `StartToAnnotate` shows it under the row «Anotar» (`#/anotar`) once the person presses «Empezar a anotar» on her new assignment or «Ir a mi lote» in the dialog of E1 (see [take a batch](take-a-batch.md)). That component gives the canvas the annotator, her assignment and, when the core knows them, the batch's code and size, and it moves the focus to the canvas. The component stories of the canvas replace the row with the canvas alone to show it in the frame.

## Operations and states

The screen calls the following operations of the local API:

| Operation | When | What the screen does with the answer |
| --- | --- | --- |
| `get_next_sequence` | At the start, and at «Volver a intentarlo» | Shows the sequence, or «No te quedan secuencias por responder en este lote.» when the answer is empty. Its `tracks` give the animals and her saved answers, and its `fields` give the progress of each field. |
| `list_fields_to_answer` | Once when the canvas opens on an assignment, and once more for a sequence whose `fields` name a field or a value that the last answer lacked | Draws the panel from its names, kinds, choices and definitions. A failed read shows its cause and «Volver a intentarlo». |
| `count_sequences_left` | Each time a sequence shows | Writes «106 por responder» and, with the batch's size, «Secuencia 15 de 120» and the 20 paws. The count includes the sequence on the canvas, so 106 left of 120 means 14 behind her. |
| `get_medium` | Each time a photo or the clip shows | Decodes the base64url content into a blob: address and frees it when the medium leaves the stage. |

The following table lists the canvas's states, each with a story and a journey:

| State | What shows | Flow |
| --- | --- | --- |
| Sequence | The first photo, its line, the tools, the controls, the progress and the footer. | UC-02 step 2 |
| Brightness | The third photo with the card «Brillo y contraste» open. | UC-02 step 2 |
| Clip | The clip in the window's player, with play, pause and speed. | UC-02 step 2 |
| Does not open | «Esta foto no se abre.» in the photo's place, when `opens` is false or the page cannot decode it. | UC-02 E1, step 1 |
| In the bin, erased | «Esta foto está en la Papelera.» or the mark «borrado»; the screen never asks for the file. | UC-02 E14 |
| Nothing left | The batch has no sequence left for her; the end question comes with V12. | UC-02 V12 |
| Core unavailable | The cause, and «Volver a intentarlo». | |
| Answering | Three animals selected, one species for all, two behaviours and «No se ve» for the sex; «Tu respuesta» counts «Cuántos 3, de las pistas». | UC-02 step 3 |
| Searching | The text «aguila» narrows the species list to «Águila mora». | UC-02 step 3 |
| Species done | The species is Final, so its card shows «Listo», «Tu respuesta» sends her to no list, and the other fields stay open. A sex she answers shows in the box «Especie resuelta». | UC-02 step 3, [D-805](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Field done | A field other than the species is Final, so its section shows «Listo». | UC-02 step 3, [D-805](../decisions.md#phase-2-requirements-september-to-november-2026) |
| People and vehicles | One animal, one person and one vehicle: the person and the vehicle have no box, «Tu respuesta» counts each from its track, and its note says that they take no field and that photos with people stay not public. | UC-02 V8, frame 490:948 |
| No tracks | «Esta secuencia no tiene pistas.» and no line of fields. | UC-02 V6 |
| Fields unreadable | The cause of the failed read and «Volver a intentarlo». | |

The canvas covers step 1 of E1 only, since `get_medium` fetches the file again. Step 2, which sends the sequence to repair with `send_sequence_to_repair` and shows the next one, comes with issue #266, «annotate offline, with doubts, comments and notices».

## The answer panel takes her answer field by field

The panel holds four cards under the tab. The following table says what each shows and the rule behind it:

| Card | What it shows | Rule |
| --- | --- | --- |
| Pistas de esta secuencia | A checkbox for each animal, with its species or «sin especie», and «Marcar todas». A person or a vehicle shows its name alone. | The first animal is selected at the start. A choice applies to every animal selected (UC-02 step 3). With none selected, the choices are disabled and the card says so. |
| Tu respuesta | For each species a box with «Cuántos 3, de las pistas» and the answers of its animals in the other fields. Animals with the same answers share one line. People and vehicles each have a box with their count. | PACHA counts the tracks of each species, of the people and of the vehicles, and she never types the count. |
| Especie | A search box, «Tus últimas respuestas», and every value that the coordination shows first, the first nine numbered 1 to 9. | The search folds capitals and accents and matches the name, a translation and the scientific name, at every rank. The list shows 30 values at most and says how many match. |
| Lo que pide el lote | One section for each other field, in the order of `list_fields_to_answer`. | A field that is Done shows «Listo» and asks nothing. |

The following rules shape the choices:

- **Several values.** A field that takes several values, such as «Qué hace», keeps each value she marks. Each value she leaves unmarked counts as not seen ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026)).
- **Definitions.** A value with a definition shows it in one line under its name, and a screen reader reads it as the value's description ([D-808](../decisions.md#phase-2-requirements-september-to-november-2026)).
- **«No se ve».** Each field takes a value or «No se ve», a typed number included. A note beside the choices says that «No se ve» counts as an answer and that a doubt sends the field to an expert ([D-564](../decisions.md#phase-2-requirements-september-to-november-2026)).
- **Dependent fields.** The species card comes before the fields that depend on it. While the species is not Final, the panel asks it together with the sex. Once it is Final, the card shows «Listo», the track rows and «Tu respuesta» name no species, and the panel asks only the sex ([D-805](../decisions.md#phase-2-requirements-september-to-november-2026)).
- **People and vehicles.** A person or a vehicle takes no field, as frame 490:948 says: «Una persona o un vehículo no lleva especie, sexo, edad ni comportamiento.» Its row has no box, so the selection holds animals only. «Tu respuesta» counts it from its track, as it counts a species, and the line above the buttons never lists a field as missing for it. The same note says that photos with people stay not public, the mark that any answer holding a person or a vehicle sets (UC-02 V8, [D-966](../decisions.md#phase-2-requirements-september-to-november-2026)). A sequence of people and vehicles alone has no line and asks no field.
- **Mixed selection.** When the selected animals answered differently, no value reads as chosen, the field's line turns dashed and a note says so. The next choice applies to all of them.
- **The line above the buttons.** The line names the fields answered on every animal and those still missing, such as «Especie, Cuántos · Falta: Qué hace». A field that is Done counts as answered.
- **Keys.** «/» moves the focus to the search while the focus is in the panel. The keys 1 to 9 choose one of the first nine values of the first list while the focus is in the species card and outside the search box, so a digit typed in the box stays text ([D-1106](../decisions.md#rules-of-the-code)).

The draft starts from her saved answers. A field that takes time ranges along the track reads its values from the track's behaviour spans, and a flagged answer is left out until its own screen exists.

## Design points that the documents left open

The documents leave the following points open, so this panel handles them as follows until the planner decides ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | This panel's handling | Reason |
| --- | --- | --- |
| Which field is «Cuántos» | A number field that depends on a field of the kind species. | `list_fields_to_answer` carries no mark for PACHA's fixed fields. A number that depends on no species gets a box to type in, with its unit, its range and «No se ve». |
| A field of the kind individual | The section says that its screen is not built, and the line of fields leaves it out. | UC-02 V15 has its own task, and the panel never offers a choice that it could not save. |
| A field with time ranges | The panel marks its values for the whole track. | The task that saves the answer writes the spans. |
| First selection | The first animal is selected when the sequence opens. | The fields never stay inert. |

## The top bar shows where she is in her batch

The screen hands the frame its levels through `useScreenBar`, as frame 395:689 draws the variant «Tipo=Anotación». From 1024 px the crumbs read «Anotar › Lote KUY26-0516-5b02 › Secuencia 15 de 120», with the 20 paws and «106 por responder» after them. Below 1024 px the bar names «Secuencia 15 de 120» with «106 por responder» beneath it.

## How the view tools work

Each tool changes only what she sees; the stored media stay as the camera took them. The following table names each method:

| Tool | Method | Key |
| --- | --- | --- |
| Zoom «−», «+», «Ajustar» | Steps of 100, 125, 150, 200, 300 and 400 % of the fitted view; the stage scrolls past 100 %. | |
| Lupa | A circle of 188 px shows the point under the pointer at 2.5 times; photos only. | Z |
| Brillo, Contraste | CSS filters from −50 to +50; +24 multiplies the brightness by 1.24. | C opens the card |
| Igualar las fotos de noche | The level stretch, measured on a sample of 64 by 64 points of the shown medium. | |
| Velocidad | A clip plays at 0,25× to 4×, and every clip she opens keeps her speed. | |

Each tool of the rail says what it is for in a tooltip, which opens on keyboard focus and on hover. The footer shows each act only when the opening screen gives its handler: «Listo, siguiente» (A), «Duda» (D), «No hay animal» (B), «Luego» and «Devolver el lote». The tasks that save the answer, flag a doubt and set a sequence aside give the first four, and the hand-back task gives the last. The panel has no act of its own.

The letter keys Z, C, A, D and B work only while the focus sits inside the screen, and a click anywhere on the screen puts it there. A letter pressed in the sidebar or the top bar therefore does nothing, as WCAG 2.2 criterion 2.1.4 asks of a shortcut of one letter ([D-1106](../decisions.md#rules-of-the-code)). A letter typed in a text field stays text.

## Refinements of the Figma

The following refinements keep the design system, and Claude reconciles the Figma with them at the end ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| «Secuencia 15 de 120» stands beside «106 por responder»; frame 46:841 writes «Secuencia 14 de 120». | The contract of `count_sequences_left` counts the sequence on the canvas among those left, so the frame's two numbers disagree by one. |
| The sidebar keeps its full width at 1440 px; frame 46:841 folds it to a rail. | [D-403](../decisions.md#phase-2-requirements-september-to-november-2026) shows the full sidebar from 1440 px. |
| The line names the height band, «3 000 a 3 500 m», in place of the habitat and the exact height. | Step 2 of UC-02 shows the height in a band of 500 m, and `get_next_sequence` carries no habitat. |
| The rail holds the magnifier and the brightness card only; the zoom slider and the box and track tools stay out. | Each other tool comes with the flow that uses it, and the header's zoom is the one control of the zoom. |
| «unos 45 min», «UC-02 · 35 casos» and «Guía · 2 min» stay out. | No operation gives a time estimate; the other two belong to the first-time guide and to the prototype's notes. |
| Zoom chips and controls carry a line of «Lienzo de anotación/marca». | A control's edge needs 3:1 against the canvas ([D-1106](../decisions.md#rules-of-the-code)). |
| A paragraph under «Igualar las fotos de noche» states its method. | The frame lacks it, and step 2 of UC-02 asks each tool to say what it is for and when to use it. |
| The play button is disabled on a photo; frames 46:841 and 462:939 draw it active on «Foto 1 de 3 · 1×». | UC-02 V9 plays clips only, and a button that does nothing on a photo is easy to use wrongly. |
| The controls sit at the foot of the column, right under the stage. | The frame puts the timeline of the tracks under them, which comes with issue #267, «draw boxes and shape tracks», so the stage takes its height. |
| «Salto 1 s», the jump by a chosen time of UC-02 V9, stays out, with the frame back and forward. | The jump belongs to the clip's timeline, which issue #267 builds. |
| «Pistas de esta secuencia» stands in the panel, with a checkbox for each animal; frame 46:841 lists the tracks in the timeline. | UC-02 step 3 selects tracks from the track list, and the timeline comes with issue #267, «draw boxes and shape tracks». The card reuses the frame's header texts. |
| The panel holds the tab «Etiquetar» alone; the tabs «Pistas y cajas» and «Conversación» stay out. | Their tasks, WS13 and WS22, add them. |
| The card «Propuestas del modelo» stays out, and «Tu respuesta» reads «Todavía no hay especie. Elige en la lista.» | The models come with a later milestone, and task WS14 adds the card. |
| «Tu respuesta» has no «Es un grupo más grande», no «propuesta aceptada» and no «Añadir un comentario». | Tasks W5-CHECKS, WS14 and WS12 add them. The hint keeps only «Cuántos sale de las pistas: no lo escribes.». |
| «Tu respuesta» lists the other answers of each animal under its species. | The card shows what PACHA would save, and the frame draws the species and the count alone. |
| «Tu respuesta» keeps the first and the last sentence of frame 490:948's third card, «Las fotos con personas quedan como no públicas: ningún paquete para publicar las lleva.» and «Una persona o un vehículo no lleva especie, sexo, edad ni comportamiento.»; the checkbox «Es el equipo instalando, revisando o retirando la cámara» and the sentence between them, which says that the coordinator uses the team's photos to correct the camera's clock, stay out. | The checkbox is the camera-setup mark of UC-02 V8, which this panel does not save, and the sentence explains that mark. The two kept sentences state rules that hold for any answer with a person or a vehicle (UC-02 V8, [D-966](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The box of a person reads «Persona · Cuántos 2, de las pistas»; frame 490:948 writes «Cuántas 2, de las pistas». | The panel writes the name of every field as `list_fields_to_answer` gives it, and the organisation names that field «Cuántos». A text of the panel never fixes a field's name, which the organisation may change. |
| A sequence with a species and a person or a vehicle shows the hint «Cuántos sale de las pistas: no lo escribes.» below all the boxes. | Frame 490:948 draws the hint under a species' box in «Con respuesta» and draws none in «Personas», and it has no state that holds both. The hint explains the count of a species' box, so it stays below the last box. |
| The boxes «Persona» and «Vehículo» name their tracks, such as «Persona 2», under their count. | The state «Personas» draws none, and a sequence may hold several tracks of one kind. The names tell her which tracks each count holds, as the boxes of the species do. |
| Frame 517:937, «Anotación/Respuesta campo por campo», stays out. | Each row of the frame is a model's proposal with «Aceptar», which UC-02 V5 describes and task WS14 adds with the card «Propuestas del modelo». The panel has no proposals yet, so the frame waits for that task. |
| While the species is Done, «Tu respuesta» titles the box of the animals «Especie resuelta», and the track rows name no species. | The frame has no state for a Final species, and `get_next_sequence` does not say which value is Final, so «Sin especie» would contradict step 2 of UC-02, which shows a Final field as done. |
| The values marked as shown first after the ninth show without a number. | Frame 46:841 draws nine rows and no state with more. UC-43 V4 step 2 shows every marked value first, and a digit reaches nine, so the tenth and later rows show and take a click. |
| A number that the organisation adds has a «No se ve» button under its box. | UC-02 step 3 lets each field take a value or «No se ve», and the frame draws no number field. |
| The card «Especie» lacks the strip «Jerarquía de la respuesta», and its hint reads «Si no estás segura de la especie, elige un género, una familia o un orden». | `list_fields_to_answer` gives each value its rank but not its ancestors. The frame's hint is a question, and the writing directive bans one. |
| The search box reads «Buscar en toda la lista» in one line, and the hint under it says what it searches. | The frame wraps «Buscar especie, género, familia u orden» over two lines, which a text box cannot do. |
| A field with definitions draws rows with the definition under the name; frame 46:841 draws chips. | [D-808](../decisions.md#phase-2-requirements-september-to-november-2026) asks that each value show its definition in one line. |
| «Cuántos» has no stepper in «Lo que pide el lote»; its count shows in «Tu respuesta». | UC-02 step 3 says she never types the count. |
| No «dudo» flag beside a field's label. | Task W5-DOUBT adds the flag. |
| The notes use the 12 px style where the frame draws 11 px, and the card subtitle takes «Neutros/tinta 2». | No text goes under 12 px, and «Neutros/tinta 3» never colours text ([D-1106](../decisions.md#rules-of-the-code)). |
| The tile of «Tu respuesta» is violet, as the frame draws it, so `IconTile` gains the tone Violet. | The design system had four tones, none violet. |

## Why the medium travels as base64url

JSON has no type for bytes, and the local API wrote them as UTF-8 text, which fails on the first byte of every JPEG. `MediaFile` therefore writes its content as base64url, and the window decodes it. A clip of 50 MB travels as about 67 MB of text; a later task may stream large clips if the measured time asks for it.
