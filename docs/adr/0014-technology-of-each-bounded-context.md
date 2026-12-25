<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0014: Fix the technology of each module and of each connection

## Overview

This record names the pattern and the technology of each of the seven modules, and the technology of each connection between the parts, pair by pair. [D-1050](../decisions.md#technology-of-the-modules) sets the list. The page applies its amendments: [D-1051](../decisions.md#technology-of-the-modules) on dependencies, [D-1055](../decisions.md#technology-of-the-modules) on Publication and analysis, [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) on the models worker, [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) on the Desktop shell's lists and [D-1087](../decisions.md#design-points-fixed-before-the-code) on Media.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- QA-n: a quality attribute of the ASR workbook.
- BCn: one of the seven bounded contexts, BC1 to BC7.
- Sn of a decision: a numbered point inside that decision, such as S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| event sourcing | A way of keeping data in which every change is stored as an event that never changes, and the current state is derived from the events. | Annotation stores every answer as a record and derives the state of each field from the answers. |
| CQRS | Command-query responsibility segregation: one model for writing and separate models for reading, kept up to date from what was written. | Annotation writes to the record files and answers queries from SQLite read models. |
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems (Learning Domain-Driven Design, Ch. 10). | Models and datasets is a domain model. |
| ports and adapters | An architecture that keeps the domain model in the centre and puts storage and outside systems behind interfaces, the ports, each served by an adapter. | Models and datasets runs its models behind one port. |
| active record | A pattern of business logic in which each object loads and saves its own row of the database, for data whose structure is complex and whose rules are simple (Learning Domain-Driven Design, Ch. 10). | Media keeps cards, media and sequences as active records. |
| service layer | The layer of a module between its screens and its active records, through which each operation passes ([D-1050](../decisions.md#technology-of-the-modules)). | The Field register runs each operation through its service layer. |
| transaction script | A pattern of business logic with one procedure for each operation (Learning Domain-Driven Design, Ch. 10). | Publication and analysis exports a package as one procedure. |
| shared kernel | A small model that two or more bounded contexts build against together, kept to what crosses their boundaries (Learning Domain-Driven Design, Ch. 4). | The kernel holds the record envelope, the verdict, the typed identifiers and the read-only views. |
| SQLite | The relational database that each module keeps in one file of its own ([D-265](../decisions.md#records-and-trust), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The Field register keeps its read models in its own SQLite file. |
| Peewee | The library that maps the rows of a SQLite file to active records ([D-1050](../decisions.md#technology-of-the-modules), [D-1087](../decisions.md#design-points-fixed-before-the-code)). | A deployment is one Peewee object of the Field register. |
| DuckDB | The embedded database over which Publication and analysis runs its queries, inside the core ([D-1050](../decisions.md#technology-of-the-modules), [D-1055](../decisions.md#technology-of-the-modules)). | An export joins copies of the other modules' rows in DuckDB. |
| Pydantic | The library that holds the typed models of the shared kernel and checks the data at the boundaries ([D-1047](../decisions.md#rules-of-the-code), [D-1050](../decisions.md#technology-of-the-modules)). | The verdict is a Pydantic model. |
| FastAPI | The local web service, over HTTP and WebSocket, through which the window calls the core ([D-1050](../decisions.md#technology-of-the-modules)). | The window calls one address for each operation. |
| Vite | The build tool of the TypeScript and React code of the window ([D-1050](../decisions.md#technology-of-the-modules)). | Vite builds the screens. |
| rclone | The program through which PACHA reaches the cloud store; PACHA drives it through its remote-control interface, and its encrypted remote holds Media's backups ([D-1050](../decisions.md#technology-of-the-modules)). | The core asks rclone to upload a record file. |
| PyInstaller | The tool that builds the Python core into one program ([D-1050](../decisions.md#technology-of-the-modules)). | The installer carries the core that PyInstaller built. |
| electron-builder, electron-updater | electron-builder packs one installer per system; electron-updater updates PACHA after PACHA's own signature check ([D-1050](../decisions.md#technology-of-the-modules)). | An update installs only when its signature checks. |
| Camtrap DP | The published data standard for camera-trap data, which PACHA's export writes ([D-083](../decisions.md#phase-11-the-business-model-august-to-september-2026), [D-084](../decisions.md#phase-11-the-business-model-august-to-september-2026)). | The export is a Camtrap DP 1.0.2 package. |
| frictionless | The standard's own validator, which decides whether a package conforms to Camtrap DP 1.0.2 (QA-7, [D-1050](../decisions.md#technology-of-the-modules)). | Publication and analysis runs it on each package. |
| HPC | A high-performance computer: a cluster that runs large jobs from a queue, often without a screen ([D-477](../decisions.md#phase-2-requirements-september-to-november-2026)). | The SLURM job kit runs a training job on an HPC. |

## Status

Accepted. This decision amends [D-1037](../decisions.md#the-model-and-how-it-is-reviewed). [D-1051](../decisions.md#technology-of-the-modules), [D-1055](../decisions.md#technology-of-the-modules), [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) and [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) amend it, and [D-1087](../decisions.md#design-points-fixed-before-the-code) confirms it for the rows of Media.

## Context

[D-1037](../decisions.md#the-model-and-how-it-is-reviewed) chose the technology of each bounded context, and the architecture came next.

## Decision

The following table gives the pattern and technology of each module, after the amendments:

| Module | Pattern | Technology |
|---|---|---|
| BC1 Annotation and BC2 Synchronisation and membership | Event-sourced domain models with CQRS. | Python with Rust for their loops ([D-1046](../decisions.md#technology-of-the-modules)); SQLite read models; integer points ([D-1044](../decisions.md#technology-of-the-modules)); cryptography for the signatures, rfc3161-client for the time stamps and keyring for the computer's key. |
| BC3 Models and datasets | Domain model behind ports and adapters. | PyTorch, ONNX Runtime, uv and SLURM. The core keeps the data and rules, and the worker only runs the models ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| BC4 Field register | Active records behind a service layer. | Peewee over SQLite; the read-only interface of Epicollect5. |
| BC5 Media | Active records behind a service layer ([D-1087](../decisions.md#design-points-fixed-before-the-code)). | Peewee over SQLite; Pillow, pillow-heif, PyAV; the Rust digests; rclone's encrypted remote. |
| BC6 Publication and analysis | Transaction scripts. | DuckDB inside the core ([D-1055](../decisions.md#technology-of-the-modules)); NumPy, SciPy, Matplotlib, XlsxWriter ([D-1051](../decisions.md#technology-of-the-modules)) and frictionless. |
| BC7 Desktop shell | [D-1050](../decisions.md#technology-of-the-modules) names no pattern; the bounded contexts document gives transaction scripts in three layers. Its lists live in the core ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | Electron with TypeScript and React built by Vite; electron-builder and electron-updater, plus PACHA's own signature check. |
| Shared kernel | Types and views for every module. | Pydantic models of the record envelope, the verdict and the typed identifiers, and the read-only views. |

The connections between the parts form pairs, as the following drawing shows:

```mermaid
flowchart LR
    W["Electron window"] -->|"FastAPI, HTTP and WebSocket"| C["Python core"]
    C -->|"PyO3"| R["Rust crate"]
    C -->|"Pydantic messages over a pipe"| K["Models worker"]
    C -->|"rclone remote control"| S["Cloud store"]
    C -->|"rfc3161-client"| T["Time-stamp authorities"]
    C -->|"SLURM job kit"| H["HPC"]
    C -->|"Camtrap DP 1.0.2"| E["Export package"]
```

The following table gives each pair, its technology and the decisions behind it:

| Pair | Technology | Decisions behind it |
|---|---|---|
| Electron window → Python core | A local FastAPI over HTTP and WebSocket that answers only on the computer, with a key per launch. TypeScript types are generated from the Pydantic models. | [D-1049](../decisions.md#technology-of-the-modules): the core runs as a local service that the window calls. S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the window hands the core the key of the launch. |
| Python core → Rust crate | PyO3, with maturin to build the crate. | [D-1046](../decisions.md#technology-of-the-modules): Rust implements three loops, and Python calls them through PyO3. |
| Python core → models worker | Pydantic messages over a pipe. | [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the worker only runs models from job sheets and never opens a database. |
| Python core → cloud store | rclone through its remote-control interface. | [D-1050](../decisions.md#technology-of-the-modules): rclone reaches the cloud store, and its encrypted remote serves Media. |
| Python core → time-stamp authorities | rfc3161-client. | [D-1050](../decisions.md#technology-of-the-modules): the time stamps of Annotation and of Synchronisation and membership. |
| Python core → HPC | The SLURM job kit. | [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the job kit carries the same job sheet as the worker. |
| Python core → export package | The Camtrap DP 1.0.2 package and the tables of camtrapR, an R package for camera-trap analysis. | [D-1050](../decisions.md#technology-of-the-modules): Publication and analysis writes the export. |

PyInstaller builds the Python core, and electron-builder packs one installer per system ([D-1050](../decisions.md#technology-of-the-modules)).

## Consequences

The bounded contexts document and its map show the technology of each context and of each boundary between the parts. [D-1051](../decisions.md#technology-of-the-modules) then reviews every dependency by its maintenance. [D-1055](../decisions.md#technology-of-the-modules) settles that Publication and analysis runs inside the core, where [D-1050](../decisions.md#technology-of-the-modules) wrote "in its own process", so PACHA keeps three processes.

## Governance

Every dependency must have a release in the last twelve months, and the pull request that adds one states its last release date ([D-1051](../decisions.md#technology-of-the-modules), section 2 of the coding rules). Later decisions amend this one, as [D-1051](../decisions.md#technology-of-the-modules), [D-1055](../decisions.md#technology-of-the-modules), [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) and [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) did. The project lead may reopen the technology of a module.

## Notes

[D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) corrects the first row for Models and datasets: the worker no longer holds the data ([ADR-0022](0022-models-worker-only-runs-models.md)). [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) moves the lists of the Desktop shell into the core ([ADR-0023](0023-shell-lists-live-in-the-core.md)). [D-1087](../decisions.md#design-points-fixed-before-the-code) gives Media the same active records as the Field register. [D-1051](../decisions.md#technology-of-the-modules) replaces openpyxl with XlsxWriter and httpx with requests ([ADR-0015](0015-every-dependency-well-maintained.md)).
