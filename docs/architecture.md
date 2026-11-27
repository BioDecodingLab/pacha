<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# Architecture

## Overview

PACHA is a modular monolith: seven modules, one per bounded context, run in one Python core ([D-1039](decisions.md#technology-of-the-modules)). The core, the Electron window and the models worker make three processes ([D-1049](decisions.md#technology-of-the-modules)). The page holds the modules and processes, the record as the event between modules ([D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), one SQLite file per module with read-only views between them ([D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1038](decisions.md#technology-of-the-modules)), and the three loops written in Rust ([D-1046](decisions.md#technology-of-the-modules)). The page also gives the C4 diagrams as small drawings and the 21 boundaries between parts as pairs. The section on SQLite files says where the code keeps each module's file, its tables and its views, and how an update rebuilds only one file ([D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), S2 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The section on process boundaries says where the code serves each operation at its own address behind the launch key, and where one enforcement point checks each act against the role matrix (S1 and S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-190](decisions.md#phase-2-requirements-september-to-november-2026)). The page condenses the Phase 4 architecture and the Phase 3 context map and records no new decision. Where a later decision changed an original, the later decision governs, and the last section lists those cases.

## Background

Codes cite the sources of each statement. The following list gives each kind of code:

- D-nnnn: a decision of the decision history. S1 to S12 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) and C52 of [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) are numbered points inside those decisions.
- BC1 to BC7: the seven bounded contexts. L1 to L25: the relations of the context map. T1 to T21: the boundary pairs of this page.
- QA-n: a quality attribute. IFR-n: an influential functional requirement. TC-n: a technical constraint.
- UC-nn: a use case, with V for a variant and E for an exception. Qnnn: an open question to the organisation.

The following table defines each term this page relies on, with one example from PACHA:

| Term | Definition | Example in PACHA |
|---|---|---|
| modular monolith | One program, installed and run as a whole, whose code is split into modules by domain that talk only through public interfaces (Head First Software Architecture, Ch. 7). | PACHA's seven modules, one per bounded context, live in one Python core, and import-linter refuses any import across them ([D-1039](decisions.md#technology-of-the-modules)). |
| bounded context | A part of the domain inside which one model and its words stay consistent (Learning Domain-Driven Design, Ch. 3). | Annotation, BC1, is one of PACHA's seven bounded contexts, and each is one module of the Python core ([D-1039](decisions.md#technology-of-the-modules)). |
| C4 model | A way of drawing a software architecture at zoom levels, from the system in its context to its containers and their components, in which every box says what it is and every arrow says what it carries and how. | The diagrams below show PACHA among its users and outside systems, then its three processes, then the components of the Python core. |
| container | In the C4 model, a part that runs or holds data, such as a process, a database or a store of files. | The models worker is a container that runs, and the record files and outbox are a container that holds data. |
| component | In the C4 model, a group of related code inside one container, reached through a clear interface. | Annotation is a component of the Python core, and the local API routes each of its operations to it. |
| dynamic diagram | A C4 diagram that follows one scenario as numbered steps across the parts that the other diagrams show. | The dynamic diagram below follows one answer in thirteen steps, from the Electron window to the review queue of another computer. |
| deployment diagram | A C4 diagram that shows where each container runs: on which computers, servers or outside services. | The deployment diagram below places the three processes and their local files on each computer, and the job kit on an HPC. |
| PyInstaller and electron-builder | PyInstaller packs a Python program with its libraries into one folder that runs without Python; electron-builder packs an Electron program into each system's installer. | PyInstaller packs the core as `pacha-core`, and electron-builder puts it beside the window in an AppImage. |
| AppImage | A Linux program in one file that runs without an install. | `PACHA-0.0.0-x86_64.AppImage` starts PACHA with a double click. |
| NSIS | The Nullsoft Scriptable Install System, which builds the setup program of a Windows installer. | electron-builder makes PACHA's Windows installer with NSIS, and it installs into the person's own folders. |
| app.asar | The archive in which electron-builder packs the window's code and its production packages. | `resources/app.asar` holds the main process, the preload script and the page. |
| main process and preload script | The main process is the window's own Node.js process, which starts the core and holds the launch key. The preload script runs before each page and hands it the bridge. | The main process adds the launch key to every call that a page sends. |
| bridge | The object `window.pacha` that the preload script gives each page, through which the page calls the local API and hears the core's messages. | `window.pacha.request(...)` sends a call, and the main process forwards it with the key. |
| single-instance lock | A lock that lets one copy of PACHA run per data folder; a second launch hands its request to the first copy and ends. | A second double click on PACHA brings the open window to the front. |
| system tray | The row of small icons beside the clock, where a program keeps working without a window. | After its window closes, PACHA stays there, and «Salir de PACHA» quits. |
| annotator | A volunteer or biologist who classifies sequences. | An annotator answers the fields of a sequence, and each answer becomes a record. |
| expert | A biologist whose answer counts toward the consensus rule at a higher weight: 0.97 at the start, against 0.80 for an annotator ([D-291](decisions.md#phase-2-requirements-september-to-november-2026), [D-940](decisions.md#consensus-and-review)). | A flagged field waits for an expert while the organisation has one (UC-37). |
| specialist | A person the organisation invites for hard cases only; her answer counts as an expert's. | A coordinator grants the role with an end date. |
| coordinator | Whoever prepares batches and distributes assignments. | A coordinator confirms every Epicollect5 entry that PACHA maps ([D-363](decisions.md#phase-2-requirements-september-to-november-2026)). |
| ML practitioner | A person who configures and runs training and inference, produces the metrics and triggers retraining. | An ML (machine learning) practitioner carries a job kit to an HPC ([D-477](decisions.md#phase-2-requirements-september-to-november-2026)). |
| sequence | The media of one deployment taken close together, grouped at import by the grouping interval; it is the unit that people annotate. | By default a new sequence starts once 30 seconds pass after the end of the previous firing ([D-260](decisions.md#phase-2-requirements-september-to-november-2026)). |
| deployment | One camera at one station for one continuous period, from its placement to its retrieval ([D-609](decisions.md#phase-2-requirements-september-to-november-2026)). | The Field register rebuilds deployments from the visits that the field team logs. |
| answer | What one person records for one field of a sequence; the consensus rule counts it, and the other voters cannot see it until the field is Final. | An annotator answers the species and the count of a sequence, one answer for each field. |
| Final | The state of one field of a sequence once the consensus rule is met for it; every computer computes it from the current answers. | A field becomes Final when its leading option is far enough ahead and at least three people agree, an expert or a specialist counting as two. |
| consensus rule | The rule that turns the answers on one field of a sequence into that field's state: each answer adds points by its author's reliability. Every computer runs it on the same answers. | Each computer runs the consensus rule over its own copy of the records, and no computer is in charge ([D-235](decisions.md#phase-2-requirements-september-to-november-2026)). |
| review queue | The pool of doubtful fields, such as flagged or disputed fields and Final fields that the random check draws. Nobody reviews from it directly: a coordinator creates review batches from it. | A Final field that the random check draws enters the review queue with that reason ([D-1085](decisions.md#design-points-fixed-before-the-code)). |
| training run | One attempt to train a model on a dataset version with one configuration. A run waits Queued while the hardware is busy, and Interrupted after a stop that nobody chose. | An Interrupted run leaves the hardware to the next queued run, and once retried it queues behind the runs waiting ([D-1022](decisions.md#phase-2-requirements-september-to-november-2026)). |
| record | One fact a person creates, such as an answer, a flag, a deployment, a person or a role. A record never changes once written: a change is a newer record that supersedes it, except a coordinator's signed blanking. | An annotator's answer to a field is one record, written in an envelope of eight fields ([D-580](decisions.md#records-and-trust)). |
| record file | The JSON Lines file in which one computer sends the records its person created since its last send, at most one every fifteen minutes unless an act is urgent. Every computer checks it on arrival and never changes it. | Each exchange packs the new records of a folder into one record file, named by its upload day, time, key and a counter ([D-582](decisions.md#phase-2-requirements-september-to-november-2026)). |
| notary stamp | A signed time certificate from an outside time-stamp authority; the later of a record file's two stamps fixes when the file arrived (TC-16). | Two notaries stamp every record file, and no computer's own clock decides anything ([D-371](decisions.md#records-and-trust)). |
| outbox | Where a person's answers, flags and messages wait, in order, on her computer when the connection drops. A power cut or closing PACHA loses nothing. | While the cloud store refuses writes, an annotator's answers, flags and messages wait in the outbox and leave when it accepts them again ([D-594](decisions.md#phase-2-requirements-september-to-november-2026)). |
| fingerprint | The SHA-256 hash of some bytes, written as 64 hexadecimal characters; a record's fingerprint hashes its line as written in the record file ([D-1092](decisions.md#design-points-fixed-before-the-code)). | The last line of a record file lists the fingerprint of each record, and the computer's key signs that list ([D-953](decisions.md#records-and-trust)). |
| Ed25519 signature | A digital signature that a computer makes with its private key and that anyone who holds its public key can check; it fails if any signed byte changes ([D-581](decisions.md#records-and-trust)). | A computer signs the first line of a record file and the list of its records' fingerprints. |
| verdict | The result of a check: for a record file, accepted or rejected with a reason; for one record of an accepted file, matches or differs. | The check of a file with a changed first line gives the verdict «rejected: signature fails». |
| event sourcing | A way of keeping data in which every change is stored as an event that never changes, and the current state is derived from the events. | Annotation stores every answer as a record and derives the state of each field from the answers with the consensus rule ([D-235](decisions.md#phase-2-requirements-september-to-november-2026), [D-1050](decisions.md#technology-of-the-modules)). |
| CQRS | Command-query responsibility segregation: one model for writing and separate models for reading, kept up to date from what was written. | Annotation writes to the record files and answers queries from SQLite read models rebuilt from them ([D-265](decisions.md#records-and-trust), [D-1050](decisions.md#technology-of-the-modules)). |
| event bus | A component that hands each new event to the parts that subscribe to its type, so the part that writes the event does not know who listens. | When Media writes that a card was imported, the event bus hands the record to Models and datasets, which runs the current model on the card ([D-833](decisions.md#phase-2-requirements-september-to-november-2026), [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| checkpoint (of a module) | The arrival position of the last record a module handled: the later notary stamp of the record's file, with the record's identifier to break ties ([D-1091](decisions.md#design-points-fixed-before-the-code)). The module keeps it in its own file and catches up from it at every start. It differs from the checkpoint of a training run, the saved state of a model at an epoch ([D-815](decisions.md#phase-2-requirements-september-to-november-2026)). | After a power cut, the Field register reads the records that arrived after its checkpoint, and a record it already handled changes nothing (C52 of [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| arrival check and verdict | The check that every computer makes on each arriving record against the state at its arrival stamp. Its verdict is «counts» or «not counted», with a reason ([D-370](decisions.md#records-and-trust)). | An answer from a revoked key arrives not counted and stays in the history. |
| record handler | One module's reaction to one record type: a class that writes the module's file from each record of that type. | Media's handler of reference distances writes the distance into Media's file ([D-1088](decisions.md#design-points-fixed-before-the-code)). |
| shared kernel | A small model that two or more bounded contexts build against together, kept to what crosses their boundaries (Learning Domain-Driven Design, Ch. 4). | PACHA's shared kernel holds the record envelope, the verdict, the typed identifiers and the read-only views ([D-1038](decisions.md#technology-of-the-modules)). |
| WAL mode | SQLite's write-ahead log: a commit goes first to a log beside the file, so a reader keeps its view of the last commit while a writer works. | Media writes a card's rows while Annotation reads Media's file through a view, and neither waits. The outbox commits every append in WAL mode before the act shows as saved ([D-577](decisions.md#records-and-trust)). |
| digest of a file | The SHA-256 of what a module's file holds: its version, its statements and its rows, independent of the order in which the rows arrived. | A test rebuilds Annotation's file from the records in another order and finds the digest of the live file (QA-4). |
| row model | A Peewee class that maps one table, so the code reads and writes its rows as objects. | `CardRow` maps the table `card` of Media's file. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Publication and analysis reads the Field register's deployments through a view and never writes them ([D-1038](decisions.md#technology-of-the-modules), [D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems (Learning Domain-Driven Design, Ch. 10). | Models and datasets is a domain model: a dataset version's draw, an acceptance against its targets and a run's states are its units. |
| active record | A pattern of business logic in which each object loads and saves its own row of the database, for data whose structure is complex and whose rules are simple (Learning Domain-Driven Design, Ch. 10). | Media keeps cards, media and sequences as active records and maps their rows with Peewee ([D-1087](decisions.md#design-points-fixed-before-the-code)). |
| transaction script | A pattern of business logic with one procedure for each operation (Learning Domain-Driven Design, Ch. 10). | Publication and analysis exports a package as one procedure that reads the other contexts' read models and writes the files ([D-204](decisions.md#phase-2-requirements-september-to-november-2026), [D-792](decisions.md#phase-2-requirements-september-to-november-2026)). |
| service layer | A layer of application code that runs each operation over the active records and holds the logic that controls them (Learning Domain-Driven Design, Ch. 10). | The service layer of Media holds the import pipeline, which stops and resumes the import of a season file by file (IFR-1). |
| local API | The interface through which the Electron window calls the Python core on the same computer. | The window calls record_sequence_answers at its own address of the local API (S1 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| launch key | The secret that the window hands the core at each start, and that every request to the local API carries (S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A request without it gets HTTP status 401. |
| role matrix | The table that states which role may make which act ([D-190](decisions.md#phase-2-requirements-september-to-november-2026)). | The row of create_person asks for the coordinator role. |
| enforcement point | The one place in the core that checks every act against the role matrix ([D-190](decisions.md#phase-2-requirements-september-to-november-2026)). | An annotator's request to export the dataset is refused there and recorded. |
| OpenAPI document | A machine-readable description of every address, input and output of an HTTP interface, which FastAPI generates from the code. | `window/src/shared/api/openapi.json` lists `/media/import_card` with its parameters, and the window's types are generated from it. |
| strict mode | Pydantic's validation that refuses a value whose type differs from the declared one, where the default mode would convert it ([D-1047](decisions.md#rules-of-the-code)). | A result whose count arrives as `true` is refused, where the default mode would take it as 1. |
| Rust crate | A package of Rust code; PACHA keeps one, which Python calls through PyO3. | The crate's consensus vote adds the integer points of every answer to a field ([D-1044](decisions.md#technology-of-the-modules), [D-1046](decisions.md#technology-of-the-modules)). |
| ports and adapters | An architecture that keeps the domain model in the centre and puts storage and outside systems behind interfaces, the ports, each served by an adapter. | Models and datasets runs its models behind one port, with the model runtimes on a laptop and the job kit on an HPC as adapters ([D-477](decisions.md#phase-2-requirements-september-to-november-2026), [D-1050](decisions.md#technology-of-the-modules)). |
| microkernel | An architecture with a stable core that holds the domain, and plug-ins that each do one job behind one contract (Head First Software Architecture, Ch. 8). | The Python core holds the data and rules of Models and datasets, and the models worker is the plug-in that only runs models ([D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| pipe | A channel between two processes on one computer that carries a stream of messages. | The Python core sends job sheets to the models worker over a pipe, and the model, its metrics and the job's progress come back ([D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| job sheet | A message that lists everything one model job needs, so the worker runs it without opening a database ([D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A training job sheet lists a dataset version's labels, the paths of its media and the settings. |
| job kit | The bundle that an ML practitioner copies to an HPC: an .sbatch script, the job sheet and a lock file of exact package versions ([D-477](decisions.md#phase-2-requirements-september-to-november-2026), S3 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The kit's script trains on the HPC and writes the model into a folder named after its run, with the run's identifier and checksums ([D-479](decisions.md#phase-2-requirements-september-to-november-2026)). |
| HPC | A high-performance computer: a cluster that runs large jobs from a queue, often without a screen ([D-477](decisions.md#phase-2-requirements-september-to-november-2026)). | PACHA reaches an HPC only through a job kit. |
| SLURM | The job scheduler of many HPC clusters, which queues each submitted job and runs it when its resources are free. | The ML practitioner submits the kit's .sbatch script, and SLURM runs it as a job on the HPC ([D-477](decisions.md#phase-2-requirements-september-to-november-2026)). |
| queue | A list of items that wait their turn and leave in a set order. | The queue of heavy tasks holds the waiting training runs in order, and when one ends Models and datasets sends the next job sheet ([D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| anticorruption layer | A translation layer that keeps an outside system's model out of a context's own model (Learning Domain-Driven Design, Ch. 4). | Models and datasets maps each category of a public model onto the organisation's species before the model is registered (relation L18 of the context map). |
| conformist | A relation in which a context takes an outside party's model or protocol as it is, because it cannot change it (Learning Domain-Driven Design, Ch. 4). | PACHA takes RFC 3161 as the time-stamp authorities define it (relation L22). |
| open-host service | A relation in which a context publishes its data in a public format, a published language, that consumers read without knowing its own model (Learning Domain-Driven Design, Ch. 4). | Publication and analysis exports Camtrap DP 1.0.2 packages that GBIF can read (relation L19). |
| Camtrap DP | The published data standard for camera-trap data, which PACHA's export writes ([D-083](decisions.md#phase-11-the-business-model-august-to-september-2026), [D-084](decisions.md#phase-11-the-business-model-august-to-september-2026)). | An export is a Camtrap DP 1.0.2 package that frictionless validates before it leaves. |
| GBIF | The Global Biodiversity Information Facility, the international network that publishes biodiversity data, camera-trap data among them, in standard formats such as Camtrap DP. | A package meant for publication needs a data licence that GBIF accepts: CC0, CC BY 4.0 or CC BY-NC 4.0 (UC-11 V4). |

## Seven modules run in one Python core

PACHA runs its seven bounded contexts as seven modules of one Python core. Each module is a package with its own dependencies and tests, and import-linter refuses any import across packages. A package boundary costs less to move than a process boundary. Two requirements force one process boundary, around the worker: inference runs outside the window (IFR-2), and the job kit runs the worker on an HPC ([D-479](decisions.md#phase-2-requirements-september-to-november-2026)). No requirement separates the other six modules at run time ([D-1039](decisions.md#technology-of-the-modules)).

The following table gives each module, what it does, its pattern of business logic and its technology ([D-1050](decisions.md#technology-of-the-modules) and the context map):

| Module | What it does | Pattern | Technology |
|---|---|---|---|
| BC1 Annotation (core) | Turns the media of a season into Final fields. The module shares sequences out as batches and assignments, collects answers and decides with the consensus rule. | Event-sourced domain model with CQRS. | Python; Rust consensus vote; SQLite read models. |
| BC2 Synchronisation and membership (core) | Lets every computer write the organisation's one store in its own cloud folders, with no server. The module signs, stamps, sends and checks record files, and keeps who belongs to the organisation in which role. | Event-sourced domain model with CQRS; storage providers behind an anticorruption layer. | Python; Rust record check; cryptography, rfc3161-client and keyring; rclone. |
| BC3 Models and datasets (core) | Registers imported models, builds dataset versions from answers, trains, evaluates and accepts models, and sets the current model of each job. The module runs inference on laptops or, through the job kit, on an HPC. | Domain model behind ports and adapters. | Python; PyTorch trains and ONNX Runtime runs inference ([D-1045](decisions.md#phase-3-domain-modelling-november-2026)); uv and SLURM for the job kit; no Rust yet. |
| BC4 Field register (supporting) | Keeps the record of the field work: cameras, stations, surveys and the deployments it rebuilds from the visits logged in Epicollect5, the phone form of the field visits. | Active record behind a service layer, with CQRS for its two stores. | Python; Peewee; requests for Epicollect5; no Rust yet. |
| BC5 Media (supporting) | Brings each memory card's photos and videos into the store, fingerprints them and groups them into sequences. The module keeps them safe through verified backups. | Active record behind a service layer, with CQRS for its two stores ([D-1087](decisions.md#design-points-fixed-before-the-code)). | Python; Rust digests; Pillow, pi-heif, PyAV; Peewee; rclone's encrypted remote for backups. |
| BC6 Publication and analysis (supporting) | Reads the whole corpus at a chosen evidence level, computes the survey figures and publishes Camtrap DP packages and camtrapR tables. | Transaction scripts in three layers. | Python; DuckDB inside the core ([D-1055](decisions.md#technology-of-the-modules)); NumPy, SciPy, Matplotlib, XlsxWriter, frictionless. |
| BC7 Desktop shell (supporting) | Hosts every module's screens in one window. The shell runs and lists background work, gathers notices, updates PACHA and keeps the measurement log. | Transaction scripts in three layers. | TypeScript, React built by Vite, and Electron for screens and updater, with electron-builder and electron-updater; Python in the core for its records ([D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |

## Three processes run on every computer

The screens run in Electron, which matches the Figma design closely and whose screens are tested with Playwright, Storybook and axe ([D-1049](decisions.md#technology-of-the-modules)). The window, the core and the worker make three processes. The following table gives each process, what it holds and the reason:

| Process | What it holds | Decisions and reasons |
|---|---|---|
| Electron window | The screens of every module, installation and self-update. The window starts the core and hands it the key of the launch (S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and closing the window leaves PACHA in the system tray. | [D-1049](decisions.md#technology-of-the-modules): Electron matches the Figma design. [D-1060](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a closed window keeps PACHA working. |
| Python core | The seven modules, the event bus, the local API and the Rust crate. The core holds every module's data, including the lists of the Desktop shell. | [D-1039](decisions.md#technology-of-the-modules): module boundaries stay cheap to move inside one application. [D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the shell's lists live here, so PACHA recovers from one place. |
| Models worker | Python with ONNX Runtime. The worker runs detection, tracking, filling, inference, training and evaluation from job sheets, and never opens a database. | [D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a job has one way in and one way out. S5 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): PyTorch comes only to computers that train. |

The local API is a FastAPI service over HTTP and WebSocket. The API answers only on the computer, with a new key at each launch, and offers one address per operation of the operations catalog, named as the catalog names it ([D-1050](decisions.md#technology-of-the-modules), S1 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The screens use TypeScript types generated from the Pydantic models of the core.

The core keeps the data and rules of Models and datasets, and the worker only runs models. A job then has one way in and one way out, on a laptop and on an HPC ([D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The worker reads media files and never opens a database, as the Rust code never does. Annotation reads the current model of each job from the core while no worker runs ([D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Only the core turns results into signed records (S10 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

The core starts the worker when a job arrives and stops it when none waits (S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A quick request, such as the detection of the sequence an annotator opens, runs ahead of a long run, which keeps its place (S7 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The installer carries ONNX Runtime only; PyTorch arrives as a training pack, checked by its signature, on computers that train (S5 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Model weights and dataset versions live in the shared folder, with one local folder per model and per version. A run cuts its crops when it reads them and never stores them (S6 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

Closing the window keeps the core and the worker running, so that a long run started before a weekend finishes unattended ([D-1060](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). PACHA then stays as an icon in the system tray, and «Salir de PACHA» in the tray quits after the warning about running work ([D-1060](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-592](decisions.md#phase-2-requirements-september-to-november-2026)). PACHA keeps the computer awake while heavy work runs (S8 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

The core keeps the lists of background work, the queue of heavy tasks, the notices and the measurement log in the Desktop shell's own file. A task's record then sits with the work it describes, and PACHA recovers from one place after a power cut ([D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-577](decisions.md#records-and-trust)). Publication and analysis runs inside the core, with DuckDB under a memory limit, because no requirement forces a fourth process ([D-1055](decisions.md#technology-of-the-modules)). The limit keeps PACHA within the 8 GB of the reference laptop (TC-4). If the measurement of the first week shows the local API slowing during an analysis, the analysis moves to a worker that the core starts on demand ([D-1055](decisions.md#technology-of-the-modules)).

PACHA makes a playable preview of every clip format that Chromium, the browser engine inside Electron, cannot play ([D-1049](decisions.md#technology-of-the-modules)). Each computer makes its own previews and never uploads them (S11 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). PyInstaller builds the Python core, and electron-builder packs one installer per system ([D-1050](decisions.md#technology-of-the-modules)).

## A saved record is the event between modules

Every act is already a record ([D-265](decisions.md#records-and-trust)), so the record is the event. The module that writes a record does not know who listens, and each module that must react subscribes to the record's type, whether the record was written on this computer or arrived from another ([D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Modules stay uncoupled and a later reaction is one more subscriber; the cost is that no single function shows a workflow, because its knowledge spreads across the modules that react ([D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), Head First Software Architecture, Ch. 4).

Each module that writes records hands them to Synchronisation and membership. That module writes them into the outbox and the record files, signs and stamps each file it sends, and checks each file that arrives, in Rust, before it counts ([D-370](decisions.md#records-and-trust), [D-581](decisions.md#records-and-trust), [D-1046](decisions.md#technology-of-the-modules)). The event bus then hands each new record to every subscriber. The records flow diagram below draws this path.

The shared kernel holds that path, except the exchange with the cloud store and the arrival check, which Synchronisation and membership adds. The following table gives each part, where its code lives and the decisions it follows:

| Part | What the code does | Code | Decisions |
|---|---|---|---|
| Envelope | `Record` holds the eight fields of the envelope and refuses a value that breaks a rule, such as an identifier other than a UUID version 7 or a time without its zone. `make_record` takes the time and the identifier from the trusted clock. | `shared_kernel/records.py` | [D-580](decisions.md#records-and-trust), [D-371](decisions.md#records-and-trust) |
| Trusted clock | `TrustedClock.now` gives the time that PACHA trusts, and `marked_now` gives it with its `TimeMark`: checked when the outside sources agree, unchecked from a network drive's own clock, and estimated from the computer's clock plus its last known error. A module that must keep the mark asks `marked_now`, as the record of an answer sets `Answer.timeEstimated` when the mark is estimated (UC-02 E12.1). | `shared_kernel/services.py` | [D-371](decisions.md#records-and-trust), C13 of [D-1066](decisions.md#rules-of-the-code) |
| Line and fingerprint | `encode_record` writes the eight fields, in their order, as one line of compact JSON in UTF-8. `fingerprint_of` hashes the line as written, and no code writes a record again to check it. | `shared_kernel/records.py` | [D-1092](decisions.md#design-points-fixed-before-the-code) |
| Outbox | `RecordOutbox.append` stores each record's line and fingerprint in the outbox's own SQLite file before it returns, and the file's WAL mode and full flushing keep that act through a kill or a cut. `withdraw` takes back only the records that no record file carries and reports each carried record as sent, since another computer may receive it. | `shared_kernel/services.py` | [D-577](decisions.md#records-and-trust), S2 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Record file | `write_record_file` writes the signed first line, the records' lines byte for byte, and a last line with their fingerprints, the Ed25519 signature and the two stamps, which the exchange adds. The signature covers the first line and the fingerprints, so a blanked body keeps it valid. | `shared_kernel/record_files.py` | [D-581](decisions.md#records-and-trust), [D-953](decisions.md#records-and-trust) |
| Whole files | `RecordOutbox.write_file` writes the records that `records_for` listed into the key's next file, flushes that file under a partial name, renames the file and only then remembers it, so after a cut the next call writes the file again whole. A record counts as carried from the transaction in which `write_file` reads its line, and the record waits until `remove` takes the file's records out after the upload. | `shared_kernel/services.py`, `shared_kernel/record_files.py` | [D-577](decisions.md#records-and-trust) |
| Event bus | `RecordBus` hands each record to the subscribers of its type twice: `hand_on_waiting` with the SHA-256 of the line that the outbox stored, and `catch_up` as an `Arrival`, which adds the arrival key, the verdict and the SHA-256 of the line in the stamped file. A failing subscriber leaves the others to finish, and the call then raises every failure. | `shared_kernel/bus.py` | [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), C16 of [D-1066](decisions.md#rules-of-the-code), [D-370](decisions.md#records-and-trust), [D-1092](decisions.md#design-points-fixed-before-the-code) |
| Subscriber | `Subscriber` hands each record to the handler of its type, with the line's fingerprint for a `LineHandler`, and commits the handler's rows and the checkpoint in one transaction. Each `<Module>Subscriber` composes one with two constants: `HANDLERS` maps each record type to its handler, and `REBUILT` names, by table, the rows that those handlers derive from records. | `shared_kernel/bus.py`, `<module>/subscriber.py` | C11 and C13 of [D-1066](decisions.md#rules-of-the-code) |
| Checkpoint | The table `subscriber_checkpoint` of each module's file keeps the arrival position of the last record that the subscriber went past, with the count of records that had arrived up to it. At every start and after each arrival, the subscriber reads the records after its checkpoint, in arrival order. | `shared_kernel/bus.py`, `<module>/tables.py` | C52 of [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](decisions.md#design-points-fixed-before-the-code) |
| Declaration of reactions | The table `subscriber_reactions` keeps each record type with the qualified name of its handler, and the rows of `REBUILT`. At a start that finds another declaration kept, the subscriber clears the derived rows and the checkpoint, then replays every record. | `shared_kernel/bus.py`, `<module>/tables.py` | C13 of [D-1066](decisions.md#rules-of-the-code), [D-694](decisions.md#phase-2-requirements-september-to-november-2026) |

The design left four points of the outbox to the code. A record that waits in the outbox has no verdict yet, since each computer reaches its verdict on arrival ([D-370](decisions.md#records-and-trust)). The outbox asks a folder rule for each record's folder (C17 of [D-1066](decisions.md#rules-of-the-code)). The outbox keeps the series of the key's files beside its records, so a computer restored from a backup finds, through `remembers_sending`, a file of its key that it does not remember (UC-10 E12). The outbox keeps its own file, `outbox.sqlite3`, which no update rebuilds from the record files (S2 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The waiting records are in no uploaded record file yet ([D-577](decisions.md#records-and-trust)), and a memory of sent files rebuilt from the record files would hide a restore from a backup (UC-10 E12).

The folder rule keeps what only coordinators may read out of the shared folder ([D-354](decisions.md#privacy-and-storage)). The core's `folder_rule_of` gives a `TypeFolderRule`, which sends each record type of `FOLDER_TABLE` to the coordinators' folder and every other record to the shared folder. `FOLDER_TABLE` lists the Field register's records for coordinators, such as `StationForCoordinators`, which carries a station's exact position, and Media's `BackupPassword` record. No start-up passes this rule yet: the core still opens with `BEFORE_SYNCHRONISATION`, whose folder rule refuses every record. The task that gives `KernelPorts` the real history and the organisation's folders must pass `folder_rule_of`, since `OneFolder` would send the private records to the shared folder.

A record handled twice changes nothing, and the checkpoint moves only at arrival (C52 of [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A handler never commits and derives its rows from the records that count ([D-235](decisions.md#phase-2-requirements-september-to-november-2026), [D-370](decisions.md#records-and-trust)). The rows after a waiting and an arrived handing therefore equal the rows after the arrived handing alone. A waiting record whose arrival check fails, for example one signed by a key revoked during the wait, loses the rows it gave while it waited.

A record can still land before a checkpoint, when the cloud store lists its file late or its notary stamp comes with a later file ([D-597](decisions.md#phase-2-requirements-september-to-november-2026)). The count beside the checkpoint then grows. For example, Annotation's checkpoint stands at 10:40 with 120 records counted, and a file stamped 10:30 lands: the history now holds 121 records up to 10:40. The subscriber then clears the rows of `REBUILT` and its checkpoint, and replays every arrived record and the waiting ones. Those rows therefore always equal one replay in arrival order ([D-694](decisions.md#phase-2-requirements-september-to-november-2026)). Synchronisation and membership keeps a checkpoint too.

Rows that no record gives, such as the exchange log of Synchronisation and membership or a download that the Desktop shell starts itself, stay, because no replay could rebuild them. One table can hold both kinds of row. The Desktop shell's file keeps the background work ([D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), where the shell lists a training run from the run's record, beside a download of a new version that the shell starts itself. For such a table, `REBUILT` gives the column and the values that mark the derived rows, here the kind `Training`, and the replay clears only those rows. A table that only the handlers write takes `EVERY_ROW`, and the replay clears it whole.

The replay rebuilds each derived row from the records alone, so it undoes any change that no record gives inside that row. The Desktop shell's own operations make such changes in its file ([D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `cancel_task`, `dismiss_task`, `retry_task` and `recover_background_work` set the state of a listed task, and `mark_notices_read` marks a notice read, each without a record. For example, a person dismisses a failed training run, which then counts as cancelled (UC-50 V4.2). One late record replays the run's records, and the run shows Failed again.

The design left four points of the bus to the code. The bus reads the records through two protocols, `ArrivedRecords` and `WaitingRecords`, which the exchange of Synchronisation and membership implements; until then, the tests plug in fakes (C12 of [D-1066](decisions.md#rules-of-the-code)). The count beside the checkpoint is new, because an arrival key alone cannot tell a record handled already from one that landed late. When a record lands late, the subscriber replays every arrived record into the rows of `REBUILT`, as it does after an update replaces the file (S2 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), so late records must stay rare. Every call of the bus runs on the thread that made it, because Python's sqlite3 lets a connection serve only the thread that opened it; PACHA's start therefore makes the bus on the thread that opens the module files.

A reaction that a later version adds also covers the records that arrived before the update, because the subscriber compares its declaration with the kept one at every start, as the planner ruled on 18 November 2026 under [D-1114](decisions.md#how-the-coding-runs). When they differ, the subscriber clears its checkpoint and the rows that the kept or the current `REBUILT` names. The subscriber then replays every arrived record in arrival order and hands the waiting records again in the order this computer made them, as after a late record ([D-694](decisions.md#phase-2-requirements-september-to-november-2026)). For example, a version that adds the Desktop shell's notice for a refused visit lists that notice for the visits refused before the update, and the download that the shell started itself stays. A version that changes what a handler derives writes a new handler class and names it on its line in `HANDLERS` (C13 of [D-1066](decisions.md#rules-of-the-code)), so the declaration changes with that line and nobody raises a number by hand. A first start and an unchanged declaration replay nothing more, and an update that changes a module's tables still replaces its file (S2 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

The Desktop shell's own operations change the state of a task and the read mark of a notice without a record, so the shell keeps those changes outside the derived rows ([Desktop shell design](design/desktop-shell.md)).

The following table gives what each module reacts to:

| Module | Reacts to | Decisions and reasons |
|---|---|---|
| Models and datasets | A card record: it runs the current model on the card, on the computer that imported it, as a task the person can follow and cancel. | [D-833](decisions.md#phase-2-requirements-september-to-november-2026): the model runs right after an import. [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the record is the event. |
| Field register | Card records and verified copies (relation L11 of the context map). | [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the writer of a record does not know who listens. |
| Media | Answers (relation L9) and reference distances: it writes the distance into its own file. | [D-1088](decisions.md#design-points-fixed-before-the-code): the Field register writes the record, and Media writes its own file. |
| Desktop shell | Card records, and refused acts, which become notices (relation L6). | [D-370](decisions.md#records-and-trust): a refused act reaches the person as a notice. |
| Annotation; Publication and analysis | Their own kinds of record, as these also arrive from other computers. | [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): subscribers receive records from any computer. |

## Each module writes its own SQLite file

Each module keeps its data in one SQLite file that only that module writes ([D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). SQLite lets one writer change a file at a time, so separate files let two modules write at the same moment without waiting for each other. The boundary of a module is a file that no other module can write ([D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), Head First Software Architecture, Ch. 7). The record files are the write side and the SQLite read models are the read side, rebuilt from the record files ([D-265](decisions.md#records-and-trust), [D-1050](decisions.md#technology-of-the-modules)).

A module reads another's data only through that module's views, from its file opened read-only ([D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The data structures of the views sit in the shared kernel beside the record envelope, and import-linter refuses any other read ([D-1038](decisions.md#technology-of-the-modules)). Between contexts of one team, a partnership can wash the boundaries out over time; a shared kernel keeps them, because it writes the integration contracts down ([D-1038](decisions.md#technology-of-the-modules), Learning Domain-Driven Design, Ch. 4). The cost is that a change to a view runs the integration tests of every module that reads it ([D-1038](decisions.md#technology-of-the-modules)).

An update of PACHA that changes a module's tables rebuilds only that module's file from the record files (S2 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A first start after such an update may take up to the hour that QA-8 allows for re-deriving the states of 100,000 sequences ([D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

### Where the code keeps each file

The code keeps the rule in the following parts:

| Part | Where | What it does |
|---|---|---|
| The opener of each module | `open_own_file` in `src/pacha/<module>/tables.py` | Opens `<data folder>/<module>.sqlite3` for writing in WAL mode, and each commit waits for the disk, so an act is on the disk before PACHA shows it saved ([D-577](decisions.md#records-and-trust)). The Field register and Media open it through Peewee, with one row model per table ([D-1087](decisions.md#design-points-fixed-before-the-code)); the other modules use Python's `sqlite3`. |
| The tables | `TABLES` in the same file | One STRICT table per entity class, with an `id` and a column per attribute, and the two tables of the subscriber, for its checkpoint and its reactions, written by `python -m tools.module_tables --design PATH` from the class diagrams. |
| The file rules | `src/pacha/shared_kernel/files.py` | Creates the tables, keeps their version in the file, writes each value in its column form, reads it back into its type and gives the digest of a file. |
| The views | `src/pacha/shared_kernel/views.py` | Each view keeps an `OwnerFile`, which opens the owner's file as a `mode=ro` URI for each read, so SQLite refuses any write through a view ([D-1038](decisions.md#technology-of-the-modules)). `AnalysisFiles` opens several files read-only in DuckDB for Publication and analysis ([D-1050](decisions.md#technology-of-the-modules)). |
| The test helper | `tests/support/module_files.py` | Arranges rows in any module's file through its owner's opener, so a task tests its reads before the owner's commands exist. |

The generator places each link of a class diagram by the rules of `tools/module_tables/rules.py`. A link goes to a column at its many end, or else at its optional end, named after the other end's role. Two many ends, or a note that says so, give a table of pairs; an association class keeps both ends in its own table. A kind of a general class keeps its own attributes in its own table, under the `id` of its general row. No column declares a foreign key, because a read model replays the records in their arrival order, which may name a row before its own record arrives ([D-265](decisions.md#records-and-trust)).

A column keeps each value in a fixed form, so that SQL compares values as Python does. An instant is UTC text to the microsecond, a duration a count of microseconds, a bool 0 or 1, and a set or an interval JSON. Publication reads with DuckDB through DuckDB's sqlite extension, which PACHA ships and never downloads while it runs (C17 of [D-1066](decisions.md#rules-of-the-code)). `scripts/check.sh` and `scripts/nightly.sh` install the extension into `build/duckdb-extensions` before the tests, so no test reaches the network ([D-1119](decisions.md#rules-of-the-code)).

### How an update rebuilds one file

Each file carries the version of its tables in SQLite's `user_version`, and `tools/module_tables/versions.json` raises a module's version only when its statements change. At its opening, a file of another version loses its tables and gets the current ones, empty, in one transaction. The new tables hold no checkpoint, so the module's subscriber replays the record files from the first, and an update rebuilds only that module's file (S2 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The digest of a file covers its version, its statements and its rows read in the order of their values. Every table is STRICT, so each column keeps one type, and that order ranks no two different values as equal. A file rebuilt in any order therefore has the digest of the live file, and so do the files of two computers that hold the same records (QA-4).

## Rust implements three loops

Python calls one Rust crate through PyO3, and maturin builds the crate into one package per system. The Rust code takes bytes and arrays, returns arrays and never opens a database; each rule exists once, so PACHA keeps no Python copy of a Rust function ([D-1046](decisions.md#technology-of-the-modules)). Two measures bound the speed: a new computer checks about 16,000 record files in under 6 minutes (QA-4), and a laptop re-derives 100,000 sequences within an hour after a rule change (QA-8). Every other part stays in Python until the measurement of the first week says otherwise ([D-1042](decisions.md#phase-3-domain-modelling-november-2026)).

The following table gives the three loops:

| Loop | Module | What it does | Decisions and reasons |
|---|---|---|---|
| Record-file check | Synchronisation and membership | Gives a verdict for each arriving file and for each of its records: the file's form, the signer's key, its Ed25519 signature and its place in the series, then each record's fingerprint. `rust/src/record_file.rs` holds it, and Python calls it as `pacha_loops.check_record_file`; the crates ed25519-dalek, sha2 and serde_json do the work. | [D-1046](decisions.md#technology-of-the-modules): the check is Rust from the first day, against 16,000 files in under 6 minutes (QA-4). [D-583](decisions.md#phase-2-requirements-september-to-november-2026): every arriving file passes it before it counts, and [D-581](decisions.md#records-and-trust) and [D-953](decisions.md#records-and-trust) fix the form of the file and the signed list of fingerprints. |
| Consensus vote | Annotation | Adds the points of the answers on one field, given as whole millionths, and returns each option's total and number of answers. `rust/src/vote.rs` holds it, and Python calls it as `pacha_loops.add_vote_points`. | [D-1046](decisions.md#technology-of-the-modules): the vote is Rust from the first day, and Python keeps no copy of the sum. [D-1044](decisions.md#technology-of-the-modules): integer points make the fingerprints of every computer match. |
| Media digests | Media | Computes the SHA-256, SHA-1, MD5 and QuickXorHash of one media file's bytes in one call, with rayon running the four digests at once. `rust/src/digests.rs` holds the loop, which Python calls as `pacha_loops.digest_media`; the crates sha2, sha1 and md-5 give the first three digests, and PACHA's own code gives QuickXorHash. | [D-1046](decisions.md#technology-of-the-modules) and [D-1051](decisions.md#technology-of-the-modules): Rust computes the digests in parallel and replaces a library with no release since 2022. [D-584](decisions.md#phase-2-requirements-september-to-november-2026): Google Drive reports MD5, SHA-1 and SHA-256, and OneDrive only QuickXorHash. |

For each answer on a field, the consensus vote takes two numbers: the position of the option that the answer chose, and the answer's points in whole millionths ([D-1044](decisions.md#technology-of-the-modules)). The points are the log-odds of the author's [reliability](glossary.md#bc1-annotation) r: the natural logarithm of the odds r / (1 - r), which divide the chance of a right answer by the chance of a wrong one ([D-272](decisions.md#consensus-and-review)). An annotator at 0.80 has odds of 0.80 / 0.20, or 4, and adds ln 4, which is 1,386,294 millionths. An expert at 0.97 has odds of 0.97 / 0.03, or 32.33, and adds 3,476,099 millionths.

Three annotators for option 0 and one expert for option 1 give option 0 a total of 4,158,882 from three answers, and option 1 a total of 3,476,099 from one. Each total is a 128-bit integer, so no sum rounds or wraps, whatever the order of the answers ([D-1044](decisions.md#technology-of-the-modules)). Annotation then decides from the totals and counts when a field becomes Final.

The record-file check takes three inputs: a file's bytes, the 32-byte public key of the computer that signed the file and, when the caller holds one, the fingerprint of the previous file in the series. The check returns a verdict for the file and one for each record. The check applies these rules in order and stops at the first that fails:

1. The first line is the JSON object of [D-581](decisions.md#records-and-trust) and names format 1. A file of another format belongs to the adapter that Synchronisation and membership keeps for it ([D-1093](decisions.md#design-points-fixed-before-the-code)).
2. The first line names the key that is the SHA-256 of the public key given.
3. Each line ends with a line feed, the file holds at least one record, and the last line is the JSON object of [D-581](decisions.md#records-and-trust). The last line must hold the field `stamps`, a list that stays empty while the file waits for its stamps, and Python verifies the stamps ([D-371](decisions.md#records-and-trust), [D-597](decisions.md#phase-2-requirements-september-to-november-2026)).
4. The last line lists one fingerprint for each record line.
5. The Ed25519 signature verifies over the first line and the listed fingerprints. The verification is strict, so a key of small order, which signs any message for anyone, fails.
6. The first line names the previous file that the caller holds. A caller that holds no predecessor passes none and checks the file again once the predecessor arrives (UC-10 E14).

A file that passes gets one more verdict for each record. The record matches when its line hashes to its listed fingerprint, and it differs when it does not. A coordinator who blanks an answer leaves a differing record in a file whose signature still holds ([D-953](decisions.md#records-and-trust)). The check never reads what a record says, so it cannot tell a blanking from an edit, and the caller counts a differing record only when a signed blanking explains it (UC-10 V7, E13). The check also returns the file's own fingerprint, which the next file of the series names ([D-581](decisions.md#records-and-trust)).

For example, an annotator's file 2 holds three answers. The caller passes the fingerprint of file 1, and the file passes with three matching records. A person who changes the first line's `"number":2` to `"number":3` breaks the signature, and the check rejects the file. A coordinator who blanks the second answer keeps the signature valid, and the check reports that record as differing.

## The C4 diagrams, from the system to its parts

The C4 model draws the architecture at three zoom levels, then adds a dynamic and a deployment view. Each diagram below keeps to about a dozen boxes.

### Level 1: PACHA among its people and outside systems

Three groups of people use PACHA, and PACHA uses seven outside systems ([D-1049](decisions.md#technology-of-the-modules)):

```mermaid
flowchart LR
  A["Annotators, experts<br/>and specialists"] -->|"answer, review"| P
  C["Coordinators"] -->|"import, publish"| P
  M["ML practitioners"] -->|"train models"| P
  P["PACHA<br/>desktop application<br/>on each computer"]
  P -->|"packages"| U["Camtrap DP and<br/>camtrapR users"]
  P -->|"checks the clock"| T["Time servers"]
  P -->|"syncs, rclone"| S["Cloud storage<br/>Google Drive, OneDrive"]
  P -->|"stamps, RFC 3161"| N["Time-stamp<br/>authorities"]
  P -->|"reads forms"| E["Epicollect5"]
  P -->|"job kits carried by<br/>the ML practitioner"| H["HPC job queues"]
  P -->|"downloads weights"| W["Third-party<br/>model publishers"]
```

### Level 2: the three processes and their files

People use only the window, and the core writes the local files: module data files, record files and the media store ([D-1049](decisions.md#technology-of-the-modules), [D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-265](decisions.md#records-and-trust)):

```mermaid
flowchart LR
  P["People who use PACHA"] -->|"screens"| W
  subgraph S["PACHA on each computer"]
    W["Electron window"] -->|"local API"| C["Python core"]
    C -->|"job sheets, pipe"| K["Models worker"]
    C -->|"writes its own files"| D[("Module data files<br/>SQLite, one per module")]
    C -->|"writes records"| R[("Record files and outbox<br/>signed JSON Lines")]
    C -->|"media, previews"| M[("Local media store")]
    K -->|"reads media"| M
  end
  C -->|"syncs, rclone"| CS["Organisation's cloud storage"]
  C -->|"job kits carried by<br/>the ML practitioner, SLURM"| H["HPC job queues"]
  C -->|"reads, stamps, downloads"| X["Epicollect5, time-stamp<br/>authorities, model publishers,<br/>time servers"]
```

### Level 3: the components of the Python core

The local API routes each call to a module. No module imports another, and the modules share the event bus, the shared kernel and the Rust crate ([D-1039](decisions.md#technology-of-the-modules), [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1038](decisions.md#technology-of-the-modules), [D-1046](decisions.md#technology-of-the-modules)):

```mermaid
flowchart LR
  W["Electron window"] -->|"HTTP, WebSocket"| API["Local API<br/>one address per operation"]
  API --> MOD
  subgraph MOD["Seven modules, one package each"]
    BC1["BC1 Annotation"]
    BC2["BC2 Synchronisation<br/>and membership"]
    BC3["BC3 Models and datasets"]
    BC4["BC4 Field register"]
    BC5["BC5 Media"]
    BC6["BC6 Publication<br/>and analysis"]
    BC7["BC7 Desktop shell"]
  end
  MOD -->|"write and subscribe<br/>to records"| BUS["Event bus"]
  MOD -->|"read views"| K["Shared kernel<br/>envelope, verdict,<br/>identifiers, views"]
  MOD -->|"PyO3"| R["Rust crate"]
```

Two links of Level 2 continue at this level: Models and datasets sends job sheets to the models worker over the pipe, and each module writes its own SQLite file ([D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

### How records flow between modules

A module writes a record, Synchronisation and membership files it, and the bus hands it to every subscriber ([D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), C52 of [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)):

```mermaid
flowchart LR
  W["Modules that write<br/>BC1, BC3, BC4, BC5, BC6"] -->|"records"| S["BC2 Synchronisation<br/>and membership"]
  S -->|"writes, signs, stamps"| F[("Record files<br/>and outbox")]
  S -->|"checks each arriving file"| R["Rust crate"]
  F -->|"each new record, and at start<br/>the records after each checkpoint"| B["Event bus"]
  B -->|"by record type"| X["Modules that react,<br/>each with its checkpoint"]
  F <-->|"rclone"| C["Cloud store"]
```

### Where background work waits

Four queues hold what waits: the list of background work and the queue of heavy tasks in the Desktop shell's file, the HPC queues and the outbox ([D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), S7 and S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)):

```mermaid
flowchart LR
  W["Electron window"] -->|"shows the lists"| D[("Desktop shell file<br/>list of background work,<br/>queue of heavy tasks")]
  M["Models and datasets"] -->|"reads the order, read-only view"| D
  M -->|"job sheets, pipe"| K["Models worker"]
  M -->|"records the run, writes the kit"| J["HPC job kit"]
  J -->|"queued by the ML practitioner"| Q["SLURM queue"]
  Q -->|"model and checksums, rclone"| C["Cloud store"]
  C -->|"results claimed by run identifier"| M
  S["Synchronisation<br/>and membership"] -->|"writes each record"| O[("Outbox")]
  O -->|"every 15 minutes at most,<br/>urgent acts at once"| C
```

A training run waits as Queued, and an Interrupted run waits for «Reintentar» and then queues behind the runs waiting ([D-815](decisions.md#phase-2-requirements-september-to-november-2026), [D-1022](decisions.md#phase-2-requirements-september-to-november-2026), [D-1090](decisions.md#the-model-and-how-it-is-reviewed)). When a heavy run ends, Models and datasets reads the order of the queue through the shell's read-only view and sends the next job sheet itself ([D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Synchronisation and membership receives every five minutes ([D-583](decisions.md#phase-2-requirements-september-to-november-2026)).

### One answer reaches every computer

Every computer that holds the same records reaches the same review queue, because the random check draws from three values that every computer holds ([D-235](decisions.md#phase-2-requirements-september-to-november-2026), [D-1085](decisions.md#design-points-fixed-before-the-code)):

```mermaid
sequenceDiagram
  actor A as Annotator
  participant W as Electron window
  participant API as Local API
  participant N as Annotation
  participant O as Outbox
  participant B as Event bus
  participant C as Consensus rule
  participant Q as Review queue
  participant S as Cloud store
  participant X as Another computer
  A->>W: 1 answers the fields of a sequence (UC-02)
  W->>API: 2 record_sequence_answers (HTTP)
  API->>N: 3 routes the call to Annotation
  N->>N: 4 creates an Answer record per field
  N->>O: 5 the record joins the outbox, through Synchronisation and membership
  O->>B: 6 Synchronisation and membership hands it to the bus
  B->>C: 7 recomputes the fields it touches (Rust vote)
  C->>Q: 8 doubtful or drawn fields enter the queue
  O->>S: 9 synchronise signs, stamps and sends (rclone, RFC 3161)
  S->>X: 10 received within five minutes (rclone)
  X->>X: 11 checked in Rust, handed on in stamp order
  X->>X: 12 the consensus rule recomputes with the same rule version
  X->>X: 13 the same entries enter the review queue
```

### Where each part runs

Each computer runs the same three processes. A GPU workstation is a full installation with the training pack and needs no job kit, and an HPC runs the kit through SLURM ([D-1049](decisions.md#technology-of-the-modules), S4 and S5 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-477](decisions.md#phase-2-requirements-september-to-november-2026)). The shared folder in the cloud store holds the record files, media, model weights, dataset versions and new versions of PACHA ([D-263](decisions.md#privacy-and-storage), [D-592](decisions.md#phase-2-requirements-september-to-november-2026), S6 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)):

```mermaid
flowchart LR
  subgraph PC["Each computer: Windows, macOS or Linux"]
    W["Electron window"] --> C["Python core"]
    C --> K["Models worker"]
    C --> F[("Module data files, record files<br/>and outbox, local media store")]
  end
  G["GPU workstation<br/>full installation<br/>and training pack"]
  CS["Cloud store, Google Drive or OneDrive<br/>shared folder: records, media, weights,<br/>dataset versions, new versions of PACHA"]
  H["HPC<br/>job kit and SLURM queue"]
  X["Outside services<br/>time servers, time-stamp authorities,<br/>Epicollect5, public model sources"]
  PC <-->|"rclone"| CS
  G -->|"rclone, like any computer"| CS
  H <-->|"rclone, dataset in, model out"| CS
  PC -->|"job kit carried by the ML practitioner"| H
  C --> X
```

Each installer carries the window, the packed core and rclone, and PACHA starts its core by itself ([D-1050](decisions.md#technology-of-the-modules), [D-263](decisions.md#privacy-and-storage)). The following table gives what each installer holds, as `window/electron-builder.yml` packs it:

| Part | Where it sits in the installer | What it is | Decisions |
|---|---|---|---|
| Window | `resources/app.asar` | The built main process, preload script and page, with the window's production packages. | [D-1049](decisions.md#technology-of-the-modules) |
| Core | `resources/core/pacha-core` | `python -m pacha.local_api`, packed by PyInstaller from `installer/core.spec`, with no tool and no training pack. FFmpeg 9.0.2 under the LGPL and pi-heif, the decoder-only build of pillow-heif, read the media, since the wheels of PyAV and pillow-heif link the GPL encoders x264 and x265. | C49 of [D-1075](decisions.md#repository-release-and-documents), TC-2 |
| rclone | `resources/rclone/rclone` | rclone v1.76.0 with its licence notice. The window names it in `PACHA_RCLONE`, which no part of the core reads yet: the core starts no rclone until a person can sign in to the cloud store. | [D-263](decisions.md#privacy-and-storage) |
| Licences | `resources/licences/FFmpeg.txt`, `resources/licences/pi-heif/` | The licences that the LGPL asks to travel with its libraries: FFmpeg's, and pi-heif's notices of libheif and libde265, which the core loads as libraries of their own. | TC-2 |

Windows gets an NSIS installer for one person, which needs no administrator right, macOS a disk image with an ad hoc signature, and Linux an AppImage (C46 to C48 of [D-1075](decisions.md#repository-release-and-documents)). C47 asks for disk images for Apple silicon and Intel; only Apple silicon has one, for macOS 14 or later, since Intel Macs wait for an ONNX Runtime wheel ([contributing](contributing.md#a-version-tag-builds-the-three-installers-on-githubs-machines)). The models worker joins the core with its own task. An installed PACHA starts in the following order (S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1060](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)):

1. The window takes the single-instance lock of its data folder; a second launch shows the first one's window and ends, because only one core may write the modules' files ([D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).
2. The main process makes a new launch key and starts `pacha-core` with `PACHA_DATA_DIR` set to `<data folder>/core`, `PACHA_RCLONE` set to the bundled rclone, and the key on the core's standard input.
3. The core reports its port, and the main process connects the bridge to the local API and relays the socket `/changes` to every page. Until then, and after a failed start, each call answers `core-unavailable`.
4. Closing the window keeps the core running, and the tray icon's «Abrir PACHA» opens the window again, a [refinement](screens/application-frame.md#refinements-depart-from-the-figma-where-it-lacks-a-state-or-conflicts-with-a-decision) of the Figma.
5. «Salir de PACHA» closes the core's input, waits up to 10 s for the core to close its files, then ends PACHA.

A development window from `npm run dev` or the journeys starts no core. `bash scripts/installer.sh` builds the installer of the system that runs it, installs it into a folder of its own, and then tests what it carries: pip-licenses on every package of the core's build environment, license-checker-rseidelsohn on the window's packages, the packed core with and without the launch key, and the smoke journey `window/e2e/installed-app.spec.ts` on the installed PACHA. Only pi-heif may carry the LGPL, because each library that it bundles is a file of its own under the LGPL; the core leaves setuptools out, whose inner copies of other packages no check reads. The nightly run calls the script on the node, and a version tag calls it on GitHub's machines for the three installers ([D-1104](decisions.md#repository-release-and-documents), [contributing](contributing.md#a-version-tag-builds-the-three-installers-on-githubs-machines)). The warning about running work before «Salir de PACHA» quits waits for the list of background work ([D-592](decisions.md#phase-2-requirements-september-to-november-2026)).

## Boundaries between parts, pair by pair

Each row is one pair of parts that meet at a boundary, T1 to T21. The Pair column names the part that starts the exchange, an arrow, the part it calls, and the technology after «by». The Reading column says what each side may assume. The following four tables group the pairs by the kind of boundary.

### Process boundaries

The following table gives the pairs between the processes and between Python and Rust:

| ID | Pair | What crosses | Decisions and reasons | Reading |
|---|---|---|---|---|
| T1 | Electron window → Python core, by FastAPI over HTTP and WebSocket. | Every catalog operation at its own address, and the Desktop shell's records that the window shows. | [D-1049](decisions.md#technology-of-the-modules): the core runs as a local service that the window calls. [D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the lists stay in the core, so the window only shows them. | The window holds no data and sends each command to its address. The core answers only calls from this computer that carry the key of the launch (S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| T2 | Python core → models worker, by Pydantic messages over a pipe. | Job sheets out; the model, its metrics and each job's progress back. | [D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the worker never opens a database, so a job has one way in and one way out. S10 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): only the core turns results into signed records. | The core hands over a job sheet and keeps every record. The worker reads media files and only computes. |
| T3 | Python → Rust crate, by PyO3, inside the core process. | Bytes and arrays for the three loops; arrays come back. | [D-1046](decisions.md#technology-of-the-modules): Rust implements the record-file check, the consensus vote and the media digests, and each rule exists once. | Python calls Rust for the three loops only. Rust computes, returns and never opens a database. |
| T20 | Local API → the module that serves an operation, by FastAPI routers. | Each call with its parameters, such as record_sequence_answers of UC-02 (annotate a sequence), and the module's answer. | S1 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): one address per operation of the catalog. [D-1039](decisions.md#technology-of-the-modules): each module is a package of its own context. | The local API holds no business rule: it checks each input, admits each act through the role matrix of Synchronisation and membership ([D-190](decisions.md#phase-2-requirements-september-to-november-2026)), and routes the call. Each module serves only the operations of its own context. |

For the exchange, the core composes `FoundedExchange` over Synchronisation and membership's file, the outbox, the bus and the services of `ExchangeServices`: the cloud store, the folders, the notaries and the stamp check. The bus reads the arrivals and the waiting records from that same file, so every module catches up from the history that the exchange keeps ([D-1091](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

The package `src/pacha/local_api/` holds the core's side of T1 and the routing of T20. The core starts as `python -m pacha.local_api`: the window names the data folder in `PACHA_DATA_DIR` and writes the launch key on the core's standard input, and the core answers with `{"port": <port>}` on its standard output (S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Standard input keeps the key out of the process list, where any program can read a command line. The following table gives each part and its file:

| Part | File | What it does | Decisions |
|---|---|---|---|
| Route table | `operations.py` | Reads each public method of the seven services as one operation, with a strict Pydantic model of its parameters. A method counts only when its name has the catalog's form, lower-case words joined by «_», such as `import_card`. | S1 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1047](decisions.md#rules-of-the-code) |
| Addresses and guards | `app.py` | Serves each operation at `POST /<module>/<operation>`, such as `/media/import_card`, and checks each result against the operation's type in strict mode. Two guards refuse a web page (a request with `Origin` or `Sec-Fetch-Site`) and a request without the key, before routing. | S1 and S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Enforcement point | `enforcement.py` | Reads the actor's roles in force through Synchronisation's people view and refuses an act outside them; each refusal becomes one log line with actor, action and time. A role counts while its grant is in force at the trusted time, so a specialist's role ends at her end date ([D-278](decisions.md#phase-2-requirements-september-to-november-2026)). | [D-190](decisions.md#phase-2-requirements-september-to-november-2026), [QA-5](quality-attributes.md#qa-5-and-the-enforcement-point) |
| Composition | `core.py` | Opens each module's file, the outbox and the bus, subscribes each module, and makes each service; one table row per module carries its adapters, and one thread runs every call, as the bus requires. Every service except Publication and analysis takes parts, which the table after this one names with their stand-ins. | [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), C13 of [D-1066](decisions.md#rules-of-the-code) |
| Local store's stand-in | `local_store_without_erasure.py` | Serves Annotation's local store: a take reads the free room of the store's disk, and the erasure of a message's text answers 501. The class keeps its own file, so `core.py` stays under Pylint's limit of 1,000 lines. | [D-593](decisions.md#phase-2-requirements-september-to-november-2026), [D-1114](decisions.md#how-the-coding-runs) |
| Stand-ins | `stand_ins.py`, `media_stand_ins.py` | Serves each part of a service that a later task builds; each call raises `NotImplementedError`, which answers 501. Media's three stand-ins keep their own file, since all the stand-ins in one file once went over Pylint's limit of 1,000 lines. | [D-1114](decisions.md#how-the-coding-runs), C12 of [D-1066](decisions.md#rules-of-the-code) |
| Clock before a sign-in | `no_trusted_time.py` | `NoTrustedTime` refuses `now`, `marked_now` and `check` with `TimeSourceError`, which answers 503, until a sign-in gives the storage's time. It keeps its own file, so `core.py` stays under Pylint's limit of 1,000 lines. | [D-371](decisions.md#records-and-trust) |
| Shell's disk lock | `shell_disk_lock.py` | Serves the Desktop shell's disk-lock port with Synchronisation's disk lock, since no module imports another's adapter. The class keeps its own file, so `core.py` stays under Pylint's limit of 1,000 lines. | [D-959](decisions.md#phase-2-requirements-september-to-november-2026), C14 of [D-1066](decisions.md#rules-of-the-code) |
| Changes socket | `changes.py` | Pushes `{"list": "notices"}` and the other three lists of the Desktop shell to every open window when a list changes. | [D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Handing outbox | `handing_outbox.py` | Writes an act's records to the outbox, then hands them to the bus; the composition gives it to Annotation, the Field register, Models and datasets and Media as their outbox. It keeps a file of its own, so `core.py` stays under Pylint's limit of 1,000 lines. | [D-577](decisions.md#records-and-trust), [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Start | `__main__.py` | Binds 127.0.0.1 on a port that the system chooses, reports it, and stops when the window closes the core's input. The log `<data folder>/pacha.log` keeps each refused act, dated in UTC, and no line per call. | S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1119](decisions.md#rules-of-the-code) |

A stand-in serves a part that a later task builds, and it refuses every call until that task replaces it. The following table gives the parts that `core.py` hands each of the six services, and the stand-ins among them:

| Service | Parts | Stand-ins |
|---|---|---|
| Synchronisation and membership | The trusted clock, the outbox, the bus, the keyring's secure store, the interface's locale, rclone's storage provider, the system's disk lock and the kernel's `AssignmentView` over Annotation's file. | The provider's store, `NoStoreSignedIn`, raises `CloudStoreError` until a person signs in to a storage, so an act writes nothing outside PACHA's files ([D-263](decisions.md#privacy-and-storage)). `AssignmentView` reads no assignment until a task builds Annotation's views, so `update_person` answers 501 when it sets a person inactive. |
| Annotation | The trusted clock, this computer's key, `LocalWorkTables`, which keeps the unsaved work, the last batch sizes and the guide's marks in Annotation's file, and `HandingOutbox`, which writes each act's records to the outbox, then hands them to the bus ([D-577](decisions.md#records-and-trust)). A take reads the people view, the kernel's `MediaView`, and `LocalStoreDisk` over the disk of Media's local store, and a partition reads the owners' views through `PartitionViews` and its lock marks through `LockMarkFiles` ([D-904](decisions.md#phase-2-requirements-september-to-november-2026)). | `LocalStoreWithoutErasure` answers 501 to the erasure of a message's text, and no part serves a batch's limit yet. |
| Field register | The trusted clock, this computer's key, `HandingOutbox`, the people view, the kernel's `OrganisationView` over Synchronisation's file, `CardView` over Media's file, `MediaView` over the files of Media and Annotation, and `AnswerView` over Annotation's file. | `EpicollectNotBuilt` serves the organisation's Epicollect5 project, which no adapter reads yet ([D-363](decisions.md#phase-2-requirements-september-to-november-2026)), and `SecretPlacesNotBuilt` the places of its client secret ([D-677](decisions.md#phase-2-requirements-september-to-november-2026)). The people view's display names and every read of `MediaView` and `AnswerView` beyond a deployment's last confirmed time answer 501 until a task builds them. |
| Models and datasets | The trusted clock, this computer's key, `HandingOutbox`, and the kernel's `OrganisationView` over Synchronisation's file and `MediaView` over the files of Media and Annotation. | `ModelsPartsNotBuilt` serves the public model source, the cloud store's removal of a weights file and the weights files that the cloud store holds. `MediaView` gives no free room until a task builds the read, so that read answers 501. |
| Media | The trusted clock, this computer's key, `HandingOutbox`, the card folder's adapter, `LocalMediaStore` in the folder `media` of the data folder, `ShellWork` over the shell's file, `RegisterVisits` over the Field register's file, `AnnotationAssignments` over Annotation's file, and the kernel's `ComputerView` and `OrganisationView` over Synchronisation's file; the default grouping interval of `OrganisationView` answers 501 until a task builds the read. `HandingOutbox` also takes back the records of a cancelled import, and the shell's file opens before the first service. | `MediaPartsNotBuilt` serves `CardWork` and `ChangeViews`, the reads of other modules' data about a card, and each read of `RegisterVisits` beyond a visit, its deployment and the deployment's visits answers 501. `MediaCloudNotBuilt` serves the cloud store, which no adapter reaches yet, and `BackupPlacesNotBuilt` the backup places, whose adapter needs the folders of the local store and of the cloud store after a person signs in. |
| Desktop shell | The trusted clock, Synchronisation's disk lock, the people view and `ViewReadings`, which reads access as a role in force. | `PendingWorkNotBuilt` and `SearchNotBuilt` serve the waiting work and the searchable names. No module serves a task's outside facts or an evaluation's finished runs yet, so `ViewReadings` gives no facts and answers 501 for the runs. |

Each outcome of a call has one status and a body that names it, so the window shows the Spanish text of that name. The following table gives the statuses:

| Outcome | Status | Body |
|---|---|---|
| A result | 200, or 204 for a command | The result as JSON, or none. |
| An exception of the contract, such as `UpdateSignatureInvalid` | 409 | `{"exception": "UpdateSignatureInvalid"}`; the OpenAPI document lists the operation's names. |
| An act outside the actor's roles | 403 | `{"exception": "ActOutsideRole"}` |
| An input that breaks the strict model, or a rule between its values that the screen assures, such as a kind of account for a network drive | 422 | `{"exception": "InvalidInput", "problems": [...]}`, without the refused value. A broken rule gives the kind `precondition`, and its service raises the kernel's `InvalidInputError`. |
| An input whose identifier names nothing, a precondition that the screen assures, such as a task that no list holds or an organisation that this computer never joined | 404 | `{"exception": "UnknownIdentifier"}`; a service raises the kernel's `UnknownIdentifierError`. |
| An operation that its task has not built | 501 | `{"exception": "OperationNotBuilt"}` |
| A result outside the operation's declared type, a fault of the core | 500 | `{"exception": "CoreFault"}`; the log names the operation, never the value. |
| An act that must date something, or an act of a person who holds a dated grant, while no source states the trusted time | 503 | `{"exception": "TrustedTimeUnknown"}`, as before the computer joins an organisation ([D-371](decisions.md#records-and-trust)). |
| An act that the cloud store does not answer, or for which the secure store refuses a key | 503 | `{"exception": "CloudStoreUnavailable"}` or `{"exception": "SecureStoreUnavailable"}`. B1 of `create_person` gives the cloud store's failure to the local API; the design names no failure of the secure store, so the local API answers it the same way. |

The role matrix lives in `src/pacha/synchronisation/role_matrix.py`. The command `python -m tools.role_matrix <design folder>` writes it from two sources, and 605 of the 665 operations ask for a role. A contract's preconditions on the actor's roles in force give 437 rows; each role condition joined by «and» at the top of a precondition counts, also when the contract names the actor through a definition, such as `a_person = PeopleView[coordinator]`. The actors of the use-case flows that call an operation give the other 168 rows, as the [design of Synchronisation and membership](design/synchronisation-and-membership.md#the-role-matrix-comes-from-the-contracts-and-the-use-cases) explains. The remaining 60 operations keep no row and admit any caller: 32 that any person may call and 28 that take no person. Eight preconditions stay in their operations, and the command lists them. Four ask a role only under a condition on the input, such as an expert who changes only a survey's design ([D-606](decisions.md#phase-2-requirements-september-to-november-2026)), and four read the roles of other people named in the input, such as the keeper of a backup place.

Most of the kernel's parts in `KernelPorts` start as stand-ins too. The bus reads the arrivals and the waiting records from Synchronisation and membership's file, where the exchange keeps them. The clock states no time until a sign-in gives the storage's time ([D-371](decisions.md#records-and-trust)). This computer's key stays empty, and no record carries that empty key: `Record` refuses a key that is not 64 hexadecimal digits, and the clock refuses an act before it makes a record. The eight stand-ins of `stand_ins.py` and `media_stand_ins.py` raise `NotImplementedError`, which answers 501.

### Records between modules

The following table gives the pairs that carry records, from the module that writes one to the review queue it reaches:

| ID | Pair | What crosses | Decisions and reasons | Reading |
|---|---|---|---|---|
| T4 | Module → module, relations L1 to L17, by the Pydantic models of the shared kernel, each view reading its module's SQLite file opened read-only. | Reads through the views, and records as the events that other modules subscribe to ([D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | [D-1038](decisions.md#technology-of-the-modules): a module reads another only through views, so the boundaries hold. [D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): only the owner writes its file. | A module reads another only through its views. A module learns what happened from the records it subscribes to; import-linter refuses any other import. |
| T13 | Module that writes records → Synchronisation and membership, by the record envelope of the shared kernel. | Annotation acts, run, model and dataset records, field-register records, card and media records, and package and licence records. | [D-265](decisions.md#records-and-trust): everything people create is a record. [D-580](decisions.md#records-and-trust): one envelope of eight fields: identifier, type, type version, author, computer key, time made, record superseded and body. | The writer does not know who sends or who listens ([D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Synchronisation and membership gives each record its place in the outbox. |
| T14 | Synchronisation and membership → record files and outbox on disk, as JSON Lines. | Each new record into the outbox, and each record file sent or received. | [D-577](decisions.md#records-and-trust): every act is on disk before it shows as saved, so a file half written or half uploaded is rebuilt from the outbox. [D-581](decisions.md#records-and-trust): a signed first line, the records, and a last line with the Ed25519 signature and two RFC 3161 stamps. | Synchronisation and membership alone writes the record files. The stamps are taken just before upload, so a file in the outbox has none yet ([D-583](decisions.md#phase-2-requirements-september-to-november-2026)). |
| T15 | Record files and outbox → event bus, inside the core process, in order and without a network. | Each new record, written here or verified from another computer, and at every start the records after each module's checkpoint. | [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the bus does not know who listens. C52 of [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) and [D-1091](decisions.md#design-points-fixed-before-the-code): each module catches up from the record files. | The record files hold every record, so a module can always catch up. The design contracts of Phase 5 decide which call puts a record on the bus. |
| T16 | Event bus → each subscribing module, by subscription to a record type. | The records in the reactions table above, each module keeping its checkpoint in its own SQLite file. | C52 of [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a record handled twice changes nothing. [D-1091](decisions.md#design-points-fixed-before-the-code): a record whose file waits for its stamp is handled when the stamp arrives. | A module reacts on its own, and a later reaction is one more subscriber ([D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The design contracts of Phase 5 list every subscriber. |
| T21 | Consensus rule → review queue, both in Annotation, on every computer. | Each doubtful field with the reason that sent it, such as a random check. | [D-235](decisions.md#phase-2-requirements-september-to-november-2026): the rule runs on every computer over its own answers, and no computer is in charge. [D-1085](decisions.md#design-points-fixed-before-the-code) and [D-1095](decisions.md#design-points-fixed-before-the-code): the draw uses the sequence's identifier, the arrival stamp of the record that made its last field Final, and the rule version in force when that record arrived. | Computers that hold the same records and the same rule reach the same queue. Nobody can tell before answering which sequences the random check draws, and PACHA keeps no record of the draw. |

### Queues and the HPC

The following table gives the pairs that carry background work:

| ID | Pair | What crosses | Decisions and reasons | Reading |
|---|---|---|---|---|
| T17 | Desktop shell records → its two lists, as rows of the shell's own SQLite file, which only the shell writes ([D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | Each task with its progress and time left (QA-9), synchronisation as a task that cannot be cancelled, and the order of the heavy tasks. | [D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the lists live in the core. [D-577](decisions.md#records-and-trust): PACHA recovers every task from this one file after a power cut. | The window only shows the lists, through the local API and the WebSocket. The lists stay in the core while the window is closed ([D-1060](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| T18 | Models and datasets → the Desktop shell's queue of heavy tasks, by the shell's read-only view. | The order of the queue and the task that holds the hardware; an Interrupted run leaves the hardware to the next queued run ([D-1022](decisions.md#phase-2-requirements-september-to-november-2026)). | [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): when a heavy run ends, Models and datasets sends the next job sheet itself. S7 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a quick request runs ahead of a long run. | Models and datasets reads the order and never writes the queue. The Desktop shell alone writes it. |
| T19 | Job kit script on an HPC → the organisation's cloud store, by rclone with the practitioner's own storage account. | The dataset version in; the model out, in a folder named after the run, with the run's identifier and the checksums of what it used. | [D-479](decisions.md#phase-2-requirements-september-to-november-2026): PACHA records the run before the kit leaves and matches results by identifier and checksums. [D-480](decisions.md#phase-2-requirements-september-to-november-2026): the kit carries no connection to the organisation's folder. | PACHA refuses a model that matches no run. Whether the compute nodes of an HPC reach the internet stays open (Q172); if only the login node does, the script fetches the data before it queues the job ([D-479](decisions.md#phase-2-requirements-september-to-november-2026)). |

### Outside parties

The following table gives the pairs with systems outside PACHA:

| ID | Pair | What crosses | Decisions and reasons | Reading |
|---|---|---|---|---|
| T5 | Synchronisation and membership → storage providers (Google Drive, OneDrive), by rclone through its remote-control interface, driven with requests, which also calls the Drive API and Microsoft Graph; anticorruption layer. | Record files, media, the providers' hashes and who can open each folder. | [D-263](decisions.md#privacy-and-storage): rclone, bundled with PACHA, is the single connection to the cloud store on all three systems, used only for copying. [D-1051](decisions.md#technology-of-the-modules): every dependency is well maintained. | PACHA's model never sees file identifiers or permission formats, and the providers see only folders and files. Each organisation registers its own client, because Google retires rclone's shared one in 2026 ([D-772](decisions.md#phase-2-requirements-september-to-november-2026)). |
| T6 | Synchronisation and membership → time-stamp authorities, by rfc3161-client, which builds each request and checks each reply against the authorities' root certificates; conformist. | A record file's fingerprint out, and a time-stamp token back. | [D-371](decisions.md#records-and-trust): two authorities stamp each record file, so no computer's clock decides. [D-581](decisions.md#records-and-trust): a record file ends with the computer's signature and the two stamps. | PACHA takes RFC 3161 as given, and the authorities see only the fingerprint. A file without its two stamps waits for them or for a coordinator's witness (UC-10 E11). |
| T7 | Epicollect5 → Field register, by requests on its read-only interface; anticorruption layer. | The entries uploaded or edited since the last read, within 500 entries a request and 5 requests a minute. | [D-363](decisions.md#phase-2-requirements-september-to-november-2026): a coordinator confirms every entry that PACHA maps. [D-634](decisions.md#phase-2-requirements-september-to-november-2026): the limits are 500 entries a request and 5 requests a minute. | The register maps the form's free-text questions onto its own model, and a changed form lists its changed questions (UC-13). Epicollect5 is read and never written. |
| T8 | Models and datasets → HPC job queues, by an .sbatch script in an environment that uv builds ([D-1045](decisions.md#phase-3-domain-modelling-november-2026)); conformist. | The kit out, and the results back, matched to their run by identifier and checksums. | [D-477](decisions.md#phase-2-requirements-september-to-november-2026): the script runs PACHA's own worker from the same job sheet as on a laptop. S3 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the kit carries a lock file, so the HPC builds the worker that made the kit. | PACHA takes SLURM's job format as given. The HPC runs the same worker as a laptop, and a GPU workstation needs no kit (S4 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| T9 | Publication and analysis → Camtrap DP consumers such as GBIF, by a Camtrap DP 1.0.2 package; open-host service. | The deployments, media and observations tables with the package descriptor, generalised places, and no media that show people. | [D-084](decisions.md#phase-11-the-business-model-august-to-september-2026): Camtrap DP is the published language, and it stays out of PACHA's storage schema. [D-1050](decisions.md#technology-of-the-modules): frictionless validates each package before it leaves. | PACHA translates its model into the published standard, and consumers read only the standard. The translation drops batches, assignments and history, which the standard cannot express ([D-083](decisions.md#phase-11-the-business-model-august-to-september-2026)). |
| T10 | Publication and analysis → camtrapR users, by camtrapR's record and camera tables; open-host service. | Both tables, with each period without work as a problem period. | [D-982](decisions.md#phase-2-requirements-september-to-november-2026): PACHA writes the camera table in camtrapR's own format and notes that the R script runs cameraOperation with hasProblems = TRUE. | PACHA writes the consumer's own format. The note on hasProblems = TRUE travels with the tables. |
| T11 | Third-party model publishers → Models and datasets, by requests; anticorruption layer. | Weights, a declared list of categories and a licence. | [D-1051](decisions.md#technology-of-the-modules): every dependency is well maintained. S12 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): public models download with requests. | The layer maps each category onto the organisation's species before the model is registered. Publishers change their contract often, from MegaDetector v5 to v6 to SpeciesNet. |
| T12 | Time servers → Synchronisation and membership, by a small query in PACHA's own code (S12 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)); conformist. | The time, which PACHA checks against the cloud store's replies. | [D-371](decisions.md#records-and-trust): three time servers cross-check the cloud's time. [D-372](decisions.md#phase-2-requirements-september-to-november-2026): the check runs when PACHA opens and then every hour. | PACHA takes the time protocol as given. The servers answer everyone the same way. |

## Later decisions replace seven statements of the originals

Where a later decision and an original disagree, the later decision governs. The following table lists the seven cases:

| Original says | Later decision | Reason |
|---|---|---|
| [D-1042](decisions.md#phase-3-domain-modelling-november-2026): every context is built in Python in version 1.0, until a measurement fails. | [D-1046](decisions.md#technology-of-the-modules): Rust implements the record-file check, the consensus vote and the media digests from the first day. | Every other part still waits for the measurement of the first week, as [D-1042](decisions.md#phase-3-domain-modelling-november-2026) says. |
| [D-1043](decisions.md#phase-3-domain-modelling-november-2026): PySide6 draws the screens. | [D-1049](decisions.md#technology-of-the-modules): the screens are TypeScript with React, in Electron. | Electron matches the Figma design closely, and its screens are tested with Playwright, Storybook and axe. |
| [D-1039](decisions.md#technology-of-the-modules): the models worker is the one separate process. | [D-1049](decisions.md#technology-of-the-modules): PACHA runs as three processes, the Electron window, the Python core and the models worker. | Electron matches the Figma design closely, and its screens are tested with Playwright, Storybook and axe. |
| [D-1050](decisions.md#technology-of-the-modules): Publication and analysis runs over DuckDB in its own process. | [D-1055](decisions.md#technology-of-the-modules): it runs inside the Python core, with DuckDB under a memory limit. | No requirement forces a fourth process, and DuckDB is built to run inside its caller. |
| [D-1050](decisions.md#technology-of-the-modules): Models and datasets runs in the models worker. | [D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): its data and rules stay in the core, and the worker only runs models. | A job then has one way in and one way out, on a laptop and on an HPC. |
| [D-1050](decisions.md#technology-of-the-modules): the Desktop shell is Electron. | [D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): its lists live in the core, in the shell's own file; the window only shows them. | A task's record sits with the work it describes, and PACHA recovers from one place. |
| C52 of [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a module keeps the number of the last record it handled. | [D-1091](decisions.md#design-points-fixed-before-the-code): the checkpoint is the arrival position of that record: the later notary stamp of its file, with the record's identifier to order ties. | Every computer shares that order, so every computer catches up the same way. |
