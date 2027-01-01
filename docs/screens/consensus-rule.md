# Consensus rule: see, change and confirm the one rule

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The screen «Regla de consenso» lets a coordinator change the organisation's one consensus rule, see what the change would do and confirm it as a new version ([UC-37](../use-cases/UC-37.md)). The screen opens at `#/regla`, under «Organización», from the sidebar row «Regla de consenso». The page holds the parameters, the effect, the confirmation and every exception of the use case. Where no read of the core gives what a frame draws, the screen leaves it out or says so, by the planner's ruling of 22 December 2026 ([D-1114](../decisions.md#how-the-coding-runs)).

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| consensus rule | The one rule of the organisation that says when a field becomes Final, by a vote weighted by reliability ([D-691](../decisions.md#phase-2-requirements-september-to-november-2026)). Each confirmed change makes a new version. | «Regla vigente · Versión 7». |
| parameter | One number or choice of the rule, with a range and a recommended value. | «Personas de acuerdo, como mínimo», 3 by default. |
| effect | What the change would do to the stored answers, computed before anyone confirms. | «Dejarían de ser Final (1)». |
| sensitive species | A species whose species field needs a stricter vote, and whose stations members other than coordinators see at about 11 km inside PACHA ([D-741](../decisions.md#consensus-and-review), [D-949](../decisions.md#privacy-and-storage)). Every file that leaves PACHA shows every station at about 11 km, sensitive or not ([D-952](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Oso andino (Tremarctos ornatus)». |
| listed species | A species whose threat category is vulnerable or worse, which therefore stays sensitive. | A species with the national category «En peligro». |
| threat category proposal | A category that an expert proposes for a species in the species table, which a coordinator accepts or rejects ([D-946](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Paca de montaña: Vulnerable (Lista nacional)». |
| superseded change | A change confirmed over the same version as another change that reached the cloud store first ([D-698](../decisions.md#phase-2-requirements-september-to-november-2026)). | Two coordinators confirm over version 7, and the change that reaches the cloud first counts. |

## The screen calls the rule's operations, three reads of names and two reads of the answers

The screen is `ConsensusRuleScreen` (`window/src/renderer/screens/consensus-rule/`), and a person without the coordinator's role sees one sentence and the screen calls nothing. The following table lists each operation with the moment of its call:

| Operation | When | Use-case step |
| --- | --- | --- |
| `get_consensus_rule` | At the start, after a confirmation, every 5 seconds until the store stamps it, and when another computer's version arrives first | main.1, main.4, E2, E3 |
| `list_rule_parameters` | With the rule, for each parameter's range and recommended value | main.1, E1 |
| `list_threat_category_proposals` | With the rule, for the experts' proposals | V2, V3 |
| `list_range_violations` | At each change of a parameter | E1 |
| `get_rule_preview` | At «Ver el efecto», after the ranges pass | main.2, E5 |
| `get_rule_feasibility_warning` | With each effect | E4 |
| `update_consensus_rule` | At «Confirmar la regla», with the version the change replaces | main.3, main.4, E2 |
| `reject_threat_category_proposal` | At the dialog's «Rechazar», with the reason | V3 |
| `list_observation_fields`, `get_observation_field` | After the rule, for the names of species and number fields | main.1, V2 |
| `get_species_threat` | For the species that the category editor shows and for each waiting proposal | V2 |
| `get_sequence_view` | For each row of the effect on screen, for the sequence's code and its answers | main.2 |
| `open_field_answers`, `open_sequence_answers` | At «Mostrar las respuestas», then `get_sequence_view` again | main.2 |

«Aceptar» on a proposal calls nothing: it enters the proposal into her values, and `update_consensus_rule` carries it (V2). The core names the signer, the expert who proposes and the person of an assignment by their display names, and a held batch by its code, so the page reads no list of people or batches.

The button «Calibrar con las respuestas de expertos» and the card «Confiabilidad aprendida» belong to the [calibration](calibration.md), which shares this page.

When the screen cannot read the names of the species and the fields, each list that needs a name says why, and the other parameters stay usable. The screen sends back unchanged what she cannot see.

The call that shows the answers depends on her roles. An expert calls `open_field_answers` with every row of the field, which [`FieldView`](../design/annotation.md) names. A coordinator without the expert's role calls `open_sequence_answers`, which closes her own answers ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Each flow of UC-37 ends in a state of the page

The page keeps the four steps of the frames: parameters, effect, confirmation and the new version. The following table lists each state:

| State | What the screen shows | Flow |
| --- | --- | --- |
| Parameters | The rule in force, how it votes and every parameter with its recommended value. A button restores each one. | main.1 |
| Out of range | The broken parameter names its range under its input, and no effect shows. | E1 |
| Effect | The requirements, the rows that would leave or become Final, the held batches and assignments that change, and «Confirmar la regla». | main.2 |
| Warning | A banner names what cannot finish and counts the fields that would wait, and she may still confirm. «Cambiar el valor» goes to «Personas de acuerdo, como mínimo», or for a sensitive species to the one of its two numbers that she changed. | E4 |
| Species that stays sensitive | A chip with a lock explains why it cannot be removed. | E5 |
| Removed species | The effect says that a protected station stays protected, and what the removal ends for new answers. | E5 |
| Another change arrived first | A notice names the version in force, keeps her values and computes the effect again. A refusal of a range at «Confirmar la regla» leads here too, because the core checks the ranges before the version. | E2 |
| Superseded | The screen shows the version in force and says whose change counts and when. The screen offers only to load that version with her own values. | E3 |
| Waiting | A banner says that the change is not yet confirmed, and «Confirmar la regla» and «Mantener la regla vigente» stay off. The page reads again every 5 seconds, or at «Volver a leer». | main.4 |
| Confirmed | The new version, what it replaced and what follows from it, with each replaced value marked in the parameters until she edits again. The core lists the replaced numbers, and the page takes the replaced species and categories from the two versions. | main.4 |
| Withdrawn | «Mantener la regla vigente» puts back the values of the version in force. | V1 |
| Proposals | Each proposal can be accepted, undone or rejected with a reason. Undoing one keeps the other proposals that she accepted for the same species. | V2, V3 |

The core marks a species' categories as sensitive from the list of sensitive species when it stores a version. The page therefore leaves that mark out when it compares her values with the version that reads back.

The page checks the ranges after each change, because the core refuses a confirmation that holds a value out of range. An open upper end of a number field reaches the window as an empty value, which `update_consensus_rule` refuses. The window therefore sends only the number fields that hold both ends. When she changes a field with no upper end, the screen asks for it before she computes the effect. From «Confirmar la regla» until the store stamps the change, the parameters take no edit. The page moves the sent values onto the new version, so an edit made meanwhile would be lost.

The page shows what the core derives and computes no state of a field. Each parameter carries the range that PACHA checks ([D-700](../decisions.md#phase-2-requirements-september-to-november-2026)). The requirements card says how many answers make a field Final and when the experts receive it. The effect lists the held batches that the change touches ([D-690](../decisions.md#phase-2-requirements-september-to-november-2026)), and says that nothing changes until she confirms.

## Refinements of the Figma

The screen follows the frames 793:106668, 793:107601, 795:107171, 795:107553, 795:108533 and 960:182873. The following table lists each difference with its reason ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| The names of the species and number fields come from the two reads of observation fields. A list that needs them says that the part is not built while the core answers 501. | The planner's ruling of 22 December 2026 ([D-1114](../decisions.md#how-the-coding-runs)). |
| The column «Ahora» takes its state from the list that holds the row. The percent of the present answers is left out, and «Valor adelante» names each value with the count of its answers. | No read weighs the answers, and the sequence's view merges a field's animals ([D-1114](../decisions.md#how-the-coding-runs), the planner's ruling of 22 December 2026). |
| Each hidden row carries its own «Mostrar las respuestas», where the frame draws one button for all. | She sees one field at a time ([D-787](../decisions.md#phase-2-requirements-september-to-november-2026), the planner's ruling of 22 December 2026). |
| «Mostrar las respuestas» calls `open_field_answers` for an expert and `open_sequence_answers` otherwise. A field view now names every row of its field. | An expert opens the answers of a field by those rows (the planner's ruling of 22 December 2026, [D-1114](../decisions.md#how-the-coding-runs)). |
| «Rango aceptado de cada grupo» says that the organisation has no species groups yet. | No operation creates or names a group (the planner's ruling of 22 December 2026, [D-1114](../decisions.md#how-the-coding-runs)). |
| A touched narrowed range says «PACHA calculará esta parte en la versión 0.5.0.». The boxes and stations whose list is empty after a change that could touch them keep «PACHA todavía no calcula esta parte.» | The core fills no list of number fields, so «Ninguna» would be false, and the arbiter's ruling of 1 January 2027 gives version 0.5.0 to that range alone ([D-1114](../decisions.md#how-the-coding-runs), reopenable). The core fills the boxes and the stations, whose sentence issue #1004 corrects (the planner's ruling of 22 December 2026, [D-1114](../decisions.md#how-the-coding-runs)). |
| The page leaves out «Siguen igual», the signing key, «Cada computadora recalcula», «Historial de la regla», the model marks and the prototype's marks. | No read gives them (the planner's ruling of 22 December 2026, [D-1114](../decisions.md#how-the-coding-runs)). |
| A category editor adds or changes a species' categories. | The frames lack the control that V2 needs. |
| The individual field uses a switch, and the tolerance of a count is a percent. | Each control matches the type of its parameter. |
| The page names «lista nacional», and the organisation's name comes from the sign-in. | The software names no organisation or country ([D-1082](../decisions.md#repository-release-and-documents)). |
| The near-miss percents and the blank arithmetic are left out. The blank's line still states its condition. | No read gives them. |
| The warning of E4 gives no number or names of active annotators. | The warning of the core counts only the fields that would wait. |
| A species shows its two names and no rank. | `FieldValueView` gives no rank. |
| «Cómo vota la regla» leaves out its worked example. | The example computes a vote, and only the core computes the vote. |
| One parameter sets the starting reliability of an expert and of a specialist, where the frame draws two rows. | The rule holds one value for both roles. |
| No «Recomendado» mark stands beside the flagged field, the two notes of the boxes, the sensitive species and the accepted ranks. | The core gives no recommended value for them. |
| Each number field has inputs for its two ends and its tolerance under the range in force, and a changed input shows «antes» with its old value. | The frames lack the control that main.1 needs, and an amber box alone would carry the change by colour. |
| A change of the sensitive species names the species added and removed, where frame 795:108533 writes both whole lists. | The sentence stays short when many species are sensitive. |
| «La regla en vigor» shows only the new version. It leaves out the frame's part on the wait, which the line under the steps says, and names no sequence that the version reopens. | The frame draws two moments in one card, and no read of the version names those sequences. |
| The waiting banner has «Volver a leer». | She may read at once, without the wait for the next read. |
| The page claims no notice to the other coordinators. | No module sends one yet. |
| A rejection opens a dialog for its reason, the effect shows five rows at a time and «Ver más filas» adds five. | The dialog keeps focus, and each row costs one read. |
| The trail reads «Organización / Ajustes / Regla de consenso», and the stepper drops the code of the use case. | The frames place the screen under «Ajustes», and a use-case code means nothing to her. |

## Tests

The component tests run against a fake core (`ConsensusRule.test.tsx`), and properties check the pure rules of the rule's view (`rule-view.test.ts`). A table of cases checks the words of each failed call (`calls.test.ts`). A story shows each state with a clean scan by axe. The journey (`window/e2e/consensus-rule.spec.ts`) scans each state in light mode and three in dark mode, follows the whole change with the keyboard alone and compares pictures at 1440, 1024 and 640 px. The scenarios of UC-37 check the operations that the screen calls.
