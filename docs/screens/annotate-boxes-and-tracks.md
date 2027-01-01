# Boxes and tracks: drawing, splitting, joining and filling on the canvas

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The annotator corrects the boxes and tracks on the annotation canvas of [annotate a sequence](annotate-a-sequence.md). She draws, moves, confirms and removes boxes, splits and joins animals, fills stretches and marks behaviour by stretches, as flows V1, V7, V9, V13, V14 and V17 of [UC-02](../use-cases/UC-02.md) describe. Each act calls an operation of Annotation, and the window reads the tracks again, also later, when the boxes that PACHA draws arrive. The screen follows the Figma frames of UC-02 and records each departure in the last section ([D-1117](../decisions.md#how-the-coding-runs)).

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| frame | One moment that the screen can show: a photo, or one tenth of a second of a clip ([D-476](../decisions.md#phase-2-requirements-september-to-november-2026)). | Three photos and a clip of 0,9 s give 3 + 10 frames. |
| box | The rectangle around one animal on one frame, kept as fractions of the width and height. | A box at `x` 0.40 and width 0.20 covers the middle fifth of the photo. |
| track | One animal across the frames, with its boxes and its answers. | «Animal 2» is the tapir at the back. |
| stretch | A run of consecutive frames of one track that she marked. | From 0:00,1 to 0:00,3 of the clip. |
| suggestion | A box that the screen draws but no record holds. | The last box of a marked animal on a frame where it has none ([D-432](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| curve | A smooth line of boxes through her boxes, which covers a stretch while PACHA fills it ([D-469](../decisions.md#phase-2-requirements-september-to-november-2026)). | Between her box at 0:00,4 and the detector's box at 0:00,8. |
| hole | The frames between two parts of a track, after she said that the animal is no longer seen. | «ya no se ve 0:00,2–0:00,4» on the animal's bar. |
| following | EdgeTAM, the model that draws an animal's box on the next frames from one box. | The chip «EdgeTAM sigue a Animal 2 · 40 %». |

## Route and how the screen opens

The canvas has no address of its own: it shows under the row «Anotar» (`#/anotar`), as [annotate a sequence](annotate-a-sequence.md#route-and-how-the-screen-opens) says. The rail gives the tools «Seleccionar» (V), «Dibujar caja» (N) and «Mover la vista» (H), and «Deshacer» and «Rehacer». A blind sequence without any track opens with «Dibujar caja» ready, and the band says that the model proposes nothing (UC-02 V17).

## The bar and the handles of the chosen box

The chosen box carries eight handles, one on each corner and edge. Once she chooses one animal, on the photo or in a list, a bar of acts stands by its box, while the mark on the first animal at the start is no choice of hers. The bar holds the animal of the box, «Confirmar caja», «Dividir», «Ya no se ve» and «Borrar caja», as frame 47:696 draws them. The animal in the bar gives this box alone to another animal. A suggestion takes no bar, and the bar hides while she draws. A press that moves the pointer less than 0,5 % of the photo counts as a click, so a tremor moves no box ([D-436](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Operations and states

The screen calls the following operations of the local API:

| Operation | Act on the screen | Notes |
| --- | --- | --- |
| `place_box` | Draw, move or resize a box, and confirm a box or a suggestion (K). | The core then fills between her box and the nearest placed or detector's box on each side (UC-02 V14.2). |
| `delete_boxes` | «Ya no se ve» (O), «Borrar caja» (Supr) on a frame or a stretch, and «Quitar el animal» (Shift + Supr). | The reach is one frame, from the frame on, a stretch or the whole animal. |
| `fill_stretch` | «Rellenar tramo» (L). | The core removes the boxes inside the stretch at once and draws new ones later. |
| `give_stretch` | «Dividir» (S), «Mover a…» and the animal of the box in the bar. | A new animal receives the boxes of a split. |
| `join_tracks` | «Unir animales» (U). | The animal listed first keeps its label ([D-442](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `list_tracks` | After each act, every 2 s while the core says that it follows, and every 2 s for 5 minutes after a box that she placed or a stretch that she filled. | The core does not say when a fill ends, so the window waits a fixed time. |
| `record_sequence_answers` | «Listo, siguiente». | Carries each behaviour span as offsets from the first medium, cut to the track's first and last box (UC-02 V13.2). |

The window checks two cases before it calls the core, so that the message names the frames: a move or a join that would give one animal two boxes on a frame ([D-440](../decisions.md#phase-2-requirements-september-to-november-2026)), and a fill that lacks a box at either end. A stretch of one image, and a stretch with no frame between its ends, each get their own message instead. A refusal of the core keeps her work and names its cause in the band. A marked stretch lasts while its animal stays marked, so «Dividir» and «Borrar» never act on an animal that she left.

While an act on boxes runs, «Listo, siguiente», «No hay animal», «Luego» and the bins of the proposals card wait. A save therefore starts from the animals that the core holds (UC-02 V7.4). The acts on boxes do not wait for a save that already runs. When she has already moved to another sequence, the answer of an old act changes nothing there. When the core takes only a part of an act, the band says so, and «Deshacer» reverses that part. When the window cannot read the tracks after an act, the band says that the change was saved.

The core keeps her earlier box beside a new one, and the detector's box beside hers. The screen therefore shows one box on each frame: the latest that she placed, or else the detector's. A box that she draws or moves while another act runs waits its turn, and a second box drawn on the same frame starts a new animal. No box changes while PACHA still prepares the sequence, and the band says why ([D-460](../decisions.md#phase-2-requirements-september-to-november-2026), UC-02 E7.2).

## The detector's boxes

The box commands of the core change her own boxes only. The screen therefore refuses to end, fill, split, join or move a stretch that holds a box of the detector, and the band says «PACHA todavía no puede cambiar las cajas del detector. No se cambió nada.» A move or a confirmation of such a box makes a box of hers, which the screen then shows. «Ya no se ve» ends a track at its next gap, so a box of the detector after that gap does not stop it (UC-02 V14.4). «Quitar el animal» takes an animal of the detector out of her answer, as the panel's removal does.

## What the window shows while PACHA fills

`place_box` alone makes the core fill, so the window calls no fill of its own ([D-436](../decisions.md#phase-2-requirements-september-to-november-2026)). Until the new boxes come, the curve covers the old filled boxes between her box and the nearest placed or detector's box on each side. The curve is a monotone cubic, so no box of it leaves the range of the boxes at its two ends ([D-469](../decisions.md#phase-2-requirements-september-to-november-2026)). After 5 minutes without new boxes, the saved ones show again. The window draws no curve on a frame whose box she removed, or inside a hole. After she corrects a box of the detector, the band reminds her that a run of bad boxes is repaired as one stretch.

## Suggestions and holes

A marked animal shows its last box on each frame where it has none: the box before the frame, or the first one after it when none comes before ([D-432](../decisions.md#phase-2-requirements-september-to-november-2026)). The counts of boxes leave the suggestion out, and «Confirmar caja» (K) confirms the suggestions of all the marked animals together ([D-439](../decisions.md#phase-2-requirements-september-to-november-2026)). No suggestion follows «Ya no se ve» until the animal has a box again ([D-437](../decisions.md#phase-2-requirements-september-to-november-2026)). The bar of the animal marks the hole only between two parts of its track, so a track that ends shows no mark ([D-438](../decisions.md#phase-2-requirements-september-to-november-2026)).

The following table lists the states that the screen adds to the canvas:

| State | What shows | Flow |
| --- | --- | --- |
| Draw | The dashed draft box with its size in pixels, two lines at the pointer and the hint in the band. Shift keeps the proportion of the box, and Escape ends the drawing. | UC-02 V1 |
| Box chosen | The handles and the bar on the photo, and the tab «Pistas y cajas» with the four numbers of the box in pixels. | UC-02 V1 |
| Suggestion | The dashed box of a marked animal on a frame where it has none. | UC-02 V1 |
| Hole | The words «ya no se ve» with their frames on the animal's bar. | UC-02 V14 |
| Stretch | The line with the stretch's times and length and «Rellenar», «Borrar» and «Mover a…», which follows the pointer while she drags. | UC-02 V9, V14 |
| Filling | The curve through her boxes, which the filling model then replaces ([D-469](../decisions.md#phase-2-requirements-september-to-november-2026)). | UC-02 V14 |
| Behaviour | A row under the animal, named after «Qué hace» or another field with time ranges, with one segment for each value ([D-804](../decisions.md#phase-2-requirements-september-to-november-2026)). | UC-02 V13 |
| Blind batch | The card «Lote a ciegas», the band and no proposal. | UC-02 V17 |

## Timeline and clip player

The timeline draws a ruler with a line at each second and at each photo, and a playhead that names the frame ([D-435](../decisions.md#phase-2-requirements-september-to-november-2026)). The detector's boxes show in amber, each with a dot. The zoom of the timeline widens the rows up to eight times, and «Salto» sets the jump back or forward to 0,5, 1 or 2 s ([D-446](../decisions.md#phase-2-requirements-september-to-november-2026)). A drag on an animal's bar that returns to its first frame marks that one image ([D-435](../decisions.md#phase-2-requirements-september-to-november-2026)). She drags the edges of a behaviour span, or steps them with the arrows, and undo takes back one whole drag ([D-299](../decisions.md#phase-2-requirements-september-to-november-2026)). A span stops at the track's first and last box. Each tool says what it does in a tooltip.

## Keyboard

Every act works with the keyboard alone ([D-1106](../decisions.md#rules-of-the-code)). The dialog «Atajos de teclado» lists the keys. Enter on the stage with «Dibujar caja» puts a box in the middle of the photo, the arrows move it by 1 px (10 px with Shift), and Enter places it. The panel's four fields change its size, and Tab moves from a chosen box to its bar. The arrows step through the frames while the whole photo shows, Shift with them jumps by «Salto», and Alt with them goes to the next box that she placed or the detector proposed.

Escape ends a drawing, and otherwise unmarks the animals, so her next box starts a new one (UC-02 V7.1). The letters, Supr and the Ctrl keys also work while the slider of the position holds the focus, and the arrows then move the slider. When an act takes away the box or the button that held the focus, the stage takes it, so the keys keep working.

## Undo and redo

The core offers no operation that undoes an act. The window therefore compares the tracks before and after each act, and reverses the act with the other operations. The window names each frame by its medium and instant, so an act stays right when the length of a clip arrives. A restored box counts as placed by her.

Undo takes an animal that she drew out of her answer, and undo of «Quitar el animal» brings the animal back with her boxes and labels. A join gives the first animal the second one's values and behaviour where the first has none ([D-442](../decisions.md#phase-2-requirements-september-to-november-2026)), and undo parts them again. Undo also reverses a behaviour that she marked, and «Deshacer» shows in the band only beside the act that it reverses.

Undo takes the acts back one at a time, the last one first. Each undo or redo changes only what its act changed, one behaviour and one stretch at a time, except that a stretch that comes back brings its behaviour even when she took that behaviour off. A new act empties the list of acts that redo could repeat. The core may give an animal a new identifier when undo or redo starts it again, and the other acts and «Ya no se ve» then follow that identifier. The history lasts while the sequence shows.

The history holds the choices of the answer panel too, so undo reaches what she does to the sequence until she saves her answer ([D-296](../decisions.md#phase-2-requirements-september-to-november-2026), UC-02 V5 step 4). Each of the following is one act:

- a value that she marks or unmarks, on one animal or on all the selected ones;
- «No se ve»;
- a number that she types, or a count that she raises;
- a comment or a doubt, once she keeps its words;
- the camera setup mark;
- one press that accepts proposals, however many values it accepts.

A choice in the panel shows no message in the band, and it drops a message that offers «Deshacer», because that button would now reverse the choice. Ctrl+Z and Ctrl+Y work on the whole screen, and a text field keeps its own undo.

An act that takes an animal's last box also takes the animal out of her answer, since a label always belongs to a box (UC-02 V1.6). Such acts are «Borrar caja» on its only box or on all of them, and «Ya no se ve» on its first frame. The bin of the proposals card removes an animal as «Quitar el animal» does, so undo brings it back ([D-437](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Refinements of the Figma

The following table lists each departure from the frames, with its reason ([D-1117](../decisions.md#how-the-coding-runs)):

| Departure | Reason |
| --- | --- |
| Enter draws a centred box, and the arrows move it. | The frames draw with the pointer only, and each tool must work with the keyboard ([D-1106](../decisions.md#rules-of-the-code)). |
| Each animal's row, in the timeline and in the panel, shows no thumbnail. | No operation gives the crop of an animal, and the media of each frame would load the whole sequence at once. |
| The card of the box has no switch «Rellenar entre las cajas colocadas», which frame 47:696 draws. | PACHA always fills between her box and its neighbours, and no operation takes that choice ([D-436](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| «Salto» stands beside «Velocidad» in the row of the play controls, and the timeline's zoom beside the slider of the position. | The timeline keeps the slider, which the frames lack and the keyboard needs. |
| A span's edges show as handles on its behaviour row. | The frames say «arrastra los bordes» and draw no handle, which leaves nothing to reach with the keyboard. |
| The bar over the box holds no species chip. | The label of the box names the species, and the tab «Etiquetar» changes it. |
| The bar stands below a box that starts in the top fifth of the photo, and inside a box that fills its height. | The frames show only a box with room above it. |
| The card «Caja en este cuadro» says how PACHA fills, with EdgeTAM and the curve. | A screen that shows a result names the method that produced it. |
| The play controls stand in a row of their own above the acts. | The acts wrap to two or three rows below 1440 px. |
| A behaviour segment in amber carries dark words. | White words on the frame's amber reach 3.6 to 1, under the 4.5 to 1 that WCAG 2.2 asks. |
| The rail holds no «X» (difference) tool, and the panel holds no «Conversación» tab. | Their tasks come later. |
| The checkboxes of the timeline are named «Marcar la pista N». | The panel's checkboxes already carry the animal's name, and two controls need two names. |
| The holes that «Ya no se ve» leaves live while the sequence shows. | The core keeps no record of them, only of the removed boxes. |
| A new animal is amber and reads «Animal 3», without the «elige la especie» of frames 47:1524 and 292:39736. | Each box carries its animal's name, so colour tells no animals apart, and the panel asks for the species. |
| A hole shows only on the animal's bar, without the dashed box, the pill and the count of frame 47:1128. | A dashed box is a suggestion that K confirms ([D-432](../decisions.md#phase-2-requirements-september-to-november-2026)), so it would offer a box where the animal is gone. |
| «Unir estos 2 animales» is a plain button without its own band, while frame 292:40690 draws it in amber. | The design system gives amber to one primary action, which here is «Listo, siguiente». |
| The marked stretch shows a line above the ruler, while frame 292:39204 draws a card under the bar. | A card under the bar would cover the next animal's row, and the buttons above name the keys L and Supr. |
| «Mover a…» opens a menu, while frame 292:39736 offers chips under «Enviar el tramo a:». | A menu holds any number of animals in one control and takes the arrow keys. |
| Each row of the timeline counts its boxes, while the frames say «mejor vista: foto 2». | The count says which boxes are hers, and no act on this screen needs the best view. |
| The panel's list of animals holds no eye. | The eye on each row of the timeline hides the animal's boxes. |
| The tab «Pistas y cajas» holds «Quitar el animal». | The frames give Shift + Supr no control for the pointer, and every key needs one. |

## What the core does not give yet

UC-02 asks for four things that the core lacks, so the screen cannot do them:

| Gap | What she sees |
| --- | --- |
| The box commands change no box of the detector (UC-02 V7.3 and V14.3). | The band says that nothing changed. |
| `list_tracks` gives no progress of the following (UC-02 V1.3). | The chip «EdgeTAM sigue a …» never shows with the real core. |
| The detector's boxes bound no fill (row FF10 of [models and datasets](../design/models-and-datasets.md)). | A corrected box of the detector makes the model follow the animal past the detector's other boxes. |
| The core keeps no record of «Ya no se ve» ([D-437](../decisions.md#phase-2-requirements-september-to-november-2026)). | A later box of the same animal makes the model fill the hole. |
