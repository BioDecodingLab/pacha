# Publication and analysis design: figures computed when asked

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

Publication and analysis, module BC6, writes Camtrap DP packages and answers the analysis queries of experts and coordinators. The module works as transaction scripts over DuckDB, an analytical database that runs inside the program that calls it. DuckDB runs inside the Python core, because no requirement forces a fourth process ([D-1050](../decisions.md#technology-of-the-modules), [D-1055](../decisions.md#technology-of-the-modules)). The module computes every figure when asked and stores none, because the sampling effort and the detection rates follow from the observations and deployments ([D-204](../decisions.md#phase-2-requirements-september-to-november-2026), [D-792](../decisions.md#phase-2-requirements-september-to-november-2026)). This page holds the module's 21 design classes, its services and stores, the path of one command and one query, and its 29 operations by use case. [D-587](../decisions.md#records-and-trust) gives every export a signed record of the rule version and the record files it used, and [D-1097](../decisions.md#design-points-fixed-before-the-code) keeps the name «release record» for that record.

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
| staging folder | The folder of the data folder where an export builds and checks its packages before anything reaches the destination. | `Staging` gives each export a folder there and deletes it when the export ends. |
| protected station | A station where an answer or a program's guess named a sensitive species, and which stays protected ([D-949](../decisions.md#privacy-and-storage)). | A station whose first puma sighting made it protected keeps its code hidden in every package for publication. |
| GPS block | The part of a photo's tags that holds the place where a camera or a phone took it. | `stage_files` cuts the tags, and the GPS block with them, from each still that leaves. |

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
| DuckDB in the Python core | Runs each analysis under a memory limit so that PACHA fits the 8 GB of the reference laptop; a long analysis or an export runs as a background job. | [D-1055](../decisions.md#technology-of-the-modules) |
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

The module has 29 operations: 3 commands and 26 queries. The following table names them by use case:

| Use case | Operations | Commands | Queries |
|---|---|---|---|
| UC-11 Export the dataset | 9 | `export_package`, `set_default_licences` | `get_analysis_input_files`, `get_analysis_inputs`, `get_default_licences`, `get_export_preview`, `get_next_package_version`, `list_export_problems`, `list_exported_packages` |
| UC-21 Analyse observations | 16 | `keep_view` | `get_activity_pattern`, `get_analysis`, `get_analysis_files`, `get_behaviour_and_structure`, `get_detections_over_time`, `get_human_disturbance`, `get_map_by_metric`, `get_model_only_analysis`, `get_opened_view`, `get_r_inputs`, `get_scope_comparison`, `get_species_inventory`, `get_view`, `list_height_band_metrics`, `list_individual_histories` |
| UC-23 Compute detection rates | 4 | none | `get_detection_rate_report`, `get_detection_rate_report_files`, `list_detection_counts_by_level`, `list_detection_rate_reports` |

Use case UC-21 holds most of the operations because each analysis the expert opens, such as the map, the activity pattern and the species inventory, is one query.

## What each built command decides beyond the design

`Publication` takes its ports, `PublicationPorts`, in its constructor, and `local_api/publication_parts.py` composes them in the running core. The following table gives each built command and the points that its code decides:

| Command | What the code does | Why |
|---|---|---|
| `set_default_licences` (UC-11 V4) | Appends one `LicenceRecord` that carries both licences, signed by the coordinator; a licence that `LicenceRecord.create` receives as None keeps the one in force. Synchronisation and membership sets the organisation's two licences once the record arrives and counts, and `OrganisationView.default_licences` reads them as empty texts while none is set. | Only Synchronisation and membership writes the organisation ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and each record supersedes the pair it read, so the latest record alone gives both licences ([D-265](../decisions.md#records-and-trust)). A record counts from its arrival, so a record that waits while the cloud store does not answer changes no licence (B1 of the contract, [D-370](../decisions.md#records-and-trust)). |

## What an export reads from the other modules

An export reads three files: the Field register's for the deployments of its scope, Media's for their media, and Annotation's for the observations. DuckDB opens each file read-only under its module's name, so one query joins them and none writes ([D-1050](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `read_packages` in `publication/sources.py` returns the rows of one package for each sampling design ([D-761](../decisions.md#phase-2-requirements-september-to-november-2026), [D-766](../decisions.md#phase-2-requirements-september-to-november-2026)): its deployments cut at the period's edges ([D-764](../decisions.md#phase-2-requirements-september-to-november-2026)), the media that a package may name ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026), [D-968](../decisions.md#phase-2-requirements-september-to-november-2026)), their sequences and their observations. The observations come from the values that Annotation keeps on each field, so Publication counts no answer ([D-1046](../decisions.md#technology-of-the-modules)). The species goes out at the rank at which it became Final ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)), a restricted field stays out, and a field with no Camtrap DP column goes as an observation tag ([D-360](../decisions.md#phase-2-requirements-september-to-november-2026), [D-955](../decisions.md#privacy-and-storage)).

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
| Agreement of the models | A field counts when every model that automated a labelled value labels exactly the labelled values, as UC-21 V12 asks of the models that cover a category. A model that covers the category but proposes another value, or stays below its threshold, leaves the field out for a person. |
| A model that did not run on a field | The model takes no part in the field's agreement, so the labels of the models that did run count. |
| The detector beside the species model | Open: UC-21 V12 counts a tapir where both models agree, the detector and the species model, which answer different fields. The code compares models field by field, so a detector that found nothing never stands against the classifier's tapir, and P1-EXPORT or the planner settles whether it should ([D-1114](../decisions.md#how-the-coding-runs)). |
| The automated categories | Models and datasets keeps no link from an accepted category to its model and value yet, so the caller of `read_packages` hands in the mapping, each category with its threshold. A model that is not in it automates nothing ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The level's name | `level_name` writes «model-only» for the models' level, in the package's description too ([D-204](../decisions.md#phase-2-requirements-september-to-november-2026), [D-316](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The observation's identifier | A UUID derived from the sequence, the track and the behaviour value, so an export of the same facts repeats it. |

The reads leave out the splits of a deployment, the median box of an observation, the classification timestamp, the classification probability and the behaviour spans. Each waits for the task that builds it.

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
| A deployment that still runs | The deployment has no end, which Camtrap DP requires, so the validation names it. |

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
| `NoFile` | The file's state is neither available nor unverified, or no still reader opens the file. |
| `PersonOrVehicle` | A mark not public holds, unless the package is internal, the coordinator chose the files of media showing people and the organisation allows them ([D-961](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1005](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `ProtectedStation` | The package is for publication and the station is protected. |
| `NoPersonAnswer` | The package is for publication and no answer in force holds the medium's sequence ([D-883](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `ClipSound` | The package is for publication, the file is a clip and the organisation has not signed the choice that allows its sound, which is off by default ([D-1006](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `CarriesGps` | The file holds GPS data and is a clip or a still that PACHA cannot cut, or a still keeps a GPS position after the cut ([D-355](../decisions.md#privacy-and-storage)). |

A request for references only takes no file. A JPEG or HEIC still leaves without its tags, which `gps.py` cuts out of the bytes: a JPEG loses its tag segments and keeps every pixel, and a HEIC photo keeps its length with an empty EXIF item, because PACHA ships no HEIC encoder. A still that has no cut leaves with its other tags, and only when it holds no GPS position: a PNG, a TIFF, a BMP, a WebP, or a HEIC whose boxes the reader cannot follow to one EXIF item inside the file. A row whose file stays out has no copy and is not public, and a file that the store lacks becomes a reference, which `stage_files` lists for the preview.

`scan_for_exact_coordinates` in `publication/checks.py` runs on the written package. It reads every cell, every text and number of the descriptor and the GPS block of every still. Every file of `media/` is a still unless `media.csv` lists it as a clip, and a file elsewhere is one when its suffix names a still. Media reads every video format that FFmpeg reads ([D-1048](../decisions.md#technology-of-the-modules)), so a clip may end in «.mpg», in «.ts» or in nothing, and the writer gives it a media type that starts with «video/».

A number is an exact coordinate when it has three decimals or more, lies off the grid of 0.1 degree and copies the exact latitude or longitude of one of the package's stations, rounded or cut at its own decimals. A still with a GPS block is a finding whatever the places are. Each problem names the file, the row and the column, never the coordinate, and the export raises `ExactCoordinateFound` when the scan returns any ([D-355](../decisions.md#privacy-and-storage)).

The design leaves the following points open, and the code decides them. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision of the code |
|---|---|
| The place that is rounded | The exact position, and the place at 1 km only when the station has no exact position, so a rounded place never carries the error of an earlier rounding. |
| A person who answered a sequence | An answer in force holds the sequence. An answer that a newer answer replaced does not count. |
| A clip's copy | A clip leaves whole or not at all, until the task that writes the clip's copy cuts its sound. |
| Where the organisation's two choices live | Synchronisation and membership keeps them in its organisation table, and `OrganisationView` reads them, off while a coordinator has signed none. |
| What the scan cannot find | A coordinate of a place that is no station of the package, a place written in degrees, minutes and seconds, a place at about 1 km, which has two decimals, such as «-0.45, -78.14», and a number with no digit before its point, such as «-.4512». A GPS position inside a HEIC photo's XMP packet is found, and that file stays out. |
