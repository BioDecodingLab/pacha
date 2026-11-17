# Media design: cards, sequences and backups as active records

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

Media, module BC5, imports the files of a camera card as media, groups them into sequences, keeps the verified backups and frees local space. The module is an active record behind a service layer: Peewee maps each row of its own SQLite file ([D-1050](../decisions.md#technology-of-the-modules)), and the Field register does the same ([D-1087](../decisions.md#design-points-fixed-before-the-code)). Rust computes the digests of media files, so each rule exists once ([D-1046](../decisions.md#technology-of-the-modules)). Each family of file formats has one reader behind one interface ([D-1048](../decisions.md#technology-of-the-modules)). This page holds the module's 44 design classes, its services and stores, the path of one command and one query, and its 83 operations by use case. [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) lets only Media write its file. [D-1036](../decisions.md#the-model-and-how-it-is-reviewed) and [D-1094](../decisions.md#design-points-fixed-before-the-code) say how the import reads a camera's clock error, and [D-1088](../decisions.md#design-points-fixed-before-the-code) makes Media apply the reference distance that the Field register records.

## Background

The following table defines each technical term this page relies on, with one example from the module:

| Term | Definition | Example |
|---|---|---|
| active record | A pattern of business logic in which each object loads and saves its own row of the database, for data whose structure is complex and whose rules are simple. | A `CardMedium` has 15 own attributes and is one row of the Media file. |
| record | A signed entry that states one act and never changes; a change is a newer record that supersedes it. | `import_card` creates a record for the card and one for each medium. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | `import_card` reads the visit of the card through `VisitView` ([D-1038](../decisions.md#technology-of-the-modules)). |
| outbox | The place on a computer's disk where new records wait, in order, until they are sent to the cloud store. | Each command ends with `RecordOutbox.append`. |
| ports and adapters | An architecture that puts storage and outside systems behind interfaces, the ports, each served by an adapter. | `SourceFolder` reads the card, `MediaStore` holds the local files. |
| digest | A short value computed from every byte of a file, which changes when any byte changes. | SHA-256 gives a photo its 32-byte fingerprint ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| fake | An object that stands in for an outside service behind the service's protocol in tests, with a simpler inside (C12 of [D-1066](../decisions.md#rules-of-the-code)). | `FakeSourceFolder` keeps card folders in memory. |
| checkpoint (of a module) | The arrival position of the last record a module handled, which the module keeps in its own file. | `MediaSubscriber` keeps `checkpoint`, an `ArrivalKey` ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| association class | An association that has attributes of its own, drawn as a class below the line of the association. | `VerifiedCopy` holds the link between a medium and a backup place, with the time of the check (A64). |
| derived association | An association that PACHA computes from the links it already holds and never records. | A card finds its sequences through its media (A112). |
| abstract class | A class that has no object of its own, because each of its objects belongs to one of its specific classes. | `Media` is abstract: each medium is a `CardMedium` or a `BroughtPhoto`. |
| media | One image or video file. | A `.JPG` photo and an `.MP4` clip are two media. |
| sequence | The media of one deployment taken close together, grouped at import by the grouping interval; the unit that people annotate. | With the default interval, a new sequence starts when 30 seconds pass after the previous firing ([D-260](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| control photo | A photo of the camera's screen, or of a phone showing the time, taken at a visit, that lets anyone measure the camera clock's error. | `correct_clock` takes the control photo times of a card. |
| arrival photo | The last file a camera recorded before a visit's control photo. | The import reads the clock error on arrival from it when the visit carries no answer on the clock ([D-1036](../decisions.md#the-model-and-how-it-is-reviewed)). |
| backup | A second copy of the organisation's media and record files, verified file by file and kept where the local store cannot fail with it. | `back_up_media` copies the media of a deployment to a backup place and verifies each copy. |
| lost medium | A medium whose file is damaged or missing with no copy left anywhere. | `mark_medium_lost` keeps its record and decides what happens to its sequence. |
| module file (SQLite) | The SQLite file in which one module keeps its data. Only that module writes it, and the other modules read it through its views, opened read-only ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The file of Media holds the card, medium and sequence rows. |
| local API | The address on this computer through which the Electron window calls the Python core. It has one address for each operation of the catalog ([D-1050](../decisions.md#technology-of-the-modules); S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `import_card` has its own address, and the window calls it when a coordinator confirms an import. |

## Design classes

Each arrow shows how the messages of the design travel along its link: `-->` one way, `<-->` both ways, and `--` where no message uses the link yet (Object-Oriented Analysis and Design for Information Systems, §13.6).

The following diagram shows the classes of an import:

```mermaid
classDiagram
    class Media {
        <<abstract>>
    }
    class CardMedium {
        file_name str
        timestamp DateTime
        time_confirmed bool
        deployment DeploymentId
    }
    class BroughtPhoto
    class Card {
        label str
        grouping_interval Optional~Duration~
        deployment DeploymentId
    }
    class Sequence {
        withdrawn bool
        in_repair bool
    }
    class CardFailure
    Media <|-- CardMedium
    Media <|-- BroughtPhoto
    Card "1" --> "*" CardMedium : media A55
    Sequence "1" <--> "1..*" CardMedium : media A5
    Card "1" ..> "*" Sequence : sequences, derived A112
    Card "1" -- "0..1" CardFailure : failure A256
```

The following diagram shows the classes of a backup:

```mermaid
classDiagram
    class Media
    class BackupPlace {
        name str
        kind
        lost bool
        keeper PersonId
    }
    class VerifiedCopy {
        verified_at DateTime
        counts_as_verified bool
    }
    class BackupRun
    class BackupPassword
    class PhotoTransfer
    Media "1" --> "*" VerifiedCopy : one for each place, A64
    VerifiedCopy "*" --> "1" BackupPlace : place
    BackupRun ..> BackupPlace : backup_place
```

The following table says what each of the 44 classes does:

| Class | Kind | What it does |
|---|---|---|
| `MediaService` | service | Receives each operation of the module from the local API and creates the records itself (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): one address per operation). |
| `MediaSubscriber` | service | Reacts to records of other modules and keeps the checkpoint (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026); [D-1093](../decisions.md#design-points-fixed-before-the-code): one adapter for each old version of a record type of Media). |
| `Card` | entity | One card with its folder label, grouping interval, period and deployment; groups each medium into a sequence. |
| `CardFailure` | entity | Why a card failed, with its kind and reason. |
| `Media`, `CardMedium`, `BroughtPhoto` | entity | A medium, with its capture method, times, time marks and deployment; a medium comes from a card, or is a photo that an expert brings from outside PACHA as a reference photo. |
| `Sequence` | entity | Media grouped together, with its flags for withdrawn, incomplete and in repair. |
| `BackupPlace`, `VerifiedCopy`, `BackupRun`, `BackupPassword` | entity | The disk or cloud account of a backup, the verified copy of a medium there, one run of a backup, and the password that locks the coordinators' part. |
| `FolderMapping`, `FolderNamePattern` | entity | The station that a card folder name stands for, and the pattern that card folder names follow. |
| `PhotoTransfer` | entity | One photo transfer that the Desktop shell lists as background work ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `TrustedClock`, `RecordOutbox` | service | The cloud store's time ([D-371](../decisions.md#records-and-trust)) and the outbox of BC2 (strike S9). |
| 22 views | view | Read assignments, batches, cameras, deployments, visits, stations, surveys, people and the other data that Media needs from other modules ([D-1038](../decisions.md#technology-of-the-modules)). |
| `SourceFolder`, `MediaStore`, `CloudStore`, `BackupDestination`, `LocalWorkStore` | port | The card folder, the local files, the cloud store, the backup place and the unsaved work of this computer ([D-1063](../decisions.md#rules-of-the-code): a protocol for every outside service). |

A card keeps its memory card as `memory_card: Optional[MemoryCardId]` (A255), read through `MemoryCardView` of the Field register. No operation writes that link yet, so it stays open ([D-1120](../decisions.md#design-points-fixed-before-the-code)). A card's importer (A195) is derived from its medium imported last and never stored ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Services and stores

The following table lists where the module keeps and reads its data:

| Part | What it holds or does | Decision |
|---|---|---|
| SQLite file of Media | The card, medium, sequence and backup place rows, which Peewee maps to their classes. Only Media writes it, and the record files rebuild it. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1087](../decisions.md#design-points-fixed-before-the-code), [D-265](../decisions.md#records-and-trust) |
| `SourceFolder` | Reads each visible file of a card folder as a `CardFile`: its path, size, time, clip length, camera tags, GPS mark, four digests and any reason it is unreadable. Adapter `CardFolder`, four files at once; fake `FakeSourceFolder`. | [D-1063](../decisions.md#rules-of-the-code), [D-1048](../decisions.md#technology-of-the-modules) |
| `MediaStore` | Holds the local files of this computer: free space, copy, read and remove. Adapter `LocalMediaStore`, one folder per card (TC-11), keeps a copy only once its fingerprint matches; fake `FakeMediaStore`. | [D-1063](../decisions.md#rules-of-the-code), [D-584](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `CloudStore` | Copies a file to the cloud store, restores one from it and fetches a file again. | [D-1063](../decisions.md#rules-of-the-code) |
| `BackupDestination` | Copies a file to a backup place and checks the copy, and restores the record files. | [D-1063](../decisions.md#rules-of-the-code) |
| File readers | `FileReader` is the one interface of `PillowReader` (JPEG, PNG, TIFF, BMP and WebP), `HeifReader` (HEIC) and `PyAvReader` (every format FFmpeg reads, and every other file). A file that no reader opens, and a recording of sound alone, read as a clip marked unreadable with its reason (MR7). | [D-1048](../decisions.md#technology-of-the-modules), [D-1052](../decisions.md#technology-of-the-modules) |
| Rust digests | `MediaDigests.of` calls the Rust loop once per file for SHA-256, SHA-1, MD5 and QuickXorHash; SHA-256 is the fingerprint. | [D-1046](../decisions.md#technology-of-the-modules), [D-584](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `MediaSubscriber` | Handles 39 reactions of the contracts: it prepares the media of a new assignment, places each card under its changed deployment, applies the reference distance of the Field register, and continues transfers when a task changes state. | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1088](../decisions.md#design-points-fixed-before-the-code) |

`ADAPTERS` in `adapters.py` names the adapter of each port, and mypy checks each adapter against its port. The contract tests in `tests/integration/media/` run on each fake and its adapter.

### What the reading of a card decides beyond the design

The following table gives each point that the design leaves open and how the code decides it:

| ID | Point | Reason |
|---|---|---|
| MR1 | `SourceFolder.files` returns `CardFile`, and `MediaStore.copy_file` takes it, where the class diagram names `FileView`. `CardFile.file_view()` gives the window its five fields. | The contracts read each file's fingerprint, camera serial number and GPS mark, which `FileView` lacks. |
| MR2 | A GPS block whose latitude and longitude are zero carries no position. | Cameras without a GPS receiver write zeros, and every photo would otherwise go only to the coordinators' folder ([D-355](../decisions.md#privacy-and-storage)). |
| MR3 | A clip's time is its `creation_time`, else its `date` with a time of day, read without its zone. | A camera writes its local clock time there, marked UTC ([D-260](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MR4 | Hidden files and folders, and links, stay out of a card. | No camera writes them; macOS, Windows and other programs add trash folders and thumbnail caches. |
| MR5 | `problem` always gives unreadable, and a file whose bytes cannot be read stops the reading of its card. | A computer cannot tell a lost card from a broken one, and a file without bytes has no digests (UC-14 E18, UC-13 V12). |
| MR6 | `read_tree` and `storage_problem` raise until the archive import exists. | `ArchiveTree` has no fields yet, and an archive may lie on a storage provider (UC-14 V9, E14). |
| MR7 | A file that no reader opens and a recording of sound alone read as a clip, marked unreadable with their reason. | The import keeps every unreadable file as an unreadable video, whose reasons include FormatNotRead and SoundOnly, and every medium has a kind (UC-14 E6.1, [D-1052](../decisions.md#technology-of-the-modules)). |
| MR8 | A clip cut short in a format without a frame count, such as MTS or Matroska, reads as whole. | Such a format names no last frame, and the clip still plays up to its cut; MP4, MOV, 3GP and AVI give their frame count (UC-14 E6). |
| MR9 | A card folder without a name of its own, such as a drive root, cannot be copied into the store. | The store names each card's folder after its card folder, and a second card's file of the same path would replace the first card's (TC-11). |

The wheels of PyAV 19.0.2 and pillow-heif 1.8.1 link libx264 and libx265, which are under the GPL. Before PACHA ships, the release must replace them with builds under the LGPL, as the design's licence notes ask (TC-2).

## How a command travels

A command enters through the local API, which calls `MediaService`. The service reads views and ports, creates the records, and appends them to the outbox. The following steps follow `import_card` (UC-14):

1. The local API calls `import_card(coordinator, confirmation)`.
2. `MediaService` reads the card's visit and its deployment from `VisitView` and `DeploymentView`.
3. `MediaService` lists the files of the card folder through `SourceFolder`, keeps the new ones, and checks the free space through `MediaStore`.
4. `MediaService` creates a `Card` when none carries the folder's name, and appends it.
5. For each file, `MediaService` copies the file through `MediaStore`, works out the clock error, the deployment and the time marks, and creates a `CardMedium`.
6. The card groups the medium into a `Sequence`, and the service appends the medium and the sequence.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant M as MediaService
    participant V as Views
    participant F as SourceFolder
    participant S as MediaStore
    participant C as Card
    participant X as CardMedium
    participant O as RecordOutbox
    API->>M: 1 import_card(coordinator, confirmation)
    M->>V: 2 get_visit, get_deployment
    M->>F: 4 files(card_folder)
    M->>S: 7 free_space()
    M->>C: 8 create(label, interval, deployment, taken_out_at)
    M->>O: 9 append(card)
    M->>S: 11 copy_file(file, card_folder)
    M->>X: 15 create(file, card, deployment, times, marks)
    M->>C: 16 group_medium(medium, interval)
    M->>O: 17 append(medium, sequence)
```

The import reads the camera's clock error on arrival from the arrival photo when the visit carries no answer on the clock ([D-1036](../decisions.md#the-model-and-how-it-is-reviewed)). [D-1094](../decisions.md#design-points-fixed-before-the-code) says how the import finds that photo itself in the two open cases. When the control photos came from a phone, the arrival photo is the card's last file in the camera's numbering. Otherwise it is the last file before the jump that the clock's correction leaves between two files, or the last file before the control photo when no jump exists. The rule ships only after a test on real cards, with the coordinator's pick of UC-14 E4 as its fallback. UC-14 E19 still asks the coordinator when the photo lies beyond the tolerance, and `get_arrival_photo_question` carries the rule.

The command appends the card and then the records of each file as it makes them, and the modules that react start from the record ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a saved record is the event). Models and datasets starts the classification of the card's sequences once the import ends, and Synchronisation uploads the card's files once the import finishes and never before. The copy and its check are outside effects, so the records state their outcome.

The audit of the design (batch B5) fixed the flow of the backup. `back_up_media` reads each file through `MediaStore`, copies and checks it through `BackupDestination`, and appends the verified copies, the place and the run (G1, G3). `back_up_media` reads the backup password through a lookup in Media's own file, because Media writes that record itself (G2; [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): each module writes only its own file).

## How a query travels

A query reads the module's rows and changes nothing. The following steps follow `get_backup_status` (UC-15):

1. The local API calls `get_backup_status(coordinator, deployment)`.
2. `MediaService` finds the backup places that hold a verified copy of a medium of the deployment.
3. `MediaService` asks each place for its copies, and returns, for each place, the date of the last check and the number of files verified.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant M as MediaService
    participant P as BackupPlace
    API->>M: 1 get_backup_status(coordinator, deployment)
    M->>M: 2 find_places_holding(deployment)
    M->>P: 3 get_copies()
    M-->>API: BackupStatus
```

## Operations by use case

The module has 83 operations: 20 commands and 63 queries. The following table counts them by use case, and an operation that serves two use cases appears under both:

| Use case | Operations | Commands | Queries | Commands named |
|---|---|---|---|---|
| UC-02 Annotate sequence | 5 | 2 | 3 | `remove_sequence_from_batch`, `send_sequence_to_repair` |
| UC-06 Partition sequences into batches | 1 | 0 | 1 | none |
| UC-07 Assign batch | 1 | 0 | 1 | none |
| UC-11 Export the dataset | 1 | 0 | 1 | none |
| UC-13 Manage deployments | 2 | 1 | 1 | `record_card_problem` |
| UC-14 Import media | 37 | 9 | 28 | `correct_clock`, `import_archive`, `import_card` and 6 more |
| UC-15 Back up media | 21 | 5 | 16 | `back_up_media`, `create_backup_place`, `record_backup_place_lost` and 2 more |
| UC-16 Review sequence | 3 | 1 | 2 | `send_sequence_to_repair` |
| UC-18 Correct a final record | 1 | 0 | 1 | none |
| UC-29 Train the model | 1 | 0 | 1 | none |
| UC-32 Run the evaluation | 1 | 0 | 1 | none |
| UC-33 Run inference | 1 | 0 | 1 | none |
| UC-36 Manage people | 3 | 1 | 2 | `record_backup_keeper` |
| UC-41 Free space | 3 | 1 | 2 | `free_space` |
| UC-43 Manage observation fields | 1 | 0 | 1 | none |
| UC-45 Converse on a sequence | 3 | 0 | 3 | none |
| UC-48 Identify an individual | 2 | 1 | 1 | `send_track_to_repair` |
| UC-50 Follow background work | 1 | 1 | 0 | `restart_photo_transfer` |
| UC-52 Consult sequences | 2 | 0 | 2 | none |

Use case UC-14 holds 37 of the 83 operations, the most of any use case of the module.
