# Field register design: cameras, deployments and visits as active records

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

The Field register, module BC4, keeps the cameras, stations, deployments, visits and surveys, and imports the field team's visits from Epicollect5. The module is an active record behind a service layer: Peewee maps each row of its own SQLite file ([D-1050](../decisions.md#technology-of-the-modules)), and Epicollect5 is read through its read-only interface. The Field register and Media rebuild their rows from the record files in the same way ([D-1087](../decisions.md#design-points-fixed-before-the-code)). This page holds the module's 37 design classes, its services and stores, the path of one command and one query, and its 98 operations by use case. [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) lets only the Field register write its file. [D-1036](../decisions.md#the-model-and-how-it-is-reviewed) lets a visit carry two optional answers about the camera's clock, and [D-1086](../decisions.md#design-points-fixed-before-the-code) names the photo that measures the clock's error «control photo». [D-1088](../decisions.md#design-points-fixed-before-the-code) makes the Field register serve the record of a reference distance. A deleted camera keeps its links, and the coordinator undoes its restore and fixes in one act while nothing recorded since depends on them ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026), [D-674](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Background

The following table defines each technical term this page relies on, with one example from the module:

| Term | Definition | Example |
|---|---|---|
| active record | A pattern of business logic in which each object loads and saves its own row of the database, for data whose structure is complex and whose rules are simple. | A `Deployment` has 21 own attributes and is one row of the Field register's file. |
| record | A signed entry that states one act and never changes; a change is a newer record that supersedes it. | `create_camera` writes the record of a new camera. |
| envelope (of a record) | The eight fields that every record has: its identifier, type, type version, author, computer key, time, superseded record and body ([D-580](../decisions.md#records-and-trust)). | The identifier is a UUID version 7 that starts with the trusted time of its making, so `rules.written_since` reads that time from the identifier alone. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Media reads the changed deployments through the views of the Field register ([D-1038](../decisions.md#technology-of-the-modules)). |
| outbox | The place on a computer's disk where new records wait, in order, until they are sent to the cloud store. | Each command ends with `RecordOutbox.append`. |
| ports and adapters | An architecture that puts storage and outside systems behind interfaces, the ports, each served by an adapter. | `EpicollectPort` hides Epicollect5, and `SecretStore` hides the operating system's secure store. |
| checkpoint (of a module) | The arrival position of the last record a module handled, which the module keeps in its own file. | `FieldRegisterSubscriber` keeps `checkpoint: ArrivalKey` ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| deployment | One camera at one station for one continuous period, from its placement to its retrieval. | `create_deployment` places a camera at a station, and the deployment starts Active. |
| visit | One visit of the field team to a deployment: a placement, a revision, a retrieval, a swap or a relocation. | `add_visit_by_hand` records a revision that no Epicollect entry shows. |
| survey | A campaign of deployments run together over one period with one design. | `create_survey` creates a survey with its name, period, design and contributors. |
| period without work | Days inside a deployment when its camera did not work, left out of the sampling effort. | `record_period_without_work` records the days between the last working photo and the visit that found the camera off. |
| control photo | A photo of the camera's screen, or of a phone showing the time, taken at a visit, that lets anyone measure the camera clock's error. | A visit holds many control photos, each with the camera time, the real time and the offset. |
| Epicollect connection | The link from PACHA to the organisation's Epicollect5 project, where technicians fill the deployment form on their phones. | `connect_epicollect_project` connects the organisation once. |
| client app | The client ID and client secret that a manager of an Epicollect5 project creates on its page, with which a program reads the project. | A coordinator gives client ID «4012» and its secret once, in `connect_epicollect_project`. |
| access token | A short text that Epicollect5 gives for a client app at sign-in and that each later request carries, valid for two hours. | `EpicollectServer` signs in once and reuses the token for the next reads. |
| module file (SQLite) | The SQLite file in which one module keeps its data. Only that module writes it, and the other modules read it through its views, opened read-only ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The file of the Field register holds the camera, station and deployment rows. |
| sensitive species | A species on the coordinators' sensitive list, whose stations every other person sees at about 11 km. | An answer that names one makes its station protected. |
| verified copy | A copy of a medium on a backup place whose fingerprint PACHA checked. | Copies on a disk recorded lost stop counting. |
| worked without data | Nights when the camera worked but its card was lost or unreadable, so no media exist. | A lost card from 16 to 19 May gives 3 such nights. |
| kept answer and «Papelera» | A kept answer is an answer of the field form that PACHA keeps as written, such as a typed note or a recorded audio. «Papelera» is the recycle bin where a file waits the organisation's days, still restorable, before PACHA erases it ([D-968](../decisions.md#phase-2-requirements-september-to-november-2026)). | A coordinator's «no» to the yearly line sends the note «Rain since dawn» to «Papelera» on 4 November; on 4 December the note is erased and its row stays. |
| local API | The address on this computer through which the Electron window calls the Python core. It has one address for each operation of the catalog ([D-1050](../decisions.md#technology-of-the-modules); S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `create_deployment` has its own address, and the window calls it from the deployment form. |

## Design classes

Each arrow shows how the messages of the design travel along its link: `-->` one way and `--` where no message uses the link yet (Object-Oriented Analysis and Design for Information Systems, §13.6).

The following diagram shows the classes of the field work:

```mermaid
classDiagram
    class Camera
    class Station
    class Deployment {
        code str
        period Interval~DateTime~
        state DeploymentState
    }
    class Visit {
        moment DateTime
        action
        clock_found_wrong Optional~bool~
    }
    class Survey
    class CameraEvent
    class PeriodWithoutWork
    class ControlPhoto
    class EpicollectEntry
    Camera "1" --> "*" Deployment : A1
    Station "1" -- "*" Deployment : A31
    Deployment "1" -- "*" Visit : A42
    Survey "*" -- "*" Deployment : A2
    Camera "1" --> "*" CameraEvent : A35
    Deployment "1" -- "*" PeriodWithoutWork : A45
    Visit "1" -- "*" ControlPhoto : A49
    Visit "1" -- "0..1" EpicollectEntry : A192
```

The following diagram shows the catalogues that the cameras and stations point to:

```mermaid
classDiagram
    class CameraMake
    class CameraModel
    class Camera
    class Owner
    class CameraSpelling
    class Station
    class Habitat
    class Locality
    CameraMake "1" -- "*" CameraModel : A39
    CameraModel "0..1" -- "*" Camera : A38
    Owner "0..1" -- "*" Camera : A40
    Camera "1" -- "*" CameraSpelling : A41
    Habitat "0..1" -- "*" Station : A33
    Locality "0..1" -- "*" Station : A32
```

The following table says what each of the 37 classes does:

| Class | Kind | What it does |
|---|---|---|
| `FieldRegister` | service | Receives each operation of the module from the local API and creates the records itself (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): one address per operation). |
| `FieldRegisterSubscriber` | service | Reacts to records of other modules and keeps the checkpoint (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026); [D-1093](../decisions.md#design-points-fixed-before-the-code): one adapter for each old version of a record type). |
| `Camera`, `CameraEvent`, `CameraMake`, `CameraModel`, `CameraSpelling`, `Owner` | entity | A camera, its dated events, its make and model, the spellings of it in the Epicollect register, and its owner. |
| `Station`, `Habitat`, `Locality` | entity | A point of the study area, with its habitat and locality. |
| `Deployment`, `PeriodWithoutWork`, `Purpose` | entity | A camera at a station for one period, the days it did not work, and the purposes of its visits. |
| `Visit`, `ControlPhoto`, `KeptAnswer`, `Carcass` | entity | A visit of the field team, its control photos ([D-1086](../decisions.md#design-points-fixed-before-the-code)), an answer of its form that the register keeps, and a carcass that it records (A51, A48). |
| `Survey`, `Contributor` | entity | A survey and the people who contribute to it. |
| `MemoryCard` | entity | The identifier of a card, for the organisation that owns it. |
| `EpicollectEntry`, `EpicollectConnection`, `MappedQuestion` | entity | One entry imported from Epicollect5, the connection to the project, and the question that fills a field of the deployment form (strike S11). |
| `ReferenceDistance` | value | The known distance at which a photo was taken, as the Field register writes it ([D-1088](../decisions.md#design-points-fixed-before-the-code)). |
| `TrustedClock`, `RecordOutbox` | service | The cloud store's time ([D-371](../decisions.md#records-and-trust)) and the outbox of BC2 (strike S9). |
| Seven views | view | Read media, cards, the organisation, batches, answers, people and sequences from other modules ([D-1038](../decisions.md#technology-of-the-modules)). |
| `EpicollectPort`, `SecretStore`, `CoordinatorsFolder` | port | Epicollect5, the operating system's secure store for the client secret, and the folder that only coordinators open ([D-1063](../decisions.md#rules-of-the-code): a protocol for every outside service). |

The Field register keeps the link of a control photo to its card medium as `medium: Optional[MediaId]` (A50). Media owns the medium, which the Field register reads through `MediaView`. The Field register writes that link itself: when it reacts to a card import or a clock correction, it records the arrival photo or a photo picked from the card as a control photo of its visit ([D-1120](../decisions.md#design-points-fixed-before-the-code), [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

## Services and stores

The following table lists where the module keeps and reads its data:

| Part | What it holds or does | Decision |
|---|---|---|
| SQLite file of the Field register | The camera, station, deployment, visit, survey, Epicollect and catalogue rows, which Peewee maps to their classes. Only the Field register writes it, and the record files rebuild it. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1087](../decisions.md#design-points-fixed-before-the-code), [D-265](../decisions.md#records-and-trust) |
| `EpicollectPort` | The read-only interface to the organisation's Epicollect5 project, which `EpicollectProject` serves (section «How the register reads Epicollect5»). | [D-363](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1050](../decisions.md#technology-of-the-modules) |
| `SecretStore` | Keeps the client app of the Epicollect project on this computer; `KeyringClientApp` serves it through keyring. | [D-677](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1063](../decisions.md#rules-of-the-code) |
| `CoordinatorsFolder` | Holds what only coordinators may read, such as the name of a station's habitat. `FolderClientApp` keeps the client app there as one plain file and writes nothing for an import's private values (FREPI-6). | [D-354](../decisions.md#privacy-and-storage), [D-1063](../decisions.md#rules-of-the-code) |
| `DeploymentMedia` | Counts the photos and videos of a deployment, all of them or those inside a period, and gives its first medium's time, from Media's view. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `RecycleBin` | Erases the kept answers whose days in «Papelera» have passed, at each start of the core and before each call (FR6-10). | [D-968](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `FieldRegisterSubscriber` | Handles 11 reactions of the contracts. It protects stations, applies verified records, derives a deployment as Ingested or Archived, keeps a lost or unreadable card's period as worked without data and resumes Epicollect fetches after a restart. | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](../decisions.md#design-points-fixed-before-the-code) |

The core gives the service the kernel's `OrganisationView` over Synchronisation's file, `CardView` over Media's file and `MediaView` over the files of Media, Annotation and the register itself and the folder of Media's local store; each file opens read-only ([D-1038](../decisions.md#technology-of-the-modules)). `MediaView.last_confirmed_time` gives no time while no medium of the deployment has a confirmed time, as `ConfirmedTimes` asks ([D-664](../decisions.md#phase-2-requirements-september-to-november-2026)).

## How a command travels

A command enters through the local API, which calls `FieldRegister`. The service creates the records of the act and appends them to the outbox. The following steps follow `record_reference_distance` (UC-13 V7):

1. The local API calls the command with the coordinator, the medium and the distance.
2. `FieldRegister` creates a `ReferenceDistance` record with the medium and the distance in metres.
3. `FieldRegister` appends the record to the outbox.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant F as FieldRegister
    participant R as ReferenceDistance
    participant O as RecordOutbox
    API->>F: 1 record_reference_distance(coordinator, medium, distance)
    F->>R: 2 create(medium, distance_metres)
    F->>O: 3 append(record)
```

The medium belongs to Media, so the Field register cannot send it a message ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): each module writes only its own file). Media reacts to the record and writes the distance into its own file ([D-1088](../decisions.md#design-points-fixed-before-the-code), [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

Longer commands such as `create_deployment` and `confirm_import` follow the same pattern. They read views and rows, create records and append them, and the other modules react from their subscribers.

## How the register's rows follow from its records

`create_survey`, `create_camera`, `create_deployment` and `add_visit_by_hand` work as the section above says. The service checks the act, creates the objects of `domain.py` and appends one record per object through `RecordWriter`. The service never writes a row: `RowHandler`, the subscriber's handler of each record type, writes the row from the record ([D-1050](../decisions.md#technology-of-the-modules), [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A row therefore changes only when its record is applied, on the author's computer and on every other. The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| FR1-1 | Record body | A record carries its object's row, one key per column in the column's form, without the columns of FR1-7, and a deployment's record adds the survey links that its act changes (FR8-2). The object's identifier is a key of the body, so every computer writes the same row. |
| FR1-2 | Repeats and refusals | The handler writes a row by its identifier, so a record handed twice leaves one row ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and a record that the arrival check refuses changes nothing. A waiting record that the author's computer applied and that then arrives refused keeps its row there, since undoing it needs the superseded record, which the tables do not name. |
| FR1-3 | Camera state | The handler derives a camera's state again after every record of the camera, its events or its deployments: Deployed while an Active deployment holds it, otherwise the state its latest event leaves. The registration always counts as the first event. |
| FR1-4 | Readable codes | A survey's code is the initials of a name of several words, or the first three letters of a name of one word, and the start year: `DS26` for «Dry season 2026», `MON26` for «Monitoring 2026»; an owner's code is its initials, such as `AWT`; a deployment's code is `ST22 CAM 207 2026-10-19`. A taken code gains `-2`, `-3` and so on (`rules.py`). |
| FR1-5 | Far coordinates | UC-13 E4 warns past 100 km from the stations of the same surveys. Cameras of one round stand up to about 54 km apart, and swapped latitude and longitude move a station thousands of kilometres. |
| FR1-6 | Outside reads | The service reads the organisation, the imported cards and the confirmed media times through three protocols of `ports.py`, which the kernel's views will serve. |
| FR1-7 | Coordinators' columns | A shared record leaves out a station's location name, exact position, exact height and random code, a camera's comment, a survey's area, a deployment's field team and a person's name typed as a contributor ([D-354](../decisions.md#privacy-and-storage), [D-874](../decisions.md#phase-2-requirements-september-to-november-2026), [D-928](../decisions.md#phase-2-requirements-september-to-november-2026)). A record whose type ends in «ForCoordinators», such as `StationForCoordinators`, carries the whole row: it fills a missing row whole and otherwise writes only those columns, so either arrival order leaves the same row. |
| FR1-8 | Local days | A survey's nights, the day of UC-13 E15 and the day of a hand visit's event are local days at the deployment's offset, where the contract writes `visit.moment.date`. A start of 20:00 at UTC−5 on 11 January falls on 11 January. |
| FR1-9 | Nights of UC-13 E5 | A deployment without an end counts its nights up to today, so a deployment placed on 8 January in a survey from 12 January has 4 nights outside. A deployment always counts its first night. |
| FR1-10 | Order of refusals | When the same camera, station and start also overlap that deployment, `create_deployment` raises DeploymentAlreadyRegistered (UC-13 E15) before DatesConflict (UC-13 E2), the more precise message. |
| FR1-11 | One reader of a row | `records.entity_of` reads each column back into its attribute's type through the kernel's `files.from_column`, the reader that the views also use and the inverse of `to_column` ([D-1038](../decisions.md#technology-of-the-modules)). A station's position, kept as the JSON text of a Pydantic model, therefore reads alike in the register and in a view. |
| FRS-1 | Surveys after a swap | The deployment that a swap or a relocation typed by hand starts joins the surveys of the one it ends, so each survey keeps counting the station's nights ([D-613](../decisions.md#phase-2-requirements-september-to-november-2026), [D-609](../decisions.md#phase-2-requirements-september-to-november-2026)); the planner set this rule under [D-1114](../decisions.md#how-the-coding-runs). A survey that ended before the visit gains no night, because a survey counts only the nights inside its period. |
| FRS-2 | Deleted surveys after a swap | `Deployment.add_surveys_of` leaves out each survey that this computer holds as deleted, since a deleted survey takes no new work ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)); the ended deployment keeps its link, and a restore brings back only that deployment ([D-608](../decisions.md#phase-2-requirements-september-to-november-2026)). A survey whose record has not arrived keeps its link, because this computer knows no deletion of it. |

`update_deployment`, `delete_deployment`, `restore_deployment`, `undo_deployment_restore`, `join_deployment_group` and `record_deployment_without_media` work the same way. The following table lists what they decide where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| FR5-1 | Changed fields | A change writes only the fields it gives, and its dates are checked as the period it leaves, so a new start after the kept end is refused (UC-13 E2). Naming the deployment's own camera changes nothing, and a corrected camera frees the one the row held, which takes its state from its events again. |
| FR5-2 | Edited meanwhile | The service keeps in `ReadRecords` the record of each deployment that each coordinator last read or changed, and `get_deployment` notes it there. A change raises DeploymentEditedMeanwhile when a later record wrote the deployment, even one that sets its values back (UC-13 E7, [D-580](../decisions.md#records-and-trust)); a state that the register derives from a backup writes no record and raises nothing. |
| FR5-3 | Warnings of a change | Dates outside the surveys warn when the start or the end changes, against the surveys kept after the change; X5 reads only a new start and the old surveys, while UC-13 E5 checks both dates against the surveys she confirms. A survey added or removed warns when one of the deployment's nights falls inside its period (UC-35 E3, [D-792](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR5-4 | One restore rule | A restore checks the deployment as its fixes leave it, with the code that `rules.name_after_fixes` gives, as for a survey: an open end with a camera that is not Registered, an overlap with the camera's other deployments, or a taken code still conflicts ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026)). An end before the start or after today resolves nothing. |
| FR5-5 | Undo of a restore | The restored deployment's record carries two columns that `deployment` gains: `standing_restore`, what the undo puts back, and `restore_basis`, a SHA-256 of its fields, visits, idle periods, followers, camera events and media count. A later record or import that changes one of them blocks the undo ([D-711](../decisions.md#phase-2-requirements-september-to-november-2026)), and the two columns make the update rebuild the register's file (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| FR5-6 | Removed rows | A corrected result and an undone restore remove an idle period through a `PeriodWithoutWorkRemoval` record that names its row ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026), [D-784](../decisions.md#phase-2-requirements-september-to-november-2026)). A camera's state skips any event that a correction names. |
| FR5-7 | Media reads | `DeploymentMedia` in `ports.py` gives a deployment's media count (UC-13 E3) and its first medium's time (UC-13 E6). While a deletion stands, the deployment's `deleted_at` tells the readers of its view to leave its media out ([D-390](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR5-8 | Previous deployment | `rules.proposed_previous` gives the station's deployment that ended last at or before the new start, of the same camera when two cameras stand there at once; `rules.group_recording_time` adds up a group's periods ([D-979](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR5-9 | Undo of an ended deployment | The undo gives a deployment that had ended before its deletion its first ending event and cause back, so the deployment keeps its first retrieval. Q4 of `undo_deployment_restore` only removes the restore's event, which would leave that deployment ended without an event. |

A revision record of a deployment, such as its end at a retrieval, names the record it supersedes, as a camera's and a survey's do (FR3-1, FR8-1).

The shared folder never holds what only coordinators read ([D-354](../decisions.md#privacy-and-storage)). The code decides the following rule, which the planner set under [D-1114](../decisions.md#how-the-coding-runs):

1. Each private value travels in a record of a type of its own, appended with the act's other records. `RecordWriter` writes a «ForCoordinators» record beside each object that has columns of `records.COORDINATORS_ONLY`, such as a station's exact position and location name ([D-874](../decisions.md#phase-2-requirements-september-to-november-2026)), or who set up a deployment, which the contract of `create_deployment` keeps in the coordinators' folder. The object's own record leaves those columns out.
2. The shared kernel's `TypeFolderRule` sends each record type that a table lists to the folder its line names, and every other record to the shared folder. `local_api.core.FOLDER_TABLE` lists `records.COORDINATOR_RECORD_TYPES` for the coordinators' folder, and `folder_rule_of` builds the outbox's rule over the organisation's folders.
3. A coordinator's computer joins an object's two records into one row whichever folder arrives first, and handles each record twice without effect ([D-1091](../decisions.md#design-points-fixed-before-the-code)). A member's computer leaves the private columns empty.

A rule that reads more than a record's type, such as the rule of restricted fields ([D-955](../decisions.md#privacy-and-storage)), joins as one more class (C13 and C17 of [D-1066](../decisions.md#rules-of-the-code)).

### How a camera changes, leaves the lists and comes back

`update_camera`, `create_cameras`, `delete_camera`, `restore_camera` and `undo_camera_restore` follow the same path, and `CameraSpelling` joins the record types. The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| FR3-1 | Current record | The camera's row keeps the shared record that last wrote it and the record that one superseded, two columns that the handler fills from the envelope, never from the body. A change names the first as the record it supersedes ([D-580](../decisions.md#records-and-trust)), as the planner ruled under [D-1114](../decisions.md#how-the-coding-runs) for cameras, deployments and surveys. |
| FR3-2 | Version she read | The service keeps in memory the record of each object that each person last read or changed (`reads.py`), and `update_camera` raises CameraEditedMeanwhile when the camera's current record differs (UC-12 E5). A query that shows a camera must note its record; until one does, and after a restart of the core, no change meets the refusal. |
| FR3-3 | Details left out | `update_camera` changes only what she gives, so a comment can be replaced but not cleared. Another make without a model drops the model of the earlier make ([D-623](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR3-4 | Names on the lists | One act adds each new make, model and owner once, so two rows that name Reconyx add one make. Two new owners with the same initials take `AT` and `AT-2`. |
| FR3-5 | Rows of a list | `create_cameras` registers the first row of each free identifier and refuses the rest, a repeat inside the list included. A list without a free row appends no record. |
| FR3-6 | Deletion | `delete_camera` sets only the deletion time: the camera keeps its state, and its deployments keep their link ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026), [D-617](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR3-7 | Restore | `rules.name_after_fixes` gives the name after the fixes for every restore: the first fix that gives a name wins ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026)). The camera keeps in `last_restore` its deletion time, its earlier identifier and the record that the restore superseded. |
| FR3-8 | Undo of a restore | The undo is refused when a change of the camera followed the restore, or when an event, a deployment or a spelling naming the camera was written since ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026), [D-711](../decisions.md#phase-2-requirements-september-to-november-2026)). CAM 203-b, placed at a station after its restore, therefore stays restored, while a deployment of May that reaches a computer late blocks nothing. |
| FR3-9 | Written since the restore | Each event, deployment and spelling row keeps the record that last wrote it, and `rules.written_since` counts that record as since the restore when it was made in the restore's millisecond or later or has not yet arrived. The rule reads the making time from the record's identifier in place of the arrival position of [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), because a deployment of May that arrives after the restore would otherwise block the undo. Two computers that hold the same records therefore give the same answer. |

The camera changes added `record`, `superseded_record` and `last_restore` to the camera table and `record` to the event, deployment and spelling tables, so the update rebuilds the register's file (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The live deployments of `delete_camera` come from a query of the service, because a frozen Camera cannot read the file.

### How a camera's events move it between its five states

`record_camera_event`, `undo_last_camera_event`, `change_retrieval_result` and `correct_register_camera_grouping` write camera events, deployments, periods without work and spellings. The other modules read these changes through the register's views, so no subscriber reacts ([D-1038](../decisions.md#technology-of-the-modules)). The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| FR4-1 | States and events | `rules.possible_events` gives the events each state allows, from the transitions of the class Camera, and `rules.STATE_AFTER` the state each event leaves. No event makes a camera Deployed, a Retired camera takes none, and no undo takes back the registration ([D-612](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR4-2 | Last event | The last event is the latest that is no correction and that no correction undid. The registration comes first; the others follow by date, then by the making time of their record, so two events of one day keep the order in which they were recorded on every computer ([D-612](../decisions.md#phase-2-requirements-september-to-november-2026), [D-580](../decisions.md#records-and-trust)). |
| FR4-3 | End of a loss | A camera not found, lost or stolen ends its deployment at the last millisecond of its last date verified working, at the deployment's offset, so that day's photos stay inside and that evening's night counts in no effort ([D-910](../decisions.md#phase-2-requirements-september-to-november-2026)). A missing last date, or one after the event's own date, raises `InvalidInputError`, which the local API answers with 422 at `event`. |
| FR4-4 | Today | A correction and the last date allowed take today by PACHA's clock at the offset of the camera's latest deployment, or of the register's latest one for a camera never placed ([D-637](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR4-5 | Later deployment | A deployment that starts on the event's own day blocks an undo or a changed result, unless the event ended it. A camera retrieved in the morning and placed elsewhere that afternoon would otherwise hold two Active deployments (UC-12 E9, [D-625](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR4-6 | Changed result | The new retrieval keeps the first one's date and visit, and the deployment's cause follows it only where a retrieval's result gave that cause, so a swap stays «swapped» ([D-649](../decisions.md#phase-2-requirements-september-to-november-2026)). A failed result's period without work ignores only the retrieval's own visit, which carries the result typed wrong, so a photo confirmed minutes after that visit leaves no night out ([D-664](../decisions.md#phase-2-requirements-september-to-november-2026), [D-784](../decisions.md#phase-2-requirements-september-to-november-2026), [D-626](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR4-7 | Spellings | A move takes the text from every other camera that records it, since two cameras renamed in turn can keep one old label, and supersedes each spelling's current record ([D-580](../decisions.md#records-and-trust)). Confirmed deployments keep their camera, and the next import groups the spelling's visits under the camera it now names ([D-647](../decisions.md#phase-2-requirements-september-to-november-2026), [D-620](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR4-8 | Refused input | A camera or an event that the register lacks raises `UnknownIdentifierError`, which the local API answers with 404, and so does a survey name that `get_survey_by_name` finds on no survey. A retrieval, a swap, a correction or the registration given to `record_camera_event`, and a reference distance that is not above 0 m, raise `InvalidInputError`, which answers 422 at `event` or `distance` ([architecture.md](../architecture.md#process-boundaries)). |

### How the camera queries read the register

The fifteen camera queries of UC-12 read the register's own file and change nothing ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `get_camera` notes the camera's current record, so a change saved after it meets the check of UC-12 E5 (FR3). The pure rules sit in `camera_views.py`, and the 500 m height band comes from the shared kernel's `height_band_of_altitude`, so a camera's page and an annotator's sequence show one band for a station ([D-874](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| QFR2-1 | Photo names | `RegisterPorts` gains `photo_names`, the make, model and serial number of a camera's last card, which `MediaView.camera_names_of_last_card` serves from the names that each medium keeps (MR10 and MR11 of [Media's design](media.md#what-the-reading-of-a-card-decides-beyond-the-design)). The view reads the camera's deployments through `DeploymentView.deployments_of_camera`, so `get_make_model_proposal` and `get_make_model_mismatch` answer through the core. |
| QFR2-2 | Names compared | A name agrees without case, so BUSHNELL agrees with Bushnell, and only a name that both the record and the photos give can disagree. A proposal takes the recorded spelling of a make or model ([D-623](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QFR2-3 | Table outcomes | `create_cameras` registers nothing for a row whose identifier a deleted camera of the same owner holds, so `list_registration_outcomes` proposes to restore that camera ([D-789](../decisions.md#phase-2-requirements-september-to-november-2026)). A row and a deleted camera without an owner count as the same owner, and a row of another owner registers a new camera, as the planner ruled under [D-1114](../decisions.md#how-the-coding-runs). |
| QFR2-4 | Station's place | `get_camera` shows a member who is no coordinator each deployment's station by its code only, and a coordinator the whole place: generalised position, 500 m height band, exact coordinates, location name, height and habitat ([D-635](../decisions.md#phase-2-requirements-september-to-november-2026), [D-874](../decisions.md#phase-2-requirements-september-to-november-2026), [D-354](../decisions.md#privacy-and-storage)). The catalog's `StationPlace` required a position and a band and so could not carry the code alone; both are now optional, and a station without an altitude shows its place without a band. |
| QFR2-5 | Previews | `get_undo_preview` and `get_result_change_preview` refuse as their commands do, and `get_undo_refusal` then says why. Only the refusal of E8 offers a changed result, since a later deployment blocks that change too ([D-626](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QFR2-6 | Restore | A taken identifier gets the fix «CAM 203-b», then «-c», then a number ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026)). The undo preview gives the keys `deleted_again` and `identifier_returns:<identifier>`, and its blocker `camera_changed` or `camera_named`. |
| QFR2-7 | Order and roles | Cameras list by identifier, deleted cameras from the latest deletion, a camera's events in the order of its last event (FR4-2) and its deployments that are not deleted by start. Only a coordinator sees an owner, a comment or a typed reason, and only a coordinator filters by owner ([D-635](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QFR2-8 | Last table | The service keeps in memory the identifiers of each coordinator's last table, since a camera that the table made and one that held the identifier before look alike in the file. After a restart every live holder reads as refused. |
| QFR2-9 | Unknown camera | A camera that the register lacks breaks P2 of `get_undo_preview`, `get_undo_refusal` and `get_result_change_preview`, so each raises `UnknownIdentifierError` before it reads the camera's history. The local API answers 404, as for the commands of FR4-8 ([architecture.md](../architecture.md#process-boundaries)). |
| QFR2-10 | Events that stand | Each event of `get_camera` adds three fields: `event`, its identifier; `corrected`, the event that a correction undid (association A36), none for any other event; and `stands`, true for an event that is no correction and that no correction undid. `events_that_stand` in the rules decides `stands` and `last_event` alike, and after an undo an event recorded again on an earlier day sorts before the undone one, so the window reads these fields in place of the order (UC-12 E4, [D-622](../decisions.md#phase-2-requirements-september-to-november-2026); the planner's ruling under [D-1114](../decisions.md#how-the-coding-runs)). |

### How a survey changes, leaves the lists and comes back

`update_survey`, `delete_survey`, `restore_survey` and `undo_survey_restore` follow the same path as the commands above. The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| FR8-1 | Current record | The survey's row keeps, from the envelope, the shared record that last wrote it, and a change names that record as the one it supersedes ([D-580](../decisions.md#records-and-trust)). `update_survey` raises SurveyEditedMeanwhile when the survey's record differs from the record that the person who saves last read or wrote (UC-35 E5, `reads.py`). |
| FR8-2 | Links of a survey and a deployment | A record carries only the links that its act adds and removes: `added_deployments` and `removed_deployments` in a survey's, `added_surveys` and `removed_surveys` in a deployment's. A visit that another computer records before a survey's change arrives therefore leaves that change in place, and each deployment keeps its other surveys ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR8-3 | Contributors | A change of the contributors writes each earlier contributor's record with its `removed_at`, a record of removal ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)), and creates one contributor per entry. The row stays, so a late `ContributorForCoordinators` record never brings a removed contributor back. |
| FR8-4 | Trap-nights of UC-35 E3 | The warning compares, before and after the whole save, the nights inside the survey's period of its deployments that are not deleted, without the nights of a period without work ([D-792](../decisions.md#phase-2-requirements-september-to-november-2026)). Nights worked without data, nights «hora no recuperable» and media in «Papelera» wait for the effort task of UC-22. |
| FR8-5 | Expert | The service reads no roles. An expert changes only the design ([D-606](../decisions.md#phase-2-requirements-september-to-november-2026)), which moves no night, so the warning never reaches an expert. |
| FR8-6 | Restore | `rules.name_after_fixes` gives the name. The survey keeps in `last_restore` its deletion time, its earlier name, the record that the restore superseded and a SHA-256 of its deployments ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR8-7 | Undo of a restore | The undo is refused when a change of the survey followed the restore or when the digest of its deployments changed ([D-711](../decisions.md#phase-2-requirements-september-to-november-2026)). An exported package must block it too (UC-35 V2.4); Publication records no export yet, so the task that records exports adds that test. |

The survey changes added `record`, `superseded_record` and `last_restore` to the survey table and `removed_at` to the contributor table, so the update rebuilds the register's file (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The record types stay at version 1, because no release has written records yet.

### How the survey queries read the register

The ten survey queries of UC-35 and `get_close_recorded_name` of UC-12 E6 read the register's own file and change nothing ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `get_survey` and `get_survey_by_name` note the survey's current record, so a change saved after them meets the check of UC-35 E5 (FR8-1). The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| FRQ5-1 | Two views | `RegisterPorts` gains `people`, the roles and display names that PeopleView reads, and `answers`, the species that a survey's Final fields name ([D-1038](../decisions.md#technology-of-the-modules)). `SurveySpecies` serves `answers`: it passes `AnswerView` the sequences that `MediaView` finds in the survey's deployments and period ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| FRQ5-2 | What a role sees | The widest role wins: a coordinator sees the exact area and every contributor; an expert or a specialist sees the generalised area and the deployments; anyone else sees neither ([D-607](../decisions.md#phase-2-requirements-september-to-november-2026), [D-672](../decisions.md#phase-2-requirements-september-to-november-2026), [D-791](../decisions.md#phase-2-requirements-september-to-november-2026), [D-675](../decisions.md#phase-2-requirements-september-to-november-2026)). Only a coordinator sees a person typed by hand ([D-928](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FRQ5-3 | Area's form | The conceptual model defines the area as the smallest rectangle that holds the stations (C4.area), and `SurveyArea` carries it as two corners, south-west then north-east. Its precision is in kilometres: 0 when exact, 1 when generalised, and 11 when a protected station, shown at one decimal of a degree, is among them ([D-949](../decisions.md#privacy-and-storage)). |
| FRQ5-4 | Close names | Without case and with spaces folded, one edit makes a name close, or two edits past eight characters, and a swap of two neighbouring letters counts as one edit. The closest name wins, and a model is compared with every recorded model, since the operation receives no make ([D-623](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FRQ5-5 | Restored name | A taken name gets the proposal «Piloto 2024 (restaurada)», then «(restaurada 2)» ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FRQ5-6 | Deployments to add | The list leaves out deleted deployments and those of the survey, and narrows by survey, camera, state, a period the deployment stands in, and the purposes marked on its visits ([D-655](../decisions.md#phase-2-requirements-september-to-november-2026)). Each deployment shows its nights inside the survey's period ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FRQ5-7 | Order | Surveys list by name, deleted surveys from the latest deletion, deployments by code and contributors by name. |
| FRQ5-8 | Undo preview | The preview gives keys that the window words, such as `name_returns:Piloto 2024` or `deployment_added:<code>` ([D-711](../decisions.md#phase-2-requirements-september-to-november-2026)). The restore keeps a digest of its deployments only, so the blocker names one deployment added or removed since, and several show as `deployments_changed` ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FRQ5-9 | Member of a contributor | `get_survey` and `get_survey_by_name` give only a coordinator the member behind each account, so a change of the contributors can keep that account (the arbiter's ruling of 15 December 2026 under [D-1114](../decisions.md#how-the-coding-runs), reopenable; [D-928](../decisions.md#phase-2-requirements-september-to-november-2026)). A person's name typed by hand on another computer shows to nobody on this computer until the contributor's record for coordinators arrives, so a change of the contributors saved before then removes that name (FR8-3). |

### How the deployment queries read the register

The fifteen deployment queries of UC-13 read the register's own file and change nothing ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `get_deployment` notes the deployment's current record, so a change saved after it meets the check of UC-13 E7 (FR5-2). The pure rules sit in `deployment_views.py`. The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| FRQ3-1 | Annotation's counts | `RegisterPorts` gains `work`: a deployment's sequences by state, its answers and the open batches that hold its sequences, which `AnnotationWork` reads through `SequenceView`, `AnswerView` and `BatchView` ([D-1038](../decisions.md#technology-of-the-modules)). The three kernel methods keep their skeleton body, so in the composed core `get_deployment`, `get_active_deployment`, `get_restore_outcome` and `get_deployment_deletion_warning` answer 501 until a task builds them; the tests plug a fake behind the port. |
| FRQ3-2 | Photos and videos | `MediaView` counts a deployment's photos and its videos apart, whole and inside a period: the class diagram gives the check of a period one count of media, while its result has two figures. Every medium counts whatever the state of its file, because a file in the recycle bin or erased keeps its record ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026)), and a period runs from its start up to its end and leaves the end out ([D-667](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FRQ3-3 | Empty forms | A deployment without recorded camera settings shows a delay of zero and an empty capture setting. One that lacks any of the four measures shows no detection geometry, since the result types have no half-filled form. |
| FRQ3-4 | Nights counted | The register derives a deployment's trap-nights at every read, and the list and the detail count them alike: the nights of its stay, less its periods without work ([D-648](../decisions.md#phase-2-requirements-september-to-november-2026)), the periods of its lost or unreadable cards and the period of a card gone with a lost camera ([D-668](../decisions.md#phase-2-requirements-september-to-november-2026)). The nights marked «hora no recuperable» wait, since no view gives the register the spans of unrecoverable time (QFR4-16). |
| FRQ3-5 | Card gone with a camera | A camera that is lost, stolen or not found at a visit, the three events that ask for a last date verified working ([D-910](../decisions.md#phase-2-requirements-september-to-november-2026)), takes its card with it. The nights from the last visit that took a card out, or from the placement, to the deployment's end are worked without data ([D-668](../decisions.md#phase-2-requirements-september-to-november-2026), UC-13 V2); no record marks that card, so the register derives the period when it reads, and a card taken out on the last day leaves none. |
| FRQ3-6 | What a role sees | A coordinator reads the exact place, the habitat, who set the camera up and the answers that the team typed; every role reads each visit's standard fields. An expert or a specialist reads the code, the generalised position, at about 11 km for a protected station, and the height band, and any other member the code only ([D-672](../decisions.md#phase-2-requirements-september-to-november-2026), [D-675](../decisions.md#phase-2-requirements-september-to-november-2026), [D-354](../decisions.md#privacy-and-storage), [D-949](../decisions.md#privacy-and-storage)). |
| FRQ3-7 | Order | Deployments list by start and then by code, deleted deployments from the latest deletion back, and a station's other deployments by start. A deployment's visits come in the order of time, its surveys by name and the team's answers by question and then text; the surveys of a period check come by name and the open batches of a deletion by code. |
| FRQ3-8 | Reopen offer | The offer stands while the deployment holds no media, replaced another camera's deployment at its station on the same day, and that camera has had no event since the swap and stands in no other deployment ([D-670](../decisions.md#phase-2-requirements-september-to-november-2026)). A camera that went out again records no event, so the check reads its Active deployment. |
| FRQ3-9 | Restore outcome | `BlockReason` names one act, the period without work, so every record made after the restore shows as that act ([D-711](../decisions.md#phase-2-requirements-september-to-november-2026)). A deployment that no restore stands behind has nothing to undo, and one that is not deleted has no restore conflict. |
| FRQ3-10 | Scenarios that wait | V1, V5, V7 and V12 name `get_effort_report` or `get_camera_operation_matrix`, which are skeletons. main-retrieve waits for the nights marked «hora no recuperable» (FRQ3-4), and main-update runs up to the import of its last card, which waits for Media's card import and for the reaction that moves a period without work to that card's last photo. |
| FRQ3-11 | Group | A deployment's group is the chain of its links in the order of time, and the nights between two deployments run from the day one ended to the day the next starts, none after a deployment that is still open ([D-198](../decisions.md#phase-2-requirements-september-to-november-2026), UC-13 V1.4). The group's recording nights add the nights of each deployment. |
| FRQ3-12 | Proposed previous | `get_proposed_previous_deployment` names the deployment just recorded at the camera, station and start, so it raises `UnknownIdentifierError`, which the local API answers with 404, when none starts then; the contract has no precondition for it. The proposal follows `rules.proposed_previous` (FR5-8). |
| FRQ3-13 | Period check | `get_period_without_work_check` reads the typed days as the contract gives them, whatever their fit: it names the camera's other deployment that the days overlap, even one that starts after this deployment ends, and counts the deployment's photos, its videos and the nights inside the days. A period that covers no night holds no instant, so it names no deployment and counts nothing, yet it still reports `outside_deployment` from its days alone. |
| FRQ3-14 | Ends for a restore | The camera's conflict proposes the end where the blocking deployment starts and, when none gives one, the last millisecond of the day before the camera's last event, so the retrieval that the restore records stays earlier than that event and the camera keeps its state ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026)). When that event falls on the deployment's first day or before, no end resolves the conflict and the fix stays empty. |
| FRQ3-15 | Kept visit | A visit that the coordinator kept after its entry left Epicollect shows `no_longer_in_epicollect` from its entry's mark, to every role ([D-678](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FRQ3-16 | Annotation's state counts | The contract takes `sequence_counts` from the annotation state of BC1, yet the composed core builds `SequenceView` over Media's file. The task that builds `state_counts` reads Annotation's file, or changes that wiring. |
| FRQ3-17 | Station's deployments | The `station_deployments` of the proposal leave out the deployment just recorded, which cannot precede itself, and the deleted deployments. |

## How other modules' records protect stations and archive deployments

`reactions.py` holds one reaction per record type of another module that changes a fact of the register. Each reaction reads the keys it needs from the record's body, keeps them in a table of its own and derives the fact again ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following table lists the reactions:

| Record | Reaction | Decision |
|---|---|---|
| `Answer`, `Proposal` | A station counts as protected (`Station.protected_since`) from the first answer or model guess that names a sensitive species in a sequence of its deployments, while those deployments stand there (FR9-6). No contract writes a `Proposal` yet (FR9-2). | [D-949](../decisions.md#privacy-and-storage) |
| `CardMedium` | A moved medium carries its sighting to the target station from the moment of the move, and both deployments derive their state again (UC-14 V3.2). | [D-949](../decisions.md#privacy-and-storage), [D-913](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `VerifiedCopy`, `BackupPlace` | An Ingested deployment becomes Archived while every file of it has a verified copy on a place not recorded lost, and returns to Ingested when one lacks it. | [D-863](../decisions.md#phase-2-requirements-september-to-november-2026), [D-913](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `Card`, `CardFailure` | `worked_without_data(deployment)` lists each lost or unreadable card's period with its nights, which the effort leaves out. A `Card` also links the card to the visit that took it out (FR2-6). | [D-668](../decisions.md#phase-2-requirements-september-to-november-2026), [D-679](../decisions.md#phase-2-requirements-september-to-november-2026) |

The following points go beyond the design:

| ID | Point | Rule in the code |
|---|---|---|
| FR9-1 | Facts kept from records | The register keeps a medium's placements, the sensitive sightings, the copies, the lost places and the cards in six tables of its own file: `medium_placement`, `sensitive_sighting`, `medium_copy`, `lost_backup_place`, `card_place` and `failed_card`. A replay of this module alone rebuilds them, whatever state Media's or Annotation's file is in, and their addition made the update rebuild the register's file (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| FR9-2 | Record of a model's guess | The design names no record that carries a model's guess per sequence, so listening to `Proposal` is this task's choice. The task that writes the inference results must write that type with `sequence` and `names_sensitive_species` (0 or 1). |
| FR9-3 | Order of records | Each row keeps the earliest or the latest record by trusted time, then by record identifier ([D-371](../decisions.md#records-and-trust)), so any order of arrival leaves the same rows. A place recorded lost stays lost. |
| FR9-4 | Which media a backup must hold | A backup must hold every medium whose latest placement is in the deployment, except an erased or lost file. A deployment with no such medium stays Ingested, and an Active or Ended one keeps its state. |
| FR9-5 | Derived columns win | After a `Deployment` or `Station` record, the handler derives the state and the protection again, so an author's older view never overwrites them. A `Deployment` record derives the protection of the station it names and of the one its row named before. |
| FR9-6 | Sightings after moves and corrections | A medium carries a sighting from the sequence it sat in when the answer or guess was made, so a medium moved before the answer protects only its new station. A correction says the deployment never stood at the station it replaces, so the deployment's sightings protect the new station from their own moments and leave the old station to its other deployments. |
| FR9-7 | Keys the readers set | An `Answer` carries `names_sensitive_species` (0 or 1), since Annotation owns the sensitive list. A `BackupPlace` of `record_backup_place_lost` carries `act` and `backup_place`, the keys that the shell reads too. |

## How a deployment comes from chosen entries and an imported card

`register_deployment_from_entries` reads the chosen entries through `EpicollectPort.read_chosen_entries`, and `entries.build_deployment` turns them into one deployment by the rules of [D-652](../decisions.md#phase-2-requirements-september-to-november-2026). The service then creates the camera if PACHA lacks it, the deployment, one visit and one entry per entry, a period without work per visit that found the camera off, and the retrieval's event. The handler of Media's `Card` record, `reactions.CardTakenOut`, keeps the card's place, which a lost or unreadable card marks ([D-668](../decisions.md#phase-2-requirements-september-to-november-2026)), and links the card to the visit that took it out ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| FR2-1 | Entry identifier | An entry keeps Epicollect's identifier as its own, so the window names an entry before PACHA registers it. Two computers that register one entry therefore make one row, and UC-13 E11 finds it. |
| FR2-2 | One deployment | A placement after another visit or a visit after the retrieval is a doubt of the import's preview ([D-652](../decisions.md#phase-2-requirements-september-to-november-2026), UC-13 E14), so the build raises ValueError and fixes nothing. Entries of two cameras, a swap or a relocation fall outside this command, whose contract writes one deployment and only retrieval events (postconditions Q8 and Q31 to Q36). |
| FR2-3 | Offset | A typed time takes the offset of the live deployment that starts last, since the rows keep no author of the answer that UC-13 V9.1 reads. With no deployment in the register, the offset is UTC. |
| FR2-4 | Periods and failures | A period without work starts at the last moment the camera worked: the placement, an earlier visit that found it working ([D-666](../decisions.md#phase-2-requirements-september-to-november-2026)) or an earlier revision that found it off and restarted it ([D-648](../decisions.md#phase-2-requirements-september-to-november-2026)). Visits typed by hand in their order follow the same rule, so no two periods overlap ([I-09](../domain-model/field-register.md#rules)), and an entry that leaves «Encendida» empty fails no retrieval. |
| FR2-5 | Entries for coordinators | An entry's typed station name, GPS reading and altitude stay with the coordinators ([D-874](../decisions.md#phase-2-requirements-september-to-november-2026)), and the class diagram makes the name mandatory. The entry's record therefore travels whole as `EpicollectEntryForCoordinators`, with no shared record (`records.ONLY_FOR_COORDINATORS`). |
| FR2-6 | Ingested | `records.derive_ingested` makes an Ended deployment Ingested while its retrieval names its card, and Ended again when the card moves ([D-679](../decisions.md#phase-2-requirements-september-to-november-2026)); the backups then decide Archived (FR9-4). The rule runs after each `Visit`, `Deployment` and `Card` record, so a record that arrives after the card keeps the state that the card gives, and a deployment whose retrieval has not arrived keeps the state of its own record. |
| FR2-7 | Swap and relocation | A card taken out at a swap or a relocation leaves its deployment Ended, since [D-679](../decisions.md#phase-2-requirements-september-to-november-2026) names only the retrieval. |
| FR2-8 | No placement | Entries whose first visit is no placement raise ValueError, since such a deployment starts at its card's first photo or on a date the coordinator gives ([D-652](../decisions.md#phase-2-requirements-september-to-november-2026), rule 3; UC-13 E14), and the command receives neither. The planner may reopen this point by giving the command that date or the card. |
| FR2-9 | One record per object | The command writes one record of the deployment, already Ended by its retrieval. The records of one act share a file and a millisecond, so their identifiers order them on another computer ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and a second record could leave the deployment Active there. |
| FR2-10 | Card before its visit | A `Card` record that arrives before the `Visit` record it names links nothing, so its deployment stays Ended. The import keeps the other order, because Media records a card only at a visit that the importing computer already holds (P2 of `import_card`). |

Media's records carry neither the camera details that the coordinator confirms nor the visit of an arrival photo, so the register records neither yet (UC-12 V6, UC-14 E19.3).

## How an Epicollect project connects and its imports are confirmed

`connect_epicollect_project` checks the client app through `EpicollectPort.check_access`, keeps the secret in `SecretStore` and `CoordinatorsFolder`, and records an `EpicollectConnection` without the secret ([D-677](../decisions.md#phase-2-requirements-september-to-november-2026)). `replace_epicollect_client_app` and `disconnect_epicollect_project` change the same connection, and the imported deployments stay. `save_form_mapping` replaces the organisation's `MappedQuestion` lines whole. `confirm_import` plans the period's entries with `import_doubts.walk_import`, as the preview does, and records each confirmed deployment with its visits, entries, purposes, carcasses, kept answers and control photos, and the cameras and stations that are new ([D-647](../decisions.md#phase-2-requirements-september-to-november-2026), [D-649](../decisions.md#phase-2-requirements-september-to-november-2026), [D-650](../decisions.md#phase-2-requirements-september-to-november-2026)). `confirm_visit_changes` applies the answers she took from the form and those she corrected, deletes the visits she deleted and rebuilds the dates of the deployments they touch. The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| FR7-1 | Plan identifiers | A planned deployment's identifier is a UUID named by its entries' Epicollect identifiers, and a doubt's by its kind and deployment. The preview, `list_import_doubts` and the confirmation plan with `import_doubts.walk_import`, so all name them alike. A confirmed deployment that the walk does not build breaks P2, and the command records nothing. |
| FR7-2 | What the plan leaves out | `imports.plan_import` leaves out the entries that no placement opens, swaps and relocations, so the walk builds those deployments with their doubts ([D-652](../decisions.md#phase-2-requirements-september-to-november-2026)). `confirm_import` records them, except the swaps, which wait for task FR-NAMED (FRC-3). |
| FR7-3 | Missing retrieval | A placement that meets an open deployment of its camera, planned or recorded, gives that deployment a missing-retrieval doubt. Her end date ends the deployment as Ended with no cause, and without a date an accepted fix ends a recorded deployment at its last medium with a confirmed time ([D-664](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR7-4 | Mapping meanings | The class diagram gives `QuestionMeaning` no fields, so a mapped question's meaning takes the values of `VisitAnswerKind`. A mapping without the action, its date and time, and the camera raises `InvalidInputError`, which the local API answers with 422 at `matches`. |
| FR7-5 | Reconnecting | A disconnected connection keeps its row as history, and only a Connected one counts as the organisation's connection, so the organisation may connect again. |
| FR7-6 | Answers she takes from the form | An answer from Epicollect is read again through `read_chosen_entries` and placed by the saved mapping; a question that no line maps changes its kept answer, and her own answer leaves PACHA's value. A camera answer moves the visit (FR7-12), and a station or card answer is refused, since the contract records no such move. |
| FR7-7 | Rebuilt dates | A rebuilt deployment runs from its remaining placement, or its old start, to its last visit that takes the camera out, which gives its cause and ending event, or else to her end date. Without either, a deployment whose own visit gave its end runs on as Active, and one whose end no visit of its own gave, such as a theft's or an imported move's, keeps that end. |
| FR7-8 | Records for coordinators only | An `EpicollectEntryForCoordinators` record writes every column of an existing row, since no shared record writes the others. A changed entry therefore reaches every coordinator. |
| FR7-9 | Secrets on other computers | The command changes this computer's secure store and the coordinators' folder. Another coordinator's computer takes the folder's app at its next read of the project, and drops an app that the folder no longer keeps (FREPI-2). |
| FR7-10 | Older seasons and overlaps | A deployment imported before its camera's running deployment leaves that one running for the camera's later placements, and the running placement gives the imported deployment a missing-retrieval doubt while it stays open (UC-13 E14.1). PACHA refuses a resolution that gives no end, and a deployment that would overlap another deployment of its camera that is not deleted (I-06), such as a season retrieved after the running placement. |
| FR7-11 | Events of a retyped visit | The contract of `confirm_visit_changes` records no camera event, so a visit retyped as a retrieval, a swap or a relocation gains no event and starts nothing. A retrieval retyped as a revision keeps its event, a moved retrieval ends its new deployment without one, and a moved visit's period without work stays in the deployment it left, as do the photos of its card, since Media reacts to no `Visit` record; the planner decides these gaps ([D-1114](../decisions.md#how-the-coding-runs)). |
| FR7-12 | Corrections and moves | `VisitChanges.visit_corrections` carries the coordinator's corrections, which the V14 and V16 operations preview and record, and the visit keeps who confirmed its last change and when ([D-656](../decisions.md#phase-2-requirements-september-to-november-2026), [D-647](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1114](../decisions.md#how-the-coding-runs)). A visit whose camera changes joins the new camera's deployment at its station that holds its moment, or, with the `VisitWithoutDeployment` fix accepted, the new camera's open deployment that began earlier; without either, PACHA refuses the move ([D-652](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR7-13 | Imported moves | While its visit is a relocation, an imported move keeps that visit in the deployment that it starts, which the visit neither ends nor reopens (FRC-1); retyped as a retrieval or a swap, the visit ends it ([D-649](../decisions.md#phase-2-requirements-september-to-november-2026)). A new time of the visit leaves the end of the cut deployment as it is, and the planner decides how that end should follow ([D-1114](../decisions.md#how-the-coding-runs)). |
| FR7-14 | Corrected dates | Apart from the overlaps of FR7-16, PACHA checks no date that she corrects, so a placement moved past its deployment's end leaves a start later than that end. The contract names no exception, and the planner decides whether `DatesConflict` applies ([D-1114](../decisions.md#how-the-coding-runs)). |
| FR7-15 | New times of moves | A deployment that a visit started begins at the new time that she corrects or accepts for that visit, so both deployments of a move typed by hand follow it ([D-649](../decisions.md#phase-2-requirements-september-to-november-2026), [D-613](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR7-16 | Overlaps of new dates | PACHA refuses new dates that would leave one camera in two deployments at once (I-06, [D-198](../decisions.md#phase-2-requirements-september-to-november-2026)), such as a retrieval moved past the camera's next placement. Only the deployment that started first, and still does, may stay open beside the other, because its missing-retrieval doubt asks her for its end ([D-652](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FRC-1 | Moves | The deployment that a move cuts, recorded or confirmed, ends at the visit with the cause Relocated and no camera event, as `add_visit_by_hand` ends it ([D-649](../decisions.md#phase-2-requirements-september-to-november-2026)). The relocation's visit stays in the deployment that it starts, as the preview shows it, and that deployment names it as its starting visit. A move within 30 m, or one whose fix she refuses, keeps the station of the deployment it cuts. An accepted move that types the cut deployment's place again, such as ST41 typed 31 m away, stands at a new station of its own, and any other accepted move stands at its grouping's station. |
| FRC-2 | New stations | A new station takes the typed name as its code, numbered «-2», «-3» when a station holds that code, as I-81 numbers deployment codes. A placement typed ST41 about 5 km from the listed ST41 therefore adds ST41-2 when she accepts the fix. One typed name gives one new station, so a move to ST43 and another camera's placement at ST43 share it (Q8 and Q9 of `confirm_import`). An accepted move joins another listed station whose reach holds its point (UC-13 V9.2). |
| FRC-3 | Refused resolutions | The command raises ValueError and records nothing for a doubt without a resolution (P3). It does the same for a swap, a camera at two places, an entry without a camera label or a resolution that names a camera, which task FR-NAMED records ([D-1114](../decisions.md#how-the-coding-runs)). A deployment without its placement, and a visit away from its deployment, are recorded only with their fix, because the resolution carries no start and no camera. An `UnrecoverableTimes` doubt needs only its resolution, since the effort reads those nights from Media ([D-981](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FRC-4 | Continued deployments | Visits that continue a recorded deployment join it, and a retrieval among them ends it with its event. The preview and the command count a continued visit's last working moment from the deployment's own visits and confirmed media, as `add_visit_by_hand` counts it. |
| FRC-5 | Periods read again | A period read again holds the registered entries of a camera's recorded deployment, which the walk builds as a run of their own and the preview leaves out (UC-13 V9.1). A move that cuts that run names the recorded deployment, so the command ends it at the visit ([D-649](../decisions.md#phase-2-requirements-september-to-november-2026)). An entry whose visit she deleted stays registered, so the preview never offers it again, and it names no deployment (UC-13 V16.5). |
| FRC-6 | Deployments that mix registered and new entries | A deployment of the walk that holds registered and new entries, such as a retrieval read with its registered placement, raises `EntryAlreadyRegistered` (X1, UC-13 E11). The planner decides whether such visits should continue the recorded deployment instead ([D-1114](../decisions.md#how-the-coding-runs)). |

## How the import screen reads a card's visit and a station's entries

Four queries answer the import screen of UC-14 and change nothing. `get_card_visit` gives the visit that holds a card, `get_deployment_status` the deployment as another computer may have left it (E17), and `list_card_entries` and `list_unregistered_entries` the Epicollect entries of a station that the coordinator may register (V9, V11). The pure rules sit in `entries.py`. The Epicollect port returns every entry of the station for a photo, and at least the period's entries for a period, so the service alone picks the result. The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| QFR-1 | Card's visit | The visit holds the card once Media's `Card` record names it (FR2-6), so `get_card_visit` answers after the import ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `shared_kernel.records.card_named` derives the card's identifier by Media's rule for a folder's name (MR9 in [media.md](media.md)) for both modules, and a card that no visit holds breaks P2 (QFR-7). |
| QFR-2 | Visit's method | `Visit.card_visit` takes the deployment and its station, because the visit keeps only its deployment's identifier. The class diagram gives the method no parameters. |
| QFR-3 | Deployment around a photo | `entries_around` splits each camera's entries at each placement and after each retrieval, swap or relocation, and proposes the deployment of the station's first visit after the first photo that took a card out ([D-653](../decisions.md#phase-2-requirements-september-to-november-2026), [D-664](../decisions.md#phase-2-requirements-september-to-november-2026), [D-683](../decisions.md#phase-2-requirements-september-to-november-2026)). A camera competes only when its deployment began by that visit, so two cameras at once propose one deployment each, and the coordinator removes the wrong one (UC-14 V11.2). |
| QFR-4 | Entry offer's moment | An entry offer, one line of the list from which the coordinator picks entries (`EntryOffer`), shows the moment that registering its entry would record, with the offset of FR2-3. `_offers_of` takes the entries themselves, since the identifiers that the design passes carry no action, time or label. |
| QFR-5 | Period's days | `list_unregistered_entries` asks the port for the period's local days and keeps each entry whose local day falls inside, both end days included ([D-654](../decisions.md#phase-2-requirements-september-to-november-2026)). An entry typed on 7 May stays in a period that ends on 7 May. |
| QFR-6 | Folder's station | `get_folder_station` of Media tells whether one card folder's name matches a station by the pattern or a kept mapping (MQ21 in [media.md](media.md#what-the-import-screens-queries-decide-beyond-the-design)). The scenario of UC-14 V11 now runs through the mapping and stays pending at the deployment that the register proposes, which no merged task binds. |
| QFR-7 | Unknown identifier | A card that no visit holds, or a deployment or station that the register lacks, raises `UnknownIdentifierError`, against P2 of the four queries. The local API answers it with 404 ([architecture.md](../architecture.md#process-boundaries)), so the screen tells a card whose visits are not in PACHA yet (UC-14 V11.1) apart from a fault. |

## How the import's queries read the project and the register without changing either

Thirteen queries serve the import screens: each reads the register's file or the Epicollect project and changes neither ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `get_import_preview` and `list_import_doubts` build every deployment that the entries describe with `import_doubts.walk_import`. `confirm_import` plans with the same walk, so it records each deployment as the preview shows it (QFR4-15). `list_deployment_rebuilds` rebuilds dates as `confirm_visit_changes` does, without writing. The pure rules sit in `import_views.py` and `import_doubts.py`. The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| QFR4-1 | Last read | `EpicollectPort.read_state` gives the last read and the latest failure, since a read is a query and the register's file cannot note it. `EpicollectProject` keeps both in memory from the core's start (FREPI-11). |
| QFR4-2 | Station limits | UC-13 V9.2 joins an entry to the station of its typed name within 100 m, or to the nearest station within 30 m whatever the name, and otherwise proposes a new station, with a `NewStationFarFromName` doubt when the name matched ([D-620](../decisions.md#phase-2-requirements-september-to-november-2026)). Both limits are settings of the organisation in Synchronisation and membership, and no view gives them to the register yet, so the preview applies their defaults, `import_views.STATION_JOIN_DEFAULTS`. |
| QFR4-3 | Cards | An entry carries no answer on its cards, so the preview groups none. `get_form_lists` groups the `MemoryCard` identifiers by `card_key`, which sets aside case, spaces, hyphens, underscores and leading zeros, and each card keeps its shortest spelling ([D-657](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QFR4-4 | What the preview offers | A deployment whose entries the register holds already is left out (UC-13 V6.1), and one that mixes held and new entries stays, so `confirm_import` refuses it (E11). A camera's first visits of a period that follow its recorded Active deployment show under that deployment's identifier, start and station. |
| QFR4-5 | Changed answers | For an entry whose upload comes after the one registered, each of the visit's six compared answers is read as imported, as the visit holds it and as Epicollect holds it now ([D-656](../decisions.md#phase-2-requirements-september-to-november-2026)). A visit is listed when Epicollect changed one, with a row for each answer that Epicollect changed (`epicollect_answer`) or she corrected (`coordinator_answer`). |
| QFR4-6 | Refused imports | The preview raises ValueError for a file that is no export (P3) and for a missing action, time or camera (P4), so the import reads nothing ([D-676](../decisions.md#privacy-and-storage)). A new question does not stop it. |
| QFR4-7 | Renamed question | An unmapped question at the position of a missing mapped one is Renamed; the position is the number that starts an export's column title, such as «14_». |
| QFR4-8 | Erasure preview | `get_register_erasure_preview` counts the kept answers, the answers to unmapped questions that a visit keeps as written, such as a typed note. It counts those outside the bin, where a removed note waits 30 days before PACHA erases it, which are the ones that `answer_register_notes_line` would send there (UC-51 V6). |
| QFR4-9 | Card labels | The register keeps a card's identifier and no label, so `card_to_move` and a rebuild's `cards` give the identifier ([D-678](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QFR4-10 | Station groupings | The names that join one station form one grouping, a name that matches no station forms one, and each placement far from the station of its name forms its own with its own doubt, since another placement of that name may still join. `confirm_import` stands each deployment where the walk places it. Her correction of a typed name applies to every deployment of that name without a far point's doubt, and her resolution decides the far one: accepted, it adds a station at its point; refused, it joins the listed station of the name (FRC-2). |
| QFR4-11 | Imported answers | The entry's row keeps each compared answer as the last confirmed import read it: `confirm_import` writes them, and `confirm_visit_changes` replaces them for every visit that a choice names, accepted or refused ([D-647](../decisions.md#phase-2-requirements-september-to-november-2026)). An entry's record of the first version takes the answers that the registering act gave the visit, whichever of the two records arrives first ([D-1093](../decisions.md#design-points-fixed-before-the-code)). |
| QFR4-12 | E8's saved mapping | The step «PACHA saves the new mapping» of UC-13 E8 reads the connected form through `list_form_questions`, while E8's Given leaves the project out of reach. The scenario pends at that step until the step's row in the protected table `tests/acceptance/steps/field_register/uc_13_manage_deployments.json` names the operations of E8, a change that waits for the project lead ([D-1114](../decisions.md#how-the-coding-runs)). |
| QFR4-13 | Doubts of E14.1 | Each relocation, swap, visit away from its deployment's station and visit that no placement opens gets the doubt and fix that UC-13 E14.1 gives its case ([D-652](../decisions.md#phase-2-requirements-september-to-november-2026)). A move within 30 m stays at its station without a doubt, and a move whose distance a missing GPS reading hides gets the doubt. `confirm_import` records each case as FRC-1 to FRC-6 say. |
| QFR4-14 | Swaps | `Entry` carries no camera brought, since the Epicollect port reads no such answer yet, so every swap ends its deployment with a `SwapWithoutCameraBrought` doubt. The deployment of the arriving camera waits for her to name it (UC-13 E14.1). |
| QFR4-15 | What `confirm_import` records | `confirm_import` records every deployment of the walk that she confirms: the deployment that a move cuts ends at the move, the one that it starts begins there, and the visits that continue a recorded deployment join it (QFR4-4, FR7-2, FRC-1, FRC-4, [D-652](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QFR4-16 | Unrecoverable times | An `UnrecoverableTimes` doubt needs the confirmed times of the deployment's media, which Media holds and no view gives the register, so the preview lists none. UC-13 E14 waits for that view too. |
| QFR4-17 | Offset of typed times | The entry keeps the offset that placed its typed times when it was registered, so a move to a deployment with another offset is no change of time ([D-647](../decisions.md#phase-2-requirements-september-to-november-2026)). A time that she accepts takes the same offset, even after she corrects a deployment's offset. |

## How the register reads Epicollect5

`EpicollectProject` serves `EpicollectPort` over Epicollect5's interface and only reads; PACHA never writes to the project ([D-363](../decisions.md#phase-2-requirements-september-to-november-2026)). The adapter has two parts, so the waits stay apart from the mapping ([D-1066](../decisions.md#rules-of-the-code), C15):

- `EpicollectServer` signs in with the client app, reuses the access token and keeps to Epicollect5's published limits ([D-634](../decisions.md#phase-2-requirements-september-to-november-2026)). `requests` makes the calls ([D-1051](../decisions.md#technology-of-the-modules)).
- `epicollect_replies` maps a reply or an export file's row into an `Entry` through the saved mapping, and reads the form's questions.

`OwnFileReads` gives the adapter the connected project, the saved mapping, the stations and the cameras' labels from the register's file. `CurrentClientApp` picks the client app that the adapter signs in with. `CoordinatorFiles` of Synchronisation serves the folder's files over the cloud store. `adapters.ADAPTERS` lists the register's adapters. The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| FREPI-1 | Where the client app lives | The secure store and the coordinators' folder each keep the client ID with its secret; the connection's record keeps neither ([D-677](../decisions.md#phase-2-requirements-september-to-november-2026)). The folder keeps the app as the plain file `epicollect-client-app.json`, never as a record, because a replaced secret must leave the folder at once (UC-13 V13.2). |
| FREPI-2 | The current app on each computer | The folder holds the current app, and a computer whose store keeps another app or none takes it at its next read. A folder without an app empties the store, and while the folder cannot be reached, the store's own app serves. |
| FREPI-3 | Answers without a field of `Entry` | The first and last photo dates and the cards taken out and put in stay as written beside the free text, since the card's import fills `Visit.photoDates` and links each card to its visit (associations A56 and A57 of the conceptual model). The camera that a swap brings stays as written until task FR-NAMED gives `Entry` its field and fills it here; no meaning maps the team's names, so they stay as written too ([D-1114](../decisions.md#how-the-coding-runs)). |
| FREPI-4 | Actions and unreadable entries | An action reads from the word that starts its answer, by a table of Spanish and English words such as «Colocación» and «Retrieval». An entry without an identifier, a creation time, a camera or a readable action is left out of the read, since no deployment can hold it. |
| FREPI-5 | Question keys | Epicollect5 names an answer by the question's position and its plain ASCII words, cut at 20 characters, such as «14_Observaciones». The adapter reads the first form's questions and leaves readme inputs out; a group or a branch is not read. |
| FREPI-6 | Private values of an import | `FolderClientApp.keep_private_values` writes nothing, because the act's records for coordinators already carry the four values to the folder (FR1-7, FR2-5, FR6-9). `confirm_import` therefore answers through the core, as the planner decided ([D-1114](../decisions.md#how-the-coding-runs)). |
| FREPI-7 | One read of the whole project | Each read takes every entry of the project, 500 a request, and serves the next reads for a minute; a period keeps the entries that the phone created on its days, in UTC. The import then shows only what is new or changed, as the preview does ([D-647](../decisions.md#phase-2-requirements-september-to-november-2026)), so no task reads only the entries changed since the last read ([D-1114](../decisions.md#how-the-coding-runs)). |
| FREPI-8 | Limits and waits | A sixth read within a minute waits for the first to age, while an eleventh sign-in within an hour fails at once as `Unreachable`, since an hour's wait would hold the core. A reached limit waits as long as Epicollect5 asks, at most 60 s and three times, and 60 s when the answer gives no wait in seconds. |
| FREPI-9 | Failures through the local API | A refused or unreachable Epicollect5 raises `EpicollectAccessError`, which answers 503 with `EpicollectUnavailable` (B1 of `connect_epicollect_project`, `replace_epicollect_client_app` and `get_import_preview`; [UC-13](../use-cases/UC-13.md) E9). `get_epicollect_connection` then gives the read's failure, `AccessRefused` or `Unreachable`, and a failure of the coordinators' folder answers 503 with `CloudStoreUnavailable`. |
| FREPI-10 | Dates | A date reads by its question's format: day, month and year in any of Epicollect5's three orders, or ISO form. A file names no format, so its dates read day first. |
| FREPI-11 | Time of the last read | The adapter notes the computer's clock, since the time only tells the coordinator when PACHA last read the project and decides nothing. The time lives in memory, so after a restart `get_epicollect_connection` gives no last read until a read works, a departure from [UC-13](../use-cases/UC-13.md) E9.1 that the planner decides ([D-1114](../decisions.md#how-the-coding-runs)). |
| FREPI-12 | Retries | A fault of the server or a server that does not answer gets three tries, 2 s and 4 s apart. A fault that lasts, or a reply that PACHA cannot read, ends the read as `Unreachable`, never as `AccessRefused`. |
| FREPI-13 | The access token | A token serves until a minute before its end. A refused token leads to one new sign-in, which tells a token that ended early from a refused app. |
| FREPI-14 | A secure store that refuses | `KeyringClientApp` raises `SecureStoreError` at each refusal of keyring, as on a computer whose keyring has no backend; the local API answers it with 503 and `SecureStoreUnavailable`. `connect_epicollect_project` then keeps no secret and records no connection. |
| FREPI-15 | Times without a date | A typed time without a date gives no typed moment, and the visit takes the phone's time (rule 2 of [D-652](../decisions.md#phase-2-requirements-september-to-november-2026)). |

No log line, error or reply holds the client secret or a token (QA-0); a service test scans the core's log, its replies and its data folder for both. The following steps ran against no real Epicollect5 project:

- A sign-in with a real client app, and the pages, dates, times, locations, checkboxes and photos of a real project's replies. The tests read an invented server and the organisation's own export file.
- Epicollect5's answer to a reached limit and to a token that ended.
- The coordinators' folder on a real storage, and the secure store of each system.

The one network test signs in with an invented client app on Epicollect5's own interface and meets its refusal, status 400, as on 27 November 2026.

## How a query travels

A query reads the module's rows and changes nothing. The following steps follow `get_deployment_status` (UC-14 E17):

1. The local API calls `get_deployment_status(member, deployment)`.
2. `FieldRegister` finds the deployment by its identifier.
3. The deployment returns its code, camera, state, whether it was deleted, and its start and end.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant F as FieldRegister
    participant D as Deployment
    API->>F: 1 get_deployment_status(member, deployment)
    F->>F: 2 find_deployment(deployment)
    F->>D: 3 status()
    F-->>API: DeploymentStatus
```

## How habitats, periods without work, distances and the notes answer are recorded

`record_habitat`, `record_period_without_work`, `record_reference_distance` and `answer_register_notes_line` follow the same path as the commands above. A period without work is the days inside a deployment when its camera did not work; the sampling effort leaves its nights out ([D-667](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table lists what the code decides where the design is silent:

| ID | Point | What the code does |
|---|---|---|
| FR6-1 | Habitat name | The shared `Habitat` record carries the number and `HabitatForCoordinators` the name, so a member's computer keeps «hábitat 2» without its name ([D-999](../decisions.md#phase-2-requirements-september-to-november-2026)). The column `habitat.name` therefore admits NULL, rule 9 of `tools/module_tables/rules.py`, and the update rebuilds the register's file (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| FR6-2 | Habitat number | A new name takes one after the highest number, and the same name finds its habitat again. Two coordinators who type a new name on two computers at once each create a habitat, both with the next number; the design names no rule that merges them. |
| FR6-3 | Days of a period | A period counts its nights as a stay does ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026)): 20 to 27 September is the 7 nights from 20 to 26 September, from the local midnight that starts the first day to the one that starts the last. The days must lie within the deployment's local days, up to today while it runs, and the period starts no earlier than the placement. |
| FR6-4 | Period without a night | A period whose last day does not follow its first covers no night. The command refuses it as PeriodWithoutWorkNotAllowed. |
| FR6-5 | Refusals | PeriodWithoutWorkNotAllowed names the live deployment of the same camera that the period meets, or says that it falls outside the deployment or meets another period of the same deployment (UC-13 E12). `ports.DeploymentMedia` counts the media inside the period, never the whole deployment's, for WarningNotConfirmed ([D-667](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FR6-6 | Reference distance | The `ReferenceDistance` record carries the medium and the distance in metres, which must be finite and above zero; Media applies it to its medium ([D-1088](../decisions.md#design-points-fixed-before-the-code)). The Field register keeps no row of it. |
| FR6-7 | Notes answer | The `RegisterNotesAnswer` record carries the answer and, for a «no», the kept answers that go to «Papelera» with the time they entered it ([D-968](../decisions.md#phase-2-requirements-september-to-november-2026)). Every computer therefore bins the same answers at one time ([D-371](../decisions.md#records-and-trust)), and `RecycleBin` erases them after the bin's days (FR6-10). |
| FR6-8 | Kept answers already out of use | A kept answer already in «Papelera» or erased keeps its state and its time, so its 30 days do not start again ([D-968](../decisions.md#phase-2-requirements-september-to-november-2026)). The record does not name it, and `RecycleBin` erases it when its first days end. |
| FR6-9 | Who reads a kept answer | A kept answer's text and recording reach coordinators only, since [UC-13](../use-cases/UC-13.md) puts the answers kept as written in the coordinators' folder (main step 2, V9). [D-650](../decisions.md#phase-2-requirements-september-to-november-2026) keeps them as written, for viewing only. |
| FR6-10 | When the bin erases | `recycle_bin.RecycleBin` erases each kept answer whose days in «Papelera» have passed by the trusted time: the row stays, marked erased, and its text goes ([D-968](../decisions.md#phase-2-requirements-september-to-november-2026)). The core runs it at each start, once the subscribers catch up, and before each call. |
| FR6-11 | Why the core runs it before each call | No record arrives when the days end, and the core stays in the system tray for days ([D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Every reader of the register's file reads within a call, so none sees a text past its days; the bin waits while the trusted clock has no time to give ([D-371](../decisions.md#records-and-trust)). |
| FR6-12 | The bin's days | The bin reads the organisation's setting `recycle_bin_days`, 30 at the start, from Synchronisation's file through `OrganisationView.recycle_bin_days` ([D-968](../decisions.md#phase-2-requirements-september-to-november-2026)). The days are periods of 24 hours in UTC from the bin's time: a note binned at 10:00 UTC on 4 November erases at 10:00 UTC on 4 December. |
| FR6-13 | Same rows on every computer | The erasure writes no record, since no person acts ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and dates each answer at the end of its days, so two computers that run it on different days write the same row. A replay of the record files brings the binned rows back, and the next run erases them with the same dates. |
| FR6-14 | Text that arrives late | The record for coordinators may arrive after the erasure and write the text back; the next run drops it, since an erased answer keeps no text ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026)). A recording keeps its fingerprint, so the part that removes an erased file from the cloud store can still find the file; no part does so yet (FR6-15). |
| FR6-15 | What the erasure leaves | The text stays in the record files and a recording's file stays in the cloud store, since the design names no part that removes either, although [D-956](../decisions.md#phase-2-requirements-september-to-november-2026) has an erased file leave the store and every computer. The backups drop the notes once Media builds its side (MB7 of [the Media design](media.md)). |

## Operations by use case

The module has 98 operations: 34 commands and 64 queries. The following table counts them by use case, and an operation that serves two use cases appears under both:

| Use case | Operations | Commands | Queries | Commands named |
|---|---|---|---|---|
| UC-12 Manage cameras | 26 | 10 | 16 | `change_retrieval_result`, `correct_register_camera_grouping`, `create_camera` and 7 more |
| UC-13 Manage deployments | 45 | 18 | 27 | `add_visit_by_hand`, `confirm_import`, `confirm_visit_changes` and 15 more |
| UC-14 Import media | 5 | 1 | 4 | `register_deployment_from_entries` |
| UC-21 Analyse observations | 1 | 0 | 1 | none |
| UC-22 Report sampling effort | 3 | 0 | 3 | none |
| UC-23 Compute detection rates | 2 | 0 | 2 | none |
| UC-35 Manage surveys | 15 | 5 | 10 | `create_survey`, `delete_survey`, `restore_survey` and 2 more |
| UC-51 Consult pending work | 2 | 1 | 1 | `answer_register_notes_line` |

Use case UC-13 holds 45 of the 98 operations, the most of any use case of the module.
