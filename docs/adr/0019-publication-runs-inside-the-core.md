<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0019: Run Publication and analysis inside the Python core

## Overview

This record places Publication and analysis, with DuckDB embedded, inside the Python core, so that PACHA keeps three processes. [D-1055](../decisions.md#technology-of-the-modules) amends [D-1050](../decisions.md#technology-of-the-modules) and settles the point that [D-1053](../decisions.md#the-model-and-how-it-is-reviewed) left open. The page also gives the fallback if analysis slows the local API.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- TC-n: a technical constraint, fixed in advance about the technology or the way the software runs.
- BCn: one of the seven bounded contexts, BC1 to BC7.
- Rn: a ruling of the context map, prepared with its options for the project lead.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| DuckDB | The embedded database over which Publication and analysis runs its queries; it runs each query on its own threads ([D-1050](../decisions.md#technology-of-the-modules), [D-1055](../decisions.md#technology-of-the-modules)). | An export joins copies of the other modules' rows in DuckDB. |
| process | One running program of PACHA: the Electron window, the Python core or the models worker ([D-1049](../decisions.md#technology-of-the-modules)). | The core is one process. |
| background work | The long operations PACHA runs on a person's computer while the person does something else, such as an import, an inference, a dataset or an export (glossary). | A long export runs as background work. |
| local API | The interface through which the window calls the Python core on the same computer ([D-1049](../decisions.md#technology-of-the-modules)). | The window starts an export through the local API. |
| bounded context | A part of the domain inside which one model and its words stay consistent (Learning Domain-Driven Design, Ch. 3). | Publication and analysis is BC6. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it. This decision amends [D-1050](../decisions.md#technology-of-the-modules).

## Context

[D-1050](../decisions.md#technology-of-the-modules) ran Publication and analysis over DuckDB "in its own process", while [D-1049](../decisions.md#technology-of-the-modules) counted three processes and the bounded contexts document placed the context in the Python core. [D-1053](../decisions.md#the-model-and-how-it-is-reviewed) left that point open.

## Decision

Publication and analysis runs inside the Python core, with DuckDB embedded there, so PACHA keeps the three processes of [D-1049](../decisions.md#technology-of-the-modules). A long analysis or export runs as a background job of the core, and DuckDB works under a memory limit, so that PACHA fits the 8 GB of the reference laptop (TC-4). If the measurement of the first week ([D-1046](../decisions.md#technology-of-the-modules)) shows the local API slowing while an analysis runs, the analysis moves to a worker that the core starts on demand, as it starts the models worker.

```mermaid
flowchart LR
    W["Electron window"] -->|"local API"| C["Python core with DuckDB"]
    C -->|"job sheets over a pipe"| K["Models worker"]
    C -.->|"only if the first week shows slowing"| A["Analysis worker"]
```

## Consequences

"In its own process" in [D-1050](../decisions.md#technology-of-the-modules) becomes the Python core. Ruling R1 draws a process boundary only where a requirement forces one ([D-1039](../decisions.md#technology-of-the-modules)), and no requirement forces one for the analysis. DuckDB is built to run inside the program that calls it. A fourth process would cost a second pipe, its own build and its own tests, for a speed that no measurement has asked for yet.

## Governance

The measurement log of the first week holds the evidence for the fallback ([D-1046](../decisions.md#technology-of-the-modules)). The memory limit keeps PACHA within TC-4, and [ADR-0045](0045-lock-the-local-files-with-sqlcipher.md) sets it at 2 GiB for each session. The project lead may reopen the decision.

## Notes

[D-1050](../decisions.md#technology-of-the-modules) lists DuckDB among the technology of Publication and analysis ([ADR-0014](0014-technology-of-each-bounded-context.md)). [D-1039](../decisions.md#technology-of-the-modules) gives the rule on process boundaries ([ADR-0003](0003-one-package-per-context-in-one-application.md)).
