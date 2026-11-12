<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0025: Settle twelve points of the architecture, S1 to S12

## Overview

This record holds the twelve points that Claude settled in the review of the architecture, each reopenable by its number. [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) lists them as S1 to S12. Code and documents cite a point as "S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)", never as a bare S1, which is a strike of the conceptual model.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| local API | The interface through which the window calls the Python core on the same computer ([D-1049](../decisions.md#technology-of-the-modules)). | The window calls one address for each operation. |
| HPC | A high-performance computer: a cluster that runs large jobs from a queue, often without a screen ([D-477](../decisions.md#phase-2-requirements-september-to-november-2026)). | A cluster runs a training job from the queue. |
| job kit | The bundle that an ML practitioner copies to an HPC: an .sbatch script, the job sheet and a lock file of exact package versions ([D-477](../decisions.md#phase-2-requirements-september-to-november-2026), S3 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The kit's lock file fixes the package versions. |
| lock file | The exact list of package versions in a job kit (S3 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The HPC builds the worker with the versions that the lock file lists. |
| training pack | The optional package that carries PyTorch, checked by its signature, to the computers that train (S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A computer that never trains never downloads it. |
| crop | The part of a photo around one detected animal, on which a classifier names the species (glossary, detector and classifier). | A run cuts the crops of a sequence when it reads the sequence. |
| playable preview | A copy of a clip in a format that Chromium plays; each computer makes its own and never uploads it ([D-1049](../decisions.md#technology-of-the-modules), S11). | A computer previews an AVI clip. |
| time check | The query of three public time servers, whose answers PACHA compares with the cloud store's replies ([D-371](../decisions.md#records-and-trust), S12). | The query is a few lines of PACHA's own code. |
| strike | A candidate concept that the conceptual model leaves out, recorded with the rule of the book that excludes it. | S1 of the model is a strike, which is why S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) is never written alone. |

## Status

Accepted from Claude's recommendation. The project lead may reopen any point.

## Context

The review of the architecture left twelve smaller points open. Claude settled them in the review and numbered them S1 to S12.

## Decision

The following table gives each point and its rule:

| Point | Rule |
|---|---|
| S1 | The local API has one address per operation of the catalog, named as the catalog names it. |
| S2 | An update rebuilds only the file of the module whose tables changed, from the record files. |
| S3 | The HPC job kit carries a lock file, the exact list of package versions, so the HPC builds the worker that made the kit. |
| S4 | A GPU workstation is a full installation of PACHA and needs no kit. |
| S5 | The installer carries the worker with ONNX Runtime only. PyTorch comes as an optional training pack, checked by its signature, only to computers that train. |
| S6 | Model weights and dataset versions live in the shared folder, with one local folder per model and per version. Crops are cut when a run reads them and never stored. |
| S7 | A quick request, such as the detection of the sequence an annotator opens, runs ahead of a long run, which keeps its place. |
| S8 | PACHA keeps the computer awake while heavy work runs. |
| S9 | The Electron window starts the core and hands it the key of the launch. The core starts the worker when a job arrives and stops it when none waits. |
| S10 | Only the core turns results into signed records. |
| S11 | Each computer makes its own playable previews of clips that Chromium cannot play, and never uploads them. |
| S12 | Public models download with requests, and the time check is a small query in PACHA's own code. |

## Consequences

Each point rests on the decisions and use cases that the review cited, such as [D-479](../decisions.md#phase-2-requirements-september-to-november-2026) for the job kit, [D-592](../decisions.md#phase-2-requirements-september-to-november-2026) for signed downloads, [D-833](../decisions.md#phase-2-requirements-september-to-november-2026) and [D-255](../decisions.md#phase-2-requirements-september-to-november-2026) for quick detection and [D-1051](../decisions.md#technology-of-the-modules) for the dependencies. The bounded contexts document records each point where it applies.

## Governance

The project lead may reopen any point by its number. Claude settled the points in the review of the architecture, which [D-1037](../decisions.md#the-model-and-how-it-is-reviewed) left to the project lead.

## Notes

Later decisions use S5 and S9: C49 of [D-1075](../decisions.md#repository-release-and-documents) repeats S5 for the installer, and [D-1096](../decisions.md#design-points-fixed-before-the-code) queues a run until the training pack is there ([ADR-0035](0035-training-run-queues-until-the-pack-arrives.md)). [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) repeats S2 ([ADR-0021](0021-one-sqlite-file-per-module.md)). [D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) repeats S8 ([ADR-0024](0024-closing-the-window-keeps-pacha-running.md)).
