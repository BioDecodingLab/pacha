# Publication and analysis design: figures computed when asked

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

Publication and analysis, module BC6, writes Camtrap DP packages and answers the analysis queries of experts and coordinators. The module works as transaction scripts over DuckDB, an analytical database that runs inside the program that calls it. DuckDB runs inside the Python core, because no requirement forces a fourth process ([D-1050](../decisions.md#technology-of-the-modules), [D-1055](../decisions.md#technology-of-the-modules)). The module computes every figure when asked and stores none, because the sampling effort and the detection rates follow from the observations and deployments ([D-204](../decisions.md#phase-2-requirements-september-to-november-2026), [D-792](../decisions.md#phase-2-requirements-september-to-november-2026)). This page holds the module's 21 design classes, its services and stores, the path of one command and one query, and its 31 operations by use case. [D-587](../decisions.md#records-and-trust) gives every export a signed record of the rule version and the record files it used, and [D-1097](../decisions.md#design-points-fixed-before-the-code) keeps the name «release record» for that record.

## Background

The following table defines each technical term this page relies on, with one example from the module:

| Term | Definition | Example |
|---|---|---|
| transaction script | A pattern of business logic with one procedure for each operation. | `export_package` is one procedure that reads views, writes the files and creates the records. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Publication reads the deployments of the Field register through `DeploymentView` and never writes them ([D-1038](../decisions.md#technology-of-the-modules)). |
| record | A signed entry that states one act and never changes; a change is a newer record that supersedes it. | A `LicenceRecord` supersedes the licences that the organisation set before ([D-265](../decisions.md#records-and-trust)). |
| outbox | The place on a computer's disk where new records wait, in order, until they are sent to the cloud store. | `export_package` appends the package record and the release record to the outbox of BC2. |
| Camtrap DP | The published data standard for camera-trap data, which PACHA's export writes. | `validates_against_camtrap_dp` checks a package before the export writes it. |
| open-host service | A relation in which a context publishes its data in a public format that consumers read without knowing its own model. | The export gives GBIF a Camtrap DP package, so GBIF needs no knowledge of PACHA's model. |
| default licences | The two licences an organisation sets once and every export starts with: one for the data and one for the media. | `set_default_licences` records both licences in one record. |
| evidence level | What an analysis or an export requires of its observations, chosen each time. | A package at the level «Solo modelos» holds the proposals of accepted models alone. |
| checkpoint (of a module) | The arrival position of the last record a module handled, which the module keeps in its own file. | `PublicationSubscriber` keeps `checkpoint: ArrivalKey` ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| command (system operation) | A system operation that changes data and returns nothing. | `keep_view` keeps the filters of an expert under a name. |
| query (system operation) | A system operation that returns data and changes nothing. | `get_species_inventory` returns the species of a scope with their counts. |
| local API | The address on this computer through which the Electron window calls the Python core. It has one address for each operation of the catalog ([D-1050](../decisions.md#technology-of-the-modules); S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `get_species_inventory` has its own address, and the window calls it to draw the inventory. |
| GBIF | The Global Biodiversity Information Facility, the international network that publishes biodiversity data, camera-trap data among them, in standard formats such as Camtrap DP. | A package that passes `validates_against_camtrap_dp` is ready for GBIF. |
| descriptor | The JSON file `datapackage.json` that names a package's tables, called resources, with their schemas, its licences and its metadata. | `write_package` writes it beside `deployments.csv`, `media.csv` and `observations.csv`. |
| profile | The JSON Schema that a descriptor must satisfy; a descriptor names its profile by address in its `profile` key. | The check reads Camtrap DP's `camtrap-dp-profile.json` and reports a descriptor without `created`. |
| table schema | The JSON file that lists the columns of a table, in order, with their types and rules. | `media-table-schema.json` lists the 11 columns of `media.csv`. |
| kept files | What a stopped export keeps under `export-staging/kept/`, encrypted with the data folder's key: its request, its plans, its box rows, what a retry compares and its finished photos and clips. | A retry of an export that stopped after 200 of 300 photos copies the other 100. |
| staging folder | The folder of the data folder where an export builds and checks its packages before anything reaches the destination. | `Staging` gives each export a folder there and deletes it when the export ends. |
| protected station | A station where an answer or a program's guess named a sensitive species, and which stays protected ([D-949](../decisions.md#privacy-and-storage)). | A station whose first puma sighting made it protected keeps its code hidden in every package for publication. |
| thread apart | A thread of its own that runs long work, so that the core's thread, which answers every call of the local API one at a time, stays free ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The export builds and writes its packages on a thread apart and hands its reports back to the core's thread. |
| exchange | One run of the synchronisation with the cloud store: PACHA sends the records that wait, receives the record files of the other computers and hands the records to the modules. | An exchange can bring the new name of a camera while an export runs. |
| session | The read-only connections to the modules' files that an export or a query opens together, with DuckDB's memory for their rows. The session shows each file as it stood at the opening. | The session of an export shows the files of the Field register, Media and Annotation at the call of `export_package`. |
| write-ahead log | The file beside a module's file to which SQLite writes each commit first (SQLite's WAL mode), so that a reader keeps its view while another connection writes. | Media's log holds the photos of a card that an exchange brought after an export opened Media's file. |
| conclusion | The last step of work apart, which the core's thread runs even when PACHA is closing, because the work already changed something outside PACHA's files ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The export hands back the records of a package that reached the destination as its conclusion, because every export carries its signed record ([D-587](../decisions.md#records-and-trust)), so a quit leaves no package without it. |
| scope of an export | The surveys, the deployments and the period that a coordinator chooses to export. | A scope of one survey and the days 3 to 5 March holds the media taken in those days by each deployment's own clock. |
| last run | What stopped the latest export of one request on this computer, which `list_export_problems` reads after the export ends. | A package that failed Camtrap DP leaves its errors there until the next run of that request passes. |
| GPS block | The part of a photo's tags that holds the place where a camera or a phone took it. | `stage_files` cuts the tags, and the GPS block with them, from each still that leaves. |
| container | The file format that holds the pictures, the sound and the tags of a clip. | A camera's `CLIP_0001.AVI` is an AVI container. |
| AVCHD | The recording format of many camcorders: H.264 pictures in an MPEG transport stream. | A camcorder's `00001.MTS` is an AVCHD clip. |
| MPEG transport stream | A container made for broadcast, which cuts a clip into small packets. Blu-ray discs use a form of it that stamps each packet with a time. | `00001.MTS` is one in the Blu-ray form. |
| Motion JPEG | A video format that stores each picture as a whole JPEG. | An older camera's `.AVI` clip holds Motion JPEG. |
| LPCM and µ-law | Two ways to store sound: LPCM keeps each sample uncompressed, and µ-law packs each sample into one byte. | A camcorder records LPCM, and a small camera records µ-law. |
| SEI unit | A part of an H.264 or H.265 stream that holds messages and no picture. Some messages hold free user data, and others steer the decoder. | An AVCHD camcorder writes its position in a message of user data. |
| stream header | The settings of one stream that the container keeps apart from its packets, which FFmpeg calls extradata. | An H.264 clip in MP4 keeps the size of its pictures there. |
| EXIF block | The block of tags that a camera writes in a photo, the GPS block among them. | Some cameras also write one into an AVI clip, as extra data of a stream. |

## Design classes

The link A176 has no arrowhead, because no message uses it yet (Object-Oriented Analysis and Design for Information Systems, §13.6).

The following diagram shows the classes that hold the module's records and the port to the export destination:

```mermaid
classDiagram
    class Publication {
        <<service>>
    }
    class PublicationSubscriber {
        checkpoint ArrivalKey
    }
    class PublishedPackage {
        version_number str
        title str
        sampling_design SamplingDesign
    }
    class ReleaseRecord {
        consensus_rule_version RuleVersionNumber
        record_files_read list~str~
    }
    class LicenceRecord
    class NamedView
    class AnalysisResult {
        <<value>>
    }
    class RecordOutbox
    class ExportDestinationPort {
        <<port>>
    }
    Publication ..> PublishedPackage : creates
    Publication ..> ReleaseRecord : creates
    Publication ..> LicenceRecord : creates
    Publication ..> NamedView : creates
    Publication ..> AnalysisResult : computes
    Publication ..> RecordOutbox : append
    Publication ..> ExportDestinationPort : write_package
    PublishedPackage "0..1" -- "*" PublishedPackage : newVersionOf A176
```

The following table says what each of the 21 classes does:

| Class | Kind | What it does |
|---|---|---|
| `Publication` | service | Receives each operation of the module from the local API and does its work itself (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): one address per operation). |
| `PublicationSubscriber` | service | Reacts to records of other modules and keeps the checkpoint (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `PublishedPackage` | entity | One published package with its version number, title, sampling design, surveys and observation tags; names the package it replaces (A176). |
| `ReleaseRecord` | entity | The signed record of the consensus rule version and the record files that an export read ([D-587](../decisions.md#records-and-trust)). |
| `LicenceRecord` | entity | The default data licence and the default media licence, in one record that supersedes the earlier one. |
| `NamedView` | entity | The filters that an expert keeps under a name on one computer ([D-1050](../decisions.md#technology-of-the-modules): BC6 keeps its kept views as records). |
| `AnalysisResult` | value | A figure of an analysis, computed when asked and never stored ([D-204](../decisions.md#phase-2-requirements-september-to-november-2026), [D-792](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `RecordOutbox` | service | The outbox of BC2, which sends the records of BC6 to the cloud store. |
| Twelve views | view | Read deployments, fields, media, sequences, people, packages, the organisation, surveys, individuals, models, the consensus rule and the record files from other modules ([D-1038](../decisions.md#technology-of-the-modules)). |
| `ExportDestinationPort` | port | Writes and locks a package, and lists the packages and analysis files at a destination ([D-1063](../decisions.md#rules-of-the-code): a protocol for every outside service). |

The package links to surveys (A175) and to observation fields (A229) by identifier, and the module reads them through `SurveyView` and `FieldView`.

## Services and stores

The following table lists where the module computes, keeps and reads its data:

| Part | What it holds or does | Decision |
|---|---|---|
| DuckDB in the Python core | Gives each session at most 2 GiB of memory, so that PACHA fits the 8 GB of the reference laptop; a long analysis or an export runs as a background job. | [D-1055](../decisions.md#technology-of-the-modules) |
| Outbox of BC2 | Receives the package, release, licence and view records, and BC2 sends them as acts to send. | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Twelve views read by BC6 | Opened read-only from the files of the other modules. | [D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `ExportDestinationPort` | The only door to the files of an export. | [D-1063](../decisions.md#rules-of-the-code) |
| `PublicationSubscriber` | Handles 24 reactions of the contracts: 21 to records of the Field register, one each to Annotation, Synchronisation and membership, and Models and datasets. | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |

## How a command travels

A command enters through the local API, which calls `Publication`. The service reads views, checks the request, calls the port, creates the records, and appends them to the outbox. The following steps follow `export_package` (UC-11):

1. The local API calls `export_package(coordinator, request)`.
2. `Publication` reads the sampling designs of the scope from `DeploymentView`.
3. `Publication` checks the package against Camtrap DP and scans for exact coordinates, and raises `PackageFailsValidation` or `ExactCoordinateFound` when a check fails.
4. `Publication` writes the package through `ExportDestinationPort`, and locks it when it carries exact places or files of media showing people.
5. When the purpose is publication, `Publication` creates one `PublishedPackage` for each sampling design and appends it.
6. For every export, `Publication` reads the rule version and the record files used, creates a `ReleaseRecord`, and appends it.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant P as Publication
    participant V as Views
    participant D as ExportDestinationPort
    participant K as PublishedPackage
    participant R as ReleaseRecord
    participant O as RecordOutbox
    API->>P: 1 export_package(coordinator, request)
    P->>V: 2 sampling_designs_of(scope)
    P->>P: 3 validates_against_camtrap_dp, scan_finds_exact_coordinate
    P->>D: 5 write_package(request)
    opt exact places or media showing people
        P->>D: 6 lock_package(request)
    end
    opt purpose is Publication
        P->>V: 7 observation_tags, next_version_number
        P->>K: 9 create(design, title, version, surveys, tags)
        P->>O: 10 append(package)
    end
    P->>V: 11 version, used
    P->>R: 13 create(rule_version, record_files)
    P->>O: 14 append(release)
```

BC2 sends the appended records to the cloud store ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a saved record is the event). The audit of the design (batch B6, G5) made `ReleaseRecord` an entity like the other record classes, because `export_package` appends it as a signed record ([D-265](../decisions.md#records-and-trust): everything people create is a record).

## How a query travels

A query reads views and computes its answer without changing anything. The following steps follow `get_species_inventory` (UC-21 V5):

1. The local API calls `get_species_inventory(expert, filters)`.
2. `Publication` reads the sequences in the scope from `SequenceView` and the deployments from `DeploymentView`.
3. `Publication` computes the species list, the richness and the other figures from the independent detections, and returns them.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant P as Publication
    participant S as SequenceView
    participant D as DeploymentView
    API->>P: 1 get_species_inventory(expert, filters)
    P->>S: 2 sequences_in(filters)
    P->>D: 3 in_scope(filters)
    P->>P: 4 inventory_of(detections, deployments)
    P-->>API: SpeciesInventory
```

The result is never stored ([D-204](../decisions.md#phase-2-requirements-september-to-november-2026), [D-792](../decisions.md#phase-2-requirements-september-to-november-2026)), so a change to the records changes the next answer and no old figure needs repair.

## Operations by use case

The module has 31 operations: 4 commands and 27 queries. The following table names them by use case:

| Use case | Operations | Commands | Queries |
|---|---|---|---|
| UC-10 Synchronise | 1 | none | `get_file_state_warning` |
| UC-11 Export the dataset | 10 | `export_analysis_inputs`, `export_package`, `set_default_licences` | `get_analysis_input_files`, `get_analysis_inputs`, `get_default_licences`, `get_export_preview`, `get_next_package_version`, `list_export_problems`, `list_exported_packages` |
| UC-21 Analyse observations | 16 | `keep_view` | `get_activity_pattern`, `get_analysis`, `get_analysis_files`, `get_behaviour_and_structure`, `get_detections_over_time`, `get_human_disturbance`, `get_map_by_metric`, `get_model_only_analysis`, `get_opened_view`, `get_r_inputs`, `get_scope_comparison`, `get_species_inventory`, `get_view`, `list_height_band_metrics`, `list_individual_histories` |
| UC-23 Compute detection rates | 4 | none | `get_detection_rate_report`, `get_detection_rate_report_files`, `list_detection_counts_by_level`, `list_detection_rate_reports` |

Use case UC-21 holds most of the operations because each analysis the expert opens, such as the map, the activity pattern and the species inventory, is one query.

## What each built command decides beyond the design

`Publication` takes its ports, `PublicationPorts`, in its constructor, and `local_api/publication_parts.py` composes them in the running core. The following table gives each built command and the points that its code decides:

| Command | What the code does | Why |
|---|---|---|
| `set_default_licences` (UC-11 V4) | Appends one `LicenceRecord` that carries both licences, signed by the coordinator; a licence that `LicenceRecord.create` receives as None keeps the one in force. Synchronisation and membership sets the organisation's two licences once the record arrives and counts, and `OrganisationView.default_licences` reads them as empty texts while none is set. | Only Synchronisation and membership writes the organisation ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and each record supersedes the pair it read, so the latest record alone gives both licences ([D-265](../decisions.md#records-and-trust)). A record counts from its arrival, so a record that waits while the cloud store does not answer changes no licence (B1 of the contract, [D-370](../decisions.md#records-and-trust)). |
| `export_package` (UC-11 main.3, main.4) | Builds one package for each sampling design of the scope in the staging folder, checks each against Camtrap DP and for exact coordinates, and only then writes them whole to the destination through `ExportDestinationPort`. The command appends one `PublishedPackage` for each design when the purpose is publication, and one `ReleaseRecord` for every export, all in one act. | A package that fails stops with `PackageFailsValidation` or `ExactCoordinateFound` before the first byte leaves, so a refused export leaves nothing at the destination (X1, X2; UC-11 E3.1, E8, QA-0, QA-7). The records come last, so no record names a package that was never written ([D-265](../decisions.md#records-and-trust), [D-587](../decisions.md#records-and-trust)). |

The design leaves the following points of `export_package` open, and the code decides them. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision of the code |
|---|---|
| A typed version | A number is two whole numbers joined by a point. The call refuses any other text before the work goes apart, and `PublishedPackage` checks the number again when it is made. |
| The next number | The next number is the minor number after the highest one on the line for the package's design, such as 1.1 after 1.0 and 2.1 after 2.0 ([D-766](../decisions.md#phase-2-requirements-september-to-november-2026)). A line holds the packages that name each other as «new version of», and a design that the line has no package of starts at 1.0. |
| The tags of a package | A package names the observation fields that Annotation offers as tags and that its own observations carry. A field that no row of the package carries stays out. |
| The files of the release record | The record lists the fingerprint of each record file that this computer accepted, in the order of the fingerprints ([D-587](../decisions.md#records-and-trust)). |
| The rule version | The version is the one whose span has no end. A computer whose Annotation file holds no rule refuses the export, since the founding record has not arrived. |
| Where the export runs | The call reads the views, lists the export as background work and returns, so the core's thread keeps answering the window. A thread of its own then builds, validates, scans and writes ([D-1055](../decisions.md#technology-of-the-modules), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| What the thread hands back | The thread never writes the shell's file or the outbox: it hands each report and, at the end, the records back to the core's thread. That thread writes them in the order handed back ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| One export at a time | The core runs one export at a time, and a second one stops as invalid input before the list shows a task. Two exports would number one line of versions from the same rows and write one hidden folder of the destination, which carries the package's name alone (UC-11 V2.2, E6). |
| A refusal that the thread finds | `PackageFailsValidation`, `ExactCoordinateFound` and a protected station without a random code show in the list as the task's failure, and the call raises them only when the work runs on the calling thread, as the tests run it. The contract of `export_package` names X1 and X2 as exceptions of the call, so the planner reconciles it with the background work of the design ([D-1114](../decisions.md#how-the-coding-runs)). |
| The order of the checks | The call refuses a scope with no sampling design and a typed version that is no number. The thread then reads and plans every package, builds and validates each, scans them, and writes last, and a protected station without a random code stops it before any file is built. |
| The scan | The scan runs on every package that does not carry exact places. A package for publication that asks for them carries them rounded and is scanned too. |
| A deployment that still runs | The package ends the deployment at the moment of the export, since Camtrap DP requires an end. |
| The people's names | `classifiedBy` names the method, and a contributor appears only by a name typed in the survey. A member's name waits for P1-NAMES. |
| The level «models only» | The export passes no automated category, because it does not yet read one from Models and datasets. The package then holds those sequences as unclassified. |
| Progress | A unit is a file that leaves or a package built, and a cancel reaches the export in the report of a unit, so the export stops at the next unit and deletes the staging folder whole. The export reads a cancel and a quit of PACHA once more before it starts to write, and a cancel that arrives later meets a write that ends whole (see «A quit during the write»). |
| A quit before the write | A quit («Salir de PACHA», [D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)) before the write stops the export at its next safe point, so nothing reaches the destination and the next start lists the task as interrupted. The export keeps its finished files for a retry. |
| A quit during the write | A quit during the copy waits for the copy, and the export hands its records back as a conclusion that the closing core runs before the files close, so a package at the destination always has its `PublishedPackage` and its `ReleaseRecord`, which leave with the next exchange ([D-587](../decisions.md#records-and-trust), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| The write | `write_package` checks the free room, copies each package into a hidden folder, and renames a package that needs no lock once the copy is complete. A copy that fails removes every hidden folder and every package finished so far. |
| The finished files | A stop, or a failure other than a refused package, keeps the finished photos and clips under `export-staging/kept/`, locked with the data folder's key ([D-880](../decisions.md#phase-2-requirements-september-to-november-2026)). A file takes its name only once it is whole, and a file that cannot be locked is copied again by the retry. |
| After a power cut | The next opening locks what a power cut left in the clear, on a thread apart under the export's name ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). No export or retry starts until that ends, and a quit leaves the rest for the next opening. |
| The kept request | The export keeps its request, its rule version and its list of record files under the same lock before its work goes apart, and adds its plans once it has read the rows. The export keeps no password: a locked package keeps the salt and the key of each package instead ([D-951](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The retry | `retry_task` sets the task running, and the core then calls `StoppedExports.take_up_retries`, which copies only the files that the export had not finished. The list tells no module of a retry, so the core makes that call after each call of the window and at PACHA's opening. |
| A retry that waits | A retry waits while another export runs, and a cancel then ends it as cancelled (UC-50 V1.2). |
| What starts a retry again | The six things of UC-11 E6.2 do: an anonymisation, an access, a station's protection, a medium's mark not public, a field's restriction and the choice on media showing people. So do a blanked answer, a medium in «Papelera», erased or retained ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026), [D-968](../decisions.md#phase-2-requirements-september-to-november-2026)) and a changed choice on clips' sound ([D-1006](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| How the change is found | `DataFolderFacts` keeps a digest of each thing for the whole organisation, read through the owners' views ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and compares before the retry reads a file. A change outside the export's scope also starts again, since a needless start costs time and a stale file leaks. |
| What the comparison reads | The export keeps a second copy of what a retry compares in a small file, so the list of background work reads that copy without the plans. Two indexes hold only the blanked answers and the media that a person took out of use, so the readings of both stay short on the core's thread ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Stopped before the rows | A retry of an export that stopped before it had read the rows starts again from the beginning, since PACHA cannot tell what to go on from (UC-50 V2.2). |
| A new start | The files of the earlier start go before PACHA reads, and each start keeps its files under a name of its own, so no retry takes back a file that a deletion left. A locked package takes a lock of the first start, so a new start that reaches more sampling designs fails and asks for a new export with its password ([D-951](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The reason in the list | The list shows why for an anonymisation, an access, a blanked answer, an erased file, a mark not public and the media choice; a file in «Papelera» or retained reads there as erased. A protected station, a restricted field and the sound choice start the export again with no reason, since `RestartReason` names none of them. |
| What a retry checks | A person who no longer coordinates gets no package, and the kept files go. A retry of a publication asks the cloud store's standing again and keeps the files when refused. |
| The version of a retry | A retried publication takes the next free number when another export took its number. A version that the coordinator typed stays. |
| The end of the kept files | The kept files leave when a retry finishes, when the coordinator cancels (UC-50 V1) or dismisses (V4) the task, when a closing PACHA refuses the start, and when the package fails a check. The kept files also leave when an update empties the list of background work (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and a retry whose request does not open asks for a new export. |
| The lock | `write_package` encrypts each file as it copies it, with AES-256-GCM under a key that scrypt derives from the password ([D-951](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1005](../decisions.md#phase-2-requirements-september-to-november-2026)). `lock_package` then marks the package and gives it its name. |
| The key of a package | Each package draws a salt of its own, so one password gives each package its own key ([D-951](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The header of a locked file | The header names the salt, the chunk size and the three settings of scrypt, so a reader needs the password alone and a later raise of the cost leaves every earlier package readable ([D-951](../decisions.md#phase-2-requirements-september-to-november-2026) governs the lock, and the point extends the reading of older formats in [D-1093](../decisions.md#design-points-fixed-before-the-code) by analogy). A header that asks for more than 64 times the default work is refused before scrypt runs. |
| The chunks of a locked file | A file is cut into chunks of 1 MiB, and the last chunk is flagged, so a cut or a reorder is found. A chunk's nonce joins a random prefix of 8 bytes, which each file draws, and the chunk's place in the file. |
| The mark | The folder takes the suffix «-interno-personas» or «-interno-coordenadas-exactas», since a colon is no character of a Windows name. Its sidecar `pacha-package.json` names the mark in words. |
| The cloud store | `export_package` refuses a package for publication unless this computer's last exchange completed and no record waits in its outbox (UC-11 E7). The window synchronises first, and an internal package needs no connection ([D-1114](../decisions.md#how-the-coding-runs), reopenable). |
| Two exports of one request | The staging folder also refuses a second export of one request that still runs, as invalid input. The destination finds the packages by the request alone, so two exports of it would write each other's packages. |
| The wiring | `local_api/publication_parts.py` composes the staging folder `export-staging`, the destination and the core's runner of work apart. The core test `test_core_export.py` exports a season through them. |
| The rows that a query reads | The modules' files are locked, and DuckDB cannot open them, so `CopiedTables` copies into DuckDB's memory the small tables that a query names and, of the tables that grow with every season, the rows of its scope ([D-880](../decisions.md#phase-2-requirements-september-to-november-2026), [QA-6](../quality-attributes.md#twelve-scenarios-cover-ten-quality-attributes)). All tables of one file show the moment at which the session opened, and the session refuses any statement but one query. |
| The moment of an export's rows | The package holds the state that its release record names ([D-587](../decisions.md#records-and-trust)). The section [What an export reads from the other modules](#what-an-export-reads-from-the-other-modules) says how PACHA keeps that moment ([D-1114](../decisions.md#how-the-coding-runs), reopenable). |

## What each built query decides beyond the design

The seven queries of UC-11 that belong to Publication serve the export's screen and change nothing, so each reads the modules' files through their views and, where it counts rows, through the DuckDB session of the export ([D-1050](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The local API lets only a coordinator call them, so no query reads a role ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table gives each query and the points that its code decides:

| Query | What the code does | Why |
|---|---|---|
| `get_default_licences` | Gives the two licences that Synchronisation and membership keeps, as empty texts while no coordinator set them. | The organisation's file is the one source of the licences, and a licence of an earlier record stays until a newer record supersedes it ([D-265](../decisions.md#records-and-trust)). |
| `get_next_package_version` | Asks `PackageView.next_version_number` for the package's own design; an identifier that no package holds raises `UnknownIdentifierError`. | The rule of the next number lives once, beside the export's call ([D-766](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_export_preview` | Reads the packages as `export_package` does, applies `protect` and `plan_files` to each, and counts rows and files from the result. | The numbers that the coordinator confirms are the numbers that the export then writes (UC-11 main.2). |
| `list_export_problems` | Joins the metadata check, which needs no file, with what the last run of the same request met on this computer. | A coordinator reads the cause of a stopped export after it stops, and the thread apart keeps no state of its own ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `list_exported_packages` | Reads the sidecar that the destination wrote beside each package. | The destination alone knows what it wrote (UC-11 main.4). |
| `get_analysis_input_files` | Lists the files that the kind of request makes, each with its short R script, and reads the species' scientific name from Annotation's file. | The scripts name their file and level, and the camtrapR script says to run `cameraOperation` with `hasProblems = TRUE` ([D-982](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_analysis_inputs` | Reads the files and the signed record beside them from the destination, and refuses a folder that holds none with `InvalidInputError`. | `export_analysis_inputs` is to write the files and has no body yet, so the real destination holds none ([D-587](../decisions.md#records-and-trust)). |

The design leaves the following points of the preview and of the problems open, and the code decides them. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision of the code |
|---|---|
| A scope that names what does not exist | `get_export_preview`, `list_export_problems` and `get_analysis_input_files` refuse a survey, a deployment or an earlier package that the files do not hold with `UnknownIdentifierError`, before any file is read for the export. A scope that names nothing reads no file at all. |
| Which packages count | A package counts in the preview only when it holds an observation at the chosen level. A scope in which no package does reaches no evidence level (UC-11 E1). |
| A medium in two packages | A deployment that two designs hold goes into each package, so its media count in each ([D-766](../decisions.md#phase-2-requirements-september-to-november-2026)). A station counts once in the places left out, whatever the number of packages that hold it. |
| The reason of a file left out | The files of media showing people read «MediaShowingPeople» in an internal package, where the coordinator chooses to leave them out, and «PersonOrVehicleInAnswerOrProposal» in a package for publication, where the rule of [D-760](../decisions.md#phase-2-requirements-september-to-november-2026) keeps them out. A file that this computer lacks or that carries GPS data has no reason of the list, so it counts under none. |
| What the reads count | The preview counts the media in «Papelera» or erased, the restricted fields that the sequences hold, and the sequences that hold a readable field without a value at the level. The last count is zero at the level «models only», which reads no field of the answers ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026), [D-360](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Sequences below the level | A sequence that holds three open fields counts once, as UC-11 main.2 shows «the fields not yet Final, held by 318 sequences». A sequence of a deployment that two designs hold counts in each package, as its media do ([D-766](../decisions.md#phase-2-requirements-september-to-november-2026)); a restricted field that is open adds no sequence, since the coordinators alone read it. |
| A restricted field in two packages | A restricted field counts once over the whole export, whatever the number of sequences and packages that hold it, as a station does. The coordinator restricted that field once. |
| Media in «Papelera» of a package | A package counts only the media in «Papelera» or erased of its own deployments, so a deployment that one design alone holds adds to that design's count alone. |
| The places left out | Every station with an exact place counts as rounded, unless an internal package asks for the exact places ([D-951](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Problems before a file is built | The check names a survey without a sampling design or without a contributor, a blank title or licence, a data licence that GBIF does not accept in a package for publication, a typed version that is no number, people's files that the organisation did not allow, and a missing password where the package is locked ([D-385](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Problems of the last run | The log keeps the problems of the validation, of the scan, of a destination without room, of a stop and of a package for publication without the cloud store for each of the last 16 requests, and a run that ends clears them. It keys a request without its password, so the password lives no longer than the call. |
| A package for publication without the cloud store | The export is refused before the list of background work shows it, and the last run holds `CloudStoreUnreachable`. The local API answers 503 with `CloudStoreUnavailable`, and Publication reads the standing through Synchronisation and membership's views ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| A request for references only | A request for references only leaves no file out. A request for the people's files still locks and marks the package, since the mark follows the request ([D-961](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The scope's media | Media in «Papelera» or erased count in no query of the screen, and a period cuts each deployment at the midnights of its own clock ([D-764](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The free room of a destination | The message of a destination without room says the free room and the room that the package needs in gigabytes with one decimal, each of 1024^3 bytes as a drive shows it (UC-11 E6.1). |
| The stations' covariates | The file of the stations' covariates takes the kind `CameraFile`, since `AnalysisInputKind` has no kind for covariates. The planner may add one ([D-1114](../decisions.md#how-the-coding-runs)). |

## What the two operations without a body must do

The command `export_analysis_inputs` and the query `get_file_state_warning` have their contracts, and task P-FILES-R (#1035) writes their bodies. Until then, the local API answers 501 to both. The arbiter added the two operations on 24 December 2026, and each is reopenable ([D-1114](../decisions.md#how-the-coding-runs)). The following table gives what each contract asks:

| Operation | What it takes | What it must do |
|---|---|---|
| `export_analysis_inputs` | A coordinator's request with at least one kind of file and an occasion length above zero days. A request for the exact places needs a password ([D-951](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1002](../decisions.md#phase-2-requirements-september-to-november-2026)). | The files for R stand at the destination together, or none does ([UC-11](../use-cases/UC-11.md) V3.2). One signed release record names the rule version and the record files used ([D-587](../decisions.md#records-and-trust)). |
| `get_file_state_warning` | A coordinator's selection of media, a card or a deployment, and the state that the files would take. | The query says what stops counting before she changes the state of the files ([UC-10](../use-cases/UC-10.md) V7.1, [D-1009](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The command exists because a query writes no file, and `get_analysis_input_files` only lists the files that a request makes. A destination that cannot be written, or that lacks room, refuses the command as it refuses `export_package` ([UC-11](../use-cases/UC-11.md) E6).

`FileStateWarning` holds the following three parts, all empty for a restore:

- **`nights`:** each deployment with the nights that would leave its trap-nights. They are the nights of the whole cards in the selection, and single files take no night away, because the rule names cards ([UC-22](../use-cases/UC-22.md) main.2).
- **`detections`:** each species with the independent detections that would leave its count ([UC-23](../use-cases/UC-23.md) main.2). The part reuses `SpeciesDetections` and leaves its rate empty.
- **`versions`:** the dataset versions that hold one of the files and could no longer be trained again ([D-968](../decisions.md#phase-2-requirements-september-to-november-2026), [D-872](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Left for later tasks

P1-SPLIT adds the splits of a deployment at the periods without work and around a lost card, and the comments of «hora no recuperable». P1-NAMES adds the people's names to `classifiedBy` and `setupBy` of an internal package, and the names of contributors who are members. The queries of UC-11 are built; `export_analysis_inputs`, which P-FILES-R (#1035) writes, gives `get_analysis_inputs` something to read.

No task covers the following two points, and the planner schedules them ([D-1114](../decisions.md#how-the-coding-runs)):

- The level «models only» needs the automated categories. Issue #222 builds `accept_model` and the view of the accepted models with their thresholds, and the task after it hands that mapping to `read_packages`.
- UC-11 main.2 says that the release record also names the time of the computer's last connection to the cloud store. Q8 of the contract and `ReleaseRecord` of the class diagram name only the rule version and the record files, and the code follows them, so the contract and the use case need one reading.

## What an export reads from the other modules

An export reads three files: the Field register's for the deployments of its scope, Media's for their media, and Annotation's for the observations. The session copies the rows of the scope into DuckDB's memory, under the module's name, so one query joins them and none writes to a file ([D-880](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1050](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `read_packages` in `publication/sources.py` returns the rows of one package for each sampling design ([D-761](../decisions.md#phase-2-requirements-september-to-november-2026), [D-766](../decisions.md#phase-2-requirements-september-to-november-2026)): its deployments cut at the period's edges ([D-764](../decisions.md#phase-2-requirements-september-to-november-2026)), the media that a package may name ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026), [D-968](../decisions.md#phase-2-requirements-september-to-november-2026)), their sequences and their observations. The observations come from the values that Annotation keeps on each field, so Publication counts no answer ([D-1046](../decisions.md#technology-of-the-modules)). The species goes out at the rank at which it became Final ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)), a restricted field stays out, and a field with no Camtrap DP column goes as an observation tag ([D-360](../decisions.md#phase-2-requirements-september-to-november-2026), [D-955](../decisions.md#privacy-and-storage)).

The rows of a package show the modules' files as they stood when the export started, whatever an exchange writes while it runs. The call of `export_package` opens the session on the core's thread, in the step that reads the rule version and the record files. That thread runs one call or one exchange at a time, so no exchange is halfway at that moment. SQLite goes on showing each open file as it stood then, because the files keep a write-ahead log ([D-577](../decisions.md#records-and-trust)). For example, a package keeps the old name of a camera that a coordinator renames during its export.

The export's thread reads every row through that session. SQLite cannot empty the log while the session is open, so the thread closes the session once it has read the rows, before it copies the first photo. A retry that starts again opens a new session, so its package and its release record show the moment of that retry ([UC-11](../use-cases/UC-11.md) E6.2). A retry that goes on from the plans of a stopped export reads no row and opens no session.

An internal package can also hold acts of this computer that still wait in its outbox, and no record file carries those acts yet. `export_package` refuses a package for publication while such an act waits ([UC-11](../use-cases/UC-11.md) E7).

A track that joined another of the same animal and a track that a person's removal ended reach no package. `_ended_tracks` names both kinds, and [the tracks of one animal](annotation.md#the-tracks-of-one-animal) says when a track joins another. The preview counts none of their fields as one that gave no value.

The level of evidence decides which of the kept values a field gives. `read_packages` takes the level, and `pacha.publication.levels` picks among the values. The level «models only» also takes the automated categories with their thresholds, and reads Models and datasets' file, for the runs that made each proposal. The following table gives each level and what it takes:

| Level | What each field gives |
|---|---|
| Final fields | The values that the field took when it became Final. |
| Final fields and expert answers | The Final fields, and each other field that an expert or a specialist answered, which gives the values that its vote puts ahead ([D-530](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Every human answer | The Final fields, and each other field that a person answered, which gives the values that its vote puts ahead ([D-530](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Models only | The labels that accepted models give in the categories they automated, when the proposal's probability is at or above the category's threshold ([D-316](../decisions.md#phase-2-requirements-september-to-november-2026), [D-837](../decisions.md#phase-2-requirements-september-to-november-2026), [D-839](../decisions.md#phase-2-requirements-september-to-november-2026)). Each observation names a machine as its method ([D-204](../decisions.md#phase-2-requirements-september-to-november-2026)), and a sequence that no label classifies goes out as unclassified. |

The design leaves the following points open, and the code decides them. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision of the code |
|---|---|
| Which sequences give observations | A sequence gives observations only when one of its fields gave values at the level, so a sequence that nothing reached stays out. At «models only», a sequence that a counted proposal covers and no label classifies gives one observation of type «unclassified», as UC-11 main.1 asks ([D-939](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Which animals a field reaches | A field of the whole sequence applies to each of its tracks, and a field of one track applies to that track alone. At «models only», a sequence with one labelled track gives that track's observation alone. |
| The observation's type | The type is the term of the observation-type field, or «unknown» when that field became Final as not visible or unknown. Without a type, a species field that became Final as not visible or unknown gives «unknown» ([D-249](../decisions.md#phase-2-requirements-september-to-november-2026)), a species gives «animal», and an observation that no field classified gives «unclassified». |
| A field with several values | A column takes the first value by name that has a term, or a scientific name for the species. Each value of the behaviour field is its own observation ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026), [D-808](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A count that is no whole number | The count rounds to the nearest whole animal, and half goes to the even neighbour. |
| The individual | The observation carries the code of the individual that Annotation links to the track. Annotation does not yet write that link from a Final answer, so the column stays empty. |
| A field with no value ahead | A tie leaves a field out of the second and third levels ([D-530](../decisions.md#phase-2-requirements-september-to-november-2026)). So does a lead for «not visible» or «unknown», since Annotation keeps no value for it. |
| Which proposals count at «models only» | A proposal counts when it arrived and its run finished with the organisation's usual settings, never a recompute ([D-835](../decisions.md#phase-2-requirements-september-to-november-2026), [D-570](../decisions.md#phase-2-requirements-september-to-november-2026)). A model counts by its latest proposal, and a blank never counts ([D-939](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A category's threshold | A label counts when its proposal's probability is at or above the category's threshold, so «above» includes the threshold itself ([D-316](../decisions.md#phase-2-requirements-september-to-november-2026), [D-837](../decisions.md#phase-2-requirements-september-to-november-2026), [D-965](../decisions.md#consensus-and-review)). A proposal with no probability reaches no threshold. |
| Agreement of the models | A field counts when every model that automated a labelled value labels exactly the labelled values (UC-21 V12). `agreed_labels` in the shared kernel holds the rule, and [Annotation's count of the level](annotation.md#which-labels-count-at-the-level-of-models-alone) uses it too. |
| A model that did not run on a field | The model takes no part in the field's agreement, so the labels of the models that did run count. |
| The detector beside the species model | Open: UC-21 V12 counts a tapir where both models agree, the detector and the species model, which answer different fields. The code compares models field by field, so a detector that found nothing never stands against the classifier's tapir, and the planner settles whether it should, since `export_package` passes no automated category yet ([D-1114](../decisions.md#how-the-coding-runs)). |
| The automated categories | The export does not yet read them from Models and datasets, so the caller of `read_packages` hands in the mapping, each category with its threshold. A model that is not in it automates nothing ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The level's name | `level_name` writes «model-only» for the models' level, in the package's description too ([D-204](../decisions.md#phase-2-requirements-september-to-november-2026), [D-316](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The observation's identifier | A UUID derived from the sequence, the track and the behaviour value, so an export of the same facts repeats it. A span's row adds the span's start and end, and a box row adds the medium and the instant. |

The reads leave out the splits of a deployment, the classification timestamp and the classification probability. Each waits for the task that builds it.

### The rows of a box and of a span

A package holds the box of each animal, and the start and end of each stretch of a behaviour, called a behaviour span (UC-11 main.2). The sequence's rows, of the level «event», still hold the animals and their counts. Camtrap DP takes a box only in a row that names its photo or clip, so each box gives a row of the level «media». `read_box_rows` in `publication/box_rows.py` makes those rows from the boxes that the vote of Annotation put in force.

A sequence of two photos, taken five seconds apart, shows a deer whose count is 2, with a box on each photo. The export writes the following rows:

| `observationLevel` | `mediaID` | `count` | `bboxX`, `bboxY`, `bboxWidth`, `bboxHeight` | `eventStart` |
|---|---|---|---|---|
| event | empty | 2 | empty | 09:00:00 |
| media | first photo | empty | 0.45, 0.2, 0.3, 0.4 | 09:00:00 |
| media | second photo | empty | 0.46, 0.2, 0.3, 0.4 | 09:00:05 |

A behaviour with spans gives one «event» row for each span. A deer that walks from 09:00:01 to 09:00:02 and again from 09:00:06 to 09:00:09 gives two rows of walking, each with its own `eventStart` and `eventEnd`. A behaviour with no span in force keeps its one row, from the sequence's first medium to its last.

The arbiter decided the following points under [D-1114](../decisions.md#how-the-coding-runs), reopenable:

| Point | Decision |
|---|---|
| What a box row repeats | A box row repeats the type, the species, the life stage, the sex and the individual of the animal's «event» row. Its count and its behaviour stay empty, so no reader counts one animal twice ([D-208](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Its moment | `eventStart` and `eventEnd` both hold the moment of the photo, or of the box's frame in a clip. The standard has no other column for that moment. |
| Which boxes go in | A box goes in when the vote put the box in force, `media.csv` holds its photo or clip and its animal has an «event» row. A box that is not in force stays out at every level of evidence. |
| The level «models only» | That level writes no box and no span, since only people's answers give them. |
| A restricted behaviour field | The field gives no span, as it gives no value ([D-360](../decisions.md#phase-2-requirements-september-to-november-2026), [D-955](../decisions.md#privacy-and-storage)). |
| A protected station and a person | A box row holds the random code of a protected station, as the «event» row does (UC-11 V1). A person's box goes in too, and a package for publication still carries no photo of her ([D-760](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The preview | The preview's count of observations leaves the box rows out. The count holds the «event» rows, one for each behaviour value or span of an animal. |

The code decides the following points too, and the planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision of the code |
|---|---|
| Memory | PACHA reads the box rows of one deployment at a time and keeps each deployment's rows in a locked file until the table is written. A season of 390,000 files therefore never sits in memory at once (QA-6, TC-4). |
| The period | A span that lies wholly outside the export's period, by the clock of its deployment, stays out ([D-764](../decisions.md#phase-2-requirements-september-to-november-2026)). A behaviour whose spans all lie outside the period gives no row, and its animal still goes out with its count. |
| A span across an edge | The span keeps both its ends, so its `eventStart` can lie before the `deploymentStart` that the period cut. |
| Tags and comments | A box row carries no observation tag, so a reader counts each tag once. The box row keeps the comment of its «event» row. |
| The descriptor | `observationLevel` of the project names «media» only when the package holds a box row. |

The rows of a box and of a span have the following limits:

| Limit | What a reader sees |
|---|---|
| Whole seconds | The tables write whole seconds, so a box 3.5 seconds into a clip that starts at 09:00:00 reads 09:00:03. Two boxed frames of one second show the same moment. |
| Time ranges of other fields | A field that an organisation adds may take time ranges ([D-804](../decisions.md#phase-2-requirements-september-to-november-2026)). The export writes the values of such a field as tags, without their ranges. |
| A corrected clock | A span keeps the instants at which the person marked it. A clock correction of the card (UC-14 V14) moves the photos and not the span, so the span can stand apart from its sequence, and a period can then leave it out. |

## What an export writes into a staging folder

A package holds three tables and one descriptor: `deployments.csv`, `media.csv`, `observations.csv` and `datapackage.json`. `write_package` in `publication/camtrap_dp.py` writes them from the rows of `read_packages` and from the package's metadata: the title, the contributors, the two licences, the evidence level and the sampling design. A package for publication adds its version number, and the earlier package's identifier as `IsNewVersionOf` (UC-11 V2, Q2 to Q7 of the contract). `classifiedBy` names the method, such as «PACHA, regla de consenso v7», and `setupBy` stays empty. The writer copies no media file: a medium's row names the file, or the path of the copy that `stage_files` made. `Staging` in `publication/staging.py` gives each export a folder of its own under the staging folder that it is given, and the export builds and checks its packages there, so nothing reaches the destination before the checks pass. `Staging` deletes that folder when the export ends, and logs a file that the system refuses to delete.

Validation runs without the network. Camtrap DP names its schemas by web address, and PACHA fetches no schema while it runs ([C17 of D-1066](../decisions.md#rules-of-the-code)), so the copy of Camtrap DP 1.0.2 in `publication/camtrap_dp_1_0_2/` travels with PACHA, and its README names the source and the licence of each file. `validate_package` in `publication/checks.py` checks the descriptor against the copied profile with `jsonschema`, each resource of the descriptor against the entry that the writer declares, and each table against its copied schema with `frictionless`, the validator that [D-1050](../decisions.md#technology-of-the-modules) names. The check registers the copies under the addresses that the standard uses. A package leaves only with zero problems. Each problem names the file, the row, the column and the deployment, so a camera tilt of 120 degrees fails as «deployments.csv, row 3 (deployment ST09_R1), cameraTilt» (UC-11 E3, QA-7).

The design leaves the following points open, and the code decides them. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision of the code |
|---|---|
| The place of a deployment | The table writes the station's generalised place, or its exact place when the package carries exact places. `protect` rounds the place and `places_of` gives its uncertainty (see the section on what a package keeps out). |
| A tilt, a heading and a delay | Each is a whole number, rounded to the nearest and with half going to the even neighbour, because Camtrap DP's columns are integers. A value outside the standard's range fails the validation. |
| A contributor's role | The role is one of Camtrap DP's five when its name matches, ignoring case and separators, and «contributor» otherwise. |
| A licence's name | «CC0», «CC BY 4.0» and «CC BY-NC 4.0» become «CC0-1.0», «CC-BY-4.0» and «CC-BY-NC-4.0», as the Data Package standard names them. Any other text keeps its words in the title and takes a name of letters, digits, «-», «.» and «_», such as «Internal-use-only». |
| A file's `filePublic` | The column is true only for a file that the package carries, when no mark not public holds. A package for publication marks every file that leaves public, and an internal package keeps the mark that Media gave it. |
| A media type | The type comes from the file's extension, and an unknown extension gives «image/*» or «video/*» by the medium's kind. |
| The tags of an observation | Each tag is a «name:value» pair, with a pipe between two pairs, and a pipe inside a text becomes a slash. |
| A deployment's comments | The comments say «parcial» when a period cut the deployment, and name each other design whose package holds it ([D-764](../decisions.md#phase-2-requirements-september-to-november-2026), [D-766](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A deployment that still runs | The export ends the deployment at its own moment, because Camtrap DP requires an end (see the points of `export_package`). |

## What a package keeps out: exact places, protected stations and people

A package without the exact places holds each station at 0.1 degree, about 11 km, and records an uncertainty of 11,000 m ([D-952](../decisions.md#phase-2-requirements-september-to-november-2026)). `protect` in `publication/places.py` rounds the station's exact position, half away from zero, and drops the exact position from the rows. Only an internal package that a coordinator locks with the exact places keeps it ([D-951](../decisions.md#phase-2-requirements-september-to-november-2026)).

A package for publication also hides each protected station ([D-949](../decisions.md#privacy-and-storage)): the location name goes out empty, and the station's random code replaces its code in every text of every row, whichever station the row belongs to. The following table lists the texts that lose the code:

| Table of the package | Texts that lose the code |
|---|---|
| Deployments | The deployment's code and feature type, the camera's identifier, make and model, and the station's code and name. |
| Media | The file's name. |
| Observations | The scientific name, life stage, sex, behaviour, individual, comments and tags. |

An observation of an open station that says «the same tapir as at ST01» therefore says «the same tapir as at X7Q2». The descriptor is no row, so the task that writes it must replace the code in its title and description too. A protected station with no random code stops the export, because nothing could take its code out.

`plan_files` in `publication/package.py` decides which files leave, and `stage_files` copies them under `media/<medium id>` in the package's folder. The first rule that applies keeps a file out, so the preview can count the files by that reason:

| Reason | The file stays out when |
|---|---|
| `NoFile` | The file's state is neither available nor unverified, no reader opens the still, or PyAV cannot read or copy the clip. |
| `PersonOrVehicle` | A mark not public holds, unless the package is internal, the coordinator chose the files of media showing people and the organisation allows them ([D-961](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1005](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `ProtectedStation` | The package is for publication and the station is protected. |
| `NoPersonAnswer` | The package is for publication and no answer in force holds the medium's sequence ([D-883](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `CarriesGps` | A still that PACHA cannot cut holds GPS data, or a copy still names a GPS position ([D-355](../decisions.md#privacy-and-storage)). |

A request for references only takes no file. A JPEG or HEIC still leaves without its tags, which `gps.py` cuts out of the bytes: a JPEG loses its tag segments and keeps every pixel, and a HEIC photo keeps its length with an empty EXIF item, because PACHA ships no HEIC encoder. A still that has no cut leaves with its other tags, and only when it holds no GPS position: a PNG, a TIFF, a BMP, a WebP, or a HEIC whose boxes the reader cannot follow to one EXIF item inside the file. A row whose file stays out has no copy and is not public, and a file that the store lacks becomes a reference, which `stage_files` lists for the preview.

### What a clip's copy keeps

Every clip leaves as a new file, which `write_clip_copy` in `publication/clips.py` makes with PyAV over FFmpeg's libraries under the LGPL ([D-1048](../decisions.md#technology-of-the-modules)). The copy moves each picture and each piece of sound as recorded and encodes nothing, so no image changes and an upright phone clip stays upright. PACHA's own file stays as it is. The following table gives what the copy keeps in each kind of package ([D-1006](../decisions.md#phase-2-requirements-september-to-november-2026)):

| Kind of package | Pictures | Sound | Tags, GPS data and other tracks |
|---|---|---|---|
| Internal | Kept | Kept | Left out |
| For publication, sound not allowed | Kept | Left out | Left out |
| For publication, sound allowed by the organisation's signed choice | Kept | Kept | Left out |

The preview counts each clip whose copy gets no sound under «ClipSound». A clip that recorded no sound counts too, because the preview opens no file.

The copy leaves out each of the following carriers of a position ([D-355](../decisions.md#privacy-and-storage)):

- the tags of the container and of its streams, the clip's start time among them;
- data tracks, subtitles and attached pictures;
- the user data in the SEI units of H.264 and H.265, which `picture_notes.py` cuts out of the packets and the stream headers;
- the tag segments of each Motion JPEG frame, which `without_tag_segments` cuts as it cuts a still's;
- the stream header of Motion JPEG, which its decoder does not need;
- a stream header that holds an EXIF block;
- a stream header of H.264 in neither of its two standard forms, such as a camera's own block in an AVI. One form opens with the byte `01`, as in an MP4, and the other with two or more zero bytes and a byte `01`, as in an MPEG transport stream.

Every other message of an SEI unit stays. A recovery point is one of them: without it, a decoder shows no picture of a clip that a camera split in the middle of a recording.

The copy keeps the clip's own container, with the following exceptions:

- An MP4 or 3GP clip whose sound its container refuses, such as µ-law, goes into QuickTime's container.
- An MPEG transport stream takes the Blu-ray form only when its sound is LPCM, because that form loses MP2 and AAC sound.

A clip that FFmpeg cannot read or copy stays out, such as a file that a failed import cut short. A write that the disk refuses is no fault of the clip, so it stops the export with its own error (UC-11 E6).

### What the scan reads

`scan_for_exact_coordinates` in `publication/checks.py` runs on the written package. The scan reads every cell, every text and number of the descriptor and the GPS block of every still. The scan also opens every clip, and `clip_holds_gps` reports one that holds any of the following:

- a tag of a place;
- the words of an XMP position;
- a track other than pictures and sound, such as a data track or an attached picture;
- a stream header that the copy would change.

The scan also reports a clip that nobody can check: one that FFmpeg cannot open, or one with a stream that FFmpeg has no decoder for.

Every file of `media/` is a still unless `media.csv` lists it as a clip, and a file elsewhere is one when its suffix names a still. Media reads every video format that FFmpeg reads ([D-1048](../decisions.md#technology-of-the-modules)), so a clip may end in «.mpg», in «.ts» or in nothing, and the writer gives it a media type that starts with «video/».

A number is an exact coordinate when it has three decimals or more, lies off the grid of 0.1 degree and copies the exact latitude or longitude of one of the package's stations, rounded or cut at its own decimals. The four box columns of `observations.csv` are the exception: they hold shares of a photo, so a share of 0.451 is no latitude. A still with a GPS block is a finding whatever the places are. Each problem names the file, the row and the column, never the coordinate, and the export raises `ExactCoordinateFound` when the scan returns any ([D-355](../decisions.md#privacy-and-storage)).

The design leaves the following points open, and the code decides them. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision of the code |
|---|---|
| The place that is rounded | The exact position, and the place at 1 km only when the station has no exact position, so a rounded place never carries the error of an earlier rounding. |
| A person who answered a sequence | An answer in force holds the sequence. An answer that a newer answer replaced does not count. |
| The tags of a clip | Every tag leaves the copy, the clip's start time among them, as a JPEG loses its tags. The package's tables give each file's time. |
| A position inside a clip's pictures | The copy keeps a position printed on the image and what codecs other than H.264, H.265 and Motion JPEG write into their pictures and stream headers, such as the user data of MPEG-2. The scan reads no packet, so it also misses a position that the copy failed to cut from an SEI unit or a Motion JPEG frame. |
| A sound that FFmpeg cannot copy | The clip stays out whole where its sound must go in, so no package holds a clip with part of its sound missing. A package without sound takes the clip. |
| Where the organisation's two choices live | Synchronisation and membership keeps them in its organisation table, and `OrganisationView` reads them, off while a coordinator has signed none. |
| What the scan cannot find | A coordinate of a place that is no station of the package, a place written in degrees, minutes and seconds, a place at about 1 km, which has two decimals, such as «-0.45, -78.14», and a number with no digit before its point, such as «-.4512». A GPS position inside a HEIC photo's XMP packet is found, and that file stays out. |
