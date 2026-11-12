<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0003: Build each context as a package of one application

## Overview

This record fixes the unit of a bounded context: a package with its own dependencies and tests inside one application, with a checker that refuses imports across packages. Ruling R1 took option 1 ([D-1039](../decisions.md#technology-of-the-modules)). [D-1049](../decisions.md#technology-of-the-modules) later counted three processes where this decision names one separate process.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).
- IFR-n: an influential functional requirement, a class of functions that poses one architectural problem.
- Rn: a ruling of the context map, prepared with its options for the project lead.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| modular monolith | One program, installed and run as a whole, whose code is split into modules by domain that talk only through public interfaces (Head First Software Architecture, Ch. 7). | PACHA's seven modules, one per bounded context, live in one Python core. |
| import-linter | A static-analysis tool that checks the allowed directions of imports between modules (C14 of [D-1066](../decisions.md#rules-of-the-code), [D-1047](../decisions.md#rules-of-the-code)). | It refuses an import from the code of one module into the code of another. |
| process | One running program of PACHA. PACHA runs three: the Electron window, the Python core and the models worker ([D-1049](../decisions.md#technology-of-the-modules)). | The core and the worker run as two processes on the same computer. |
| HPC | A high-performance computer: a cluster that runs large jobs from a queue, often without a screen ([D-477](../decisions.md#phase-2-requirements-september-to-november-2026)). | PACHA reaches an HPC only through a job kit. |
| job kit | The bundle that an ML practitioner copies to an HPC: an .sbatch script, the job sheet and a lock file of exact package versions ([D-477](../decisions.md#phase-2-requirements-september-to-november-2026), S3 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The kit runs the worker on the HPC. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it. [D-1049](../decisions.md#technology-of-the-modules) amends it.

## Context

Ruling R1 of the context map asked whether each context runs as its own program or as part of one application. Two requirements ask for a process boundary: inference runs outside the window (IFR-2), and the job kit runs the worker on an HPC ([D-479](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Decision

Each bounded context is a project inside one application: a package with its own dependencies and tests. A checker refuses imports across packages. The worker of Models and datasets is the one separate process.

## Consequences

The seven contexts stay as drawn. The worker is the one process boundary that the requirements ask for. The cost is an import checker and one test run for each package.

## Governance

import-linter checks every change for imports across packages ([D-1039](../decisions.md#technology-of-the-modules), C14 of [D-1066](../decisions.md#rules-of-the-code)). Each package runs its own tests. The project lead may reopen the decision.

## Notes

[D-1049](../decisions.md#technology-of-the-modules) amends the count of processes: the Electron window, the Python core and the models worker run as three processes ([ADR-0013](0013-electron-window-and-python-core.md)). [D-1055](../decisions.md#technology-of-the-modules) applies the same rule: a process boundary exists only where a requirement forces one ([ADR-0019](0019-publication-runs-inside-the-core.md)).
