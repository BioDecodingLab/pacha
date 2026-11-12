<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0023: Keep the Desktop shell's lists in the Python core

## Overview

This record keeps the list of background work, the queue of heavy tasks, the notices and the measurement log in the Python core, in the Desktop shell's own file. The Electron window only shows them. [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) amends [D-1050](../decisions.md#technology-of-the-modules), with Head First Software Architecture as the reason.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- IFR-n: an influential functional requirement, a class of functions that poses one architectural problem.
- UC-nn: a use case. Vn is one of its variants, and En is one of its exceptions.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| background work | The long operations PACHA runs on a person's computer while the person does something else, such as an import, an inference, a dataset or an export (glossary). | A running import is one entry of the list. |
| queue | A list of items that wait their turn and leave in a set order. | The queue of heavy tasks holds the waiting training runs. |
| measurement log | The log that measures, in the first week, the figures that bound PACHA's speed (IFR-10, [D-1042](../decisions.md#phase-3-domain-modelling-november-2026)). | The log holds the speed of the record-file check. |
| local API | The interface through which the window calls the Python core on the same computer ([D-1049](../decisions.md#technology-of-the-modules)). | The window reads the list through the local API. |
| WebSocket | The second channel of the local API, beside HTTP, through which the window shows the lists ([D-1050](../decisions.md#technology-of-the-modules), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A task that changes appears in the window through the WebSocket. |
| Electron window | The process that runs the screens and also installs and updates PACHA ([D-1049](../decisions.md#technology-of-the-modules), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The window shows the lists and updates the program. |

## Status

Accepted. This decision amends [D-1050](../decisions.md#technology-of-the-modules).

## Context

[D-1050](../decisions.md#technology-of-the-modules) built the Desktop shell as Electron with TypeScript and React, and named no home for the shell's lists of work.

## Decision

The list of background work, the queue of heavy tasks, the notices and the measurement log live in the Python core, in the Desktop shell module's own file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The Electron window only shows them, through the local API and the WebSocket. Installation and self-update stay in Electron.

## Consequences

Head First Software Architecture, Ch. 4, asks that a component's operations belong together, so a task's record sits with the work it describes. After a power cut PACHA recovers from one place ([D-577](../decisions.md#records-and-trust), UC-50 V3). The Desktop shell module is split across two languages: its screens and its updater in TypeScript, its records in Python.

## Governance

The Desktop shell's file follows the rule of one writer for each file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The window only shows the lists ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The project lead made the decision from Claude's recommendation.

## Notes

[D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) adds that Models and datasets reads the order of the queue through the Desktop shell's read-only view ([ADR-0002](0002-read-other-contexts-through-read-only-views.md)) and sends the next job sheet itself. [D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) keeps the core running when the window closes, so the lists survive a closed window ([ADR-0024](0024-closing-the-window-keeps-pacha-running.md)).
