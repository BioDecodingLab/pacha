<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0006: Build every context in Python and measure the two speed limits first

## Overview

This record chooses Python for all seven contexts in version 1.0 and sets a measurement in the first week that decides whether a context needs another language. Ruling R2 of the context map took option 1 ([D-1042](../decisions.md#phase-3-domain-modelling-november-2026)). [D-1046](../decisions.md#technology-of-the-modules) amended it for three loops, and [D-1049](../decisions.md#technology-of-the-modules) amended it for the screens.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- QA-n: a quality attribute of the ASR workbook.
- IFR-n: an influential functional requirement, a class of functions that poses one architectural problem.
- Rn: a ruling of the context map, prepared with its options for the project lead.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| quality attribute | A property the system must have beyond its functions, such as privacy or performance; the ASR workbook states each one with a code QA-n. | QA-4 bounds the check of the record files, and QA-8 bounds the replay after a rule change. |
| measurement log | The log that measures, in the first week, the figures that bound PACHA's speed (IFR-10, [D-1042](../decisions.md#phase-3-domain-modelling-november-2026)). The Desktop shell keeps it in the core ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The first week's log shows whether the check of record files meets QA-4. |
| hot path | The part of a context that sets its speed, and the part that moves to another language when its figure is missed ([D-1042](../decisions.md#phase-3-domain-modelling-november-2026)). | The check of a record file is the hot path of Synchronisation and membership. |
| bounded context | A part of the domain inside which one model and its words stay consistent (Learning Domain-Driven Design, Ch. 3). | Media is one bounded context. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it. [D-1046](../decisions.md#technology-of-the-modules) and [D-1049](../decisions.md#technology-of-the-modules) amend it.

## Context

Ruling R2 of the context map asked in which language each context is built.

## Decision

Every context is built in Python in version 1.0. The measurement log measures in the first week the two figures that bound the speed: the check of the record files (QA-4) and the replay after a rule change (QA-8). A context that misses one moves its hot path to another language behind the same package boundary.

## Consequences

All seven contexts start in Python, and the shared kernel stays the same source files. The cost is the risk of a late failure, which the measurement of the first week limits.

## Governance

The measurement of the first week decides a move to another language. The project lead may reopen the decision.

## Notes

[D-1046](../decisions.md#technology-of-the-modules) moved three loops to Rust from the first day and left every other part waiting for the first-week measurement ([ADR-0010](0010-rust-implements-three-loops.md)). [D-1049](../decisions.md#technology-of-the-modules) moved the screens to TypeScript and React in Electron ([ADR-0013](0013-electron-window-and-python-core.md)). [D-1055](../decisions.md#technology-of-the-modules) keeps the first-week measurement as the trigger for moving the analysis to its own worker ([ADR-0019](0019-publication-runs-inside-the-core.md)).
