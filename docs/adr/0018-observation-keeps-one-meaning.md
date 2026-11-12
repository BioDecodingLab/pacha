<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0018: Keep one meaning for the word observation

## Overview

This record fixes one meaning for the word observation inside PACHA and leaves Camtrap DP's wider meaning to the export. [D-1054](../decisions.md#the-model-and-how-it-is-reviewed) decides it, with Learning Domain-Driven Design as the reason.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Cnn of the conceptual model: a concept, such as C38 for NotPublicMark.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| observation | One classification: what was seen, by whom or by what, when, with what certainty: a person's answer or a model's proposal (glossary, [D-1054](../decisions.md#the-model-and-how-it-is-reviewed)). | An annotator's answer on the species of a sequence is one observation. |
| answer | What one person records for one observation field of a sequence: a value, not visible, or unknown. | An annotator answers "tapir" for the species field. |
| proposal | An observation that a model made and that no person has yet confirmed ([D-1053](../decisions.md#the-model-and-how-it-is-reviewed)). | A model proposes a species that a person later confirms. |
| field of a sequence | One question that a batch asks about a sequence, such as its species or its count, whose answers the consensus rule turns into its state. | The species and the count are two fields of one sequence. |
| Camtrap DP | The published data standard for camera-trap data, which PACHA's export writes ([D-083](../decisions.md#phase-11-the-business-model-august-to-september-2026), [D-084](../decisions.md#phase-11-the-business-model-august-to-september-2026)). | The export writes observations in Camtrap DP's sense. |
| published language | A public format that consumers read without knowing the model behind it (Learning Domain-Driven Design, Ch. 4). | Camtrap DP is the published language of the export. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it.

## Context

Camtrap DP uses the word observation for the record that PACHA derives from all the answers to a field. PACHA's model and glossary use the word for one classification. The two meanings clash.

## Decision

The word observation keeps one meaning in PACHA: one classification of one observation field of a sequence, a person's answer or a model's proposal (the concept Observation, C10). The values that every computer derives from the answers keep their name, the values of a field of a sequence. Camtrap DP's word observation for them appears only at the export, where the published language translates them ([D-083](../decisions.md#phase-11-the-business-model-august-to-september-2026), [D-084](../decisions.md#phase-11-the-business-model-august-to-september-2026)).

## Consequences

Nothing in the model, the operations catalog or the use cases is renamed. The glossary row of observation and the concept Observation now say where Camtrap DP's word applies. Renaming Observation, its two kinds and every citation in the catalog would cost more than it explains, against the rule H of the attribute review ([D-1053](../decisions.md#the-model-and-how-it-is-reviewed)). Learning Domain-Driven Design keeps one meaning per term inside a context and lets a published language keep its own words at the boundary.

## Governance

The glossary holds the one meaning, and the export is the only place that translates it. The project lead may reopen the decision.

## Notes

[D-587](../decisions.md#records-and-trust) stays as written: its "observations" are the values of a field of a sequence.
