<!-- markdownlint-disable MD013 -- tables, diagrams and one-line paragraphs cannot wrap at 80 characters -->

# Desktop shell (BC7)

## Overview

This page holds the rules of the Desktop shell (BC7), which keeps no concept in the conceptual model: its tasks, notices and measurements are plain records with a few states (QA-9), which strikes S12 and S13 leave out of the model. The module hosts the screens of every module in one window, runs and lists background work, gathers notices and each person's waiting work, updates PACHA and keeps the measurement log. The module is a set of transaction scripts in a minimal layered architecture, because running jobs is a generic problem that the simple patterns solve.

The list of background work, the queue of heavy tasks, the notices and the measurement log live in the Python core, in the module's own file, and the Electron window only shows them ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Closing the window keeps PACHA working in the system tray ([D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The screens run in Electron with TypeScript and React, and the core serves them through a local API ([D-1049](../decisions.md#technology-of-the-modules)). The record of a new version of PACHA is the version record ([D-1097](../decisions.md#design-points-fixed-before-the-code)).

## Background

The following table defines each term that this page relies on, with one example from PACHA:

| Term | Definition | Example |
| --- | --- | --- |
| module (bounded context) | A part of the domain inside which one model and its words stay consistent. PACHA has seven, BC1 to BC7, and they run as modules of one Python core ([D-1049](../decisions.md#technology-of-the-modules)). | Annotation is BC1. Annotation keeps its own SQLite file, and the other modules read it only through views ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| concept | A kind of thing PACHA keeps facts about, with its attributes and invariants. | Camera is a concept, and CAM 205 is one camera, known by the label written on it. |
| pair | One association or generalisation, shown as one entry with its diagram, its decisions and how each side reads it ([D-1080](../decisions.md#the-model-and-how-it-is-reviewed)). | P163 is the entry of association A109, Survey and Batch. |
| transaction script | A pattern of business logic with one procedure for each operation. | Publication and analysis exports a package as one procedure that reads the other modules' read models and writes the files ([D-204](../decisions.md#phase-2-requirements-september-to-november-2026), [D-792](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| layered architecture | An architecture that stacks the code in layers, such as presentation, business logic and data access, each layer calling only the one below it. | The Field register puts a service layer between its screens and its active records, and the Desktop shell uses three layers. |
| background work | The long operations that PACHA runs on a person's computer while she does something else, such as an import, a synchronisation or a training run ([D-936](../decisions.md#phase-2-requirements-september-to-november-2026)). | PACHA lists every such operation within 1 second of its start ([D-992](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| queue (of heavy tasks) | The line of heavy tasks that wait for one computer: training runs, evaluations and inference runs. Each starts by itself when the one before ends ([D-826](../decisions.md#phase-2-requirements-september-to-november-2026)). | When run 19 holds the GPU, evaluation 14 waits behind it. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Publication and analysis reads the Field register's deployments through a view and never writes them ([D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| shared kernel | A small model that several modules build against together, kept to what crosses their boundaries. | PACHA's shared kernel holds the record envelope, the verdict, the typed identifiers and the read-only views ([D-1038](../decisions.md#technology-of-the-modules)). |
| testing pyramid, diamond and reversed pyramid | Three shapes of a test suite, which Learning Domain-Driven Design, Ch. 10, matches to the pattern of the business logic: mostly unit tests, mostly integration tests, or mostly end-to-end tests. | Annotation's tests form a pyramid with its aggregates as units, Media's a diamond of integration tests over real folders, and those of Publication and analysis a reversed pyramid that exports a package and validates it (QA-7). |
| monotonic clock | A clock that only moves forward and ignores changes to the system time. | A measurement keeps its duration right when the computer's clock is reset during an import (IFR-10). |

## What the module is

The following table gives the module's type and the patterns for its logic, architecture and tests, which Learning Domain-Driven Design, Ch. 10, picks for it:

| Property | Value |
| --- | --- |
| Type | supporting module |
| Business logic | Transaction script |
| Architecture | Minimal layered architecture (three layers) |
| Tests | Reversed testing pyramid |
| Concepts in the model | 0 |
| Pairs reviewed here | 0 |

The module reads the data of other modules only through read-only views in the shared kernel, and the import checker refuses any other read ([D-1038](../decisions.md#technology-of-the-modules)). The following table lists what it reads:

| Module | Concepts read |
| --- | --- |
| BC2 Synchronisation and membership | Person, RoleGrant |

The module also reads the tasks, notices and measurement events that every module publishes.

## Kept outside the conceptual model

The module keeps no concept in the model. The following table lists what it holds and why the model leaves each item out:

| Item | Why the model leaves it out |
| --- | --- |
| Background task, Progress record, Queue of heavy tasks | S12: The items describe how and where the software runs. The module keeps them in its own file in the Python core ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Notice | S13: Messages between computers and screens stay out of the domain. |
| Version record | [D-1097](../decisions.md#design-points-fixed-before-the-code): the record of a new version of PACHA that the shared folder holds, which PACHA reads to learn whether a newer version exists. It takes this name so that «release record» keeps its meaning. |
| Measurement event | IFR-10: one timing in the measurement log that checks every quality attribute. |

## Rules

The module guards the following rules:

- Every operation longer than 5 seconds appears in Follow background work within 1 second, with its progress and the time left, and no task fails silently (QA-9).
- A cancelled task is discarded except the whole units it finished, and a task stopped by a shutdown or a power cut shows as interrupted and continues when retried (QA-9, [D-577](../decisions.md#records-and-trust)).
- A synchronisation cannot be cancelled (QA-9).
- PACHA installs a new version only after checking its signature, never during an exchange or with work not saved ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Measurements stay on the organisation's computers and store, and durations come only from the monotonic clock ([D-311](../decisions.md#phase-2-requirements-september-to-november-2026), IFR-10).

## Pairs

The module has no pair, because it keeps no concept in the model.

## Pairs reviewed in another module

No pair of another module reaches this module.
