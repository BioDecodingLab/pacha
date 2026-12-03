# Media design: cards, sequences and backups as active records

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

Media, module BC5, imports the files of a camera card as media, groups them into sequences, brings an assignment's media to its holder's computer, keeps the verified backups and frees local space. The module is an active record behind a service layer: Peewee maps each row of its own SQLite file ([D-1050](../decisions.md#technology-of-the-modules)), and the Field register does the same ([D-1087](../decisions.md#design-points-fixed-before-the-code)). Rust computes the digests of media files, so each rule exists once ([D-1046](../decisions.md#technology-of-the-modules)). Each family of file formats has one reader behind one interface ([D-1048](../decisions.md#technology-of-the-modules)). This page holds the module's 44 design classes, its services and stores, the path of one command and one query, and its 83 operations by use case. [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) lets only Media write its file. [D-1036](../decisions.md#the-model-and-how-it-is-reviewed) and [D-1094](../decisions.md#design-points-fixed-before-the-code) say how the import reads a camera's clock error, and [D-1088](../decisions.md#design-points-fixed-before-the-code) makes Media apply the reference distance that the Field register records.

## Background

The following table defines each technical term this page relies on, with one example from the module:

| Term | Definition | Example |
|---|---|---|
| active record | A pattern of business logic in which each object loads and saves its own row of the database, for data whose structure is complex and whose rules are simple. | A `CardMedium` has 17 own attributes, the class diagram's 15 and the camera's make and model (MR10), and is one row of the Media file. |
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
| SQLite file of Media | The card, medium, sequence and backup place rows, which Peewee maps to their classes, the `held_sequence` rows of MC1, the `taken_batch` rows of MA1, and the `brought_photo` rows of MA9 beside their `media` rows of MA15. Only Media writes it, and the record files rebuild it whole, except the `discarded_import` notes of MQ12, which only this computer's cancel writes. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1087](../decisions.md#design-points-fixed-before-the-code), [D-265](../decisions.md#records-and-trust) |
| `SourceFolder` | Reads each visible file of a card folder as a `CardFile`: its path, size, time, clip length, camera tags, GPS mark, four digests and any reason it is unreadable. `read_tree` gives an archive's card folders as an `ArchiveTree` (MI24). Adapter `CardFolder`, four files at once; fake `FakeSourceFolder`. | [D-1063](../decisions.md#rules-of-the-code), [D-1048](../decisions.md#technology-of-the-modules) |
| `MediaStore` | Holds the local files of this computer: free space, copy, keep a received file, read and remove. `copier` opens a `CardCopier` for one card (MI34). Adapter `LocalMediaStore`, one folder per card (TC-11), keeps a copy only once its fingerprint matches; fake `FakeMediaStore`. | [D-1063](../decisions.md#rules-of-the-code), [D-584](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `CloudStore` | Copies a card file, or writes a restored file or a brought photo, into a named folder of the cloud store, gives the SHA-256 of a file in a folder and fetches a file again. Adapter `RcloneCloudStore` over rclone's remote control (MA5); fake `FakeMediaCloud`. | [D-1063](../decisions.md#rules-of-the-code) |
| `Assignments` | Tells whether a person's assignment of a batch counted and stays open, and lists the sequences that a batch holds now and those it has ever held. Adapter `AnnotationAssignments` over Annotation's views; fake `FakeAssignments`. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `Computers` | Gives the person whose computer a key signs for, tells whether a removal deleted a person, and gives a person's status. `ComputerView` serves it from Synchronisation and membership's file; fake `FakeComputers`. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `CardVisits` and `Organisations` | Read the Field register's visits, deployments, stations, surveys, camera records and entries' control photos, and the organisation's default grouping interval and arrival photo tolerance. Adapter `RegisterVisits` reads `RegisterViews` and `OrganisationView`, fakes `FakeCardVisits` and `FakeOrganisation`; only the default grouping interval, which an archive card groups by, still answers 501. | [D-1038](../decisions.md#technology-of-the-modules), [D-260](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `BackupDestination` | Copies a file to a backup place, checks the copy, reads it back for a restore, tells whether a place is connected and why a location cannot be one, and restores the record files. `RcloneBackupDestination` serves it through rclone's remote control (MB8 to MB16, MB24, MB27, RS2). | [D-1063](../decisions.md#rules-of-the-code) |
| File readers | `FileReader` is the one interface of `PillowReader` (JPEG, PNG, TIFF, BMP and WebP), `HeifReader` (HEIC) and `PyAvReader` (every format FFmpeg reads, and every other file). A file that no reader opens, and a recording of sound alone, read as a clip marked unreadable with its reason (MR7). | [D-1048](../decisions.md#technology-of-the-modules), [D-1052](../decisions.md#technology-of-the-modules) |
| Rust digests | `MediaDigests.of` calls the Rust loop once per file for SHA-256, SHA-1, MD5 and QuickXorHash; SHA-256 is the fingerprint. `fingerprint_of` asks the loop for SHA-256 alone, `digest_media(content, 1)`, which computes it through the same Rust function. | [D-1046](../decisions.md#technology-of-the-modules), [D-584](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `MediaSubscriber` | Applies the records of Media's own types to their rows: `Card`, `CardMedium`, `Sequence`, `FolderMapping`, `FolderNamePattern`, `BackupPlace`, `VerifiedCopy`, `BackupRun`, `BackupPassword` and `BroughtPhoto`. A row keeps the columns of its latest record (MC10), and the subscriber derives `card.backed_up` again only after a record that can change it (MB5, MI35). It deletes a sequence's row at its `SequenceRemoval` and notes the holds of Annotation's `Answer`, `BatchMembership` and `HeldField` records (MC1). The subscriber also handles 39 reactions of the contracts: it prepares the media of a new assignment, places each card under its changed deployment, applies the reference distance of the Field register, and continues transfers when a task changes state. | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1088](../decisions.md#design-points-fixed-before-the-code) |

`ADAPTERS` in `adapters.py` names the adapter of each port, and mypy checks each adapter against its port. The contract tests in `tests/integration/media/` run on each fake and its adapter.

The core gives the service `CardFolder`, a `LocalMediaStore` in the folder `media` of the data folder, and `RegisterVisits`, the adapter of `CardVisits` over the kernel's views of the Field register's file and of Synchronisation's file, each opened read-only ([D-1038](../decisions.md#technology-of-the-modules)). `RegisterViews.over` opens the register's five views. The following table names the view method behind each read; a method marked «added» is one that the class diagrams lack ([D-1114](../decisions.md#how-the-coding-runs)):

| Read of `CardVisits` | View method | What it reads |
|---|---|---|
| `get_visit`, `get_deployment` | `VisitView.get_visit`, `DeploymentView.get_deployment` | A visit with its deployment, camera, state and station code, and the deployment's row. |
| `get_visits`, `get_visits_by_id` | `VisitView.get_visits`, `VisitView.get_visits_by_id` (added) | The deployment's visits in time order, with their answers on the camera's clock ([D-1036](../decisions.md#the-model-and-how-it-is-reviewed)). |
| `find_visits` | `VisitView.find_card_visits` (added) | The candidate visits of MQ1 and MV2. |
| `find_station` | `StationView.find_station` (added) | The station whose code equals the folder's code exactly. |
| `find_deployment` | `DeploymentView.find_deployment` (added) | A deployment's row by its identifier, a deleted one with its deletion time. |
| `survey_name_of` | `SurveyView.survey_name_of` (added) | The name of MV3. |
| `get_camera` | `CameraView.identity_of` (added) | The make, model and serial number of the deployment's camera record, as a `CameraIdentity`. |
| `entry_control_photos` | `VisitView.entry_control_photos` (added) | The offers of MV1. |
| `taking_out` | `VisitView.taking_out` | The earliest visit of the deployment that names the card, or None (MC4). |
| `arrival_photo_tolerance` | `OrganisationView.get_arrival_tolerance` | Column `arrival_photo_tolerance` of Synchronisation's organisation row, 30 minutes from the founding. |

An operation answers a broken precondition with one of the kernel's two refusals ([architecture.md](../architecture.md#process-boundaries)). A card, a medium, a backup place or a backup password that Media lacks raises `UnknownIdentifierError`, which answers 404, and so does a move that names no recorded medium. MR12 to MR14 give the answers to a card folder or an archive that this computer cannot read.

### What the reads of the Field register decide beyond the design

The following table gives each point of the reads that the design leaves open and how the views decide it:

| ID | Rule in the code | Reason |
|---|---|---|
| MV1 | An entry's control photo offers its medium once a card's import links one, else the control photo's own identifier as text. The offer shows the camera's time once known, else its visit's typed time. | The catalog defines `time_shown` as the time that the camera wrote, and the register keeps no file name and no time of an entry's photo until a card's import reads them ([D-1036](../decisions.md#the-model-and-how-it-is-reviewed)). The typed time claims no clock error without evidence, and the visit alone tells that the team used a phone ([D-1094](../decisions.md#design-points-fixed-before-the-code)). |
| MV2 | `find_card_visits` gives the station's visits when the request names a station, else the named deployment's, else every deployment's, in time order. A deleted deployment's visits never come. | A deleted deployment's media stop counting ([D-390](../decisions.md#phase-2-requirements-september-to-november-2026)), so it can take no card. The service picks the visit after the first photo itself (MQ2). |
| MV3 | `survey_name_of` gives the first name, in alphabetical order with case and accents ignored, of the deployment's surveys that no coordinator deleted, or None. | A deployment belongs to several surveys or to none, and the screens name one survey. A tie falls to the name as written, then to the identifier, so every computer shows the same one. |

### What the reading of a card decides beyond the design

The following table gives each point that the design leaves open and how the code decides it:

| ID | Point | Reason |
|---|---|---|
| MR1 | `SourceFolder.files` returns `CardFile`, and `MediaStore.copy_file` takes it, where the class diagram names `FileView`. `CardFile.file_view()` gives the window its five fields. | The contracts read each file's fingerprint, camera serial number and GPS mark, which `FileView` lacks. |
| MR2 | A GPS block whose latitude and longitude are zero carries no position. | Cameras without a GPS receiver write zeros, and every photo would otherwise go only to the coordinators' folder ([D-355](../decisions.md#privacy-and-storage)). |
| MR3 | A clip's time is its `creation_time`, else its `date` with a time of day, read without its zone. | A camera writes its local clock time there, marked UTC ([D-260](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MR4 | Hidden files and folders, and links, stay out of a card. | No camera writes them; macOS, Windows and other programs add trash folders and thumbnail caches. |
| MR5 | `problem` always gives unreadable, and a file whose bytes cannot be read stops the reading of its card. | A computer cannot tell a lost card from a broken one, and a file without bytes has no digests (UC-14 E18, UC-13 V12). |
| MR6 | `read_tree` gives the card folders of an archive on this computer (MI24), and `storage_problem` raises. | A storage provider's refusal needs its client, which no task has built yet (UC-14 E14). |
| MR7 | A file that no reader opens and a recording of sound alone read as a clip, marked unreadable with their reason. | The import keeps every unreadable file as an unreadable video, whose reasons include FormatNotRead and SoundOnly, and every medium has a kind (UC-14 E6.1, [D-1052](../decisions.md#technology-of-the-modules)). |
| MR8 | A clip cut short in a format without a frame count, such as MTS or Matroska, reads as whole. | Such a format names no last frame, and the clip still plays up to its cut; MP4, MOV, 3GP and AVI give their frame count (UC-14 E6). |
| MR9 | A card folder without a name of its own, such as a drive root, cannot be copied into the store. | The store names each card's folder after its card folder, and a second card's file of the same path would replace the first card's (TC-11). |
| MR10 | A medium keeps the make and the model that its file names, as the file writes them, in `camera_make` and `camera_model` beside `camera_serial_number`. Its `CardMedium` record carries both and keeps version 1. | The Field register proposes a camera's make and model from its last card and warns when they differ (UC-12 V6.1, E7; [D-623](../decisions.md#phase-2-requirements-september-to-november-2026)). The class diagram gives a medium only its serial number, so the planner added both names on 21 November 2026 under [D-1114](../decisions.md#how-the-coding-runs); no release has written records yet, so no old version needs an adapter ([D-1093](../decisions.md#design-points-fixed-before-the-code)). |
| MR11 | `MediaView.camera_names_of_last_card` takes the camera's card whose latest medium was imported last, among the cards of its deployments that no coordinator deleted. Each name is the one that most of that card's media carry, by the kernel's `most_carried`, which the import's preview also uses; a tie goes to the name that sorts first. | Media's file keeps no camera, so the view reads the camera's deployments through the register's `DeploymentView.deployments_of_camera` ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A card counts as imported when its last medium was (C36), a deleted deployment's media stop counting (UC-13 E3), and a card whose media name nothing gives no names. |
| MR12 | A query that reads a card folder this computer cannot read, except the preview of MR13, raises `InvalidInputError` at the field that carries the folder. Its message points to `get_card_reading_problem` without the path. | The planner chose 422 for these queries under [D-1114](../decisions.md#how-the-coding-runs) (UC-14 E18). |
| MR13 | `get_card_import_preview` gives the same answer at `request`, and `import_card` at `confirmation`. | The planner ruled a preview that holds nothing, from B1 of its contract, but the preview's type always holds a visit and a span, so the code chose 422. The import answers alike, since it reads a folder that its preview already read (UC-14 main.2). |
| MR14 | `get_archive_proposal` holds no folder when the archive cannot be read, and `get_archive_import_result` answers 422 at `source`. | B1 of `get_archive_proposal` reads no folder (UC-14 E14), while the result reads the folders that its proposal already read. |

The wheels of PyAV 19.0.2 and pillow-heif 1.8.1 link libx264 and libx265, which are under the GPL, so neither ships (TC-2). The core reads HEIC photos with pi-heif, the decoder-only build of pillow-heif, and the tests write their HEIC samples with pillow-heif. The installer builds PyAV from its source against FFmpeg 9.0.2 under the LGPL ([architecture](../architecture.md#where-each-part-runs)).

### What the import of a card decides beyond the design

The following table gives each point of UC-14 that the design leaves open and how the code decides it. `rules.py` holds the pure rules, `card_import.py` the choices that depend on one card, `records.py` the step from record to row, and `shared_copies.py` the shared copy of a photo:

| ID | Point | Reason |
|---|---|---|
| MI1 | A card's identifier follows from its folder name, a medium's from its fingerprint, a sequence's from its card and its first medium's fingerprint, and a folder mapping's from its folder name. | Two computers that import one card at once make one row for the card, for each medium and for each sequence (UC-14 E16), and a second mapping of a name replaces the first. A record that both write changes nothing the second time ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| MI2 | A file joins the closest sequence whose gap is below the grouping interval, so a gap equal to the interval opens a new sequence. The gap counts from the end of the previous firing, a clip's start plus its length, and a clip of unknown length ends at its start ([D-260](../decisions.md#phase-2-requirements-september-to-november-2026)). | The use case says «below» the interval and fixes neither the tie nor the unknown length. |
| MI3 | Each file's records reach the outbox before the next file is copied, so an import that stops resumes at the next file. A repeated import records only the fingerprints that no medium holds, then copies again each file whose medium stays unverified (MQ13); its task finishes at once when no file is left. | The checkpoint of IFR-1 is the record itself. |
| MI4 | The task joins the list of background work with no total when the import starts, before message 2 of the design's internal sequence diagram reads the card, and gets the number of files left to copy as its total once the read ends. A refusal or a failure ends it as failed with its reason, and a cancel during the read takes effect when the read ends. | Reading every byte of a card takes minutes, QA-9 asks to see the task within a second, and the design's diagram holds no message to the background work. `SourceFolder.files` reads the whole card in one call, so the first safe point to stop and the count of the files both come after it returns. |
| MI5 | A cancel removes every copy of this import and takes back its waiting records with their rows, in one transaction of the outbox. When a record file already carried some records, the import appends one discarded card that names them, and every computer stops counting them (UC-14 V15.2, E16.1). | A record file never changes once uploaded (TC-15), so only a record can withdraw a record ([D-570](../decisions.md#phase-2-requirements-september-to-november-2026), [D-574](../decisions.md#phase-2-requirements-september-to-november-2026)). MI21 gives the discarded card that reaches a computer after its import of the card ended. |
| MI6 | The derived columns of `card` and `sequence` start neutral: no flag set, the card's period running from the deployment's start to its visit, the sequence's capture time at its earliest medium. `card_medium` gains the column `store_path`. | A column cannot hold no value, and the store finds a copy by the path in the card's folder ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026), TC-11). |
| MI7 | A camera time takes the deployment's UTC offset, and so does the file-system date of a file without a time. The medium keeps the camera time beside the corrected one (QA-7). | The camera writes a local time without a zone. |
| MI8 | The clock readings are the typed control photos, the arrival photos the coordinator confirms and the visits' own answers. Each reading moves only the file it names, and the readings pair in the order of the visits: a control photo with the next visit's error on arrival, else with the next control photo (UC-14 E4.3). | Many photos may share one camera time when a clock stops, so the time names no file, and the camera's times lose their order when a clock fails. |
| MI9 | A photo is among the card's first photos, and its time confirmed, when it comes before the first file whose time falls back in the camera's numbering (MI16) and before the first file that a reading shows with an error. A photo that the coordinator names as arrival or control photo becomes a camera setup file. | [D-664](../decisions.md#phase-2-requirements-september-to-november-2026) calls the first photos right and does not say how far they reach. A time before the deployment's start is the sign of a wrong clock, and a card taken out at a revision starts after that date (V7). |
| MI10 | The card goes to the first visit at or after its first photo that is not a placement ([D-683](../decisions.md#phase-2-requirements-september-to-november-2026)). | A placement puts a card in, and every other visit takes one out. `first_visit_taking_out` serves the preview of task Q-M1, since the import takes the visit that the coordinator confirmed. |
| MI11 | The arrival photo is the card's last file in the camera's numbering when the control photos came from a phone. Otherwise it is the last file before the control photo, or the last file before a step back in time that leaves the tolerance, when the team took photos after it corrected the clock. | [D-1094](../decisions.md#design-points-fixed-before-the-code) names the two cases and not the jump. A step forward looks like a night without photos, which every visit has, so only a step back counts; the nightly run tests the rule on real cards against the visit's time in the field register's form. |
| MI12 | The free room is the volume's free bytes minus 2 GiB, and the import refuses a card larger than that. | An operating system counts a gigabyte as 2^30 bytes. |
| MI13 | A photo that carries GPS gets a shared copy only when it is a JPEG, which loses no pixel: the copy drops the segments that hold tags. Other formats keep no fingerprint of a shared copy yet. | The reading of the card computes the fingerprint, and the upload writes the same bytes ([D-881](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MI14 | When a pair shows two errors, the jump is the one step between two files that only a failure explains: a step back in time when the clock fell behind, or the one step at least as long as the change when it ran ahead. The files before it keep the earlier error, those after it take the later error when their times run on to the later reading, and the others keep the camera's time, marked unrecoverable ([D-981](../decisions.md#phase-2-requirements-september-to-november-2026)). | UC-14 E4.3 names the jump and does not say how to find it. No step, or several, leave the moment of the failure unknown, and a stopped clock gives photos that do not run on. |
| MI15 | A medium whose time cannot be rebuilt is a sequence of its own, as a time-lapse photo is, and so is a file imported with the date of the file system, which stays unconfirmed. | A time that is no real time cannot join a burst, and the use case says never one sequence of 214 (UC-14 E4). The file-system date is when the copy was made, and E2 judges a file's period by confirmed times only ([D-685](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MI16 | The camera's numbering orders files by folder, then by name with digit runs as numbers, and an eight-digit name MMDDNNNN (month, day, counter) by counter, then date, except in a folder where two such names share a counter. Such a folder, whose counter wrapped after 9999, goes by camera time: the first photos end before it, and a pair of two errors that reaches it leaves its unconfirmed files unrecoverable. | The date in a name would break the order at a stopped clock (UC-14 E4) or a new year, and a plain counter reads as a date only from 01010000, beyond a season's 390,000 files (QA-6, [D-1114](../decisions.md#how-the-coding-runs)). A wrapped folder's camera times may come from a failed clock, so the coordinator picks the arrival photo there ([D-1094](../decisions.md#design-points-fixed-before-the-code)), and the card's first photo (MI10) keeps the order by name because its time is right ([D-664](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MI17 | The import's count of files done holds each file once: a file that this import copied while the other computer recorded it returns with that computer's discarded card, and its second copy adds nothing. A file that the other computer recorded before the read returns as one more file, and the task's total grows by it. | The count never passes the task's total (UC-50 main.2), and the second copy gives the file its only medium (UC-14 E16.1, V15). |
| MI18 | Only a recording of a file keeps a medium's row; a grouping's record and an act's record of a medium only place it, and each row keeps the records behind it in `row_record`. Each import records the card before its first file, so the card's row stays while counted media of the card remain. | A discarded card drops a row only when no counted record keeps it, so a row that the other computer's recording gave stays, and a grouping's record handed again later gives no medium back (UC-14 V15.2, E16.1; [C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A move, a regrouping and a correction give each new sequence a random identifier, and each of their records of a medium names the record it supersedes, so it only places the medium, also in a sequence that the act keeps (MC9). |
| MI19 | An import groups nothing per file: each medium's first record names the sequence it would open. The import that records the card's last file groups the card once, also when its copy failed, and an import that finds no new file groups a card whose media name sequences without rows. | UC-14 E16.1 and the rule of `Card.importedAt` give the grouping to the computer that records the card's last file ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026)), and a stop before the grouping leaves it to the next import (UC-14 E3.1, IFR-1). A medium stays where the latest grouping placed it, whatever the order of arrival ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)): Media keeps the grouping's sequence in `row_record`, and Models ranks a grouping's record above every first record (`sequence_opened_by` in the kernel). |
| MI20 | A file that a later import adds joins one of the card's sequences or opens its own, and no two sequences join. The grouping records only a sequence it opens and a medium that moves, so a sequence that a row holds keeps its identifier and its media. | UC-14 V1.3 says that the sequences keep their grouping, and clauses Q19 and Q21 of `import_card` open a sequence only for a file that falls within none. A medium that left its sequence would leave that sequence's answers behind. |
| MI21 | A discarded card that reaches a computer after its import of the card ended removes the named rows there too, and the next import of the card copies their files. A sequence left without a medium keeps its row, which no reader counts. | The planner decided this on 20 November 2026 under [D-1114](../decisions.md#how-the-coding-runs): Media copies nothing by itself, since the card may no longer sit in a reader, and UC-14 V1 copies the files of an incomplete import. A sequence holds one or more media (association A5 of the conceptual model), so a reader such as `get_card_import_result` takes a card's sequences from the media that name them. |
| MI33 | `LocalMediaStore.stage_file` reads the card file once and writes it to the disk under a hidden name only when the SHA-256 of those bytes equals the reading's fingerprint. Bytes that differ write nothing, and the medium stays unverified. | A read-back of the copy came from the system's file cache, the same bytes, so it checked nothing more. On one core, SHA-256 alone hashes a 10 MB photo in 6 ms, and the four digests take 33 ms ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1046](../decisions.md#technology-of-the-modules)). |
| MI34 | `CopyAhead` stages up to three files of `CardQueue.peek` on threads of their own while the import records the file before them, and a staged copy takes its final name only on its file's turn. A hidden copy that the import never asks for leaves the store at the next file or when the copier closes, and a power cut leaves only hidden copies. | Recording a file takes about as long as copying the next, and both the disk and the Rust digest release Python's interpreter lock (QA-6). A cancel or a power cut must leave no copy under a name that no medium holds (UC-14 V15.2, E16.1), and the fakes copy through `OneAtATime` so that a test's hook runs where the import stands. |
| MI35 | After a medium's record, `RowHandler` derives `Card.backedUp` again only when the medium joins or leaves a card or its file turns erased or back, and `Sequence.incomplete` only when the medium is lost before or after. Each derivation covers both the old and the new card or sequence, also when an older record arrives late and only moves the medium (MI19). | The grouping writes half its records to move media that are not lost. A lost medium that moved once left its old sequence marked incomplete (UC-15 E2.2; [D-863](../decisions.md#phase-2-requirements-september-to-november-2026), [D-302](../decisions.md#phase-2-requirements-september-to-november-2026)). |

On 26 November 2026, four pinned cores of the node, at load 61, imported the benchmark's 24 invented files of 10 MB in 1.05 s a round. That rate is 22.8 files and 228 MB a second, against the 13.5 files and 139 MB of QA-6.

### What the import of an archive decides beyond the design

`import_archive` reads the tree, finds each card's station and visit, then imports the confirmed cards one by one through the steps of `import_card`. The following table lists what the code decides where the design is silent:

| ID | Decision | Reason |
|---|---|---|
| MI22 | A folder name pattern marks the station's code with `{station}` once and the revision's number with `{revision}` at most once, as in `{station}_R{revision}`; `save_folder_name_pattern` refuses any other pattern. The pattern's identifier follows from the organisation, so a later pattern replaces the earlier one. | The contract gives the pattern only by its example ST03_R1 (UC-14 V9.1). |
| MI23 | A saved mapping wins over the pattern and names a whole folder name or a station's code, so mapping CAM22 matches CAM22_R1 and CAM22_R2. A leading «copia» or «copia de» never takes part in a match. | In UC-14 V11, a card such as CAM22_R2 finds its station by itself after she maps CAM22_R1 once, and V9.2 ignores a copy's prefix. |
| MI24 | A card folder is the first folder on the way down that holds a photo, a clip or a camera's DCIM folder; a spreadsheet, a note or desktop.ini marks none. The tree reads the first photo in the camera's numbering (MI16), with its time and serial, and the files' count and size. | Each revision folder is one card, and a locality folder may keep a spreadsheet beside its card folders (UC-14 V9.2). |
| MI25 | A card whose new files would leave under 2 GiB free stops the import before the card, and the task fails with that reason. She frees room and imports the archive again, which hides the cards already finished. | The shell's list has no state for a task that waits for room ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), so the import cannot wait and go on by itself (UC-14 V9.4). |
| MI26 | Each deployment at the folder's station offers its first visit after the card's first photo that took a card out, reading the photo at its own offset. Of the offers that the serial leaves (MI30), only deployments with a visit before the photo count as cameras at the station, unless none has one. | A camera that serves its station for years carries one serial, so without this filter its later deployment would send each older card to her ([D-683](../decisions.md#phase-2-requirements-september-to-november-2026)). A card's first photos may precede the recorded placement (UC-14 E2), so a station where no deployment had a visit before the photo keeps every offer. |
| MI27 | An archive card imports with the organisation's default interval, no answers on the clock and no placement, and a file without a readable time keeps the file system's date. A card with a problem therefore copies whole, and `get_archive_import_result` derives the answers that wait. | The archive asks nothing while it copies ([D-684](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MI28 | A deployment's key in the proposal is its identifier as text. | Every confirmed deployment is registered before the copy (P4), so `get_archive_proposal` keys registered deployments the same way. |
| MI29 | The adapter reads the top folder on this computer, so an archive copies like a card into the local store. A storage provider's tree and the copy inside the provider wait for a later task. | Media's cloud store has no adapter yet (UC-14 V9.4). |
| MI30 | The first photo's serial decides first: only the offers of deployments whose camera carries it stay, and every offer stays when none does (`CardVisits.get_camera`). More than one offer left after MI26, or a chosen visit that already holds a card, gives the card no visit, and she decides. | [D-683](../decisions.md#phase-2-requirements-september-to-november-2026) gives the serial, else her, and a photo with a camera's serial proves that the camera stood at the station before its recorded placement (UC-14 E2). One visit takes one card, so a card never moves on to a later visit ([D-651](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MI31 | The folders take their visits in the order of their first photos, so of two folders that claim one visit the earlier card takes the visit. A folder already imported is left out of the proposal. | The first photos are right ([D-683](../decisions.md#phase-2-requirements-september-to-november-2026)), and the proposal hides imported cards (UC-14 V10.2). |
| MI32 | The task counts the finished cards of the cards to import, and a cancel discards only the card in progress. A card that a crash cut short counts as imported, and importing it alone adds its missing files (UC-14 V1). | The list shows each task's time left (QA-9), finished cards stay after a cancel ([D-574](../decisions.md#phase-2-requirements-september-to-november-2026)), and the contract hides every card whose label exists. |

### What moving, regrouping and re-timing decide beyond the design

`move_media`, `regroup_sequences` and `correct_clock` change a card that an import made (UC-14 V3, V8, V12, V14). The card cuts and corrects its own media (`Card.regroup`, `Card.cut_again`, `Card.correct_times`), `card_changes.py` holds the move's plan across cards, `rules.cut_firings` cuts a card by its interval and gives the preview its count, and `reactions.py` notes the holds. The following table gives each point that the design leaves open and how the code decides it:

| ID | Point | Reason |
|---|---|---|
| MC1 | Media notes each hold on a sequence in its table `held_sequence`, one row per `Answer`, `BatchMembership` or `HeldField` record of Annotation, read by the body's `sequence`; a refused record drops its row, and a body without a sequence gives none. The contracts of `cancel_batch`, `delete_batch`, `free_unanswered_sequences` and `escalate_fields` end a batch or a field's hold, so the tasks that build them end the hold in `reactions.py`. | The Media rows of `accept_partition`, `record_sequence_answers` and `record_answer` ask Media to note the holds, where the diagrams read Annotation's views. None of the four operations is built yet, and no contract gives Media a row for them. |
| MC2 | A held sequence is never cut. A move takes every medium of a held sequence that holds a selected one, and the card moves whole when all its media move, those included. | [D-681](../decisions.md#phase-2-requirements-september-to-november-2026) moves such sequences whole, with their answers, and an open batch keeps them (UC-14 V12.1). |
| MC3 | Each act cuts again only the sequences it touches: all of a card's for a regrouping, and those of the moved media for a move. Each group, cut as MI2 cuts at the import, becomes a new sequence of one card and one deployment. Every old sequence ends as a `SequenceRemoval` record that names it and deletes its row, where the `records` list of the three contracts names a `Sequence` record. | The handler of a `Sequence` record writes the columns that the body carries, so the removal of [D-228](../decisions.md#phase-2-requirements-september-to-november-2026) takes a type of its own (C13 of [D-1066](../decisions.md#rules-of-the-code)). The kernel's `RemovalRecord` names one record of Annotation, while this removal ends a sequence that several records wrote. |
| MC4 | `CardVisits.taking_out` gives the visit that took a moved card out in its new deployment, or None while the register holds none; the card's row then keeps no visit. A correction reads the UTC offset of a typed time from the card's own deployment (`CardVisits.find_deployment`), never through that visit. | The design's view returns a VisitId; a field entry may arrive after the move. A card without that visit still has a deployment, so a typed time never reads as UTC. |
| MC5 | A clock correction reads the visits' answers on the clock and the control photos that the coordinator gives, by identifier or by path in the card folder, and applies `plan_times`, the rule of the import (MI8, MI14), whose `TimePlan` stands for the design's `ClockSpan`. A medium that the plan marks unrecoverable leaves an unheld sequence for one of its own, unless it is alone already. | V14.3 corrects as E4 does. «As in V12» keeps both answered and batched sequences whole. |
| MC6 | A correction leaves a medium already marked unrecoverable as it is, and refreshes the capture time of each kept sequence whose earliest medium moved. | A row cannot tell a stopped clock from a file-system date (UC-14 E5.2). The capture time derives from the media ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MC7 | Annotation handles Media's `CardMedium` and `Sequence` records only to set aside a sequence in repair and to free a withdrawn one ([annotation.md](annotation.md#how-a-sequence-in-repair-or-withdrawn-leaves-the-work-of-its-batch)). A move therefore keeps the batch's sequences, and the damage of a moved medium follows the medium to its new sequence. | Media never cuts a held sequence, so its identifier stays (the BC1 row of `move_media`). Two computers that regroup and batch one sequence at once remain a planner point. |
| MC8 | The card's methods of the diagrams take the card's media as an argument and return a `CardChange` of the objects to append, where the diagrams return records. A move cuts each card through `Card.cut_again`, so the step `regrouped_sequences` has no method of its own. | The card is an active record whose media live in rows of their own ([D-1087](../decisions.md#design-points-fixed-before-the-code)), so the service loads them once. A move selects media of several cards, and each card cuts only its own. |
| MC9 | A move, a regrouping and a correction give each new sequence a random identifier (`Sequence.create_after_import`), while the import names a sequence by its card and first medium (MI1). Each record of a medium that they write names the latest counted record behind the medium's row as the one it supersedes, so Media reads it as a placement, also in a sequence that the act keeps (MI18, MI19). | Otherwise a regrouping could name an old sequence again, which its contract ends, and a kept sequence's first medium would keep its row after a discarded card withdrew its file (MI21, UC-14 E16.1). The planner decided the superseded record on 20 November 2026 under [D-1114](../decisions.md#how-the-coding-runs), from the envelope's field of [D-580](../decisions.md#records-and-trust), and the coordinator acts after the import, so the act's placement is the latest. |
| MC10 | A row keeps the columns of its latest counted record by time, and a removal joins those records, so a record made earlier changes no column and gives no removed row back. A placement that arrives before every recording of its medium keeps its body in `row_record` until a recording gives the row. | Otherwise another computer's import that arrives after a move, a regrouping or a correction undoes the act on both computers (UC-14 E16; [D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). An import made after the act, on a computer that has not yet received it, overrides the act alike on both, which remains a point for the planner. |

### What the import screen's queries decide beyond the design

The 14 queries of UC-14 read the card folder through `SourceFolder` and the module's rows, and change nothing. The preview, the arrival photo question, the clock check of a card folder and `list_files_outside_period` read the card with the same `ImportRun` as `import_card`, so they show the times, marks and placements that the import then records. `card_queries.py` holds the rules that shape their results, and `rules.py` the grouping, the suggestion and the clock jumps. The following table gives each point that the design leaves open and how the code decides it:

| ID | Rule in the code | Reason |
|---|---|---|
| MQ1 | `CardVisits` gains the reads that the contracts name: the visits by identifier, the visits of a station, a deployment by identifier, its survey's name, its camera record, the control photos of the visits' entries and the organisation's tolerance. `CardWork` reads the models' run of a card and the import's task. | The view's `Visit` carries no identifier, and the contracts read `StationView`, `CameraView`, `SurveyView`, `OrganisationView`, `InferenceRunView` and `TaskView` ([D-1038](../decisions.md#technology-of-the-modules)). |
| MQ2 | The preview picks the first visit after the card's first file in the camera's numbering, read in each visit's own offset, and raises `LookupError` when none took a card out. Files she left out drop out of every count. | A failed clock can date a later file before the first one ([D-683](../decisions.md#phase-2-requirements-september-to-november-2026)), and UC-14 V11 adds the missing visits. |
| MQ3 | The chart counts sequences as the preview's count does, files that never group included, at 15 round intervals from 5 s to 1 hour, each about 1.5 times the one before. The suggestion is the middle value of the longest run with one count, the lower of two middles and the first of two runs. | UC-14 main.2 asks for a round value inside the widest stretch and fixes no scale. On a card of bursts 400 s apart, the run from 15 s to 300 s gives 60 s. |
| MQ4 | A visit's control photo on the card is the first that the card holds of these: one she typed with a real time within the tolerance; the file after a step back in time that lands within the tolerance of the visit's time; the first file dated after the visit's typed minute and within the tolerance. [D-1094](../decisions.md#design-points-fixed-before-the-code) finds the arrival photo before it, and the phone's rule applies only to the visit that took the card out. | The team corrects a wrong clock before the control photo (UC-14 E4.2), so a fast clock leaves a step back after the arrival photo. A form types the minute the team arrived, so a right clock stamps the arrival photo in that minute. |
| MQ5 | A jump of the clock check is a stretch of files that starts with a step back in time or lies outside the period; a file without a time stays out. | A step forward looks like a night without photos (MI11). |
| MQ6 | The result names as left out the folder's unrecorded files without a time and those that another card holds (UC-14 E11.2), and as missing the other unrecorded files; a folder that no longer reads gives neither. The night share counts only media whose night is measured, and `replaced_files` and `added_files` follow MQ16. | The result receives no confirmation, so a file she left out at UC-14 E7.2 that no card holds still shows as missing. No task measures night yet ([D-874](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MQ7 | The camera-setup mark of UC-14 E4.1 and E19.3 lands on a medium only when `import_card` records the card, so the scenarios of E4 and E19 report pending at the step where PACHA marks the photo. | No operation of the catalog reads the marks of a card folder before the import, and `get_clock_check` of a folder receives none of her answers. |
| MQ17 | `list_files_recorded_by_other_import` lists the card's media whose recording another computer signed, each with who imported it and when, and leaves out every medium that this computer recorded. `media_recorded_by` finds those media in `row_record`, which keeps the computer's key from each record's envelope ([D-580](../decisions.md#records-and-trust)). | The band of UC-14 E16.1 names another computer's files, while the import in hand records its own; without the filter, a card of 2,412 files imported on one computer would show all 2,412 as recorded elsewhere. The planner settled the contract on 26 November 2026 under [D-1114](../decisions.md#how-the-coding-runs), and a discarded import's files leave the list with their rows (MI18). |

The view names no control photo on the card. The times alone cannot place the control photo of MQ4 on the following two kinds of card, so the guess takes a wrong file there:

- A control photo stamped in the visit's typed minute reads as the arrival photo, so a wrong clock shows no error until the visit's answer or her pick of UC-14 E4 gives it.
- A team photo stamped after the typed minute, with no step back after it, reads as the control photo. E19 then asks about the file before it, often an animal's photo of the night before. Her «no» leaves the visit without evidence (UC-14 E19.3) until the visit's answer or her pick of E4 gives it. The following three cards hold such a team photo:
  - A right clock whose team photo reads 15:01:30 before a control photo at 15:03.
  - A clock a minute or more fast that the team left as it was.
  - A fast clock whose control photo the team took more than the clock's error after the team photo, such as a clock 10 minutes fast with its team photo at 15:10 and its control photo at 15:12:30.

### What the reports of later changes decide beyond the design

Ten queries of UC-14 report what a repeated import, a move, a regrouping, a clock correction and an archive import changed: `list_files_to_copy_again`, `count_files_already_imported`, `list_changed_sequences`, `list_card_sequences`, `list_sequences_blocking_regroup`, `get_media_move_warning`, `get_media_move_result`, `get_time_correction_result`, `get_archive_proposal` and `get_archive_import_result`. Each reads Media's own rows and the card folder, and changes nothing. `later_changes.py` holds the rules that shape their results. The new port `ChangeViews` reads the authors of answers, a batch's code, a station's protection, the dataset versions of moved media and the shell's import tasks from their owners' views ([D-1038](../decisions.md#technology-of-the-modules)); no adapter serves it yet. The following table gives each point that the design leaves open and how the code decides it:

| ID | Rule in the code | Reason |
|---|---|---|
| MQ8 | Each medium that a move takes to another deployment keeps the deployment it left, in the new column `card_medium.moved_from`. `get_media_move_result` recomputes that deployment as the source. | The contract reads the source from the moved media, which already name the target, and a card that moves whole keeps no other trace of where it was (UC-14 V3.2). |
| MQ9 | A sequence changed when the card's latest import, which starts when its task joins the list, recorded one of its media or copied one again. The sequence is new when that import recorded all of them. | An added file joins the sequence it falls within or opens its own, and no two sequences join (UC-14 V1.3, MI20). |
| MQ10 | The archive proposal places a folder whose station has no visit in the register under a new deployment of that station, with the campaign folder as its survey. A folder whose registered station has no free visit after its first photo goes to the cards without a visit. | Media reads no Epicollect entry, so the window builds the new deployment with `list_unregistered_entries` and `register_deployment_from_entries` (UC-14 V9.3, V11). PACHA proposes the survey and never creates it ([D-655](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MQ11 | A card of the archive waits when its clock failed (MQ15), when it holds another camera's files or when a confirmed time lies outside the period, in that order. Only the media that the card's deployment still holds count, so her move of the files that hold the card ends its wait. | A card keeps no trace of its archive, and the archive asks nothing while it copies, so the result reads the tree again for each card that its folders name ([D-684](../decisions.md#phase-2-requirements-september-to-november-2026), MI27). A card leaves the list once her answer removes its problem, as a single card does, and E7.2 and E2.2 answer by placing the files in their own deployment (UC-14 V9.4). |
| MQ12 | A cancel notes on this computer, in `discarded_import`, the card of its import and the copies it removed, whether or not a record of the card had left. The archive's result shows the latest such card that no import has made again, with its count of removed copies. | A cancel before any send leaves nothing of the card in the cloud store ([D-574](../decisions.md#phase-2-requirements-september-to-november-2026)), so no record can carry it, and the result is read where the cancel happened (UC-14 V10.2). An update that changes Media's tables drops the note with them (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), which loses only the result of a cancel before the update. |
| MQ13 | A repeated import copies again, after its new files, each file whose medium stays unverified, and records the medium available when the copy matches. A copy that fails again leaves the medium unverified, and a cancel during these copies discards nothing. | A file copied again replaces a checked copy of an earlier import, so a cancel keeps it (UC-14 V1.2, V1.3). |
| MQ14 | The results of a move and of a clock correction count the night share as MQ6 does, over the media whose night is measured. | The contract of `get_time_correction_result` divides by every medium, so a medium that no task measured would count as a day photo. No task measures night yet ([D-874](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MQ15 | The clock of an archive card failed while a jump of the clock check (MQ5) holds a time that is neither confirmed nor marked «hora no recuperable». A jump of confirmed times, such as the first photos before the period's start, is a matter of the period (E2). | A later time that is not confirmed is a clock question, and a span marked unrecoverable raises E4 no more (UC-14 E2.1, E4.4). |
| MQ16 | `replaced_files` counts the media that the latest import copied again, `added_files` those it recorded, and both are 0 after a card's first import. | The contract leaves `replacedBy` and `addedBy` undefined, so both count from the latest import's start, as MQ9 does. |

### What the backup decides beyond the design

The following table gives each point of UC-15 that the design leaves open and how the code decides it. `backups.py` holds the pure rules of a run, `backup_queries.py` the rules of the screens' reads and `backup_rows.py` their reads of the file, `records.py` the loaders and the derived `card.backed_up`, and `backup_destination.py` the places reached through rclone's remote control:

| ID | Point | Reason |
|---|---|---|
| MB1 | A run gives each medium one step: copy, check again, drop or keep. An erased file with any copy on the place, counting or not, leaves the place at every run, whatever the request names. | Each backup drops what was erased since its last run ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026)), and a copy that failed its check again still lies on the place. Removing a file that the place lacks changes nothing. |
| MB2 | A run that brings the place up to date (`only_what_the_place_lacks`) copies no media and only drops the erased files. | UC-15 V9.2 shows no media to copy. No port gives Media the record files yet, so the run copies none (MB7). |
| MB3 | A copy's record leaves as soon as its check passes, and the place's `last_run_at` and the run follow at the end, so a cancel keeps every checked copy. A run with failed files fails in the list of background work and names them. | A stopped run keeps the cards whose files all verified, and a retry continues from the last file verified (UC-15 E2, E3.2; UC-50 V2). |
| MB4 | A copy's identifier follows from its medium and its place. A check again, a failed check again or a drop writes a new record under that identifier, with `counts_as_verified` set to the outcome. | One medium has one copy per place, and a record never changes once written ([D-265](../decisions.md#records-and-trust)). |
| MB5 | `card.backed_up` derives after each card, copy and place record, and after a medium's record that MI35 names: every medium of the card that was not erased has a counting copy on a place not lost. | The contract derives `Card.backedUp` ([D-863](../decisions.md#phase-2-requirements-september-to-november-2026), [D-913](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MB6 | The service reads each file from the local store, or from the cloud store when this computer holds none, and checks it against the import's SHA-256 through the Rust digests. A file that fails, or that neither store gives, records no copy, and a run that needs the cloud store while it does not answer copies nothing. | A damaged file must never count as verified ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026), [D-969](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1046](../decisions.md#technology-of-the-modules); UC-15 E7). |
| MB7 | The record files of the three folders, the person files and the register's notes wait for `RecordView`, the view of Synchronisation's records that Media reads, which has no method yet. A run copies and drops none of them. | Media may not import Synchronisation's code ([D-1066](../decisions.md#rules-of-the-code), C14). The restore of UC-15 V5 needs these files. |
| MB8 | `ProtectedPassword.text` is rclone's obscured form, which rclone turns back into the password without any key. The core's `FOLDER_TABLE` lists `BackupPassword` for the coordinators' folder, and the outbox files it there once a start-up passes `folder_rule_of`, which none does yet. | Later backups do not ask again (UC-15 V8.4), and only coordinators may read the form ([D-354](../decisions.md#privacy-and-storage)). |
| MB9 | A disk copy, and any copy in the coordinators' part, is read back. A cloud copy is checked by the provider's first hash of SHA-256, QuickXorHash, SHA-1 and MD5. | The crypt layer hides the provider's hashes ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MB10 | `BackupDestination` changed: `copy_and_check` and `lock_coordinators_part` take the password, `remove_listed_files` takes media identifiers and every recorded password, and `check_copy` is new. `MediaPorts` gains `organisations`, `destination` and `cloud`. | The definition `verified` reads the place for a check again (UC-15 V1.3), and a run loads only the columns it needs. |
| MB11 | Each computer keeps the locations of the places it reaches in `backup_places.json`, and `keep_location` creates the place's folder. | The model gives a place no location (UC-15 V2.1). |
| MB12 | A `BackupPlace` record's body adds two keys: `act`, the command that wrote it, and `backup_place`, the place's identifier. | The shell and the Field register react to `record_backup_place_lost` by those keys ([desktop-shell.md](desktop-shell.md)). |
| MB13 | A photo with GPS leaves its original in the coordinators' part and its members' copy in `media`, and counts only when each matches its fingerprint from the import. A photo in a format without a members' copy (MI13) leaves its original only, so only the password restores it. | A lost password then loses no photo ([D-861](../decisions.md#phase-2-requirements-september-to-november-2026), [D-881](../decisions.md#phase-2-requirements-september-to-november-2026); UC-15 E6.4). The room needed counts such a photo twice, since its members' copy only drops tag segments. |
| MB14 | A copy that fails its check right after its upload leaves the place at once, and one that fails a check again keeps its bytes and its record, which no longer counts, until the next copy or drop. A locked original under an older password stays until the drop, since its next copy takes another name under the newer password. | No record names a failed upload, so no later run could drop it once its file is erased ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026)). The drop opens the coordinators' part with every recorded password (MB15). |
| MB15 | A run locks what it copies with the newest password. A drop removes an original under every recorded password, and a check again passes an original that any recorded password opens. | rclone's crypt layer names each file by its password, and a backup made before a new password keeps its own (UC-15 V8.1, V8.4). With the newest password alone, an erased original would keep its exact location on the place ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MB16 | A copy that rclone refuses to read back fails its check, as a locked original whose bytes changed does, and the run names its file. When the daemon itself stops answering, the run fails without judging the copy. | Such a copy restores nothing, so its card must not count as backed up or be offered for erasure (UC-15 E2.2; [D-863](../decisions.md#phase-2-requirements-september-to-november-2026)). Media may not import Synchronisation's errors (C14 of [D-1066](../decisions.md#rules-of-the-code)), so it asks the daemon whether it still answers. |
| MB17 | `list_failed_files` lists the files of the request without a counting copy on the place. After a run, these are the files it could not copy or verify, whether a check failed or the run stopped first. | No record names a copy that failed right after its upload (MB14), so the rows cannot tell the two causes apart (UC-15 E2.1, E3.1). |
| MB18 | A plan or a result shows each deployment that the request names and the deployment of each card it names. A request of every card not backed up also covers the cards that the place's latest run copied, so the progress and the result keep the cards that this run made backed up. | The contract collects only named deployments, while UC-15 V4.1 names a card, and a run makes its cards backed up, which the request would then lose (UC-15 E3.1, E3.2). The latest run copied after the run before it ended, and `row_record` keeps each record's time, since a run's row keeps none. |
| MB19 | The plan counts the files that the run copies or checks again, by the steps of MB1 and MB2, and shows a place that is not connected without free room. The result leaves out a deployment with no file verified on the place, and states no time. | The plan then agrees with what `back_up_media` does (UC-15 V9.2). No port measures the bytes per second of a run's first minute yet. |
| MB20 | A restore's destination problem reads the cloud store and the backup, and either one that does not answer gives `NotConnected`. A restore's bytes, progress and failed files come from `_plan_restore`, `_restore_progress` and `_failed_restore_files`, which the restore's task fills. | The contract names the cloud store, while UC-15 E1.2 names the backup disk that is not plugged in. |
| MB21 | `set_backup_password` keeps nothing when the two entries differ, so `get_backup_password_status` still shows no new password. | UC-15 V8.3 asks again for both entries, and the status contract reads whether a password is held. |
| MB22 | A place holds an erased file until a run finishes there after the erasure, and both `get_backup_removals` and `get_lost_place_effect` read this rule. The counts of erased messages, person files and blanked record files stay 0. | Each run drops what was erased since its last run ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026)), and a drop leaves the copy's row (MB4). The other counts wait for the record files (MB7). |
| MB23 | Every query counts a copy only when its file was not erased and its place is not lost. `get_lost_place_effect` marks the place lost, even before the place's record arrives. | A copy counts only when it matched the import's SHA-256 ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026)), and a lost place stops counting ([D-913](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MB24 | `RcloneBackupDestination` reads a place as connected when its folder lists. A location fails on the local store's disk or in the cloud store's account, which the adapter receives, and any other location fails when no place on this computer keeps it. | rclone names a disk folder by its path and an account by its remote, and reads a Windows drive letter as a folder (UC-15 E1.1, E4.1, E5.1). |
| MB25 | After a run of every card not backed up that stopped before its first copy, the progress and the result show the run before it and offer only cards already backed up (MB18). | A stopped run writes no record of its own, only one per copy it checked (MB3). Before its first copy, no row shows that it ran. |
| MB26 | The destination problem of a place that is not connected shows `NotConnected` with 0 bytes free. | Such a place cannot report its room (UC-15 E1.1). The field `free` has no empty value, so 0 stands for the room that the place cannot report. |
| MB27 | A new folder lies on the disk of the folder above it, while a recorded place whose folder is missing lies on no disk of this computer (MB24). | A new place's folder may not exist yet. An unplugged disk's mount point under «/media» lies on the system disk, so it would read as the local store's disk (UC-15 E1.1). |

### What the restore and a lost medium decide beyond the design

The following table gives each point of UC-14 V5 and E13, UC-15 V5 and UC-36 V9 that the design leaves open and how the code decides it. `restores.py` holds the pure rules of a restore, `restore_rows.py` its loaders, and `records.py` the derived `incomplete` flag:

| ID | Point | Reason |
|---|---|---|
| RS1 | A restore reads the named place, or the first place by name whose copy counts when none is named, and covers only the media that such a place holds. A damaged medium that no place holds fails the restore by name, and any other medium stays out. | UC-14 V5.1 names only the deployment, and the backup never held the media it lacks (UC-14 E13.1). |
| RS2 | An original with GPS and a file marked «retener» return to the coordinators' folder, and every other file to the shared folder. A file in «Papelera» returns and keeps its state, and an erased file never returns. | UC-15 V5.4 ([D-864](../decisions.md#phase-2-requirements-september-to-november-2026), [D-956](../decisions.md#phase-2-requirements-september-to-november-2026), [D-968](../decisions.md#phase-2-requirements-september-to-november-2026)). `CloudStore.restore_file` and `CloudStore.hash_of` take the folder, and `BackupDestination.read_file` takes the password of the part it reads. |
| RS3 | A given password opens the coordinators' part, followed by every password this computer holds. Without a password that part stays out, and a photo with GPS returns as its members' copy and keeps its state. | Each original stays under the password of its run (MB15), and Q1 checks the original's fingerprint (UC-15 E6.3, E6.4). |
| RS4 | Before it reads a file, the restore compares the cloud store's SHA-256 of the file in its folder with the import's fingerprint, and a file that matches takes no read, write or room. Every other file passes the Rust digests before the cloud store takes it and checks its copy, and a damaged medium turns available, its reason cleared, once all its files pass. | A retry thus continues from the last file restored and verified, and each record leaves at once, so a cancel keeps what the restore repaired (B3; UC-15 E3.2; [D-584](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1046](../decisions.md#technology-of-the-modules)). A restore stopped at photo 30,000 of 40,295 restores only the 10,295 left. |
| RS5 | The cloud store must answer and hold the room before the list shows the restore, so a refused restore changes nothing. The room counts each file at its original's size, and the shell lists the restore as backup work. | UC-15 E1 and E7; the members' copy is smaller than its original (MB13). The shell has no task kind for a restore. |
| RS6 | The restore restores no record files, so it calls no `restore_record_files`. | The computers hold every record file ([D-267](../decisions.md#phase-2-requirements-september-to-november-2026)), and a backup holds none yet (MB7). |
| RS7 | `mark_medium_lost` refuses a medium that is neither unverified nor unreadable, or that a place not lost holds with a counting copy. The command writes a Sequence record only when the sequence stays in annotation and she withdraws it, or the medium was its last. | A lost mark never returns ([D-302](../decisions.md#phase-2-requirements-september-to-november-2026); UC-14 E13.3). |
| RS8 | `Sequence.incomplete` derives after each medium and sequence record: a medium of the sequence is lost, and the sequence is not withdrawn. | The contract derives it, so annotating from the remaining media needs no record ([D-302](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| RS9 | `record_backup_keeper` writes the place again with the `act` «record_backup_keeper» and checks no role, since Media holds no people. P1 belongs to the one role check of QA-5, and P3 to the window, where the coordinator picks the keeper from the coordinators (UC-36 V9.2). | The role check covers the person who acts, never a person named in an argument, so the contract gives P3 to the window ([D-862](../decisions.md#phase-2-requirements-september-to-november-2026)). |

### When media reach and leave a computer

A person who takes a batch, or to whom a coordinator assigns one, works it from her local store: its media arrive once the assignment counts and leave when it ends (UC-01 main.4, UC-07 main.4). Ivo, an annotator, works his own take on the desktop where he took it, because its room check ran there (UC-01 E5). A coordinator's assignment to Ivo reaches both his desktop and his laptop. The computer that signs a reference photo keeps the expert's photo without metadata (UC-49), and the computer of a person deleted or set inactive erases its whole copy (UC-36). The following rows say what the code decides beyond the design:

| ID | What the code does | Why |
|---|---|---|
| MA1 | Media's subscriber notes each take and each assignment in `taken_batch` with the key of the computer that signed it. `AssignmentMedia.prepare` serves the records that MA7 names and asks Annotation, through `Assignments`, whether each counted and stays open. | Annotation's file keeps no computer, and only Annotation decides when a take counts and when an assignment ends (UC-01 E9; [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| MA2 | An open assignment needs the media of every sequence its batch holds now, except lost and erased ones. A downloaded file stays only when its SHA-256 equals the original's or, for a photo with GPS, the members' copy's. | The preparation counts at most the media that the take's room check counted, and a member reaches only the shared folder ([D-354](../decisions.md#privacy-and-storage), [D-584](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MA3 | A file arrives only while it leaves at least 2 GB free. With 2 GB and 10 MB free, a file of 10 MB arrives and one of 10 MB and 1 byte fails the download, and the files left wait for the next preparation. | Below 2 GB free the computer receives no more media ([D-593](../decisions.md#phase-2-requirements-september-to-november-2026); UC-10 E7). |
| MA4 | Each download shows as a `Download` task of the holder, and a preparation with nothing to download lists none. A file leaves when no open assignment needs it, a batch of the takes that MA7 serves here held its sequence, and `row_record.computer` shows that another computer's key signed its recording. | A file imported here therefore never leaves, and the cloud store keeps every file. Every fact of the rule comes from the records, so an update that replaces Media's tables keeps it (UC-01 main.4; QA-9; S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| MA5 | `RcloneCloudStore` keeps each file at `media/<medium>` in the shared or the coordinators' folder, and `fetch` reads the coordinators' folder first where this computer reaches it. `copy_file` takes the whole `CardFile` and the folder, since the fingerprint names the medium. | The class diagram gives no layout, so the cloud store follows the backup places (MB8; [D-354](../decisions.md#privacy-and-storage)). |
| MA6 | The core still serves the local store and the cloud store with stand-ins, so nothing runs `AssignmentMedia.prepare` or `LocalCopy` yet. The task that wires the sign-in passes the reached folders to `RcloneCloudStore`, builds `LocalMediaStore` over `local_copy.stored_paths`, and runs the preparation and `keep_brought_photos` after each exchange and `erase_if_access_lost` at each start. | The cloud store's folders are known only once a person signs in, which no task builds yet. Neither class serves an operation of the catalog, so both stay off `MediaService`, whose public methods are its addresses (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| MA7 | A record that the holder's own key signed serves only the computer that signed it, and so does a record whose signing key has no registration yet. A record that another person's key signed, such as assign_batch's or reassign_assignment's, serves every computer of the holder and never the coordinator's. | The contracts send the media to the computer of each person named (UC-07 main.4, V1.2). A take's room check ran on the computer that took it (UC-01 E5), and each computer keeps its 2 GB free (MA3). |
| MA8 | The closings of cancel_assignment, hand_back_assignment, cancel_batch and free_unanswered_sequences need no reaction of Media, since the next preparation removes the files of what Annotation's views stop counting (MA4). An escalated field's media wait for a later task of Media, which prepares them for the person named and removes them once she no longer holds the field. | Only Annotation decides when an assignment ends or a sequence leaves its batch ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The preparation reads only `BatchAssignment` records, and an escalation is an `Escalation` record, which no code writes yet. |
| MA9 | A `ReferencePhoto` record's first version gives a `brought_photo` row for its medium, with the record's file, author and signing key in `row_record`; a refused first version removes both rows. `LocalCopy.keep_brought_photos` keeps each photo that this computer signed under `brought/<medium>` above the 2 GB floor, and a file that has gone waits for a later run. | The class diagram gives the brought photo no attribute, so the file has no column of its own; `row_record` already keeps a record's key and body (UC-49 main-create.2, [D-593](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| MA10 | `without_metadata` writes the photo again from its pixels, so no EXIF, XMP, ICC, GPS or comment block remains, and the expert's own file stays as she gave it. A JPEG stays a JPEG, at quality 95 when EXIF turns it upright, and any other photo, a phone's HEIC included, becomes an upright PNG in RGB or RGBA. | A reference photo carries no GPS (UC-49 Part 1, QA-0, [D-354](../decisions.md#privacy-and-storage)). |
| MA11 | A `ReferenceDistance` record sets `card_medium.reference_distance_metres` once it counts, and the last distance to arrive wins; a waiting or refused record, or a distance not above zero, sets nothing. A later `CardMedium` record keeps the distance that the row holds. | Only Media writes its file, and a computer that had not received the distance writes the medium again without it ([D-1088](../decisions.md#design-points-fixed-before-the-code), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| MA12 | `LocalCopy.erase_if_access_lost` erases every held file of the organisation, the cards imported here included, once this computer's person is deleted or set inactive. The erasure asks the cloud store nothing, and a computer whose own key has no registration yet keeps its copy. | The removal and the inactive status reach this computer only through an exchange, so their arrival is the connection that [D-769](../decisions.md#phase-2-requirements-september-to-november-2026) names, and both acts withdraw the shared folder (UC-36 main-delete.2, main-update.2). The coordinator saw the media still waiting to go up before the act, and the card keeps their originals (UC-36 V10). |
| MA13 | From the arrival of her removal or her inactive status, `keep_brought_photos` keeps no photo, and `AssignmentMedia.prepare` neither brings nor removes a file. `Computers.status_of` reads her status as the last arrived record left it, so both runs resume once a role granted again makes her active. | The contracts of delete_person and update_person delete the organisation's local copy, so no later run may refill it before the erasure (UC-36 main-delete.2, main-update.2). A person made active again downloads the organisation's copy again (UC-36 V3). |
| MA14 | A shared folder that the storage refuses erases nothing while neither her removal nor her inactive status has arrived here, although [D-769](../decisions.md#phase-2-requirements-september-to-november-2026) names that refusal as a second trigger. No task serves the refusal yet, because the design does not say what such a computer saves and deletes. | Only Synchronisation's errors tell a refused folder from a provider that does not answer, and Media may not import them (C14 of [D-1066](../decisions.md#rules-of-the-code)). The same refusal must also save the unsent answers and delete the record files, the database and the person files (UC-36 main-update.2). |
| MA15 | Once `keep_brought_photos` holds a photo without a `media` row, it writes the copy to `media/<medium>` of the shared folder and, when the provider's hash equals the copy's SHA-256, a `BroughtPhoto` record: kind still, fingerprint and size from `MediaDigests`, and the expert as `imported_by`. A differing hash, or the `ConnectionError` of a full store, a refusal or a lost connection, writes no record, and the next run sends the photo again. | The record follows the file, so no computer fetches a file that the store lacks, and every computer's subscriber gives the medium the `media` row that `get_medium` reads (UC-48 E7, [D-584](../decisions.md#phase-2-requirements-september-to-november-2026)). A reference photo carries no GPS, so the shared folder, which every member reaches, may hold it ([D-354](../decisions.md#privacy-and-storage), QA-0). |

## How a command travels

A command enters through the local API, which calls `MediaService`. The service reads views and ports, creates the records, and appends them to the outbox, and the subscriber writes the rows from them. The following steps follow `import_card` (UC-14):

1. The local API calls `import_card(coordinator, confirmation)`.
2. `MediaService` lists the import as background work, before it reads the card (MI4).
3. `MediaService` reads the card's visit and its deployment from `VisitView` and `DeploymentView`, and lists the files of the card folder through `SourceFolder`.
4. `MediaService` keeps the new files, which no medium holds yet, and refuses the import with `NoRoomForCard` or `DeploymentChangedMeanwhile` before any change, ending the task as failed with the reason.
5. `MediaService` creates a `Card` when none carries the folder's name, and appends it.
6. For each file that no medium holds yet, `MediaService` copies and checks it through the card's `CardCopier`, which copies the next files meanwhile (MI34), works out the clock error, the deployment and the time marks, and appends a `CardMedium`. A file that the other computer recorded meanwhile is skipped, and a cancel discards the card at the next file (MI5).
7. When every new file has a medium right after this import recorded one, the import recorded the card's last file. The import groups every medium of the card that no sequence holds yet, whichever computer recorded it, and appends the sequences it opens and the media that join another medium's sequence (MI19, MI20).

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant M as MediaService
    participant V as Views
    participant F as SourceFolder
    participant S as MediaStore
    participant W as BackgroundWork
    participant C as Card
    participant X as CardMedium
    participant O as RecordOutbox
    API->>M: 1 import_card(coordinator, confirmation)
    M->>W: start(Import)
    M->>V: 2 get_visit, get_deployment
    M->>F: 4 files(card_folder)
    M->>S: 7 free_space()
    M->>C: 8 create(label, interval, deployment, taken_out_at)
    M->>O: 9 append(card)
    M->>S: 11 copy(file, next files) through copier(card_folder)
    M->>X: 15 create(file, card, deployment, times, marks)
    M->>O: 17 append(medium)
    M->>W: advance(files done)
    M->>O: retract(records) and append(discarded card), on a cancel
    M->>O: append(sequences, media joined), after the last file
```

The import reads the camera's clock error on arrival from the arrival photo when the visit carries no answer on the clock ([D-1036](../decisions.md#the-model-and-how-it-is-reviewed)). [D-1094](../decisions.md#design-points-fixed-before-the-code) says how the import finds that photo itself in the two open cases. When the control photos came from a phone, the arrival photo is the card's last file in the camera's numbering. Otherwise it is the last file before the control photo, or the last file before a step back in time that the clock's correction leaves when the team took photos after it (MI11). The rule ships only after a test on real cards, with the coordinator's pick of UC-14 E4 as its fallback. UC-14 E19 still asks the coordinator when the photo lies beyond the tolerance, and `get_arrival_photo_question` carries the rule.

The command appends the card and then the records of each file as it makes them, and the modules that react start from the record ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a saved record is the event). The card's sequences mark the end of its import: Models and datasets starts the run only on the computer that wrote them ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026)), and Synchronisation uploads the card's files only after them, never before ([D-574](../decisions.md#phase-2-requirements-september-to-november-2026)). The copy and its check are outside effects, so the records state their outcome.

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

## How the annotation screen reads its media

Three queries serve the annotation screen: `get_medium`, `get_media_wait` and `count_fields_waiting_for_media`. The reads live in `media/wait_rows.py`, and the code decides the following points:

| Point | What the code does |
| --- | --- |
| Hidden file | An erased file shows to nobody, and a file in the recycle bin only to a coordinator; Media reads her roles through the new port `MemberRoles` ([D-1038](../decisions.md#technology-of-the-modules)). |
| File that opens | A still opens when Pillow verifies it; a clip opens when its container holds every frame its index names. |
| Room | `free_above_floor` keeps its sign, so the screen says how much room is lacking below the 2 GB floor ([D-593](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Review fields | `AssignmentView.review_fields_of` gives each field with its sequence in one read, in place of a second view. |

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
