<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0024: Keep PACHA running in the system tray when the window closes

## Overview

This record keeps the core and the worker running when a person closes the window, and leaves PACHA as an icon in the system tray. [D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) sets it, with the unattended finish of long work as its reason. S8 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) keeps the computer awake.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).
- QA-n: a quality attribute of the ASR workbook.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| system tray | The row of icons beside the clock, where PACHA stays after its window closes ([D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The PACHA icon stays visible after the window closes. |
| core | The Python program that holds the seven modules; it runs apart from the window ([D-1049](../decisions.md#technology-of-the-modules)). | The core keeps a run going while the window is closed. |
| models worker | The process that runs the models; the core starts it when a job arrives and stops it when none waits (S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A training run continues in the worker. |
| quality attribute | A property the system must have beyond its functions; the ASR workbook states each one with a code QA-n. | QA-3 expects a season of 100,000 images in about three days. |
| background work | The long operations PACHA runs on a person's computer while the person does something else (glossary). | An import runs as background work. |

## Status

Accepted.

## Context

A long run started before a weekend must finish without anyone at the computer. Closing the window would otherwise stop it.

## Decision

Closing PACHA's window keeps PACHA working: the core and the worker continue, and PACHA stays as an icon in the system tray, beside the clock. «Salir de PACHA» in the tray quits, after the warning about running work that [D-592](../decisions.md#phase-2-requirements-september-to-november-2026) gives.

## Consequences

A long run started before a weekend finishes unattended, as QA-3 expects of a season of 100,000 images in about three days. [D-572](../decisions.md#phase-2-requirements-september-to-november-2026) still covers a PACHA that a person quits or a computer that goes off. Head First Software Architecture, Ch. 2, puts the architectural characteristic first, here the unattended completion of long work. The tray icon exists on Windows, macOS and Linux, and people learn that a closed window is not a stopped PACHA. S8 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) keeps the computer awake while heavy work runs.

## Governance

The warning of [D-592](../decisions.md#phase-2-requirements-september-to-november-2026) stands between a person and the quit. The project lead made the decision from Claude's recommendation.

## Notes

[D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) holds S8 ([ADR-0025](0025-twelve-architecture-points-s1-to-s12.md)). [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) keeps the lists of background work in the core, so they survive a closed window ([ADR-0023](0023-shell-lists-live-in-the-core.md)).
