<!-- markdownlint-disable MD013 -- tables, diagrams and one-line paragraphs cannot wrap at 80 characters -->

# Domain model

## Overview

This page maps PACHA's seven modules and links to one page for each. Each module page lists its concepts, its rules and one entry for each pair of related concepts, 255 pairs in all (D-1080). The domain model holds 118 concepts, 244 associations and 11 generalisations, derived from the 49 approved expanded use cases, and the pages follow its division into one chapter for each module (D-1033).

Two decisions shape how the modules relate. A module reads another's data only through read-only views kept in the shared kernel, and each module keeps its own SQLite file, so no module can corrupt another's data (D-1038, D-1057). Modules tell each other that something happened through records, and a saved record is the event, so the module that writes it does not know who listens (D-1056).

## Background

The following table defines each term that this page relies on, with one example from PACHA:

| Term | Definition | Example |
| --- | --- | --- |
| module (bounded context) | A part of the domain inside which one model and its words stay consistent. PACHA has seven, BC1 to BC7, and they run as modules of one Python core (D-1049). | Annotation is BC1. Annotation keeps its own SQLite file, and the other modules read it only through views (D-1057). |
| concept | A kind of thing PACHA keeps facts about, with its attributes and invariants. | Camera is a concept, and CAM 205 is one camera, known by the label written on it. |
| association | A link between two concepts, with a role and a multiplicity at each end. | A29 links Organisation and Person: an organisation has many members, and a person record belongs to one organisation. |
| pair | One association or generalisation, shown as one entry with its diagram, its decisions and how each side reads it (D-1080). | P163 is the entry of association A109, Survey and Batch. |
| shared kernel | A small model that several modules build against together, kept to what crosses their boundaries. | PACHA's shared kernel holds the record envelope, the verdict, the typed identifiers and the read-only views (D-1038). |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Publication and analysis reads the Field register's deployments through a view and never writes them (D-1038, D-1057). |
| record | A signed entry that states one act and never changes. A change is a newer record that supersedes it (D-265). | When an annotator answers a field, PACHA writes an Answer record in an envelope of eight fields (D-580). |
| checkpoint (of a module) | The arrival position of the last record a module handled: the later notary stamp of the record's file, with the record's identifier to break ties (D-1091). | After a restart, the Field register reads the records that arrived after its checkpoint, and a record it already handled changes nothing (C52 of D-1079). |
| upstream and downstream | In a relation between two modules, the upstream side supplies the data and the downstream side uses it. | The Field register is upstream of Media, because Media reads the deployment, visit and station of a card (K15). |
| partnership | A relation in which two modules adapt to each other as they change, and neither side dictates the contract. | Synchronisation and membership and each module it serves are partners for sending records and moving files (K01 to K05). |

## The seven modules

The following table lists the modules with their type, their size in the model and their page:

| ID | Module | Type | What it does | Concepts | Pairs |
| --- | --- | --- | --- | --- | --- |
| BC1 | [Annotation](annotation.md) | core | Annotation turns the media of a season into Final observation fields, with batches, assignments, answers, review and the consensus rule. | 53 | 118 |
| BC2 | [Synchronisation and membership](synchronisation-and-membership.md) | core | Synchronisation and membership lets every member's computer write the organisation's one store with no server, and keeps who belongs to the organisation and in which role. | 3 | 6 |
| BC3 | [Models and datasets](models-and-datasets.md) | core | Models and datasets registers, trains, evaluates and accepts the models that propose, builds dataset versions and runs inference. | 33 | 76 |
| BC4 | [Field register](field-register.md) | supporting | The Field register keeps cameras, stations, surveys and the deployments rebuilt from visits, with the sampling effort in trap-nights. | 20 | 42 |
| BC5 | [Media](media.md) | supporting | Media brings each card's photos and videos into the store, fingerprints them, groups them into sequences and keeps them safe in verified backups. | 8 | 11 |
| BC6 | [Publication and analysis](publication-and-analysis.md) | supporting | Publication and analysis computes survey figures at a chosen evidence level and publishes packages in Camtrap DP and tables for camtrapR. | 1 | 2 |
| BC7 | [Desktop shell](desktop-shell.md) | supporting | The Desktop shell hosts the screens of every module, lists background work and notices, updates PACHA and keeps the measurement log. | 0 | 0 |
| - | Total | - | All seven modules | 118 | 255 |

## How the modules relate

The following diagram draws the 21 relations between modules, with an arrow from the upstream module to the downstream one. The five modules in the box apply the verified records that Synchronisation and membership gives them (K01 to K05), and the other six modules send their tasks, notices and measurements to the Desktop shell (K06 to K11).

```mermaid
flowchart LR
    BC2["BC2 Synchronisation and membership"]
    subgraph apply["Modules that apply records"]
        BC1["BC1 Annotation"]
        BC3["BC3 Models and datasets"]
        BC4["BC4 Field register"]
        BC5["BC5 Media"]
        BC6["BC6 Publication and analysis"]
    end
    BC7["BC7 Desktop shell"]
    BC2 -->|records, members| apply
    BC2 -->|sync task, notices, new versions| BC7
    apply -->|tasks, notices, measurements| BC7
    BC4 --> BC1
    BC4 --> BC3
    BC4 --> BC5
    BC4 --> BC6
    BC5 --> BC1
    BC5 --> BC3
    BC5 --> BC6
    BC3 --> BC1
    BC3 --> BC6
    BC1 --> BC6
```

Every relation uses the shared kernel. The five relations of Synchronisation and membership with Annotation, Models and datasets, the Field register, Media and Publication and analysis add a partnership for the services beyond the kernel (K01 to K05). The following table lists each relation with what flows:

| Relation | Upstream | Downstream | What flows |
| --- | --- | --- | --- |
| K01 | BC2 Synchronisation and membership | BC1 Annotation | Verified records in the order the cloud stamped them; people, role grants, specialties and time limits. Back: acts to send and the verdict on each record. |
| K02 | BC2 Synchronisation and membership | BC3 Models and datasets | Verified records and file transfers; the practitioner's storage account for the job kit. Back: run, model and dataset records to send. |
| K03 | BC2 Synchronisation and membership | BC4 Field register | Verified records, the coordinators' folder and the Epicollect key. Back: camera, station, deployment, survey and visit records. |
| K04 | BC2 Synchronisation and membership | BC5 Media | Media transfers and the provider's hash after upload. Back: card and media records and the files to upload. |
| K05 | BC2 Synchronisation and membership | BC6 Publication and analysis | Who is a coordinator, and the record files an export used. Back: package and licence records. |
| K06 | BC2 Synchronisation and membership | BC7 Desktop shell | The synchronisation task, notices of refused acts and new versions of PACHA. |
| K07 | BC1 Annotation | BC7 Desktop shell | Tasks with progress and time left, notices, the work waiting for each role and measurement events. |
| K08 | BC3 Models and datasets | BC7 Desktop shell | The same four kinds of data. Back: the order of the queue of heavy tasks, through a read-only view (D-1079). |
| K09 | BC4 Field register | BC7 Desktop shell | The same four kinds of data. |
| K10 | BC5 Media | BC7 Desktop shell | The same four kinds of data. |
| K11 | BC6 Publication and analysis | BC7 Desktop shell | The same four kinds of data. |
| K12 | BC3 Models and datasets | BC1 Annotation | Proposals mapped onto field values, the current model of each job with its thresholds, ranking scores and filled boxes. Back: answers at a chosen evidence level, observation fields and corrections. |
| K13 | BC5 Media | BC1 Annotation | Sequences, media with their file states, and which media this computer holds. Back: the media an assignment needs prepared. |
| K14 | BC4 Field register | BC1 Annotation | Surveys, stations, deployments and cameras. Back: the stations where a sensitive species was recorded. |
| K15 | BC4 Field register | BC5 Media | The deployment, visit and station of a card. Back: cards and verified copies, which move a deployment to Ingested and then Archived. |
| K16 | BC5 Media | BC3 Models and datasets | Media and sequences for inference, training and evaluation. Back: which cards an inference run covered. |
| K17 | BC4 Field register | BC3 Models and datasets | Stations drawn into test groups, and deployments and surveys that scope a dataset or a retraining. |
| K18 | BC1 Annotation | BC6 Publication and analysis | The value of each field at each evidence level, boxes, behaviour spans, individuals, the rule version, sensitive species and the not-public marks. |
| K19 | BC4 Field register | BC6 Publication and analysis | Deployments split at periods without work, exact or generalised stations, surveys, contributors and trap-nights. |
| K20 | BC5 Media | BC6 Publication and analysis | Media with file names and fingerprints, and sequences as Camtrap DP events. |
| K21 | BC3 Models and datasets | BC6 Publication and analysis | Accepted models, per-category thresholds and model names. |

## Rules that bind every module

The following rules hold for all seven modules:

- Each module keeps its data in a SQLite file of its own, which only that module writes, so no module can corrupt another's data (D-1057).
- A module reads another's data only through the read-only views of the shared kernel, and the import checker refuses any other read, so each module's model stays its own (D-1038).
- Every act is already a record, so the record is the event: each module that must react subscribes to the record types it needs, whether the record was written here or arrived from another computer (D-1056).
- Each module that reacts to records keeps its checkpoint, catches up from the record files at every start and handles a record twice without effect, so a restart resumes where the module stopped (C52 of D-1079, D-1091).
- The shared kernel holds the record envelope, the verdict, the typed identifiers and the read-only views, and nothing more (D-1038, D-1050).
- Models and datasets keeps its data and rules in the Python core, and the models worker only runs models from job sheets, so the worker never opens a database (D-1058).
- PACHA reads records written by an older version at two levels: Synchronisation and membership keeps one adapter per old format of the record file, and each module keeps one adapter per old version of each record type it owns, so a new version never rewrites a record file (D-1093, D-592).
- The Desktop shell keeps its lists of background work, queue of heavy tasks, notices and measurement log in the Python core, and the Electron window only shows them (D-1059).
