<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

# Code layout: each operation is one method of its module's service class

## Overview

This page says which file of the Python core holds each operation, class and type. The generator `tools/skeletons` wrote the skeletons of the catalog's first 665 operations from the design files, and `tools/skeletons/operations.json` lists all 684 operations of today's catalog. Each operation is one public method of its module's service class, with the catalog's signature and its design contract in its docstring, and a body that raises `NotImplementedError` until the task that builds the operation fills it ([D-1114](decisions.md#how-the-coding-runs)). The local API will give each such method an address of its own (S1 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The shared kernel holds the types that cross module boundaries: the catalog's identifiers, enumerations and DTOs, the views and the record envelope ([D-1038](decisions.md#technology-of-the-modules), [D-1050](decisions.md#technology-of-the-modules)). A test checks that every operation exists exactly once, in its module, with the catalog's signature. The last section lists the points that the design leaves open, with the planner's decision on each ([D-1114](decisions.md#how-the-coding-runs)).

## Background

The following table defines each term that this page relies on, with one example from PACHA:

| Term | Definition | Example |
| --- | --- | --- |
| skeleton | A method or class with its final name, signature and docstring, whose body only raises `NotImplementedError`. | `DesktopShell.cancel_task` states its contract and raises `NotImplementedError`. |
| operations catalog | The list of the 684 system operations, each with its parameters and its result; the local API takes one address from each. | `cancel_task(member: PersonId, task: TaskId) -> None`. |
| design contract | The preconditions, postconditions and exceptions of one operation, with the use-case steps and decisions behind each. | `cancel_task` requires a task that runs or waits, and leaves it Cancelled or Stopping. |
| class diagram | The design classes of one module, with their attributes, their method signatures and their stereotypes: service, entity, value, view or port. | The class diagram of the Desktop shell holds 16 classes. |
| service class | The class whose public methods are its module's operations; its private methods are the internal steps that the class diagram gives it. | `DesktopShell._find_task` is a step of `cancel_task`. |
| DTO | A data transfer object: the data that an operation receives or returns, as a frozen Pydantic model in strict mode ([D-1047](decisions.md#rules-of-the-code)). | `get_background_task` returns the DTO `BackgroundTask`. |
| typed identifier | A type of its own for one kind of identifier, so mypy refuses a `PersonId` where a `TaskId` belongs (C7 of [D-1066](decisions.md#rules-of-the-code)). | `TaskId = NewType("TaskId", UUID)`. |
| read-only view | The class through which a module reads another module's data, from that module's file opened read-only ([D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The Desktop shell reads a person's roles through `PeopleView.roles_in_force`. |
| port | A protocol for an outside service, behind which a test plugs in a fake (C12 of [D-1066](decisions.md#rules-of-the-code)). | `DiskLockPort` hides the check that the disk is locked. |
| subscriber | The class of a module that reacts to records and keeps its checkpoint ([D-1091](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `DesktopShellSubscriber.checkpoint` holds an `ArrivalKey`. |
| ledger | The file `tools/skeletons/generated.json`, which keeps the fingerprint of every file that the generator wrote. | A service file whose fingerprint differs from the ledger's holds filled bodies, so the generator leaves it alone. |
| summary line | The first line of a docstring: one whole sentence that fits beside the opening quotes within 100 characters. | `Returns the acceptance targets in force.` |
| goal | The sentence of a design contract that states what its operation achieves, often from its actor's side. | The goal of `create_survey` reads «The coordinator creates a survey with its name, period, design and contributors.» |
| strike | A candidate concept that the conceptual model leaves out, with the rule of the book that excludes it ([domain model](domain-model/README.md)). | Strike S13 keeps notices and refused acts out of the model, so the class diagrams hold them as classes of their modules. |

## Each module keeps its operations in one service class

The service class of a module holds one public method per operation of the catalog, and nothing else in public. The private methods are the class diagram's internal steps of the service, which only the service calls. The following table gives each module's service:

| Module | Package | Service class | Operations | Internal steps |
| --- | --- | --- | --- | --- |
| BC1 Annotation | `pacha.annotation` | `Annotation` | 232 | 135 |
| BC2 Synchronisation and membership | `pacha.synchronisation` | `Synchronisation` | 66 | 39 |
| BC3 Models and datasets | `pacha.models` | `Models` | 158 | 63 |
| BC4 Field register | `pacha.field_register` | `FieldRegister` | 98 | 69 |
| BC5 Media | `pacha.media` | `MediaService` | 85 | 38 |
| BC6 Publication and analysis | `pacha.publication` | `Publication` | 31 | 22 |
| BC7 Desktop shell | `pacha.desktop_shell` | `DesktopShell` | 14 | 8 |

## Each module holds six files

The following table gives the six files of every module and the rule that shapes each:

| File | What it holds | Rule |
| --- | --- | --- |
| `service.py` | The service class: the operations first, in the catalog's order, then the internal steps. | S1 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): one address per operation. |
| `subscriber.py` | The subscriber, with its checkpoint, its map `HANDLERS` from record type to handler, and `REBUILT`, the rows or the columns that those handlers derive, by table. The Desktop shell builds its handlers from `REACTIONS` and `RUN_REACTIONS` in place of `HANDLERS`. | C52 of [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](decisions.md#design-points-fixed-before-the-code). |
| `domain.py` | Entities as classes with typed attributes, values as frozen data classes, the other classes of the class diagram, and the types that the module alone names without fields. A kind inherits from its general class. | C8 and C11 of [D-1066](decisions.md#rules-of-the-code). |
| `ports.py` | One protocol per outside service of the module. | C12 of [D-1066](decisions.md#rules-of-the-code). |
| `errors.py` | One exception per name that the module's contracts give, each a `ContractError`, with the contract's meaning. | The window shows the Spanish text of each name, so Ruff's rule N818, which asks for the suffix «Error», skips these files. |
| `tables.py` | The tables of the module's own SQLite file and `open_own_file`, which opens it for writing; the Field register and Media add one Peewee row model per table. `tools/module_tables` writes it from the class diagrams. | [D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026); [architecture.md](architecture.md#where-the-code-keeps-each-file) gives the rules. |

A module whose ports reach an outside service adds its adapters beside these files, with a table `ADAPTERS` that names the adapter of each port for the core's start-up (C12 and C13 of [D-1066](decisions.md#rules-of-the-code)). Media and Models and datasets keep them in `adapters.py`, and Synchronisation and membership in the folder `adapters/`, one file per outside service. The Field register's `adapters.py` holds the table, and the adapters sit beside it: `epicollect.py` and `epicollect_replies.py` read Epicollect5, and `client_apps.py` keeps the client app. Synchronisation's `adapters/coordinator_files.py` serves the register's `FolderFiles` over the cloud store.

Annotation's `adapters.py` holds its table `ADAPTERS` and the adapters beside it: `LocalStoreDisk` serves `LocalStore.free_bytes` and `LocalStore.read_disk`, `MessageTexts` serves `LocalStore.drop_text`, `AnnotationLocalStore` joins the two, `ErasedTextNotes` serves `BackupPort`, and `PartitionViews` serves `PartitionReads` over the owners' views. `LocalWorkTables` serves `LocalWorkStore` in `local_work.py`. Synchronisation's `adapters/lock_marks.py` serves Annotation's `LockHeartbeats` over the cloud store, and `local_api/annotation_parts.py` hands it to Annotation. Annotation adds `defaults.py`, the values that its subscriber writes when an organisation is founded: the first rule, the six default fields and their dependencies ([D-1098](decisions.md#design-points-fixed-before-the-code)).

Models and datasets adds six files beside its table: `model_source.py` serves the source of models, `local_models.py` the folders where each model keeps its weights, `downloads.py` the download of a public model, `model_reader.py` the reading of a model's file with ONNX Runtime, `public_models.py` the table of public models that a release can download (S6 and S12 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and `option_views.py` the lists that a run's scope is picked from. Models and datasets also keeps the messages to and from the models worker in `worker_messages.py`, which loads no database code, since the worker's package `pacha_worker` imports it ([D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

## The shared kernel holds what crosses modules

The following table gives the files of `pacha.shared_kernel`:

| File | What it holds |
| --- | --- |
| `identifiers.py` | 58 typed identifiers: the catalog's 57 and `AcceptanceTargetId`. PACHA's own identifiers are UUIDs version 7 ([D-580](decisions.md#records-and-trust)). The readable `BatchCode` and five identifiers from outside PACHA, such as `ComputerKeyId`, are text, and `RuleVersionNumber` is a number. |
| `enumerations.py` | 262 enumerations: the catalog's 246, with eight values that the conceptual model or the contracts add (O10), the 15 of the conceptual model that the catalog lacks, and `StoreWrites`, the cloud store's state that the enforcement point reads. |
| `dtos.py` | The catalog's 807 DTOs. |
| `values.py` | The interval, the arrival key, the fingerprint, four values of the conceptual model, the sent file that the outbox remembers, the readings of a deployment with its surveys, a sequence and a medium that a partition reads, those of an annotation batch and of a field's name, an answer that does not count, and 12 types that a view or two modules name without fields. |
| `pending_items.py` | `PendingItems`, which makes each item of a person's home and holds the one rule that counts the days of a wait. The modules that own the work call it ([D-1038](decisions.md#technology-of-the-modules)). |
| `role_grants.py` | `role_has_begun`, which compares a role's start with an instant at the precision of one second, `role_grant_at`, the one rule that gives a role grant's state at an instant and whether its role counts then, and `role_was_given`, which tells whether it gave the role by then. The people view and Synchronisation's rows call them, so the enforcement point and every module that reads a role apply them ([D-278](decisions.md#phase-2-requirements-september-to-november-2026)). |
| `author_roles.py` | `author_held_one_of`, which tells whether a record's author held a role that the record needs: at its arrival, or earlier if a coordinator's decision counts the record. Annotation asks it of takes and rejections, and `coordinators.py` of the acts of coordinators ([D-1114](decisions.md#how-the-coding-runs)). |
| `coordinators.py` | `CoordinatorsInForce`, which tells whether a coordinator made a record, its adapter over the people view and `blanking_counts`. Annotation and Models and datasets ask it of each blanked answer, and the Field register asks it of each survey's record, where it is the only guard ([D-190](decisions.md#phase-2-requirements-september-to-november-2026)). |
| `records.py` | The record envelope, its line in a record file, its fingerprint, the maker of a record from the trusted clock, and the verdict of the arrival check ([D-580](decisions.md#records-and-trust), [D-1092](decisions.md#design-points-fixed-before-the-code), [D-370](decisions.md#records-and-trust)). |
| `package_lines.py` | `next_number`, the one rule that numbers the next version of a published package on its line, one line of numbers for each sampling design ([D-766](decisions.md#phase-2-requirements-september-to-november-2026)). The view of packages reads the rows and calls it. |
| `model_results.py` | `agreed_labels`, the one rule of which models' proposals label a field by themselves, and `RunSettings`, how one inference run was made. Annotation's count and Publication's export call the rule ([D-839](decisions.md#phase-2-requirements-september-to-november-2026)). |
| `setting_chains.py` | `standing_changes`, the one rule that orders the changes of a model setting and drops the ones that lost. Models and datasets and the view of its file call it. |
| `numbering.py` | The order in which a camera numbered the files of a card. Media's import and `clock_spans.py` call it. |
| `clock_spans.py` | `unrecoverable_stretches`, the one rule that gives the stretches of a deployment whose times cannot be rebuilt ([D-981](decisions.md#phase-2-requirements-september-to-november-2026)). `MediaView.unrecoverable_spans` calls it. |
| `sequence_states.py` | `field_state`, which gives a field's state over its rows, `is_complete`, the one rule that tells whether every field a batch asks of a sequence is Final or spared by a Final blank, and `sequence_state`, which gives the sequence's state from it ([D-269](decisions.md#consensus-and-review), [D-277](decisions.md#consensus-and-review)). Every read of Annotation that asks whether a sequence is complete calls `is_complete`, and `FieldOfASequenceView` calls `sequence_state` for the Field register. |
| `field_reading.py` | What a person may read of a field: `may_answer`, `sequences_left_to`, `asks_annotators`, `joined_no_other`, `track_goes_on` and `final_value_name`. Annotation's reads and `FieldView` share them, so the report of an exchange hides what Annotation hides ([D-955](decisions.md#privacy-and-storage), [D-1018](decisions.md#phase-2-requirements-september-to-november-2026)). |
| `review_waits.py` | Which rows wait for an expert, and `sequences_left_to_review`, the sequences that she still has to answer blind (UC-16 main.2). Annotation's review reads and `FieldView` share the conditions ([D-1018](decisions.md#phase-2-requirements-september-to-november-2026)). |
| `record_files.py` | The record file's signed first line and last line, the signer's protocol with its Ed25519 adapter, and the writing of a file whole to disk ([D-581](decisions.md#records-and-trust), [D-577](decisions.md#records-and-trust)). |
| `views.py` | 47 read-only views and the 21 data structures they return, each a frozen copy of the class that owns the data. Every view keeps an `OwnerFile`, which reads the owner's file read-only, and `AnalysisFiles` names the files that a DuckDB session copies its rows from. |
| `jpeg.py` | `without_tag_segments`, the one cut that takes the segments of EXIF, XMP and comments out of a JPEG and keeps every pixel. Media calls it for the shared copy of a photo, and Publication for each still and each Motion JPEG frame of a package ([D-355](decisions.md#privacy-and-storage)). |
| `own_lock.py` | PACHA's own lock on the local files: `open_file`, which opens every SQLite file with the key of its data folder, and `save_locked` and `read_locked` for a record file that waits to go up ([D-880](decisions.md#phase-2-requirements-september-to-november-2026)). |
| `copied_tables.py` | `CopiedTables`, the DuckDB session that copies what a query reads from the locked files into its memory ([D-1050](decisions.md#technology-of-the-modules)). A `ScopedQuery` names its large tables, of which the session copies only the rows that its list of identifiers reaches, one part of a long list at a time. |
| `files.py` | The place, tables, version, column forms and digest of each module's own file ([D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `backup_holdings.py` | `DEPLOYMENTS_HELD` and `holdings_text`, the one rule that tells which deployments a backup place holds. Media's service and the kernel's `BackupView` use it (C14 of [D-1066](decisions.md#rules-of-the-code)). |
| `held_copies.py` | `HeldCopy`, the entry of one record file that this computer holds, and `HeldCopyBytes`, the port that reads its bytes. `RecordView` gives the entries and Synchronisation serves the port, both for the backup of the record files that task M11 (#402) builds ([D-972](decisions.md#phase-2-requirements-september-to-november-2026)). |
| `paths.py` | `joined` puts a store path in POSIX form, such as `CAM03_R4/DCIM/100MEDIA/IMG_0042.JPG`, inside a folder of any system. `inside` also refuses a path that leaves the folder on that folder's system, such as `..\notes.txt` on Windows. |
| `services.py` | The outbox, which every module writes through and which stores each record in the outbox's own SQLite file before `append` returns ([D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-577](decisions.md#records-and-trust)); the folder rule; and the protocol of the trusted clock. |
| `bus.py` | The event bus, the subscriber that keeps each module's checkpoint, the tables of that checkpoint, of the declared reactions and of the lines applied while they waited, `DerivedRows`, which names the rows that a replay clears or the columns that it resets, and the protocols of the arrived records, the waiting records and a record handler ([D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](decisions.md#design-points-fixed-before-the-code)). |
| `seen_versions.py` | `SeenVersions`, the version of each object that each person last saw, which four services compare with the object before a change ([CE-5](use-cases/common-exceptions.md#ce-5)). When PACHA takes her act back, the note returns to the version that she saw before the act. |
| `work.py` | The one way every module starts a background task and reports its progress and time left, as two protocols that the Desktop shell serves, and how a task uses the hardware that runs the models (QA-9, S7 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `WorkApart` runs long work on a thread of its own, which hands each write back to the core's thread through `ThreadApart` ([D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `errors.py`, `frozen.py` | The base class of the contracts' exceptions, and the base class of the kernel's frozen, strict Pydantic models. |

## Files meet in one direction

The following table gives each pair of files that meet and what crosses between them:

| ID | Pair | What crosses | Decisions and reasons | Reading |
| --- | --- | --- | --- | --- |
| F1 | `service.py` → `domain.py`, `ports.py` | The classes that an operation's steps call. | [D-1050](decisions.md#technology-of-the-modules): each module keeps its pattern of business logic. | The domain never imports the service. |
| F2 | `ports.py` → `domain.py` | The domain classes that a port takes or returns, such as `BackgroundTask` in `CloudStorePort.fetch_version`. | C12 of [D-1066](decisions.md#rules-of-the-code). | The domain never imports a port. |
| F3 | Module → shared kernel | Identifiers, enumerations, DTOs, values, records, views and the outbox. | [D-1038](decisions.md#technology-of-the-modules): the views' data structures sit in the kernel. | import-linter refuses any import between modules. |
| F4 | Kernel `views.py` → `dtos.py` | The rows that a view returns, such as `MediaView.get_media` giving `dtos.MediaView` items. | [D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): only the owner writes its file. | The DTO keeps the bare name, and the file writes it `dtos.MediaView` beside the view of the same name. |

## The generator follows eight rules

The generator applies the following rules where the design files meet the code:

1. The catalog's signature wins where a class diagram differs, as for 24 operations of Models and datasets, because the contracts and the local API follow the catalog.
2. A name that a DTO and a module's class share, such as `Answer`, names the DTO in an operation's signature and the module's class elsewhere; the file writes the DTO as `dtos.Answer`.
3. A name that a DTO and a view share, such as `MediaView`, names the DTO inside a type, since a view returns rows and never itself.
4. Inside a DTO, a list becomes a tuple and a set a frozenset, so a DTO stays immutable and fits in a set (C8 of [D-1066](decisions.md#rules-of-the-code)).
5. A parameter of type `bool`, a parameter with a default, and every parameter after either pass by keyword, so a call reads `set_read(read=True)`.
6. A parameter that no argument of a message gives, by position or by name as in `name=value` or `name?=value`, takes the default its type implies: `None` for an optional type and `frozenset()` for a frozenset. Twenty-two methods take such defaults, so a call such as `_find_rule_in_force()` works as the diagrams write it; a left-out parameter of another type stays mandatory (O12).
7. An enumeration keeps the catalog's values and adds each value that the conceptual model or a contract names, in the catalog's form; a value keeps the design's characters, so an en dash stays an escape (O10). A member's name writes each word of its value in capitals, a one-letter word included, so `DesignAAndB` becomes `DESIGN_A_AND_B`.
8. A decision of the conceptual model that records how the project ran, such as an audit of the documents, stays out of an enumeration's docstring, since the history lives in this folder ([D-1069](decisions.md#repository-release-and-documents)).

## Docstrings name no one, use the repository's words and state each fact once

The design texts pass through four guards before they reach a docstring ([D-1082](decisions.md#repository-release-and-documents), C32 of [D-1070](decisions.md#repository-release-and-documents), [D-1063](decisions.md#rules-of-the-code)):

- A sentence that names a person of the use-case scenes, the organisation, its initials or the university leaves the text; when only its example names someone, only the example leaves. The guard compares hashes of the words, so the repository never holds the names.
- A real station code becomes `ST` with its digits, and a real camera label becomes `CAM` with its number, such as `CAM 205`; the prefixes are compared by hash, so a datum such as WGS84 keeps its name.
- Where a design file cites [D-1063](decisions.md#rules-of-the-code) for C12 or C8 of [D-1066](decisions.md#rules-of-the-code), the docstring cites C12 or C8 itself (O11). A section of Object-Oriented Analysis and Design for Information Systems, written «s12.6.3» in the design files, takes the book's title and reads «§12.6.3».
- A clause that only says how the design files record or classify a fact leaves the text, such as «It is a design item of strike S15, so its model_ref is the place» or a field's «catalog gap, verdict computed». The clause's citation joins the clause before it, and a bracket that held only the clause leaves with it. A field that cites its strike reads «strike S13». So does the store that a contract test's definition reads, where «own store, partition lock (S12)» becomes «own store, partition lock (strike S12)». A design file goes by the name of its document, such as the conceptual model or the operations catalog; the command stops at any generated line that still names a design item, a catalog gap or a design file.

A summary line holds one whole sentence. A longer first sentence splits by itself at a semicolon, before a citation at its end or before an example at its end. A clause that opens with or holds a pronoun, such as «she issues it to herself», never splits by itself, since its noun would stay on the summary line. Any other long sentence takes a summary and a rest written by hand from `tools/skeletons/summaries.json`, so the rest adds what the summary leaves out. The file holds 402 such pairs, and the command stops and names each sentence that lacks one.

An operation's docstring then states only the facts of its contract's goal that the summary, its rest and the contract's sections lack (`tools/skeletons/goals.py`). The goal first loses its actor, such as «The coordinator», and its words are compared without articles, pronouns, hyphens or word endings. A goal or a clause of it that adds no word leaves, and a goal that holds the whole summary and more takes the summary's place. A goal that still shares a quarter of its words with the summary takes a text from `tools/skeletons/goals.json`, which states only what the goal adds. The file holds 134 such texts, and the command stops and names each goal that lacks one.

A class takes the definition of its concept in the conceptual model, or of its term in the glossary, as its docstring. A class that neither the model nor the glossary defines takes its text from `tools/skeletons/classes.json`, which holds 38 texts written by hand, such as «A coordinator's spare key, trusted from the start and printed as a recovery code.» The command stops and names each class that the file lacks and whose note in the class diagram matches one of the following cases, as «Spare key (S10); [D-1004](decisions.md#phase-2-requirements-september-to-november-2026)» does:

- The note restates the class's name or holds codes alone.
- The note opens with a code, a section number or a word in lower case.
- The note cites a code outside brackets.
- The note names a design file, such as `contexts.json`.

## Running the generator again keeps every filled body

The design files stay outside the repository, so the command takes their folder: `python -m tools.skeletons --design PATH`, or the folder that `PACHA_DESIGN` names. The generator writes a file only while the file still matches its fingerprint in the ledger, so a task's filled bodies survive a new run, and the command names each file it kept. The same design files give the same bytes on every run. The generator also writes `tools/skeletons/operations.json`, the list of operations that `tests/unit/architecture/test_operations_of_the_catalog.py` checks the code against where the design files are absent. `tests/unit/tools/test_skeleton_catalog.py` runs the generator's reading of the catalog and the context map on an invented design folder, so a wrong module or type fails there before it reaches both files. A change to the catalog therefore reaches a service already filled only by hand, and the first test names the operation that differs.

## Points the design leaves open

The design files contradict each other or stay silent on the following points. The skeleton takes the default of the third column, and the paragraph below the table gives the planner's decisions:

| ID | Point | What the skeleton does |
| --- | --- | --- |
| O1 | Two class diagrams give `PeopleView.get_person` two results: `PersonReading` for Annotation and `Person` for Media. | Keeps `PersonReading`, which 22 steps call; Media's one step needs the other form. |
| O2 | Two class diagrams give `MediaView.media_of` two signatures: by track for Annotation and by export request for Publication and analysis. | Keeps the form by track, which four steps call; `get_export_preview` needs the other. |
| O3 | Annotation's class diagrams give `RecordOutbox.append` one record, and the others any number. | Keeps `append(*records)`, which also takes one record. |
| O4 | The class diagram of Models and datasets differs from the catalog in 24 signatures, such as `begin_dataset_version`. | Follows the catalog and the contracts. |
| O5 | The class diagrams name 44 types without their fields, such as `KeptUnits`, `StorageProvider` and `PersonReading`. | Writes each as a class without fields: 13 in the kernel and 31 in their modules. |
| O6 | Ten names, such as `AnswerView` and `FieldView`, are both a DTO and a view. | Keeps both, in `dtos.py` and `views.py`. |
| O7 | The design gives the verdict of the arrival check no values. | Writes `counts` and `not counted`, the words of [D-370](decisions.md#records-and-trust). |
| O8 | The catalog gives no base type for its identifiers, except `RuleVersionNumber`. | Writes UUIDs, and text for `BatchCode` and the five identifiers that come from outside PACHA. |
| O9 | Three kinds give a method of their general class another signature: `Species.create` takes other parameters, `Acceptance.summarise` returns another type, and `AnnotationBatch.count_sequences_left` renames its parameter. | Keeps the class diagrams' signatures; each line tells mypy or Pylint why, and each kind's docstring says that it cannot replace its general class everywhere (C11 of [D-1066](decisions.md#rules-of-the-code)). |
| O10 | The catalog gives `ControlPhotoSource` three values, while the conceptual model also lists the arrival photo that a coordinator confirms ([D-1036](decisions.md#the-model-and-how-it-is-reviewed), [D-1094](decisions.md#design-points-fixed-before-the-code)). The contracts add values to `StopReason` and `UnreadableReason`. | Adds `ArrivalPhoto` in the catalog's form, five values to `StopReason` and two to `UnreadableReason`. |
| O11 | The class diagrams of 12 ports cite [D-1063](decisions.md#rules-of-the-code) for a protocol per outside service, and eight contract texts cite it for enumerations; C12 and C8 of [D-1066](decisions.md#rules-of-the-code) make these points. | Cites C12 and C8 of [D-1066](decisions.md#rules-of-the-code), since a decision wins over a design file. |
| O12 | Messages of the sequence diagrams leave out nine parameters that the class diagrams make mandatory: `uses_usual_settings`, `uses_brighter_copy` and `state` of `InferenceRun.create`; `answers`, `stations` and `media` of `Models.draw_split`; `state`, `batch_size` and `continued_from` of `TrainingRun.create`. | Keeps them mandatory, since their types imply no default. |

The planner decided the twelve points on 13 November 2026, and each decision stays reopenable ([D-1114](decisions.md#how-the-coding-runs)). The skeleton's choice of the third column stands for every point. The following four decisions leave a change to a later task:

- O1: step 3 of `list_backups_kept` in Media takes `PersonReading` too, because the step only finds the person and the result reads none of her attributes.
- O2: the task that builds `get_export_preview` adds its query to `MediaView` under the name `media_of_export`, so each name of a view keeps one meaning (C10 of [D-1066](decisions.md#rules-of-the-code)).
- O5: the task that first reads a field of one of the 44 types gives the type its fields, from the result rows of the contract that the task builds.
- O9: the task that fills `AnnotationBatch.count_sequences_left` names its parameter `holder`, as `Batch` does. The task that builds `get_accepted_model` gives the summary of `Acceptance` the name `summarise_accepted_model` and leaves `summarise` with the signature of `ModelDecision`. Both kinds then replace their general class everywhere (C11 of [D-1066](decisions.md#rules-of-the-code)). `Species.create` keeps its parameters, because the four steps that create a species call `Species.create` by name.
