# Annotate a sequence: the canvas, the answer panel and the save

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The annotation screen shows the next sequence of an annotator's batch and takes her answer, field by field. The canvas shows one photo or clip at a time, as step 2 of UC-02 describes: it draws the line above the media, two view tools, the controls and the fixed footer, and hands the batch's progress to the top bar. The answer panel at the right, tab «Etiquetar», follows step 3, and [the models' proposals](annotate-with-proposals.md) have a page of their own: she selects one animal or several, answers each field that her batch asks, and sees what PACHA would save. «Listo, siguiente» and «No hay animal» first check her answer, then save it with `record_sequence_answers`, the dialog «Guardada» shows what she answered and how many sequences she has left, and the next sequence follows (UC-02 step 4).

The check calls `list_rule_violations` before each save. An error, such as a field without an answer, is named in a band at the foot of the stage and blocks the save (UC-02 E8). A warning about a count that she raised above its tracks opens the dialog «Mira otra vez la cuenta», and saving again keeps her count (UC-02 E5). «Atajos» in the top bar opens the dialog «Atajos de teclado», which lists each key of the screen.

The view tools change only what she sees, and the panel keeps her marks in the window until she saves them. The window shows each medium from the bytes that `get_medium` returns, so Electron serves no folder of the computer ([D-1049](../decisions.md#technology-of-the-modules)). When `get_next_sequence` gives no sequence, the canvas asks «¿Quieres terminar el lote?» with her counts, and «Terminar el lote» ends the batch with `end_batch`; «Lote terminado» then shows the assignment Complete and the space freed (UC-02 V12). The screen follows Figma frames 46:841, 47:2461, 51:2451, 51:2537, 51:2644, 182:15693, 182:16238, 183:17881, 512:91681, 305:39864, 368:43576, 395:689, 395:698, 462:939, 379:78662, 490:948, 368:43721, 183:16443 and 182:17340, with the refinements listed below ([D-1117](../decisions.md#how-the-coding-runs)).

The species card also takes the two answers of an animal that she cannot name. The row «No sé qué animal es» flags the species: PACHA records it as unknown, which is not a vote, and the ready doubt reads «No lo sé» (UC-02 V2, [D-718](../decisions.md#phase-2-requirements-september-to-november-2026)). A genus, a family, an order or a class that she chooses from the list counts at that rank and at every rank above it, and PACHA sends the species to the experts itself where the batch asks it (UC-02 V3, [D-293](../decisions.md#phase-2-requirements-september-to-november-2026)).

«Luego» keeps her boxes and answers on her computer without saving them as her answer, and shows the next sequence (UC-02 V11). The screen also keeps her work after each change, so an interruption loses at most her last change (UC-02 E2, [D-577](../decisions.md#records-and-trust)). The next session opens that sequence first, and a line at the foot of the stage says that PACHA recovered her work. A new answer to an earlier sequence is the exception, as [Changing an earlier answer](#changing-an-earlier-answer) says.

She can also go back and change an answer that she gave through this assignment (UC-02 V10), as [Changing an earlier answer](#changing-an-earlier-answer) says.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| sequence | The photos and clips that one camera took of one passage, grouped at import; the unit that an annotator answers. | Three photos and a clip of station KUY03, taken from 14:11:12 to 14:11:15. |
| current answer | The latest answer that a person gave on a sequence, which is the one that counts. PACHA keeps the earlier one as superseded. | She answers «Zorro», then answers again «Zorro, Sentado», and the second answer is current. |
| assignment | One person's hold on one batch, which the screen receives from the screen that opens it. | Nora's assignment on batch KUY26-0516-5b02. |
| blob: address | An address that the page makes for bytes it holds in memory, which no other page and no file can reach. | `blob:…/3f2a`, the first photo, freed when she moves to the second. |
| base64url | The text form of bytes in RFC 4648, section 5, which JSON can carry. | The first three bytes of a JPEG, `FF D8 FF`, travel as `_9j_`. |
| track | One animal, person or vehicle that the detector followed across the photos and the clip. | «Animal 2» is the tapir at the back of the sequence. |
| answer draft | What she marked on each animal, which the window keeps until she saves it. | Three tapirs marked «Camina» wait in the draft until she presses «Listo, siguiente». |
| time on screen | How long the sequence stayed in front of her before she saved it, counted while the window is visible and no card covers it. Her answer records it, and QA-1 measures her speed from it. | A sequence open for 7 s, with the window hidden for a minute in between, records `PT7S`. |
| set aside | To leave a sequence for the end of the batch and keep what she marked. | «Luego» on the 14th of 120 sequences. |
| kept work | Her answer so far that PACHA holds on her computer without recording it. | A tapir chosen on Animal 1 before the window closed. |
| behaviour span | A stretch of a track that she marked with a behaviour. | A tapir walks through a 15 s clip and eats from 0:05 to 0:09: «Come» is a span, while «Camina» for the whole track has none. |
| field dependency | A field that PACHA asks together with another while that field is not Final ([D-805](../decisions.md#phase-2-requirements-september-to-november-2026)). | The sex comes with the species until the species becomes Final. |
| flag | A mark on a field that she cannot answer. PACHA records the field as unknown, which is not a vote, and sends it to the experts. | She cannot name a small animal, so she flags its species. |
| doubt | The text that a flag carries: her own words, or the ready text «No lo sé» when she writes none. | A flag without words carries «No lo sé». |
| rank | The level of a value of the species list in the classification of living things: species, genus, family, order or class. | «Felinos pequeños» stands at the genus rank, as «Leopardus». |
| coarser answer | A value of the species list at a rank above the species. It counts at that rank and at every rank above it. | «Felinos pequeños», at the genus rank, for a small spotted cat that she cannot tell from another. |
| consistency rule | A rule of the core that her answer must keep. A rule that she breaks is an error, which blocks the save, or a warning, which asks for a second look. | A field that the batch asks without an answer is an error, and a count above its tracks is a warning. |
| raised count | The count of a species that she sets above the number of its tracks, for a group too large to box one by one. | Seven guans cross in a group, she boxes three, and she raises the count to 7. |
| second look | The dialog that asks her to look at a warning once more before her answer saves. | «Mira otra vez la cuenta» asks whether she means 7 where the tracks give 3. |
| level stretch | A view filter that maps a photo's 2nd percentile of luminance to black and its 98th to white. | A night photo whose points lie between 0.10 and 0.40 spreads from 0 to 1. |
| end question | The dialog that asks whether she ends the batch once every sequence has an answer or a flag. | «¿Quieres terminar el lote?» with 37 answered, 2 flagged and 1 blank. |
| space freed | The bytes of the batch's media that this computer holds and that leave it when she ends the batch. | «PACHA liberó 1,8 GB de tu computadora». |

## Route and how the screen opens

The canvas has no address and no sidebar row of its own: `StartToAnnotate` shows it under the row «Anotar» (`#/anotar`) once the person presses «Empezar a anotar» on her new assignment or «Ir a mi lote» in the dialog of E1 (see [take a batch](take-a-batch.md)). That component gives the canvas the annotator, her assignment and, when the core knows them, the batch's code and size, and it moves the focus to the canvas. The component also gives the bytes of the batch's media, whether she is handing the batch back and the handler of «Seguir con …», which [annotate offline and notices](annotate-offline-and-notices.md) uses. The component stories of the canvas replace the row with the canvas alone to show it in the frame. When she ends the batch, `StartToAnnotate` gives the canvas the handler of «Tomar otro lote», which shows [take a batch](take-a-batch.md) again.

The media stage, the line above it, the view tools and the controls under it live in `Canvas.tsx`, which the [review screen](review-a-doubtful-field.md) draws too. The canvas takes the media and the place of a sequence and nothing else, so each screen keeps its own panel, footer and batch progress.

An address of the form `#/seguir/<sequence>` opens the canvas on her answer to that sequence, which is where the search of UC-51 V3 leads ([D-1114](../decisions.md#how-the-coding-runs)). `ResumeToAnnotate` reads the identifier with `useAddressedRecord()` and passes it to the canvas as `addressed`. A sequence that she did not answer through this assignment shows «Esa secuencia no la respondiste con este lote.» and none of its media.

## Operations and states

The screen calls the following operations of the local API, with the inputs that the contract names:

| Operation | When | What the screen does with the answer |
| --- | --- | --- |
| `get_next_sequence` | At the start, at «Volver a intentarlo» and after a save, when she leaves the dialog «Guardada» | Shows «Buscando la próxima secuencia…» while it reads, then the sequence, or «No te quedan secuencias por responder en este lote.» and the end question when the answer is empty. Its `tracks` give the animals and her saved answers, and its `fields` give the progress of each field. |
| `list_fields_to_answer` | Once when the canvas opens on an assignment, and once more for a sequence whose `fields` name a field or a value that the last answer lacked | Draws the panel from its names, kinds, choices and definitions. A failed read shows its cause and «Volver a intentarlo». |
| `count_sequences_left` | Each time a sequence shows, and once after each save | Writes «106 por responder» and, with the batch's size, «Secuencia 15 de 120» and the 20 paws. The count includes the sequence on the canvas, so 106 left of 120 means 14 behind her. |
| `list_rule_violations` | At «Listo, siguiente» and at «No hay animal», before the save | Names what blocks the save or asks for a second look, as the section «Checking her answer before it saves» says. A failed call saves nothing and shows its cause. |
| `record_sequence_answers` | After the check passes, and after she keeps a count in the second look | Saves her answer for the sequence, or the blank answer: values, `not visible`, flags, `raised_counts` and `second_look_confirmed`. A refusal keeps her answer on the screen and names its cause. |
| `get_current_answer` | Once after a save of «Listo, siguiente» | Gives the answer as the core holds it, which the dialog «Guardada» writes. A blank answer reads nothing back. |
| `get_answer_counts` | Each time the end question opens | Writes her answered, flagged and blank counts in the question and in «Lote terminado». A failed read shows its cause and «Volver a intentarlo». |
| `get_assignment` | With the counts, and once after the end | Gives the batch's code and size for the question, and tells whether the assignment is still open. After the end it tells whether the assignment is Complete. |
| `get_space_freed` | With the counts | Gives the bytes that leave her computer, which «Lote terminado» writes. A failed read leaves that sentence out and does not stop the question. |
| `end_batch` | At «Terminar el lote» | Ends the batch. A refusal keeps the question open and names its cause. |
| `get_medium` | Each time a photo or the clip shows | Decodes the base64url content into a blob: address and frees it when the medium leaves the stage. |
| `keep_partial_answer` | After each change of her answer or of her boxes on the next sequence, an undo and a redo included, once the fields are read | Keeps her answer so far and the time on screen, in place of the earlier ones. The calls leave one after another, and none leaves while a save, «Luego» or a repair runs. |
| `set_aside_sequence` | At «Luego», once the keeps under way end | Sets the sequence aside with what she marked, and the next sequence shows. A refusal keeps the sequence and says why. |
| `get_current_answer` | For the first sequence of a session that carries work of hers | Tells recovered work from a saved answer. A failed read shows no line. |

The following table lists the canvas's states, each with a story and a journey:

| State | What shows | Flow |
| --- | --- | --- |
| Sequence | The first photo, its line, the tools, the controls, the progress and the footer. | UC-02 step 2 |
| Brightness | The third photo with the card «Brillo y contraste» open. | UC-02 step 2 |
| Clip | The clip in the window's player, with play, pause and speed. | UC-02 step 2 |
| Does not open | «Esta foto no se abre.» in the photo's place, when `opens` is false or the page cannot decode it. | UC-02 E1, step 1 |
| In the bin, erased | «Esta foto está en la Papelera.» or the mark «borrado»; the screen never asks for the file. | UC-02 E14 |
| Nothing left | «No te quedan secuencias por responder en este lote.» and, once she closed the question, the button «Terminar el lote», which stays busy while the next question reads her counts. | UC-02 V12 |
| End question | The dialog «¿Quieres terminar el lote?» with her three counts, over the canvas. | UC-02 V12, frame 183:17881 |
| Question unreadable | The same dialog with the cause of the failed read and «Volver a intentarlo». | |
| Refused end | A red band above the buttons says that ending needs a connection, and the assignment stays open. | UC-02 V12 step 3, [D-370](../decisions.md#records-and-trust) |
| Batch ended | The dialog «¡Terminaste tu lote!» with her counts, the assignment Complete and the space freed. | UC-02 V12 step 3, frame 512:91681 |
| Core unavailable | The cause, and «Volver a intentarlo». | |
| Answering | Three animals selected, one species for all, two behaviours and «No se ve» for the sex; «Tu respuesta» counts «Cuántos 3, de las pistas». | UC-02 step 3 |
| Searching | The text «aguila» narrows the species list to «Águila mora». | UC-02 step 3 |
| Flagged species | The row «No sé qué animal es» stands pressed under «Especie» with the note that a flag is no vote, and «Tu respuesta» counts the animal under «Duda». | UC-02 V2, frame 182:15693 |
| Coarser rank | She chose a family from the list. The row «Comadrejas y afines» with «Mustelidae · familia · tu respuesta» and the note on how the answer counts stand under «Especie». | UC-02 V3, frame 182:16238 |
| Species done | The species is Final, so its card shows «Listo», «Tu respuesta» sends her to no list, and the other fields stay open. A sex she answers shows in the box «Especie resuelta». | UC-02 step 3, [D-805](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Field done | A field other than the species is Final, so its section shows «Listo». | UC-02 step 3, [D-805](../decisions.md#phase-2-requirements-september-to-november-2026) |
| People and vehicles | One animal, one person and one vehicle: the person and the vehicle have no box, «Tu respuesta» counts each from its track, and its note says that they take no field and that photos with people stay not public. | UC-02 V8, frame 490:948 |
| No tracks | «Esta secuencia no tiene pistas.» and no line of fields. | UC-02 V6 |
| Fields unreadable | The cause of the failed read and «Volver a intentarlo». | |
| Saved | The dialog «Guardada» over the canvas: her answer in neutral badges, «Te faltan 105.» and «Siguiente secuencia». | UC-02 step 4, frame 51:2451 |
| Blank saved | The same dialog, saying «Respondiste que no hay animal en esta secuencia.» with no badges. | UC-02 V6 |
| Moving on | «Buscando la próxima secuencia…» while the next sequence is read, with no panel, no «Listo, siguiente» and no «No hay animal». The footer keeps «Devolver el lote» when the opening screen gives it. | UC-02 step 4 |
| Set aside | After «Luego», the next sequence shows, and this one returns at the end of the batch with her work and its time on screen. | UC-02 V11 |
| Recovered work | A warning line at the foot of the stage says «Recuperamos tu trabajo sin guardar de esta secuencia: PACHA lo guarda con cada cambio.», and the sequence shows her work. | UC-02 E2, frame 183:16443 |
| Save failed | A red band above the line of fields names the cause, her answer stays and both acts work again. The same band names a check that failed. | UC-02 E4, E8, E10, E15 |
| Missing answer | The amber band at the foot of the stage names the fields without an answer and says that nothing saved. | UC-02 E8, frame 305:39864 |
| Raised count | The box of the species reads «Cuántos 7, más que las pistas» above a stepper that stops one above the tracks. | UC-02 step 3 |
| Second look | The dialog «Mira otra vez la cuenta» over the canvas, with «Guardar con 7» and «Revisar la cuenta». | UC-02 E5, frame 51:2537 |
| Shortcuts | The dialog «Atajos de teclado» over the canvas, with one row for each key that works. | UC-02, frame 51:2644 |

The canvas fetches a medium that does not open once more (UC-02 E1 step 1). Step 2 sends the sequence to repair and shows the next one, as [annotate offline and notices](annotate-offline-and-notices.md) says.

## The answer panel takes her answer field by field

The panel holds four cards under the tab. The following table says what each shows and the rule behind it:

| Card | What it shows | Rule |
| --- | --- | --- |
| Pistas de esta secuencia | A checkbox for each animal, with its species or «sin especie», and «Marcar todas». A person or a vehicle shows its name alone. | The first animal is selected at the start. A choice applies to every animal selected (UC-02 step 3). With none selected, the choices are disabled and the card says so. |
| Tu respuesta | For each species a box with «Cuántos 3, de las pistas», the link «Es un grupo más grande» and the answers of its animals in the other fields, one line for animals with the same answers. People and vehicles each have a box with their count. | PACHA counts the tracks of each species, of the people and of the vehicles, and she never types the count. She raises a species' count only for a group too large to box, and never below its tracks. |
| Especie | The row «No sé qué animal es», the value of a coarser rank that she holds, a search box, «Tus últimas respuestas», and every value that the coordination shows first, the first nine numbered 1 to 9. | The search folds capitals and accents and matches the name, a translation and the scientific name, at every rank. The list shows 30 values at most and says how many match. |
| Lo que pide el lote | One section for each other field, in the order of `list_fields_to_answer`. | A field that is Done shows «Listo» and asks nothing. |

The following rules shape the choices:

- **Several values.** A field that takes several values, such as «Qué hace», keeps each value she marks. Each value she leaves unmarked counts as not seen ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026)).
- **Definitions.** A value with a definition shows it in one line under its name, and a screen reader reads it as the value's description ([D-808](../decisions.md#phase-2-requirements-september-to-november-2026)).
- **«No se ve».** Each field takes a value or «No se ve», a typed number included. A note beside the choices says that «No se ve» counts as an answer and that a doubt sends the field to an expert ([D-564](../decisions.md#phase-2-requirements-september-to-november-2026)).
- **Dependent fields.** The species card comes before the fields that depend on it. While the species is not Final, the panel asks it together with the sex. Once it is Final, the card shows «Listo», the track rows and «Tu respuesta» name no species, and the panel asks only the sex ([D-805](../decisions.md#phase-2-requirements-september-to-november-2026)).
- **People and vehicles.** A person or a vehicle takes no field, as frame 490:948 says: «Una persona o un vehículo no lleva especie, sexo, edad ni comportamiento.» Its row has no box, so the selection holds animals only. «Tu respuesta» counts it from its track, as it counts a species, and the line above the buttons never lists a field as missing for it. The same note says that photos with people stay not public, the mark that any answer holding a person or a vehicle sets (UC-02 V8, [D-966](../decisions.md#phase-2-requirements-september-to-november-2026)). A sequence of people and vehicles alone has no line and asks no field. The note also says that the team's photos at the camera help the coordinator correct the camera's clock, and the [camera setup mark](annotate-offline-and-notices.md) stands above the note (frame 47:3888).
- **The flag.** The row «No sé qué animal es» flags the species of the selected animals, and it takes the flag off when all of them hold it. A value, «No se ve» or a number replaces a flag. The note says that the doubt reads «No lo sé» and that a flag is no vote ([D-718](../decisions.md#phase-2-requirements-september-to-november-2026)), and the count of the flagged animals still comes from their tracks (UC-02 V2).
- **«Duda».** The act in the footer, with the key D, opens the question of which fields she doubts, as [annotate offline and notices](annotate-offline-and-notices.md) says (UC-02 V4). «Duda» waits while no animal is selected, and a sequence with no animal or with no field to flag has no «Duda».
- **A coarser answer.** A genus, a family, an order or a class that she chooses by search, among her recent answers or among the first values is saved as any value. The card shows it with its common name, scientific name and rank, and a note says that it counts at that rank and above it ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)) and that PACHA sends the species to the experts where the batch asks it, so she flags nothing (UC-02 V3).
- **Mixed selection.** When the selected animals answered differently, no value reads as chosen, the field's line turns dashed and a note says so. The next choice applies to all of them.
- **The line above the buttons.** The line names the fields answered on every animal and those still missing, such as «Especie, Cuántos · Falta: Qué hace». A field that is Done counts as answered.
- **Keys.** «/» moves the focus to the search while the focus is in the panel. The keys 1 to 9 choose one of the first nine values of the first list while the focus is in the species card and outside the search box, so a digit typed in the box stays text ([D-1106](../decisions.md#rules-of-the-code)).

The draft starts from her saved answers. A field that takes time ranges along the track reads its values from the track's value answers and from its behaviour spans, and an answer that she flagged comes back as a flag.

## Design points that the documents left open

The documents leave the following points open, so this screen handles them as follows until the planner decides ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | This screen's handling | Reason |
| --- | --- | --- |
| Which field is «Cuántos» | A number field that depends on a field of the kind species. | `list_fields_to_answer` carries no mark for PACHA's fixed fields. A number that depends on no species gets a box to type in, with its unit, its range and «No se ve». |
| A field of the kind individual | The section says that its screen is not built, and the line of fields leaves it out. | UC-02 V15 has its own task, and the panel never offers a choice that it could not save. |
| A field with time ranges | The panel marks its values for the whole track, and a stretch that she marks on [the timeline](annotate-boxes-and-tracks.md) adds a span to the save (UC-02 V13.1). | A span records a stretch that she marked, so a value for the whole track needs none. |
| First selection | The first animal is selected when the sequence opens. | The fields never stay inert. |
| A field that is Done or of the kind individual | The save sends no answer for it, and the check names it as missing when the core lists it. | The core's check and contract exception X5 read every field that the batch asks on each track. The window cannot answer a Done field, since `get_next_sequence` does not say which value is Final, so a task of the core settles it. |
| A raised count on the running core | The window sends `raised_counts`; the core answers 501 and the band says «Esta parte de PACHA todavía no está construida.». | `record_sequence_answers` refuses `raised_counts` until a task writes its record, so a second look ends in that band on the running core. |
| The names of the rules | The window knows the core's text for a field without an answer, «asked field without an answer», and words every other error as a rule it does not know, without a name. A warning opens the dialog of the raised counts while she holds a raised count, and the dialog without a count otherwise. | The schema types `rule` as free text, so the window cannot check a name that a later version adds. A rule enumeration in the schema would let the band name each rule with its field and its animal (UC-02 E5.1). |
| «No hay animal» on the running core | The window sends `blank: true`; the core answers 501 until a task writes the blank's record, and the band says «Esta parte de PACHA todavía no está construida.». | `record_sequence_answers` refuses `blank`, `marked_camera_setup` and `raised_counts` today. |
| A sequence with no animal track | Only «No hay animal» shows. | A sequence of people alone is answered by accepting the models' proposals (UC-02 V8), and the card of the proposals lists animals only. |
| Leaving the dialog «Guardada» | Every way out shows the next sequence. | Her answer is saved, and a second save of the sequence would add a second answer. |
| The span of a behaviour | A behaviour for the whole track sends no span; a span comes only with a stretch that she marks. | `record_sequence_answers` creates a span only for each stretch that she marked (Q18 to Q21), the core keeps it for good, and a span over the whole sequence would cover the stretch of another behaviour (UC-02 V13.2). |
| People and vehicles in the answer | The save sends no entry for a person or a vehicle track, so her answer holds no person, records no count of people and sets no not-public mark. The mark rests on the model's proposal, and the card of the proposals lists animals only. | The window cannot name a person or a vehicle in a value, since `list_fields_to_answer` marks no choice as one and frame 490:948 gives a person no field. UC-02 V8.2 and V8.3 and postcondition Q22 of `record_sequence_answers` expect the answer to hold one and to set the mark ([D-966](../decisions.md#phase-2-requirements-september-to-november-2026)), so the planner decides how the window sends it ([D-1114](../decisions.md#how-the-coding-runs)). |
| A coarser answer | A value of its rank in the species list, offered through the search, her recent answers and the first values. | `list_fields_to_answer` gives each value its rank and no link to the values above it, so the panel cannot draw a chain of ranks. The planner decided this on 28 November 2026, and it stays reopenable ([D-1114](../decisions.md#how-the-coding-runs)). |
| «No hay animal» on a sequence with tracks | The button shows where frame 46:841 draws it. With proposals, the screen calls `clear_proposals` first and then saves the blank (UC-02 V6.1). | The running core answers 501 to the blank after `clear_proposals` removed the tracks that she drew, so no answer is saved until issue #1029 records a blank ([D-1114](../decisions.md#how-the-coding-runs)). |
| The space freed | The question reads `get_space_freed` before the end, and «Lote terminado» writes that figure. A read that fails leaves the sentence out, since the figure feeds that sentence alone. | The contract gives the bytes that leave her computer once the assignment ends, and a read after `end_batch` could find the media already gone and write 0 B. The design places the read at V12.3, after the end, so the planner decides whether the contract or the screen changes ([D-1114](../decisions.md#how-the-coding-runs)). |
| An assignment that is no longer open | The canvas asks nothing and keeps «No te quedan secuencias por responder en este lote.». | `end_batch` would end an assignment that other answers already completed (UC-02 V19, E10). The notice of V19 is on [annotate offline and notices](annotate-offline-and-notices.md). |
| «Volver al inicio» | The button stays out. | Task W3-LINKS (#578) links it to the [home](home.md), as [take a batch](take-a-batch.md) says. |
| «Revisar mis respuestas» | It closes the question and opens [her earlier answers](#changing-an-earlier-answer). With no answer to review, it leaves the canvas with the button «Terminar el lote». | Step 2 of V12 sends her back to her answers. |
| The counts | The question writes each count as `get_answer_counts` gives it, and takes the number of sequences from `get_assignment`. | The contract does not say whether the answered count holds the flagged and blank sequences. The frame's three counts add up to the batch's size. |
| A read of the assignment that fails after the end | «Lote terminado» leaves out the sentence on the assignment. | The batch has ended, and the screen writes only what it read. |

## Saving her answer

«Listo, siguiente» and «No hay animal» check her answer and then call `record_sequence_answers` with her annotator, her assignment and the sequence, as step 3 of [UC-02](../use-cases/UC-02.md) asks. The following rules shape the answer:

- **One entry for each animal.** Every animal track carries the fields she marked: one value answer for each value of a field, `not visible` for «No se ve», `unknown` with no value and no doubt for a flag, and the count. A person or a vehicle track sends no entry, as the open point «People and vehicles in the answer» says.
- **The count.** PACHA counts the tracks that share a species answer and sends that number as the count of each. Animals that answer «No se ve» for the species form one group and those that flag it form another, each counted from its tracks, and a Done species puts every animal in one group. A count that she raised travels as the count of each animal of its species and as an entry of `raised_counts` (UC-02 E5); `second_look_confirmed` is true only after she keeps the count in the second look.
- **Behaviours.** A behaviour that she marks for the whole track travels as its value answer with no span (UC-02 V13.1). A span travels for each stretch that she marks with the acts of [boxes and tracks](annotate-boxes-and-tracks.md), cut to the track (UC-02 V13).
- **Time on screen.** The count starts when the sequence shows. It stops while the window is hidden or a [start-up question](sign-up.md) covers it, so a sequence that she cannot see gains no time. It travels as an ISO 8601 duration, such as `PT7.5S`.
- **A flag.** The answer of a flag carries her words as `doubt`, or `null` without words, and then the core writes the ready text «No lo sé» (UC-02 V2.1, V4.1). A genus, a family or an order travels as a value of the species field, with no flag and no doubt (UC-02 V3.1).
- **Blank.** «No hay animal» sends `blank: true` and no track, and asks no confirmation (UC-02 V6).
- **One save.** A save that is under way or done ignores every later call, so a double click or a held key records one answer. A key A or B held down acts once.
- **The keys.** A and B work only while the screen has the focus (WCAG 2.2 criterion 2.1.4, [D-1106](../decisions.md#rules-of-the-code)). The dialog «Guardada» has no letter key, since frame 51:2451 sets «Con tecla» of its button to false.

After a save the screen reads `get_current_answer` and `count_sequences_left` and opens the dialog. Its title, description and rows follow frame 51:2451. Animals that hold the same answers share one group of rows, and a sequence with several groups names the animals of each group above its rows. A read that fails changes nothing about the save: the dialog then says «Tu respuesta quedó guardada.». The dialog opens with the focus on «Siguiente secuencia». The button, the cross and Escape each show the next sequence, and a click on the veil does nothing. When the next sequence shows, the screen takes the focus, so the letter keys work at once.

A save that fails shows its cause in a red band above the line of fields, and her answer stays as she left it. The following table lists the causes:

| Refusal | What the band says after «No se guardó tu respuesta.» |
| --- | --- |
| `AssignmentNoLongerOpen` | Tu asignación en este lote ya no está abierta. |
| `SequenceNoLongerInBatch` | La coordinación sacó esta secuencia de tu lote. |
| `FieldNoLongerAsked` | La coordinación dejó de pedir un campo de este lote. |
| `FieldWithoutAnswer` | Falta responder un campo en alguna pista. Elige un valor o «No se ve» en cada campo. |
| `IndividualOnTwoTracks` | Elegiste el mismo individuo para dos animales. Un individuo va en una sola pista de la secuencia. |
| `IndividualMergedOrDeleted` | Otra persona ya unió o borró el individuo que elegiste. Elige otro. |
| `NoRoomForAnswers` | Tu computadora tiene menos de 500 MB libres. Libera espacio y guarda otra vez. |
| Another status or no answer | The words of every call of the canvas, or «PACHA encontró un error al guardar.» for a status that the contract does not name. |

The band leaves when she changes her answer or saves again. The check names the missing fields before the save, so `FieldWithoutAnswer` reaches the band only when the check and the save disagree. The two refusals of an individual (UC-48 E4 and E5) cannot reach her yet, since the panel leaves out the field of the individual (UC-02 V15).

## Checking her answer before it saves

Both acts call `list_rule_violations` before `record_sequence_answers`. The core names each consistency rule that the answer breaks, with the track and the field that break it, and gives it the severity Error or Warning. The following table says what the screen does with each result:

| The core says | The screen does |
| --- | --- |
| Nothing | Saves the answer. |
| An error: an asked field without an answer | Saves nothing, and the band at the foot of the stage names each missing field once, in the order of the batch, as «Falta responder «Qué hace» y «Sexo».». The band tells her to choose a value or «No se ve», and adds «o marca una duda» only when every field it names can carry a flag, which today is the species. |
| An error of a rule that the screen does not know | Saves nothing. The band reads «Tu respuesta rompe una regla de PACHA: todavía no se guardó nada.». |
| A warning while she holds a raised count | Saves nothing yet and opens «Mira otra vez la cuenta», which names each raised count. «Guardar con 7» saves the same answer with `second_look_confirmed`; «Revisar la cuenta», the cross and Escape save nothing and return her to the count. |
| A warning while she holds no raised count, such as a rule that a later version adds | The dialog «Mira otra vez tu respuesta» asks for the same look without a count, with «Guardar así» and «Revisar la respuesta». |
| The call fails | Saves nothing. The red band of a failed save names the cause. |

The following rules shape the check:

- **A change takes the band away.** The band of a missing field and the band of a failed check leave as soon as she changes a mark or the count. The check runs again at her next press of the act.
- **The raised count.** «Es un grupo más grande» starts a count one above the tracks, and the stepper moves it. The count never goes below that, and «Volver a contar las pistas» takes the raise away. A count stops being raised once the tracks of its species reach it, or once she takes the species off its last animal. The count of a species whose animals she removed waits for an undo to bring them back.
- **Only a named species.** Animals without a species, and animals answered «No se ve», show no link, since the core's raised counts name a species.
- **The dialog starts on «Revisar la cuenta».** Enter therefore saves nothing, as the dialog says. After a return the focus goes to the box of the raised count, or to the control that held the focus when she asked to save, as for a warning that names no count.
- **One check for each press.** Keeping the count saves the answer that the dialog holds, without a second check, since the dialog is modal and the answer cannot change while it is open.
- **The blank answer.** «No hay animal» goes through the check too. Its answer holds no track, so the core's rules give nothing.

## Setting a sequence aside and recovering her work

The screen writes her work as `keep_partial_answer` and `set_aside_sequence` take it: her values, stretches of behaviour, raised counts, comment, camera setup mark and time on screen. Each value that she accepted from a model keeps its origin and its model. The core holds this work on her computer and writes no record of it ([D-577](../decisions.md#records-and-trust)). Before the fields are read, as on a sequence in preparation, «Luego» sends the work that the sequence brought.

A sequence comes back with her values and stretches in its `tracks`. A later `list_tracks` gives her saved answers alone, so the panel holds the opening ones until she changes them. No track holds her comment, camera setup mark, raised counts or time on screen, so `get_next_sequence` gives them in the field `kept` of `SequenceToAnswer`. The count of her time on screen starts from the kept time, so her answer counts only the time that the sequence was on her screen.

The following choices settle what the documents left open ([D-1114](../decisions.md#how-the-coding-runs)):

| Choice | Reason |
| --- | --- |
| `SequenceToAnswer` gains the field `kept`, empty while PACHA keeps no work. | The [design](../design/annotation.md) had recorded that no field gave her comment, camera setup mark, raised counts and time back. |
| A session starts when the canvas opens, and the line shows only on its first sequence. | UC-02 E2 opens the interrupted sequence first, and a sequence that she set aside returns without the line. |
| The line shows when the sequence carries an answer, a comment, a camera setup mark or a raised count that her saved answer lacks. It also shows for kept work on a sequence that she never saved and that holds a box that a person placed. | A saved answer keeps no camera setup mark, so a kept mark always counts. The core records her boxes apart from the kept work, which may then hold no mark. |
| Each act of hers on boxes or tracks that the core takes keeps her work again, while the tracks that a stage of the preparation brings keep nothing. | [UC-02](../use-cases/UC-02.md) E2.1 keeps her boxes and her answers after every change. The keep carries the time on screen and marks the sequence as left open. |
| With one sequence left, «Luego» shows the same sequence again. | [UC-02](../use-cases/UC-02.md) V11 returns a set-aside sequence at the end of the batch, and nothing stands before it. |

## Ending the batch needs her choice and the cloud store

The question comes only when `get_next_sequence` gives no sequence, so a sequence that she set aside returns first (UC-02 V11). The dialog opens after three reads at once: `get_answer_counts`, `get_assignment` and `get_space_freed`. Its text follows frame 183:17881: the three counts, the batch's size and code, and what ending does. The focus starts on «Revisar mis respuestas», the amber button, so Enter never ends the batch, as the frame says. A failed read of the counts or of the assignment shows «PACHA no pudo contar tus respuestas.», the cause in the canvas's words and the button «Volver a intentarlo». A failed read of the space freed changes nothing in the question, since only «Lote terminado» uses it.

«Terminar el lote» calls `end_batch` with her and her assignment, and a click while the call is under way does nothing. The screen then reads `get_assignment` again and opens «Lote terminado», which has no way out but its buttons, so Escape closes nothing. The sentence «Tu asignación … quedó Completada.» shows only when that read gives the state Complete, so a read that fails claims nothing. «Tomar otro lote» shows only when the window gives its handler, and «Volver al inicio» only when the window gives that one. With neither button, the dialog itself holds the focus and shows its ring (WCAG 2.2 criterion 2.4.7, [D-1106](../decisions.md#rules-of-the-code)).

«Revisar mis respuestas» leaves the question without ending and opens [her earlier answers](#changing-an-earlier-answer), and Escape closes it. Both do nothing while `end_batch` is under way. After Escape, or when she has no answer to review, the canvas offers «Terminar el lote» again, and each question reads her counts anew. While a question reads, the button stays on the canvas, busy, and holds the focus. Ending needs the cloud store: unlike an answer, it cannot wait in the outbox ([D-370](../decisions.md#records-and-trust)). A refused end shows its cause in a red band above the buttons, keeps the question open and leaves the assignment open. The following table lists the causes:

| Refusal | What the band says |
| --- | --- |
| `503` `CloudStoreUnavailable` | «Terminar el lote necesita conexión. PACHA no terminó nada y tu asignación sigue abierta.» |
| `507`, the cloud store refuses this computer's writes or is full | «La nube no recibe ahora lo que escribe esta computadora. PACHA no terminó nada y tu asignación sigue abierta.» |
| `403`, `404`, `501` or another `503` | «No se terminó el lote.» and the canvas's words for that status. |
| No answer from the core, or a request that the window did not send | «No se terminó el lote.» and the canvas's words for that case. |
| Any other status | «No se terminó el lote. PACHA encontró un error al terminar el lote.» |

## Changing an earlier answer

Three acts open the view of her earlier answers (UC-02 V10): the button «Mis respuestas» in the top bar, the button «Revisar mis respuestas» of the end question, and the address `#/seguir/<sequence>`. The button in the top bar shows once she has answered a sequence through this assignment, and waits while the box of a comment is open, as «Luego» does. The view starts on her latest answer, and «Anterior» and «Posterior» move through her answers one sequence at a time.

The canvas shows the media, the boxes and the stretches of behaviour of the earlier sequence. The panel «Tu respuesta actual» writes her answer as the dialog «Guardada» does, with her comment. A blank answer reads «No hay animal», and a sequence with no current answer of hers says so. «Responder de nuevo», or the key A, opens the fields with that answer, its comment and its camera setup mark. Until then the boxes take no change and draw no handle, and a try to change one or to undo shows a notice that asks her to press «Responder de nuevo».

Saving runs the check of [Checking her answer before it saves](#checking-her-answer-before-it-saves) and calls `record_sequence_answers`, which makes the new answer current and the earlier one superseded ([D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). The panel «Lo que falta para ser Final» then says, for each field of her batch, whether it is Final or how many answers that agree it still needs. «Seguir con el lote» returns to the next sequence, and the end question comes again when nothing is left.

The view reads through the following operations, with the inputs that the contracts name:

| Operation | When | What the view does with the answer |
| --- | --- | --- |
| `list_sequences_answered_in_assignment` | When the canvas shows a new sequence, when she opens the view, after «Cancelar» or «Volver a intentarlo», and when PACHA announces a change while the view is closed | Decides whether «Mis respuestas» shows, and orders «Anterior» and «Posterior», the latest answer first. The view reads only a sequence of this list. |
| `list_tracks` and `/media/list_sequence_media` | For each sequence on view | Give the boxes and the media. A medium with the status `Damaged` puts the sequence in repair. |
| `get_current_answer` | For each sequence on view | Gives the answer that the panel writes and that the fields open with. |
| `list_field_needs` | For each sequence on view, and after the new answer saves | Tells which fields are Final, and how many answers each of the others still needs. |
| `list_fields_to_answer` | For each sequence on view | Gives the fields that her batch asks, with their choices. |

The view is in one of the following states:

| State | What shows |
| --- | --- |
| Reading | «Buscando tu respuesta…». |
| A failed read | The cause, «Volver a intentarlo» and «Volver al lote». |
| A sequence of another batch | «Esa secuencia no la respondiste con este lote.» and «Volver al lote». |
| Her answer is gone | «Ya no tienes una respuesta actual en esa secuencia.», a line that says why and «Volver al lote». |
| Looking | The canvas, with the panel «Tu respuesta actual». «Atajos de teclado» lists the keys that change nothing, and «A» to answer again. |
| Looking at a sequence in repair | Her answer, with «Esta secuencia está en reparación: por ahora no puedes responder de nuevo.» in place of «Responder de nuevo» and its key A, since nobody answers from it (UC-02 E1, [D-301](../decisions.md#phase-2-requirements-september-to-november-2026)). A try to change a box shows the same line, and the view learns of the repair from a medium with the status `Damaged`, or from a repair of its own that the core does not report yet. |
| Answering | The fields, the line «Respondes de nuevo esta secuencia.», «Cancelar», which saves no new answer, and a warning of what a removal does. The footer has no «Luego» and no «Devolver el lote». |
| A box changed while answering | The box stays changed after «Cancelar», since PACHA records each change of a box as she makes it. |
| An animal removed while answering | PACHA deletes her saved answer on the animal at once, and «Cancelar» does not bring it back (UC-02 V14.3). If it was her only animal, the view shows that her answer is gone. |
| A photo that does not open | The sequence goes to repair with none of her work, and the view gives way to the next sequence (UC-02 E1, [D-301](../decisions.md#phase-2-requirements-september-to-november-2026)). A sequence already in repair is not sent again, and offline a photo that is not on this computer still says that it waits for the connection (UC-02 E3). |
| Saved | The panel «Lo que falta para ser Final». A try to change a box shows a notice that sends her to «Mis respuestas». |
| A failed read of the needs | The cause, «Volver a intentarlo» and «Seguir con el lote». |

The core gives the window less than the use case describes in the following cases:

| Case | What the view does |
| --- | --- |
| Her new answer is interrupted before she saves it (UC-02 E2). | The view keeps no unsaved work of an earlier sequence, so she answers it again. The core gives a sequence with kept work as the next one, and no operation drops that work after «Cancelar» ([D-1114](../decisions.md#how-the-coding-runs)). |
| Her answer holds a field that this batch does not ask, given through another batch or before a restriction (UC-02 E15). | The panel counts it as done, without its name, and the save leaves it out, with her raised count where the batch asks no count. No operation gives an annotator the name of a field that her batch does not ask. |
| Both batches ask the field. | The field stays open to her change, since no operation tells which assignment gave an answer. UC-02 V10 shows it as done, and the planner may reopen this point ([D-1114](../decisions.md#how-the-coding-runs)). |
| She opened the experts' reply on the sequence (UC-45 V3). | `get_answer_lock` asks for the identifier of the field of the sequence, which no read of an annotator gives, so the panel states the rule in a note. PACHA saves a later answer, and that answer does not count ([D-717](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| She showed the sequence as a coordinator (UC-52 step 4). | The window cannot ask `get_answer_lock` for the same reason, so the panel says nothing of it. The core locks her answers on the fields that she showed ([D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The sequence is of a blind batch (UC-02 V17). | No operation tells it for an earlier sequence, so the card «Lote a ciegas» and the mark of the timeline do not show. `list_tracks` still leaves the proposals out. |
| The view sends a sequence to repair, and she does not open it again before the file is restored (UC-02 E1 step 2). | No operation tells a repair that has not arrived from one that is over. The view therefore shows the sequence as in repair until she leaves «Anotar». |

## The top bar shows where she is in her batch

The screen hands the frame its levels through `useScreenBar`, as frame 395:689 draws the variant «Tipo=Anotación». From 1024 px the crumbs read «Anotar › Lote KUY26-0516-5b02 › Secuencia 15 de 120», with the 20 paws and «106 por responder» after them. Below 1024 px the bar names «Secuencia 15 de 120» with «106 por responder» beneath it. At every width the button «Atajos» ends the bar, after the window's own tools, and opens the dialog «Atajos de teclado». Below 1440 px the button shows its icon alone, so the crumbs read whole from 1024 px, and its name stays «Atajos de teclado».

## How the view tools work

Each tool changes only what she sees; the stored media stay as the camera took them. The following table names each method:

| Tool | Method | Key |
| --- | --- | --- |
| Zoom «−», «+», «Ajustar» | Steps of 100, 125, 150, 200, 300 and 400 % of the fitted view; the stage scrolls past 100 %. | |
| Lupa | A circle of 188 px shows the point under the pointer at 2.5 times; photos only. | Z |
| Brillo, Contraste | CSS filters from −50 to +50; +24 multiplies the brightness by 1.24. | C opens the card |
| Igualar las fotos de noche | The level stretch, measured on a sample of 64 by 64 points of the shown medium. | |
| Velocidad | A clip plays at 0,25× to 4×, and every clip she opens keeps her speed. | |

Each tool of the rail says what it is for in a tooltip, which opens on keyboard focus and on hover. The screen owns «Listo, siguiente» (A), «Duda» (D), «No hay animal» (B) and «Luego», which change her answer or keep it. The opening screen gives «Devolver el lote», which opens [the hand-back](hand-back-a-batch.md). «Luego» shows while a sequence is on the canvas, also while it is still prepared (UC-02 E7), and it has no letter key.

The letter keys Z, C, A, D and B work only while the focus sits inside the screen, and a click anywhere on the screen puts it there. A letter pressed in the sidebar or the top bar therefore does nothing, as WCAG 2.2 criterion 2.1.4 asks of a shortcut of one letter ([D-1106](../decisions.md#rules-of-the-code)). A letter typed in a text field stays text.

The dialog «Atajos de teclado» lists the keys that work now, in the order of the frame: Z, C, 1 to 9 in the species card, «/» to search, D, B and A, and after them [the keys of the boxes and tracks](annotate-boxes-and-tracks.md#keyboard). A control that does what a key does announces that key with `aria-keyshortcuts`. Escape, the jump by «Salto» and the move to the next or the previous box are keys without a control of their own. The dialog closes with «Entendido», the cross or Escape, and the focus returns to «Atajos».

## Refinements of the Figma

The following refinements keep the design system, and Claude reconciles the Figma with them at the end ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| «Secuencia 15 de 120» stands beside «106 por responder»; frame 46:841 writes «Secuencia 14 de 120». | The contract of `count_sequences_left` counts the sequence on the canvas among those left, so the frame's two numbers disagree by one. |
| The sidebar keeps its full width at 1440 px; frame 46:841 folds it to a rail. | [D-403](../decisions.md#phase-2-requirements-september-to-november-2026) shows the full sidebar from 1440 px. |
| «Luego» shows only while a sequence is on the canvas; frame 183:16912 also draws it on the stage that waits for a photo. | Without a sequence «Luego» has nothing to set aside, and the screen already leaves out the other acts there. |
| «Luego» waits while a save or the clearing before a blank runs, while the fields of a prepared sequence are read and while the comment box is open, and no frame draws these states. | A saved sequence must not stay as unsaved work ([UC-02](../use-cases/UC-02.md) V11), and an open box holds text that she has not kept. Only the fields tell the counts that she raised in a saved answer, so an earlier «Luego» could keep none of them. |
| The set-aside state has no frame, so the button «Luego» of frame 46:841 leads to the next sequence. | [UC-02](../use-cases/UC-02.md) V11 asks only for the next sequence. |
| The line names the height band, «3 000 a 3 500 m», in place of the habitat and the exact height. | Step 2 of UC-02 shows the height in a band of 500 m, and `get_next_sequence` carries no habitat. |
| The rail holds the pointer tools, the magnifier, the brightness card, the [recompute tool](annotate-with-proposals.md#asking-for-the-proposals-again), and undo and redo; the zoom slider and the difference tool stay out. | Each other tool comes with the flow that uses it, and the header's zoom is the one control of the zoom. |
| «unos 45 min», «UC-02 · 35 casos» and «Guía · 2 min» stay out. | No operation gives a time estimate; the other two belong to the first-time guide and to the prototype's notes. |
| Zoom chips and controls carry a line of «Lienzo de anotación/marca». | A control's edge needs 3:1 against the canvas ([D-1106](../decisions.md#rules-of-the-code)). |
| A paragraph under «Igualar las fotos de noche» states its method. | The frame lacks it, and step 2 of UC-02 asks each tool to say what it is for and when to use it. |
| The play button is disabled on a photo; frames 46:841 and 462:939 draw it active on «Foto 1 de 3 · 1×». | UC-02 V9 plays clips only, and a button that does nothing on a photo is easy to use wrongly. |
| The player has no button for one frame back or forward, which UC-02 V9 names. | The arrows and the slider of the timeline step one frame. |
| «Pistas de esta secuencia» stands in the panel, with a checkbox for each animal; frame 46:841 lists the tracks in the timeline. | UC-02 step 3 selects tracks from the track list, and [the timeline](annotate-boxes-and-tracks.md) lists them too. The card reuses the frame's header texts. |
| The panel holds the tabs «Etiquetar» and [«Pistas y cajas»](annotate-boxes-and-tracks.md); the tab «Conversación» stays out. | Its task, WS22, adds it. |
| «Tu respuesta» reads «Todavía no hay especie. Elige en la lista.» | The proposals show in [their own card](annotate-with-proposals.md). |
| «Tu respuesta» has no «propuesta aceptada». | The card of the proposals marks what she accepted. |
| «Tu respuesta» lists the other answers of each animal under its species. | The card shows what PACHA would save, and the frame draws the species and the count alone. |
| The box of a person reads «Persona · Cuántos 2, de las pistas»; frame 490:948 writes «Cuántas 2, de las pistas». | The panel writes the name of every field as `list_fields_to_answer` gives it, and the organisation names that field «Cuántos». A text of the panel never fixes a field's name, which the organisation may change. |
| A sequence with a species and a person or a vehicle shows the hint «Cuántos sale de las pistas: no lo escribes.» below all the boxes. | Frame 490:948 draws the hint under a species' box in «Con respuesta» and draws none in «Personas», and it has no state that holds both. The hint explains the count of a species' box, so it stays below the last box. |
| The boxes «Persona» and «Vehículo» name their tracks, such as «Persona 2», under their count. | The state «Personas» draws none, and a sequence may hold several tracks of one kind. The names tell her which tracks each count holds, as the boxes of the species do. |
| While the species is Done, «Tu respuesta» titles the box of the animals «Especie resuelta», and the track rows name no species. | The frame has no state for a Final species, and `get_next_sequence` does not say which value is Final, so «Sin especie» would contradict step 2 of UC-02, which shows a Final field as done. |
| The values marked as shown first after the ninth show without a number. | Frame 46:841 draws nine rows and no state with more. UC-43 V4 step 2 shows every marked value first, and a digit reaches nine, so the tenth and later rows show and take a click. |
| A number that the organisation adds has a «No se ve» button under its box. | UC-02 step 3 lets each field take a value or «No se ve», and the frame draws no number field. |
| The card «Especie» lacks the strip «Jerarquía de la respuesta», and its hint reads «Si no estás segura de la especie, elige un género, una familia o un orden». | `list_fields_to_answer` gives each value its rank but not its ancestors. The frame's hint is a question, and the writing directive bans one. |
| The search box reads «Buscar en toda la lista» in one line, and the hint under it says what it searches. | The frame wraps «Buscar especie, género, familia u orden» over two lines, which a text box cannot do. |
| A field with definitions draws rows with the definition under the name; frame 46:841 draws chips. | [D-808](../decisions.md#phase-2-requirements-september-to-november-2026) asks that each value show its definition in one line. |
| «Cuántos» has no stepper in «Lo que pide el lote»; its count shows in «Tu respuesta». | UC-02 step 3 says she never types the count. |
| No «dudo» flag beside the label of a field other than the species. | «Duda» asks which fields she doubts and flags each one, as [annotate offline and notices](annotate-offline-and-notices.md) says. |
| The row «No sé qué animal es» also shows unpressed, on the surface with the card's line, while no flag is set. | Frame 182:15693 draws only the pressed row. The row is the control that sets the flag and takes it off, so it needs a resting state. |
| The flagged state keeps the search and the list under the flag, and the frame's row «Cuántos» stays out. | The card is the species card in every state, so a value that she chooses takes the flag off in one step. The count shows in «Tu respuesta», as for every species. |
| The hint of the row reads «Marcas la especie con una duda; PACHA cuenta el animal por sus pistas»; the frame ends it with «responde cuántos si lo sabes». | The card has no control for the count, since the frame's row «Cuántos» stays out, and the count comes from the tracks (UC-02 V2.1). The hint does not ask her for an answer that she cannot give. |
| The note of the flag reads «Tu duda dice «No lo sé». No es un voto: la especie pasa a la revisión de los expertos.»; the frame adds «si no escribes otra» and «(UC-16)». | Her own words go in the dialog of «Duda», and a use-case code says nothing to a biologist. |
| The row of a coarser answer names the value by its common name, with «Mustelidae · familia · tu respuesta» under it. The frame names the value by its scientific name alone, «Cervidae», over «familia · tu respuesta». | A species shows as its common name, scientific name and rank, as the rows of the list do, and the frame's invented data holds no common names. |
| The chips «Mammalia · clase», «Artiodactyla · orden» and «Mazama · género» stay out of the card. | `list_fields_to_answer` gives each value its rank and no link to the values above it, so the panel cannot draw the ranks around her answer. She reaches a coarser value through the search, her recent answers and the first values. |
| The note of a coarser answer begins «Tu respuesta es de un rango más alto que la especie.»; the frame begins «La niebla no deja ver la especie: puedes responder la familia, el género o el orden.». | The frame's first sentence gives a reason that holds for one scene, and the hint under the search already says that she may answer a genus, a family or an order. |
| «Duda» draws disabled while no animal is selected. | The frames draw it ready. A button that does nothing when pressed invites a second press, so it waits, as the design system's disabled button does. |
| The notes use the 12 px style where the frame draws 11 px, and the card subtitle takes «Neutros/tinta 2». | No text goes under 12 px, and «Neutros/tinta 3» never colours text ([D-1106](../decisions.md#rules-of-the-code)). |
| The dialog «Guardada» takes a veil over the page; frame 51:2451 draws the card alone. | A modal dialog needs a veil to show that the page behind waits, as the dialogs of the design system have. |
| The field names of the dialog read in «Neutros/tinta 2», where the frame draws «Neutros/tinta 3». | «Neutros/tinta 3» reaches 3.0:1 on white, short of the 4.5:1 that text needs ([D-1106](../decisions.md#rules-of-the-code)). |
| The dialog writes each value as its list names it, with a capital. The frame writes «camina» and «adulto» in lower case. | The names come from `list_fields_to_answer`, and the organisation writes them. |
| The dialog names the animals of each group above its rows when the answer holds more than one group. | The frame draws one animal. |
| The cross of the dialog shows the next sequence, and its name stays «Cerrar el diálogo». | The frame gives the cross no action, and a dialog that stays after the answer is saved would invite a second save. |
| The chip «Si era la última del lote →» stays out. | The dialog «Guardada» says «No te falta ninguna.» for the last sequence, and its button leads to the end question, so a chip would repeat it. |
| The question and «Lote terminado» take a veil over the page; frames 183:17881 and 512:91681 draw the card alone. | A modal dialog needs a veil to show that the page behind waits, as the dialogs of the design system have. |
| The labels of the counts agree with them: «1 respondida», «0 vacías». | The frames draw 37, 2 and 1 only. |
| «Lote terminado» leaves out the sentence on doubts when she flagged none, and says «Este lote no tenía fotos ni videos en tu computadora; la nube los guarda.» when no byte was freed. | The frame draws two doubts and 1,8 GB. |
| While a question reads her counts, «Terminar el lote» stays on the canvas, busy, and holds the focus. | The Figma draws no state for the read. A dialog and a button that both leave the page drop the focus to the page and show no work under way (WCAG 2.2 criterion 2.4.3, [D-1106](../decisions.md#rules-of-the-code)). |
| Three states have no frame: the question that cannot read her counts, the refused end and the canvas once she closes the question without ending. | The first two use the design system's text and error band, and the third the empty state with an amber button ([D-1117](../decisions.md#how-the-coding-runs)). |
| The seal and the circular arrow are plain strokes of `icons.tsx`. | The Phosphor package is older than the twelve months that [D-1051](../decisions.md#technology-of-the-modules) allows, so the window's glyphs stand in for it ([design system](design-system.md#open-points)). |
| A red band above the line of fields names the cause of a failed save. | The Figma has no state for it, and the band is the design system's error band ([D-1117](../decisions.md#how-the-coding-runs)). |
| The stepper of a raised count stands in «Tu respuesta», under the link «Es un grupo más grande»; frame 305:39864 draws a stepper under «Cuántos» in «Lo que pide el lote». | UC-02 step 3 says that she never types the count and that PACHA shows what it saves, so the count stays in one place. The stepper stops one above the tracks, and «Volver a contar las pistas» takes the raise away. |
| The band of a missing field names the fields in the order of the batch and offers the flag only when every field it names can carry one. | Frame 305:39864 names one field and offers the flag. Every field that is not Done can carry a flag, except the count and an individual, which have none. |
| The dialog «Mira otra vez la cuenta» names the species as its list writes it, with a capital, and has a plural variant and one without a count. | Frame 51:2537 names one species in lower case. A batch may raise two counts, and a rule that a later version adds may warn about another part. |
| The dialog «Atajos de teclado» lists the keys that work now, and has no choice of the letters' language or of the keyboard and no paragraph on the mouse. Its button «Ver la guía de la primera vez» belongs to [the guide](annotate-with-proposals.md#the-guide-of-a-first-sequence). | The frame lists every key of the full tool. No setting holds the language of the letters or the layout of the keyboard, and the mouse paragraph names tools that come later. |
| The rows Z and C name the one key that works, each with a text of its own that also says what the key does: «Lupa: agranda el detalle bajo el puntero, solo en fotos» for the frame's «lupa», and «Brillo y contraste: abre o cierra la tarjeta» for «Brillo y contraste». Frame rows «H · Z» and «C · X» pair two keys; H has a row of its own, and X is not listed. | The key X would work nowhere, and the dialog lists only the keys that work. The frame's texts say what the pair does, so each new text says what its one key does. |
| The row «1 … 9» says «marcadas», where the frame says «resaltadas». | The panel marks tracks with checkboxes and says «las pistas que marcaste», so the dialog uses its word. |
| The dialog lists the row «/», which goes to the species search; the frame has no row for it. | The key works in the panel, and a person who uses the keyboard alone needs to find it. |
| The keys of the dialog draw in «Neutros/tinta 2»; frame 51:2644 draws them in «Neutros/tinta 3». | «Neutros/tinta 3» reaches 3.0:1 on the dialog's white, and text needs 4.5:1 ([D-1106](../decisions.md#rules-of-the-code)). Size and weight follow the frame. |
| The button «Atajos» shows its icon alone below 1440 px, 8 px closer to the status. | Frame 395:689 draws only a 1368 px bar, and with the word the crumbs end in ellipses at 1024 px. The button keeps its name «Atajos de teclado» for assistive tools and in a Radix Primitives tooltip, which opens on keyboard focus and on hover ([D-1106](../decisions.md#rules-of-the-code)). |
| The band of a missing field stands at the foot of the stage, 12 px above the controls; frame 305:39864 draws it against the photo's lower edge. | The frame's photo fills the stage. The stage here centres a photo that does not fill it, so the band keeps one place whatever the photo's size. |
| The tile of «Tu respuesta» is violet, as the frame draws it, so `IconTile` gains the tone Violet. | The design system had four tones, none violet. |
| The panel of an earlier answer does not say when she gave it. Frame 182:17340 says «Respondida el …». | No operation gives the time of an answer. |
| The panel of a sequence in repair shows a line in place of «Responder de nuevo». The frame draws no such state. | Nobody answers from a sequence in repair ([D-301](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1117](../decisions.md#how-the-coding-runs)). |
| The panel has «Anterior», «Posterior» and «Respuesta N de M», and the top bar has «Mis respuestas». The frame has neither. | UC-02 V10 has her pick a sequence, and no operation describes the sequences well enough for a list to pick from ([D-1117](../decisions.md#how-the-coding-runs)). |
| The line above an earlier sequence gives its medium and time, without station or height, and the top bar names «Mis respuestas» without paws or a position. | No operation names the station of an earlier sequence or the place of that sequence in the batch. |
| The panel lists every field of her answer, with the species heavier, where frame 182:17340 writes the species alone. «Responder de nuevo» shows the key «A», which the frame hides. | Her batch may ask several fields, and A answers again without the mouse. |
| While she answers again, the line above the fields also warns that a removal deletes her saved answer on the animal at once. | The core ends those answers before any save (UC-02 V14.3), and the Figma draws no state for it. |
| While she only looks, the panel has the tab «Etiquetar» alone and no footer. | The other tabs and the footer act on an answer that she has not opened yet. |
| While she answers again, a line with «Cancelar» stands above the fields, and the button of the dialog «Guardada» reads «Ver lo que falta». | UC-02 V10 lets her leave without saving, and the next thing she sees is what each field needs. |
| The panel «Lo que falta para ser Final» has no frame, and follows the design of the panel of her answer. | UC-02 V10 asks PACHA to show the needs, and the Figma draws no state for them ([D-1117](../decisions.md#how-the-coding-runs)). |

## Why the medium travels as base64url

JSON has no type for bytes, and the local API wrote them as UTF-8 text, which fails on the first byte of every JPEG. `MediaFile` therefore writes its content as base64url, and the window decodes it. A clip of 50 MB travels as about 67 MB of text; a later task may stream large clips if the measured time asks for it.
