<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0035: Queue a training run until the training pack arrives

## Overview

This record says what happens when a person starts a training run on a computer without the training pack: the run is Queued, the pack downloads as background work, and the run starts by itself once the pack's signature checks. [D-1096](../decisions.md#design-points-fixed-before-the-code) sets it on top of S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).
- QA-n: a quality attribute of the ASR workbook.
- UC-nn: a use case. Vn is one of its variants, and En is one of its exceptions.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| training pack | The optional package that carries PyTorch, checked by its signature, to the computers that train (S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A laptop that only annotates never downloads it. |
| training run | One attempt to train a model on a dataset version with one configuration (glossary). | UC-29 starts one. |
| Queued | A state of a run: started while the hardware is busy, or on a computer without the training pack; the run waits in the queue of heavy tasks and starts by itself (glossary). | A run waits Queued for the pack. |
| evaluation | One record of how a model does on the organisation's own cameras (glossary). | An evaluation that trains is UC-32. |
| background work | The long operations PACHA runs on a person's computer while the person does something else (glossary). | The download of the pack is background work. |
| signature | The proof of authorship of a file, which PACHA checks (glossary); S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) checks the training pack by it. | The pack's signature must check before the run starts. |

## Status

Accepted. The project lead made this decision, option 2 of the sixth design point of Phase 5, as recommended.

## Context

S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) says the installer carries ONNX Runtime only, and PyTorch comes as an optional training pack. A person can still start a training run (UC-29) or an evaluation that trains (UC-32) on a computer without the pack.

## Decision

Starting a training run (UC-29) or an evaluation that trains (UC-32) on a computer without the training pack records the run as Queued and starts the download of the pack as background work. The run starts by itself once the pack's signature checks (S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and it fails with its reason if the download fails.

```mermaid
flowchart LR
    S["Start a training run"] --> P{"Training pack present?"}
    P -->|"yes"| R["Run starts"]
    P -->|"no"| Q["Run is Queued; pack downloads as background work"]
    Q -->|"signature checks"| R
    Q -->|"download fails"| F["Run fails with its reason"]
```

## Consequences

No run waits for a person, as [D-1022](../decisions.md#phase-2-requirements-september-to-november-2026) requires, and the download is long background work like any other (QA-9). The contracts of four commands gain the Desktop shell's download of the pack and the stop reason TrainingPackNotDownloaded. The four commands start training on this computer: start_training_run, queue_training_run, start_experiment_series and start_evaluation. Three of their diagrams read whether the pack is there. The states of TrainingRun and Evaluation in the conceptual model and the glossary's state Queued follow.

## Governance

The four contracts carry the rule, and the scenarios of UC-29 and UC-32 become acceptance tests ([D-1047](../decisions.md#rules-of-the-code)). The project lead made the decision.

## Notes

S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) holds the training pack ([ADR-0025](0025-twelve-architecture-points-s1-to-s12.md)). [D-1045](../decisions.md#phase-3-domain-modelling-november-2026) splits PyTorch from ONNX Runtime ([ADR-0009](0009-pytorch-trains-and-onnx-runtime-infers.md)). C49 of [D-1075](../decisions.md#repository-release-and-documents) repeats the rule for the installer.
