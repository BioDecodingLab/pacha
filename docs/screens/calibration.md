# Calibration: learn each reliability from the experts, then accept or decline

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

A coordinator calibrates the consensus rule from the answers that experts confirmed, reads what was learned and accepts or declines it ([UC-47](../use-cases/UC-47.md)). The calibration has no address of its own: it sits on the page «Regla de consenso» at `#/regla`, where the frame 53:3750 draws it. The screen covers the main flow, the variants V2 and V3 and the exceptions E1 to E7. Where no read of the core gives what a frame draws, the screen leaves it out or names it by the tail of its identifier.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| reliability | The share of correct answers that the rule expects from a person, for one species group or one observation field ([D-723](../decisions.md#phase-2-requirements-september-to-november-2026)). The reliability sets the weight of that person's answers. | «Olga Peña · Mamíferos medianos · 0,91». |
| calibration | A new set of reliabilities learned from the checked answers, which counts once a coordinator accepts it and the cloud store registers it. | «Nueva calibración lista». |
| counted calibration | The one calibration that the rule uses now. Of two that replace the same calibration, the first to reach the cloud store counts ([D-710](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Calibrada el 1 oct por Nora Salcedo». |
| audit | A check by two statistical models that lists each Final field where a model is surer of another value than the rule, above the audit line ([D-739](../decisions.md#phase-2-requirements-september-to-november-2026)). | «MACE ve más probable otro valor (81 %)». |
| MACE | A statistical model that estimates how often each person answers from knowledge and how often at random. | A person who guesses gets a low share. |
| hierarchical Dawid-Skene | A statistical model that estimates how often each person confuses one answer with another. | A person who calls one deer another deer. |
| validation report | A replay of the sequences that experts checked at random, which compares the rule with three other methods. | «Acierto por método» with 412 sequences. |
| Final | A field of a sequence whose consensus rule is met. | A species field on which enough people agree. |
| audit line | How sure a model must be of another value for the audit to list the field, 70 % by default ([D-739](../decisions.md#phase-2-requirements-september-to-november-2026)). | «por encima de la línea de auditoría del 70 %». |
| recall | Of the sequences that are of one species, the share that a method gets right. The report calls it «Aciertos por especie». | The rule finds 97 of 100 sequences of one deer. |
| flagged annotator | An annotator who agrees with the experts more often than chance explains, which only coordinators see ([D-960](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Coinciden con expertos más de lo que explica el azar». |

## The screen adds a button, a card, dialogs and two pages to the rule page

The rule page calls `useCalibrationSection` (`window/src/renderer/screens/calibration/`). The following table lists each operation with the moment of its call:

| Operation | When | Use-case step |
| --- | --- | --- |
| `get_counted_calibration` | With the page, for who calibrated last, and after an acceptance | main.1, E2, E6, E7 |
| `get_people_listing` | With the page, for the names of the people | main.2 |
| `get_calibration_preview` | At «Calibrar con las respuestas de expertos», and again after a refused acceptance | main.1, main.2, E1, E3, E5 |
| `get_consensus_rule` | When the values or the counted change name a newer version than the page shows. Also with the report, for the points of the detector's vote. | V2, E3, E7 |
| `open_field_answers` | Before the values of the audit's fields show | main.2, main.4 |
| `accept_calibration` | At «Aceptar la calibración», with the values she reviewed | main.3 |
| `get_latest_rule_change` | After a refusal for a newer rule, and after an acceptance, before `get_counted_calibration` | E3, E7 |
| `get_calibration_result` | Once her calibration is the counted one | main.4 |
| `decline_calibration` | At «Mantener los valores» | V3 |
| `get_validation_report` | At «Ver el informe de validación» | V2 |

The calibration takes the names of the observation fields and of their values from the rule page, which reads them with `list_observation_fields` and `get_observation_field`. A field or a value that neither read names shows the last four characters of its identifier.

The audit's values stay hidden until `open_field_answers` succeeds. A field whose values she saw never reaches her review batches or random checks ([D-782](../decisions.md#phase-2-requirements-september-to-november-2026)). The saved page says so only to a coordinator who is also an expert or a specialist, and only once that record stands.

A newer version moves the rule page onto it, with her unsigned edits, so that the audit line is that of the version that computed the values. The page does not move while a change that she signed waits for the cloud store. The report names no version, so the page reads the rule in force each time the report opens.

PACHA handles records in arrival order ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). The page therefore reads the latest change of the rule before the counted calibration, so a newer version never shows without the calibration that beat it.

## Each flow of UC-47 ends in a state of the screen

The following table lists each state:

| State | What the screen shows | Flow |
| --- | --- | --- |
| Card | Who calibrated last and when, or that each role's starting value rules. Before she calibrates, it shows no figures. | main.1 |
| Computing | «Calculando la calibración…», with the header button busy. | main.1 |
| Ready | A dialog with each value that would change, the number of fields that would move and the audit. The card holds every value, the flagged annotators, each model's precision by category and each field that would move, with its sureness beside what the rule asks. | main.2 |
| At the bound | A value that the rule holds at the limit of its role's range carries «en el tope», such as 0,995 for an expert ([D-708](../decisions.md#phase-2-requirements-september-to-november-2026)). | E4 |
| Saved | A page with the fields judged again and the disagreements that go to the review queue. «Entendido» returns to the rule page. | main.3, main.4 |
| Waiting | A notice says that the cloud has not registered her calibration, or that PACHA could not read whether it counts. The page asks again every 5 seconds, and «Leer otra vez» asks at once. | main.4 |
| Declined | A notice says that nothing was saved, and that the audit's disagreements still go to the review queue. | V3 |
| Report | The page «Informe de validación» replaces the rule page, and «Volver» returns to the link that she used. | V2 |
| Nothing to learn | A dialog says that no expert has confirmed an answer, and the values stay. | E1 |
| Another counted | A dialog names whose calibration counted, and «Revisar los valores» computes again. | E2 |
| Rule changed | The dialog names who saved the new version and shows the values computed with it. | E3 |
| Answers changed | The dialog says what arrived since the first values of the review were computed, and shows the new ones. | E5 |
| Another arrived | A dialog names whose calibration arrived before she accepted, and nothing of hers is saved. | E6 |
| Newer rule first | A dialog says that her calibration does not count, and which calibration judges the fields now ([D-710](../decisions.md#phase-2-requirements-september-to-november-2026)). | E7 |
| Failure | The dialog stays open with the reason. Accepting speaks of the calibration and declining of the audit and the flags; without the cloud, both say that nothing was saved ([D-594](../decisions.md#phase-2-requirements-september-to-november-2026)). | main.3, V3 |

A dialog that she closes leaves the values on the card, and «Decidir sobre esta calibración» opens it again. When the core stops answering during an acceptance or a decline, the dialog says that PACHA could not confirm what it saved.

## The report gives every figure of the four methods

The report shows the figures that `get_validation_report` returns for the rule, plain majority, MACE and the hierarchical Dawid-Skene model ([D-724](../decisions.md#phase-2-requirements-september-to-november-2026), [D-740](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table lists them:

| Figure | Form |
| --- | --- |
| Accuracy | The whole period, and month by month, each with its 95 % interval |
| Missed animals, answers per Final field, accuracy of what a method holds sure at 95 % | One row per method |
| Recall of each species | One row per method under each species, with its interval |
| Experts' confirmations of accepted proposals and of chosen species | A sentence each with its interval, or a sentence that says there is none |
| Each expert's agreement | The count and the share with its interval, or that no experts have been compared |

Before any sequence is checked at random, the report says so and shows no empty figure.

## Refinements of the Figma

The screen follows the frames 53:3750, 61:6283 and 895:120416, the report 895:119685 and the frames of the variants and exceptions. The following table lists each difference with its reason ([D-1117](../decisions.md#how-the-coding-runs)):

| Refinement | Reason |
| --- | --- |
| The card shows values only once she calibrates, with one line of introduction before. | No read gives the values of the counted calibration. |
| Each row gives her record and her two scores as shares, where the frame gives counts such as «9 de 10 bien». | The preview carries shares and no counts. |
| The note under «en el tope» names the value that holds, without what a higher one would weigh. | The preview gives no value beyond the bound. |
| The dialog leaves out the number of confirmed fields. | The preview gives no count. |
| Each value names its species group or field. | A person has one value for each, so a name alone would be ambiguous. |
| «la calibración anterior» stands where a frame names a calibration by a code. | Calibrations have no code. |
| The dialog of E2 offers «Revisar los valores», where the frame offers a return to step 2. | The screen has no numbered steps of its own, and the values must be computed again. |
| The dialog of E3 names who, which version and when, without what changed. | `get_latest_rule_change` gives only those three. |
| A field of a sequence reads «Campo de una secuencia (0141)» and a model «Modelo 0121», each with the last four characters of its identifier. | No read gives a coordinator the sequence, the field's name or the model's name. |
| The card adds the flagged annotators, the drawing weights, each model's precision by category, the fields that would move and the audit. | The use case asks for them (main.2, [D-835](../decisions.md#phase-2-requirements-september-to-november-2026), [D-960](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A weight of 10 or more reads whole, and a smaller one with a decimal. | A weight is 1 ÷ the average miss ([D-709](../decisions.md#phase-2-requirements-september-to-november-2026)), so more decimals read as thousands. |
| The audit's sentence gives the surest model and its share, without what the rule decided or the other model's share. | `AuditFinding` carries neither. |
| The saved page names no expert who receives the disagreements and no author who is told. | `get_calibration_result` gives neither. |
| The dialog of E6 names when the other calibration was saved, without when it arrived. | `get_counted_calibration` gives no arrival time. |
| The report gives the figures of the table above in tables, in place of the frame's sentences on missed animals, sureness and months. | The use case asks for them for each method and month (V2). |
| The experts' subtitle gives no number of sequences. | The report carries none for the experts' check. |
| The rule page keeps its own column widths, with the card above «Cómo vota la regla». | The page holds the parameters of UC-37 in its wide column. |
| The notice of V3 stays on the rule page until «Entendido». | The frame draws no screen after the notice. |

## What the design leaves open

The following points need a read that no operation gives yet:

- the sequence and the field name of a field of a sequence, and the name of a model;
- the values of the counted calibration, and the number of confirmed fields;
- the value that the rule decided on an audited field, which UC-47 main.2 puts in its sentence ([D-716](../decisions.md#phase-2-requirements-september-to-november-2026));
- the counts behind each score, and the names of the people who receive the disagreements or are told.

## Tests

The component tests run the flows against a fake core (`Calibration.test.tsx`), and unit tests check the pure rules (`calibration-view.test.ts`). A story shows each state with a clean scan by axe. The journey (`window/e2e/calibration.spec.ts`) scans each state in light mode and three in dark mode, follows the main flow with the keyboard alone and compares pictures at 1440, 1024 and 640 px. The scenarios of UC-47 check the operations that the screen calls.
