# Answer with the model's proposals, a sequence in preparation and the guide

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The annotation screen shows what the models proposed for each animal and lets the annotator accept it, correct it or answer without it (UC-02 V5 and E6). While this computer still prepares a sequence, the screen shows which stage runs and lets her set the sequence aside (UC-02 E7). The screen opens under `#/anotar`, on the sequence that `get_next_sequence` gives. At her first sequence, a guide walks her through the parts of the screen (UC-02 V18). She can also ask for the proposals of one sequence again, and only she sees them (UC-02 V16). The canvas, the answer panel and the save are on the page [Annotate a sequence](annotate-a-sequence.md).

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| proposal | A value that a model gives one field of one animal, with its probability, and that no person has confirmed. | «Oso andino», 92 %, for the species of «Animal 1». |
| agreed proposal | A proposal whose field holds no second value, or a field that takes several values. | Both models propose «Camina», or one model alone proposes it. |
| acceptance | Her act of taking one or more proposals as her own answer, which records the model each came from. | «Aceptar el animal (2)» takes the species and the behaviour of «Animal 1». |
| preparation | The stages in which this computer runs the detector, the tracker and the models on a sequence. | «Preparando · 2 de 6: pistas» while the tracker runs. |
| guide | The one-time walk through five parts of the screen at her first sequence. | «Paso 3 de 5 · Las propuestas del modelo». |
| blind batch | A batch whose annotators see no proposal of any program. | A batch made to measure agreement on boxes. |
| detection threshold | The lowest score at which the detector keeps what it finds. | 0,2 is the threshold that the benchmark chose ([D-965](../decisions.md#consensus-and-review)). |
| recompute | A new run of the detector over one sequence, at her request, with a lower threshold, a brighter copy or both. | A night sequence gets its first proposal at 0,10 on the brighter copy. |

## What the card shows and does

The card «Tu respuesta, campo por campo» stands first in the panel. The card lists each animal with each field that the batch asks, except the count, which comes from the tracks. The title becomes «Dos modelos, dos opiniones» when a field of one value that is not Done holds two values from two models (UC-02 E6). Where one model gave both values, as after a recompute, the title is «Un mismo modelo, resultados distintos». Each of the two values then stands as a card, with its probability in a coloured badge and its model under it. The following table gives each control and state of the card:

| Control or state | What happens | Use case |
| --- | --- | --- |
| A value with its probability and model | Accepts that value for that animal (`accept_proposals`, scope of one value). Where two models differ, her answer records the model that she picked. | V5, E6 |
| «Aceptar en todos: Especie» | Accepts that field for every animal that has no answer on it. A field of one value with two proposed values takes neither. | V5, E6 |
| «Aceptar lo que coincide (n)» | Accepts every agreed proposal where she has no answer. A field of several values also gains each proposed value that she has not marked ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026)). | V5, E6 |
| «Aceptar el animal (n)» or Enter | Accepts every agreed value of one animal, or of the selected animals with Enter. | V5 |
| A field of several values with a value marked | The row still offers each proposed value that she has not marked. The row reads «aceptada» only when a model proposed every marked value. | V5 |
| «ya está resuelto» | The field is Done. The card offers, counts and sends nothing on it. | Step 2 |
| «espera tu especie» | The field depends on the species, she has not answered it, and the species models name two values or none. No acceptance takes the field, and no button counts it. | E6 |
| «Otra» or «Elegir» | Selects the animal and moves the focus to the card of that field, where her choice replaces the value. | V5 |
| «Ver» | Opens the frames on which the detector found that animal, with its boxes (`get_animal_preview`). The frames play once, unless motion is reduced, and she steps through them or plays them again; closing returns the focus to «Ver». | V5 |
| The bin beside an animal | Removes the animal with every box (`delete_boxes`, the whole animal) and reads the tracks again (`list_tracks`). The removal enters [undo and redo](annotate-boxes-and-tracks.md#undo-and-redo), waits while an act on boxes runs and is refused while PACHA prepares the sequence. | V5, V8 |
| While the core records an acceptance or a removal | «Listo, siguiente», «Duda», «No hay animal» and «Luego» wait, so no save leaves it out and no press is lost. A value that she chooses meanwhile stays hers. | V5 |
| A blind batch | The card says that no program proposes anything. | V17 |

The core's `accept_proposals` knows neither a choice that she has not saved, nor the progress of a field, nor its dependency on the species, nor which fields her batch asks. A wide acceptance therefore travels as she made it only while the core would take exactly what the card fills and no proposal is on a field outside the batch. Otherwise, and while the core may hold proposals that the screen has not read, as before the first answer on the stages, it travels as one call for each value. The screen drops a call that has not left yet when her own answer takes the place of its value.

The note «Cuántos sale de las pistas» gives the count of each species that she marked, with the count that she raised. The photos draw one box for each animal, person and vehicle, with a label such as «Animal 1 · oso andino 92 %». Her own choice replaces the proposed name. A species with two proposed values, or one that is Done, gets no proposed name, and a box that is only a suggestion is not drawn.

## While a sequence is prepared

The screen asks `get_preparation_progress` every 2 s while a stage is left, and again when the background work changes. When a stage ends, the screen reads the sequence again (`get_next_sequence`), or only its tracks (`list_tracks`) once the core gives another sequence. The stage counts as ended when that read succeeds, and a refused read is asked again.

A sequence with no track cannot be saved until the core has answered once on the stages, since a stage may still bring an animal (UC-02 E7.2). After a refused first read no sequence can be saved, and the screen asks again, unless the core answers 501. A 501 says that this version has no such read: the screen then shows no preparation, holds no save and records a wide acceptance one value at a time. The screen also reads the sequence again at the first answer, when that answer follows a refusal or the sequence has no track. The following table gives what each part shows:

| Part | What it shows or does |
| --- | --- |
| The ring above the stage, before the zoom | «Preparando · 2 de 6: pistas». |
| The card «Propuestas del modelo» | Each stage with what it does and whether it is done, runs or waits. A note gives the usual time of the stage that runs. |
| «Pistas de esta secuencia», until the tracker ends | «Sin pistas todavía: aparecen cuando el seguidor termina…», when the sequence has no track. |
| «Tu respuesta» | «Cada parte de tu respuesta se llena cuando termina su etapa.» |
| The footer | «Listo, siguiente», «Duda» and «No hay animal» are drawn and wait, with their keys A, D and B. |
| «Luego» | Sets the sequence aside with what she marked (`set_aside_sequence`), and the next sequence shows. The sequence does not come back if she accepted a value, as the open points say. |
| Until the first answer on the stages | A sequence with no track says «Sin pistas todavía: PACHA aún no sabe…», «Tu respuesta» says when she can save, and «No hay animal» waits. After a refused read other than a 501 every sequence waits, and the footer says why and offers «Luego». |

## The guide of a first sequence

The screen asks `list_guide_parts` once for each assignment, and the core gives the parts and their order. The screen asks with `from_help` false, so the core gives none after `close_guide`, and it leaves the proposals out on a blind batch. The core also gives each part a line and a key, which the screen leaves out: she reads the texts of the Figma. The guide frames each part in turn, the tracks at their card in the panel, and its last card ends with «Empezar a anotar». A part that the footer would cover scrolls to the top of the window.

Ending, skipping or pressing Esc on the first showing calls `close_guide` once. She reopens the guide from «Atajos» with «Ver la guía de la primera vez», which calls no operation.

## Asking for the proposals again

The tool «Recalcular propuestas» of the rail, or the key R, opens the dialog of frame 51:2565 (UC-02 V16). The dialog offers a lower threshold and a brighter copy of the media, and says that the stored photo does not change. «Recalcular» works once she has set at least one of them, and `recompute_proposals` then asks for a run of the detector, which serves her alone ([D-835](../decisions.md#phase-2-requirements-september-to-november-2026)). A blind batch shows no tool (UC-02 V17).

The request names no run. Before it asks, the screen therefore reads `list_background_tasks` and her earlier proposals with `list_recomputed_proposals`, and it asks for no run while either read fails. The screen then waits for the new inference task to end, looking again every 2 s and at each change of the list. When a result is on a track that the screen does not hold, the screen reads `list_tracks` too, since a recompute can find a new animal.

A run goes on after she leaves the sequence, and no operation links a task to a sequence. The screen therefore reads both lists whenever a sequence opens and at each change of the tasks, so it shows the results of her earlier recomputes. The screen asks again 2 s after a failed read. While an inference task of hers goes, the screen also looks again every 2 s, and a wide acceptance travels one value at a time. A run that she asked for before she left has no line, and the tool stays free.

The card lists every result of her recomputes under «Propuestas del recálculo»: the track, the field, the value and its probability (UC-02 V16.2). Each result says how it was made: «Recalculada: umbral 0,10, copia con más brillo», or «imagen guardada» for the media as taken. The list holds a result also where no row offers it, because the batch does not ask the field, the usual run names the value or the field is Done. A field that the batch does not ask is the detector's «Tipo de observación».

A value that no usual proposal names also joins its row, where one press accepts it. A value that the usual run proposed keeps its own probability in the row. A wide acceptance travels one value at a time while the list holds a result, an inference task of hers goes or the list is unread. The core therefore records only what the card fills. The following table gives each state of the screen:

| State | What shows |
| --- | --- |
| The run goes | «Recalculando las propuestas…», and the tool and R wait. Her earlier results stay listed. |
| She leaves and comes back while the run goes | No line, and the tool and R work. The new results join the list when the run ends. |
| The run ended with a new result | The list with each result, and a line that says so. |
| The run ended without one | «El recálculo terminó sin propuestas nuevas.» A result that reads like an earlier one is not new. |
| The run failed or stopped | «El recálculo no terminó. Puedes pedirlo otra vez.» |
| The core refused the request | The dialog stays open and gives the reason. If she closed it meanwhile, the line of the panel gives the reason. |

## Keys

The dialog «Atajos de teclado» lists the following keys beside those of [the canvas](annotate-a-sequence.md), Enter only where the sequence carries proposals:

| Key | Act |
| --- | --- |
| Enter | Accepts the proposals of the selected animals. A focused control keeps its own Enter. |
| R | Opens the dialog of the recompute, outside a blind batch. |
| + and − | Zooms the view in and out. |
| Space | Plays or pauses a clip. A focused control keeps its own Space. |

## Where the screen departs from the Figma

Each row is a refinement that [D-1117](../decisions.md#how-the-coding-runs) allows, to reconcile in the Figma at the end:

| Refinement | Reason |
| --- | --- |
| The card names models by number, on the cards of two opinions too (frame 47:3005). | No operation gives an annotator a model's name or which model is the current one. |
| The line under the title explains the probability, where frame 182:16785 names the models. | No operation gives their names. |
| The state of two models keeps the rows and buttons of frame 182:16785 under the title of frame 47:3005. Its subtitle names the batch's fields that wait, such as «Sexo». | Frame 47:3005 draws one field of one animal, and a batch names its own fields. |
| No «Ocultar el modelo de comparación» (frame 47:3005). | No operation says which model is the comparison model. |
| Each animal has «Ver» and a bin, from component 492:961, and no thumbnail. | No operation gives the crop of an animal. |
| The sentence «Cambiar la especie vuelve a calcular…» is left out. | No operation computes the proposals of one field again for her. |
| The note of the preparation gives the usual time of the stage that runs, where frame 143:14526 gives fixed examples. | The core measures that time on her computer. |
| The panel and the footer say that PACHA does not know yet how far the preparation is, or could not read it. | The Figma draws no such state. |
| The guide's texts for the tracks and the timeline name only keys that exist. | The keys of the frames for tracks and timeline belong to screens that are not built. |
| The guide's text for the proposals says that pressing a value accepts it. | No button has the name «Aceptar». |
| «Saltar la guía» takes the second ink. | The third ink does not reach 4.5 to 1 ([D-1106](../decisions.md#rules-of-the-code)). |
| «Ver la guía de la primera vez» stands in «Atajos», and the dialog lists Enter, + and −, and Space. | The frames draw no help, and the guide names these keys (frame 142:14182). |
| The dialog of the frames of one animal, which opens still where motion is reduced. | The Figma draws no frame for it, and motion respects that setting ([D-1106](../decisions.md#rules-of-the-code)). |
| The dialog's slider names the top of its range «el de siempre» and writes no «(antes 0,20)», unlike frame 51:2565. | Only an expert can read the detector's threshold (`get_detection_setting`, [D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The slider runs from 0,05 to 0,20, and its top sends no threshold, so the core takes the detector's own. | The 0,20 is the benchmark's choice ([D-965](../decisions.md#consensus-and-review)). |
| «Recalcular» waits until she sets one control, and a line under the help says so. | With neither, the run would make the usual result again. |
| The line of the panel that says where the run stands, or why the core refused it. | The Figma draws no state between the dialog and the new proposals. |
| The list «Propuestas del recálculo» on the card. | The Figma draws no recomputed proposal, and a row cannot show a field that the batch does not ask (UC-02 V16.2). |
| The title «Un mismo modelo, resultados distintos», with its subtitle. | Frame 47:3005 draws two models, and a recompute can bring a second value from one model. |

## Open points

The planner may decide each of the following points ([D-1114](../decisions.md#how-the-coding-runs)):

- An accepted value makes the core count the sequence as answered. If she then presses «Luego», the sequence does not come back and PACHA never asks her the other fields, against UC-02 V11.2 and E7; the core needs a task for it. The same happens when she sends such a sequence to repair and it comes back (UC-02 E1.2).
- For the same reason, the screen then reads only the tracks of that sequence, so the proposals of a later stage do not show.
- `accept_proposals` records on a Done field, on a field that waits for her species and on a field that the batch does not ask. The window narrows its calls, and the rule may belong in the core.
- The running core answers `get_preparation_progress` with 501 until a task builds `InferenceRunView.stages_of`. Until then the screen shows no preparation and cannot hold the save.
- When the last stage ends between `get_next_sequence` and the first answer on the stages, a sequence with tracks does not show that stage's proposals. A wide acceptance made after that answer would then record them unseen, and closing this gap of milliseconds takes a second read of every sequence. While the core answers 501, every wide acceptance travels one value at a time and records nothing unseen.
- No operation lets her hide the comparison model's proposals (UC-02 E6.2).
- No operation undoes an acceptance, so «Otra» replaces the value instead.
- A box that PACHA only suggests cannot be confirmed on this screen yet.
- The running core answers `recompute_proposals` with 204 once the run starts. It answers 404 while no detector is current, while the detector's files are missing or damaged on her computer, and when the photos of the sequence are not there. The dialog then names these three causes together, since the answer does not tell which one holds.
- No subscriber of Annotation keeps the proposals of a recompute, and no view serves `list_recomputed_proposals` for a finished run, so the core needs a task before an accepted value can name its model.
- No operation tells an annotator the detector's threshold. If an expert lowered it below 0,20, some positions of the slider raise it, against UC-02 V16.
- No operation links a task to a sequence. Another run started at the same moment therefore delays the line of a recompute that finds nothing, and a sequence that she left shows no line for its run. If she comes back and asks again while the first run goes, a new result of that run makes the line say that the recompute ended. The line then stays, also when the second run fails or finds nothing. Any inference task of hers on this computer also holds wide acceptances to one value at a time.

The scenarios of UC-02 run against the core. The window's tests, stories and journeys run against a fake core with invented stations, people and media ([D-1082](../decisions.md#repository-release-and-documents)).
