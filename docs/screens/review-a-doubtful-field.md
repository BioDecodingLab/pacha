# Review a doubtful field: blind answer, then the earlier answers

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The review screen shows an expert the doubtful field that waits for her, answers hidden, and then shows what her answer did. She sees the sequence on the canvas of the annotation screen, why the field is in her queue and what would make it Final, with the value unnamed ([D-735](../decisions.md#phase-2-requirements-september-to-november-2026), [D-746](../decisions.md#phase-2-requirements-september-to-november-2026)). She chooses a value, with a comment if she wishes, and the screen checks it against the consistency rules and saves it. The earlier answers, the model's proposals, the flag's doubt and the conversation then appear, and her answer is locked ([D-737](../decisions.md#phase-2-requirements-september-to-november-2026)).

After her answer, the card «Qué hizo tu respuesta» names the consensus rule in plain words: the value ahead with its points, its lead over the next value, the lead that the rule asks and the answers still needed. She can set a field aside, move to the field before or after, go back to her answers, and end her batch when none is left (UC-16 main flow, V5, V6, V11 and E5). When no field waits, an expert sees the review batches on offer and takes one ([take a batch](take-a-batch.md), UC-01 V1). She can also [escalate the field](escalate-a-field.md).

The screen also gives the other kinds of answer of [UC-16](../use-cases/UC-16.md). She fixes boxes or marks a person before she answers (V1 and V8), and answers each doubt of one sequence (V4 and V10). An unknown or a coarser rank says what it did (V2 and V3). A locked answer offers a comment or the escalation (V12), a field whose answers she showed follows its own rule (E9), and the blank sweep belongs to another task.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| doubtful field | A field of a sequence that waits in the review queue for an expert's answer. | The species of a night sequence that an annotator flagged. |
| blind | The state of a field before she answers: the doubt, the proposals, the earlier answers and the conversation stay hidden ([D-735](../decisions.md#phase-2-requirements-september-to-november-2026)). | The card lists why the field is here and what it needs, and nothing else. |
| reveal | What the core shows once her answer is saved: the earlier answers, the proposals, the conversation and the outcome. | `get_answered_field` answers only after her `record_answer`. |
| answers still needed | The mixes of answers that would make the field Final, each as a number of annotators and of experts or specialists. | One expert and one annotator, or two experts. |
| consensus rule | The rule that turns the current answers on a field into its state: it adds the points of each answer and decides when one value leads by enough. | An expert's answer counts 3.48 points and an annotator's 1.39. |
| lead | The points of the value ahead minus those of the next value. The rule makes the field Final when the lead reaches the lead that it asks. | Margay leads by 2.09 points against the 2.94 that the rule asks. |
| locked answer | Her answer on a field once she has seen the earlier ones; she can comment or escalate but not change it ([D-737](../decisions.md#phase-2-requirements-september-to-november-2026)). | After the reveal, the list of values leaves and «Respuesta bloqueada» stays. |
| marked not blind | The mark of an answer that she gives after she showed the field's answers as coordinator ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026)). The calibration does not learn from it. | «no a ciegas» beside the field. |
| track | The boxes of one animal, person or vehicle across the photos of a sequence. | «Animal 1». |
| set aside | To leave a field for the end of her batch and keep her unsaved choice. | «Luego» on the 12th of 62 fields. |
| review batch | The batch of doubtful fields that an expert answers; its assignment becomes Complete when she ends it ([D-448](../decisions.md#phase-2-requirements-september-to-november-2026)). | Batch MPC25-1003-5b02 of 62 fields. |

## Route and how the screen opens

The row «Revisar» of the sidebar, in the group «Mi trabajo», opens `#/revisar`. `ReviewScreen` takes the person and her roles from the sign-in and first gives `ReviewDoubtfulField` no assignment. The core then chooses her first field from all her review work: escalated fields first, then the least certain (UC-16 step 1). A window with no person shows «Falta saber quién eres».

The first read decides what the row shows:

| The first read gives | What the row shows |
| --- | --- |
| A field of her review batch, or a field escalated to her by name | The review canvas, and no offer. |
| No field, to an expert | The review batches on offer under «Elige tu próximo lote de revisión» (UC-01 V1). |
| No field, to any other role | «No tienes dudas por responder.», since only the expert role takes a review batch ([D-413](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A failure | Its cause with «Volver a intentarlo», and no offer. |

«Empezar a revisar» on the page of a taken batch opens the canvas on the new assignment. She may hold a review batch that has no field left for her: the dialog of UC-01 E1 then names it, and «Ir a mi lote» opens the canvas, which asks whether she ends the batch (UC-16 V6). Closing the card of an ended batch starts the row again, so the offers show when no field waits. When the control that she used leaves with its screen, the screen that follows takes the focus ([D-1106](../decisions.md#rules-of-the-code)).

The assignment of a field of a batch carries the rest of the session, and the batch's code comes from `get_assignment`. A field that an expert escalated to her belongs to no batch, so it gives the session no assignment. The next read then covers all her work again, and the offers show when nothing is left.

The canvas is the one of the annotation screen, moved to `Canvas.tsx` and given a slot at the end of its header, where the review puts the pager «‹ Duda 7 de 62 ›». The other screen draws the canvas as before.

The screen hands the top bar its levels through `useScreenBar`: the first crumb «Revisar», then «Lote MPC25-1003-5b02» and «Revisión · 12 de 62 dudas», the 20 paws and «59 dudas por responder», then «Atajos». Frame 50:1784 draws «Anotar» as its first crumb and «50 dudas por responder», and the refinements below give the reason for both. Below 1440 px the paws leave, so the crumbs read whole from 1024 px.

## Operations and states

The screen calls the following operations of the local API, with the inputs that the contracts name:

| Operation | When | What the screen does with the answer |
| --- | --- | --- |
| `get_next_doubtful_field` | At the start, at «Volver a intentarlo» and when she moves on after an answer or a set-aside | Shows the first field of the sequence, or nothing when none is left. The core refuses a closed assignment with 409, which the screen words. |
| `get_adjacent_doubtful_field` | At the arrows of the pager, also on the field she went back to | Shows the field before or after, answered fields included ([UC-16 V11](../use-cases/UC-16.md)). |
| `get_observation_field` | Once for each field that shows | Names the field and its values, since the queries of the review carry identifiers only. A failed read shows its cause and a retry. |
| `list_broken_consistency_rules` | At «Listo, siguiente», before the save | An error blocks the save with a band that names the rule and the field, and a warning opens the second look ([UC-16 E5](../use-cases/UC-16.md)). |
| `record_answer` | After the check passes, and after she keeps an answer in the second look | Saves the value, the count or the unknown, with her comment and the boxes that she changed or drew. A refusal keeps her choice and names its cause. |
| `get_answered_field` | After the save, for a field she reaches with the pager, and when she goes back to her answers | Reveals the earlier answers, the proposals, the conversation and the outcome. |
| `get_field_outcome` | When the read above fails after a save | Shows the outcome alone with a note that the earlier answers could not be read. |
| `set_aside_field` | At «Luego» | Keeps her unsaved choice and boxes with the core and shows the next field ([UC-16 V5](../use-cases/UC-16.md)). |
| `get_review_progress` | With each field, and when the question of the end opens | Gives the fields left for the top bar and her two counts. |
| `get_assignment` | With each assignment, and after the end | Gives the batch's code and tells whether the assignment is open or Complete. |
| `end_batch` | At «Terminar el lote» | Ends the batch. A refusal keeps the question open and names its cause. |
| `get_answer_lock` | Once her answer shows | Words why the answer is locked, and offers the comment and the escalation that the core allows. A failed read shows its cause and a retry. |
| `get_people_and_vehicles` | After her answer, once no doubt of the sequence waits for her | Counts the people and vehicles of the sequence and the media that are not public. A sequence with neither shows no card. |

The offers call the operations of [take a batch](take-a-batch.md). The screen has the following states:

| State | What the screen shows |
| --- | --- |
| Reading | «Buscando tu próxima duda…» in place of the canvas. |
| Blind | The canvas, and in the panel «Por qué llegó aquí», «Campo con duda: …» and «Tu respuesta como experta». The tab «Conversación» is disabled. |
| Drawing | The card «Tus cajas» with what the new box shows, and the count of unsaved boxes with «Quitar mis cajas». |
| Several doubts | The card «Dudas de esta secuencia», one row for each doubt with who flagged it and whether she answered it. The card also shows for one doubt about one animal of several. |
| Shown, only active expert | A warning that she showed this field's answers, and the mark «no a ciegas». |
| Shown, for another expert | A warning that another expert answers this field, because she saw its answers as coordinator, and no answer card. The footer button moves on. |
| Saving | The footer button busy, and no box tool. The second click of a double click is ignored. |
| Blocked or failed | A band at the foot of the stage when a rule at the level Error breaks, or a line above the footer when a call failed. Nothing saved. |
| Second look | The dialog «Mira otra vez la cuenta», or «Mira otra vez tu respuesta» for a warning that names no count. |
| Revealed | The cards that [the reveal](#blind-answer-then-the-reveal) lists. The tab «Conversación» turns on beside «Etiquetar», and it links to [the conversation of the sequence](conversation.md). |
| Nothing left in the batch | The question «¿Quieres terminar el lote de revisión?» with her two counts, then «Tu asignación de revisión quedó Completada» with a button «Cerrar». After it closes, the row starts again. |
| No field and no batch | For an expert, the review batches on offer; for another role, «No tienes dudas por responder.». |

## Blind answer, then the reveal

Before she answers, the panel gives only the reasons of the field and what it needs. «Por qué llegó aquí» writes one line for each reason, and a flag names the person who set it ([D-749](../decisions.md#phase-2-requirements-september-to-november-2026)). The card of the field says how many more agreeing answers make it Final and from whom, as «Con 2 respuestas más que coincidan, el campo queda Final: una de experta o especialista y una de anotadora, o dos de expertas o especialistas. El valor no se nombra.». A random check or a sensitive species that is already Final says so instead.

Her answer is a value of a species or list field, a whole number for a number field, or «Tampoco sé», which counts as an unknown vote ([UC-16 V2](../use-cases/UC-16.md)). «Tampoco sé» takes the place of a chosen value or number and empties the number box. The core derives the rank from the value, so the answer names none. «Añadir un comentario», at the foot of the answer card, opens a box whose words travel with the answer ([D-280](../decisions.md#phase-2-requirements-september-to-november-2026)). «Listo, siguiente» with nothing chosen names the missing field and saves nothing. A rule at the level Error, such as a count of zero, shows the band «Tu respuesta rompe la regla «un animal con cuenta cero» en «Cuántos»: la cuenta no puede ser cero. Todavía no se guardó nada.» and saves nothing ([UC-16 E5](../use-cases/UC-16.md)).

A species field draws one search box, as frame 50:1784 does. With no choice it lists under the box the values marked shown first, or the first 30 when none is marked, and typing narrows them. Once she chooses, the box holds her choice under a 2 px amber line. The rows stay while the focus is in the box, a row or «Tampoco sé», so the arrow keys can browse them. They leave when the focus moves elsewhere in the window, and a switch to another window keeps them. Only the box and the rows bring them back, so «Tampoco sé» never moves under the pointer.

After a pick, the rows stay as her words found them until she types again, presses «Tampoco sé» or moves the focus elsewhere. After either of the last two acts, the rows start again from the first values. Her first key replaces the words of her choice. Typing in the box drops what she had chosen, «Tampoco sé» included, so «Listo, siguiente» saves nothing until she chooses again.

A list field has no search box, and its rows are its only control. It lists every value, those marked shown first ahead of the others ([UC-43 V4](../use-cases/UC-43.md)).

Once the answer is saved, the panel shows the following cards, in this order:

- **Saved note.** «Tu respuesta quedó guardada: …», her comment, and what follows from an unknown or a coarser rank. Her own unknown reads «No sé».
- **Reopened note.** The note shows when her answer took a Final field back to Open ([UC-16 V10](../use-cases/UC-16.md)).
- **Her locked answer.** The value, the mark «no a ciegas» when her answer carries it, and why she cannot change it, with the acts that the core allows. A specialist who gets no names sees the lock note under the saved note.
- **Reasons.** The same lines, where the flag now quotes the doubt in its author's words.
- **Earlier answers.** One row for each person and each model. A flagged answer is marked «duda», a counted one «voto» and one that the rule does not count «sin voto»; a proposal is marked «propuesta», and «sin probar» when the model was never tested ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)).
- **What her answer did.** The rule in plain words, the value ahead with its points, the lead against the lead that the rule asks, and the answers still needed. The card adds that the field was Final when she answered, that it stays in the queue, or that it waits for another expert.
- **People and vehicles.** The card shows only when the sequence holds a person or a vehicle, or media that are not public ([UC-16 V8](../use-cases/UC-16.md)).

The footer button keeps its label and moves on. A double click saves once and does not skip the reveal, since the second click of it is ignored.

## The kinds of answer

Each flow below offers the acts that its steps name in the use case, and no other act:

| Flow of UC-16 | What she does | What the screen does |
| --- | --- | --- |
| V1 | Fixes the boxes before she answers | «Dibujar caja» (N) and «Seleccionar» (V) work on the detector's boxes and her own, since a box that a person placed stays hidden with that person's answer ([D-735](../decisions.md#phase-2-requirements-september-to-november-2026)). Her boxes travel with `record_answer` or `set_aside_field`, and a box of another animal takes no change. |
| V2 | Cannot name the animal | The saved note says that «No sé» counts as a vote. The note adds whether the field stays Open, became Final as unknown or waits in «necesita otro experto o un especialista». |
| V3 | Names a coarser rank | The note names the rank at which the answer counts, and who may still answer. |
| V4 | Meets several doubtful fields | The card lists each doubt, and the panel answers one at a time. The footer button goes to the next unanswered doubt that takes an answer, and then to the next sequence. |
| V8 | Sees a person or a vehicle | She picks «Una persona» or «Un vehículo» for the new box. PACHA does not publish the photo that the box marks ([D-352](../decisions.md#privacy-and-storage)). |
| V10 | Answers another doubt of the sequence | The doubt shows blind to its earlier answers. A Final field that her answer reopens says so, and who is told ([D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| V12 | Wants to change a saved answer | A note says why the answer is locked and offers «Añadir un comentario», a link to [the conversation](conversation.md). The escalation shows while the field is not Final ([D-737](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| E9 | Showed the field's answers as coordinator | The field that the core offers her takes her answer, marked «no a ciegas», also when the arrows bring it back. Before any such offer, a shown field that she reaches with the arrows takes none ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026)). |

A sequence with several animals or several doubts follows four more rules:

- The card «Dudas de esta secuencia» names the animal of each doubt, also of a single doubt, so she knows which animal the field asks about ([UC-16 V4](../use-cases/UC-16.md)).
- A box that a person placed on an animal stays hidden while a doubt about that animal, or about no single animal, waits for her ([D-735](../decisions.md#phase-2-requirements-september-to-november-2026)).
- The count of people and vehicles waits until no doubt of the sequence waits for her, since it takes in what others answered on a track ([D-735](../decisions.md#phase-2-requirements-september-to-november-2026)).
- «Revisar mis respuestas» reads the reveal of each doubt of the sequence, so a doubt that she answered shows as answered. A doubt without a reveal, such as one that she escalated, has left her work ([UC-16 V13](../use-cases/UC-16.md)). The list and the footer leave that doubt out, while its placed boxes and the count of people stay hidden ([D-735](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Setting a field aside, moving between fields and ending the batch

«Luego» calls `set_aside_field` with her unsaved choice and asks for the next field. The core puts the set-aside field last in her batch. A refused call keeps her on the field and says why.

The arrows of the pager call `get_adjacent_doubtful_field`. The field she left keeps waiting, and a neighbour that she already answered shows with the reveal. The arrows are off at the first and the last place.

When no field is left, the screen asks «¿Quieres terminar el lote de revisión?» with her answered and escalated counts. «Revisar mis respuestas» and Escape take her back to the last answered field that she saw in this visit, with her answer, the reveal and the pager ([UC-16 V6](../use-cases/UC-16.md)). A field that she answered earlier counts once she reaches it with the arrows, since it opens with its reveal. When she saw no answered field in this visit, it closes the question and leaves a button that asks again.

«Terminar el lote» calls `end_batch` once and reads the assignment: only a Complete assignment writes «Tu asignación de revisión quedó Completada», and any other state writes «Terminaste tu lote de revisión». Without the cloud store the end is refused and the assignment stays open ([D-370](../decisions.md#records-and-trust)). «Cerrar» on the card of the ended batch leaves the dialog, so the keyboard is never trapped ([D-1106](../decisions.md#rules-of-the-code)), and the row starts again.

## Refinements of the Figma

The following refinements keep the design system, and Claude reconciles the Figma with them at the end ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| The panel holds the tabs «Etiquetar» and «Conversación», the second disabled until she answers, as frame 50:1784 draws it; «Pistas y cajas» stays out. | The conversation shows only after her answer ([D-735](../decisions.md#phase-2-requirements-september-to-november-2026)). The tab of tracks needs commands that PACHA gives to annotators only, so the segmented control shows two options, the disabled one at 40% opacity. |
| The box tools work on photos only, and the frames' undo buttons stay out. | A box of `record_answer` names a photo and no instant of a video. Undo needs the commands of tracks, so «Quitar mis cajas» drops her unsaved boxes. |
| The card «Tus cajas» stands above the answer card, and only while she draws or holds unsaved boxes. | She sees what the new box shows before she draws it. A card that always showed would push the answer down for a flow that few fields need. |
| The cards «Dudas de esta secuencia» and «Personas y vehículos» keep the look of the panel's cards, and the first also shows for one doubt of several animals. | UC-16 V4 and V8 ask for both, and the panel answers one field at a time. The photo alone does not say which animal a single doubt asks about. |
| Her comment is a button at the foot of the answer card that opens a box, with no preview. | UC-16 V1 and V2 let her comment with her answer ([D-280](../decisions.md#phase-2-requirements-september-to-november-2026)), and frame 50:1784 draws no control. The core gives the preview of a comment to annotators only. |
| After her answer, her locked answer stands under the saved note, as frame 928:139659 sets it, and frame 235:16388 puts it last. | She sees at once why she cannot change her answer. |
| The warning of a field for another expert adds «Viste las respuestas de este campo como coordinadora.» to the words of frame 929:145482. | [UC-16 E9](../use-cases/UC-16.md) step 1 gives that reason, and without it she does not learn why the answer card is missing. |
| The note of a reopened field names nobody. | `get_field_outcome` gives no list of the people whom PACHA tells. |
| The frames' notes about the prototype stay out. | Those notes describe the prototype and no state of the screen. |
| A species field lists values under the search box while she has no choice or browses them. A list field always lists every value. | Frame 50:1784 draws only the state with a choice, and she needs the values to make one. The list is the one of the annotation screen. |
| The search box that holds her choice draws its 2 px line in «Marca/ámbar ícono», and a ring in «Neutros/tinta» surrounds it while it holds the focus. | Frame 50:1784 draws «Marca/ámbar», which reaches 2.2:1 on white, under the 3:1 that a control's border needs, and the focus line of a field is already that 2 px amber line ([D-1106](../decisions.md#rules-of-the-code)). The box of her saved answer is no control and keeps the frame's amber. |
| The band of a rule at the level Error names the rule and the field. | No frame draws it. UC-16 E5 step 1 asks the system to name both, and the wording follows the core's rule `COUNT_OF_ZERO`. |
| The footer holds «Listo, siguiente», «Luego» and, while she is in a batch, «Devolver el lote»; «Duda» and «No hay animal» stay out. | UC-16 gives an expert no flag, and its blank answer belongs to the blank sweep. An expert hands back a review batch through [the hand-back](hand-back-a-batch.md) ([D-484](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| «Añadir un comentario» is a link to [the conversation of the sequence](conversation.md). | The comment is UC-45, and the conversation screen writes it. [Escalating](escalate-a-field.md) has its own page. |
| «Por qué llegó aquí» and the field card leave out «hace 3 días» and «hace 2 días». | `DoubtfulField` carries no time for the flag. |
| The model's row reads «Modelo» in place of «Modelo SpeciesNet v4». | The review gives the model as an identifier, and no read in the screen's scope names it. |
| The line above the stage leaves out «de noche». | The media of a sequence under review carry no day or night. |
| The card «Qué hizo tu respuesta» is new. | CODING_RULES section 3 asks every result to name its method, and the frame gives the state only in the subtitle of «Respuestas anteriores». |
| The notes take the tokens «Estados/información» and «Estados/éxito» in place of the frame's own blue and green. | The design system keeps one palette, and the ink of both reaches 4.5:1 in both modes ([D-1106](../decisions.md#rules-of-the-code)). |
| The second look drops the species of the count that frame 926:137802 names. | `list_broken_consistency_rules` and the sequence under review give no species for the animal. |
| The card «Tu asignación de revisión quedó Completada» holds «Cerrar», and «Volver al inicio» only when the screen has a way home. | The link to the [home](home.md) waits for task W3-LINKS (#578), and a modal dialog without a control traps the keyboard (WCAG 2.2, criterion 2.1.2, [D-1106](../decisions.md#rules-of-the-code)). «Volver al inicio» shows once `ReviewDoubtfulField` receives `onHome`. |
| Below 1440 px the 20 paws leave the top bar. | The three crumbs, the paws and the line «59 dudas por responder» need about 940 px, and the bar has 896 px at 1024 px. The frames draw no medium layout ([D-402](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The first crumb reads «Revisar». | The sidebar row has that name, and the crumbs repeat it. |
| The line reads «59 dudas por responder»: the fields of the batch minus those she answered and escalated, the one on screen included. The frame's «50 dudas por responder» is the 62 fields minus her place, 12. | A field that she set aside or passed with the arrows still waits for her, so a count by place would drop it. `get_review_progress` gives the two counts that the screen subtracts. |

## Points the design leaves open

The planner decides each point ([D-1114](../decisions.md#how-the-coding-runs)), and until then the screen handles it as follows:

| Point | What the screen does |
| --- | --- |
| The issue lists no `end_batch` and no `get_assignment`, yet UC-16 V6 calls both. | The screen calls them as the annotation screen does. |
| `get_observation_field` admits experts and coordinators only, so a specialist ([UC-16 V9](../use-cases/UC-16.md)) gets no names. | The screen says so, and she can answer «Tampoco sé» or [give the field back](escalate-a-field.md). |
| `get_next_doubtful_field` gives back her unsaved work in `kept_work`, and `keep_partial_work` keeps it after each change ([the core's rules](../design/annotation.md#how-pacha-keeps-the-work-that-a-reviewer-has-not-saved)). | The screen calls neither yet: in the same visit a field she set aside keeps her boxes and returns with no choice and no comment, and a later visit restores nothing. The task that builds [UC-16 E3](../use-cases/UC-16.md) on the screen does both, but it cannot bring her comment back, since `UnsavedWork` has no field for one. |
| An animal that only a person boxed has no detector's box ([UC-16](../use-cases/UC-16.md) step 2). | The photo shows no box of it before her answer, since the person's box is part of a hidden answer ([D-735](../decisions.md#phase-2-requirements-september-to-november-2026)). In a sequence with several animals, the card «Dudas de esta secuencia» still names it. |
| A shown field that she reaches with the arrows before the core offered her any such field ([UC-16 E9](../use-cases/UC-16.md)). | The field takes no answer, although she may be the only active expert. No read tells the screen whether another expert is active. |
| No read open to an expert lists the fields of a sequence that are not doubtful ([UC-16 V10](../use-cases/UC-16.md)). | She answers another field of the sequence only when it is doubtful. |
| `record_answer` keeps a box of a person on her answer and creates no track ([UC-16 V8](../use-cases/UC-16.md)). | PACHA marks the photo not public, and `get_people_and_vehicles` counts no person that only her box shows. |
| `DoubtfulField` carries no mark of her own answer. The contract of `get_answered_field` makes the caller assure that she saved an answer on the field. | For a field reached with the arrows, any failed read shows the field blind, and `record_answer` then refuses a second answer with `AnswerLocked`, so no data is lost. A mark of her answer on `DoubtfulField` would remove the guess. |
| No read names her last answered field when she opens a batch that she answered in an earlier visit. | «Revisar mis respuestas» goes back only to an answered field that she saw in this visit. Without one, the screen shows the plain state. |
| A field that takes several values, such as «Qué hace»: in [UC-43](../use-cases/UC-43.md) «one answer takes one value or several». | The `Answer` of `record_answer` holds one `value`, so the screen offers one. |
| An individual field ([UC-48](../use-cases/UC-48.md)). | The screen says that the field is answered when she identifies an individual. |
| The proposals carry no detector threshold today. | The row leaves «umbral del detector» out when the core gives none. |
| `local_media_only` for a computer whose store is unreachable ([UC-16 E4](../use-cases/UC-16.md)). | The screen always asks for fields with the cloud store in reach. |
| A field escalated to her while she works on a batch, though [UC-16](../use-cases/UC-16.md) step 1 puts escalated fields first. | The next read names the batch, so the field waits until she ends the batch or leaves the row «Revisar». When she returns to the row, the first read covers all her review work. |
