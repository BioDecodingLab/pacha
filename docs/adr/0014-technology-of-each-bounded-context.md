<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0014: Fix the technology of each module and of each connection

## Overview

This record names the pattern and the technology of each of the seven modules, and the technology of each connection between the parts. D-1050 sets the list. The page applies its amendments: D-1051 on dependencies, D-1055 on Publication and analysis, D-1058 on the models worker, D-1059 on the Desktop shell's lists and D-1087 on Media.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- QA-n: a quality attribute of the ASR workbook.
- BCn: one of the seven bounded contexts, BC1 to BC7.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| event sourcing | A way of keeping data in which every change is stored as an event that never changes, and the current state is derived from the events. | Annotation stores every answer as a record and derives the state of each field from the answers. |
| CQRS | Command-query responsibility segregation: one model for writing and separate models for reading, kept up to date from what was written. | Annotation writes to the record files and answers queries from SQLite read models. |
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems (Learning Domain-Driven Design, Ch. 10). | Models and datasets is a domain model. |
| ports and adapters | An architecture that keeps the domain model in the centre and puts storage and outside systems behind interfaces, the ports, each served by an adapter. | Models and datasets runs its models behind one port. |
| active record | A pattern of business logic in which each object loads and saves its own row of the database, for data whose structure is complex and whose rules are simple (Learning Domain-Driven Design, Ch. 10). | Media keeps cards, media and sequences as active records. |
| service layer | The layer of a module between its screens and its active records, through which each operation passes (D-1050). | The Field register runs each operation through its service layer. |
| transaction script | A pattern of business logic with one procedure for each operation (Learning Domain-Driven Design, Ch. 10). | Publication and analysis exports a package as one procedure. |
| shared kernel | A small model that two or more bounded contexts build against together, kept to what crosses their boundaries (Learning Domain-Driven Design, Ch. 4). | The kernel holds the record envelope, the verdict, the typed identifiers and the read-only views. |
| SQLite | The relational database that each module keeps in one file of its own (D-265, D-1057). | The Field register keeps its read models in its own SQLite file. |
| Peewee | The library that maps the rows of a SQLite file to active records (D-1050, D-1087). | A deployment is one Peewee object of the Field register. |
| DuckDB | The embedded database over which Publication and analysis runs its queries, inside the core (D-1050, D-1055). | An export reads the other modules' files through DuckDB. |
| Pydantic | The library that holds the typed models of the shared kernel and checks the data at the boundaries (D-1047, D-1050). | The verdict is a Pydantic model. |
| FastAPI | The local web service, over HTTP and WebSocket, through which the window calls the core (D-1050). | The window calls one address for each operation. |
| Vite | The build tool of the TypeScript and React code of the window (D-1050). | Vite builds the screens. |
| rclone | The program through which PACHA reaches the cloud store; PACHA drives it through its remote-control interface, and its encrypted remote holds Media's backups (D-1050). | The core asks rclone to upload a record file. |
| PyInstaller | The tool that builds the Python core into one program (D-1050). | The installer carries the core that PyInstaller built. |
| electron-builder, electron-updater | electron-builder packs one installer per system; electron-updater updates PACHA after PACHA's own signature check (D-1050). | An update installs only when its signature checks. |
| Camtrap DP | The published data standard for camera-trap data, which PACHA's export writes (D-083, D-084). | The export is a Camtrap DP 1.0.2 package. |
| frictionless | The standard's own validator, which decides whether a package conforms to Camtrap DP 1.0.2 (QA-7, D-1050). | Publication and analysis runs it on each package. |

## Status

Accepted. This decision amends D-1037. D-1051, D-1055, D-1058 and D-1059 amend it, and D-1087 confirms it for the rows of Media.

## Context

D-1037 chose the technology of each bounded context, and the architecture came next.

## Decision

The following table gives the pattern and technology of each module, after the amendments:

| Module | Pattern | Technology |
|---|---|---|
| BC1 Annotation and BC2 Synchronisation and membership | Event-sourced domain models with CQRS. | Python with Rust for their loops (D-1046); SQLite read models; integer points (D-1044); cryptography for the signatures, rfc3161-client for the time stamps and keyring for the computer's key. |
| BC3 Models and datasets | Domain model behind ports and adapters. | PyTorch, ONNX Runtime, uv and SLURM. The core keeps the data and rules, and the worker only runs the models (D-1058). |
| BC4 Field register | Active records behind a service layer. | Peewee over SQLite; the read-only interface of Epicollect5. |
| BC5 Media | Active records behind a service layer (D-1087). | Peewee over SQLite; Pillow, pillow-heif, PyAV; the Rust digests; rclone's encrypted remote. |
| BC6 Publication and analysis | Transaction scripts. | DuckDB inside the core (D-1055); NumPy, SciPy, Matplotlib, XlsxWriter (D-1051) and frictionless. |
| BC7 Desktop shell | The records of its lists in the core (D-1059). | Electron with TypeScript and React built by Vite; electron-builder and electron-updater, plus PACHA's own signature check. |
| Shared kernel | Types and views for every module. | Pydantic models of the record envelope, the verdict and the typed identifiers, and the read-only views. |

The following table gives the technology of each connection between the parts:

| Connection | Technology |
|---|---|
| Window and core | A local FastAPI over HTTP and WebSocket that answers only on the computer, with a key per launch; TypeScript types generated from the Pydantic models. |
| Python and Rust | PyO3, with maturin to build the crate. |
| Core and models worker | Pydantic messages over a pipe. |
| Core and cloud store | rclone through its remote-control interface. |
| Core and time-stamp authorities | rfc3161-client. |
| Core and an HPC | The SLURM job kit. |
| Export | The Camtrap DP 1.0.2 package and the tables of camtrapR, an R package for camera-trap analysis. |
| Build | PyInstaller builds the Python core, and electron-builder packs one installer per system. |

## Consequences

The bounded contexts document and its map show the technology of each context and of each boundary between the parts. D-1051 then reviews every dependency by its maintenance. D-1055 settles that Publication and analysis runs inside the core, where D-1050 wrote "in its own process", so PACHA keeps three processes.

## Governance

Every dependency must have a release in the last twelve months, and the pull request that adds one states its last release date (D-1051, section 2 of the coding rules). Later decisions amend this one, as D-1051, D-1055, D-1058 and D-1059 did. The project lead may reopen the technology of a module.

## Notes

D-1058 corrects the first row for Models and datasets: the worker no longer holds the data ([ADR-0022](0022-models-worker-only-runs-models.md)). D-1059 moves the lists of the Desktop shell into the core ([ADR-0023](0023-shell-lists-live-in-the-core.md)). D-1087 gives Media the same active records as the Field register. D-1051 replaces openpyxl with XlsxWriter and httpx with requests ([ADR-0015](0015-every-dependency-well-maintained.md)).
