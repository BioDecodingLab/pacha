# Desktop shell design: the core holds the work lists, the window shows them

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

The Desktop shell, module BC7, keeps the background work, the queue of heavy tasks, the notices and the measurement log in the Python core. They live in its own SQLite file, so PACHA recovers from one place after a power cut ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The Electron window only shows these lists through the local API, and installation and self-update stay in Electron ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). This page holds the module's 16 design classes, its services and stores, the path of one command and one query, and its 14 operations by use case. [D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) keeps PACHA in the system tray when the window closes, so long work finishes unattended. [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) lets Models and datasets read the order of the queue through a view of the shell. [D-1097](../decisions.md#design-points-fixed-before-the-code) names the record of a new PACHA version «version record», so «release record» keeps its meaning for the export.

The window installs the version that the core downloaded and checked at the next start, and waits while an exchange runs or work is not saved ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)). The code now lists every module's long work through one kernel protocol, keeps each person's change to a task or a notice apart from the rows that records give, turns a refused record of the main journey into a notice for its author, and lists a notice for the people whom the acts of other modules concern, as the files of those modules name them. The code also lists the heavy runs of Models and datasets from their records, downloads the training pack before a run that needs it, and keeps each model's timing ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1096](../decisions.md#design-points-fixed-before-the-code)). The home now reads the work that waits for each role from the file of the module that holds it ([D-1038](../decisions.md#technology-of-the-modules)).

## Background

The following table defines each technical term this page relies on, with one example from the module:

| Term | Definition | Example |
|---|---|---|
| bounded context | A part of the domain inside which one model and its words stay consistent. | The Desktop shell is BC7, one of seven, and each is one module of the Python core ([D-1039](../decisions.md#technology-of-the-modules)). |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | `TaskView` lets Models and datasets read the order of the queue and never write it ([D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| background work | The long operations PACHA runs on a person's computer while she does something else, such as an import, an upload, a synchronisation, inference or training. | PACHA lists an import of one card within 1 second of its start. |
| queue (of heavy tasks) | The line of heavy tasks that wait for one computer, each starting by itself when the one before ends. | A training run asked while another holds the GPU waits as Queued. |
| safe point | A moment between two whole units of a task, where the task stops without leaving a unit half done. | An import cancelled while it copies a file shows Stopping, then Cancelled once that file is whole (UC-50 E2.1). |
| kept change | The state, kept units or read mark that a person's command sets, kept apart from the rows that records give. | A dismissed task stays Cancelled after a replay of the records. |
| notice | A message for one person that the shell lists until she marks it read. | A record that arrives and does not count lists a notice for its author. |
| pending item | One kind of waiting work that another module reports for a role, with its count. | A review batch with 62 doubts is a pending item of an expert. |
| reaction | The shell's handler for one record type of another module, which lists a notice in the shell's own file. | `GiveBackNotice` tells the expert who escalated a field why the specialist gave it back ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| audience | The port through which the shell asks other modules' views who a notice goes to. | `NoticeAudience.coordinators` names the people who held the coordinator role when a record arrived ([D-1038](../decisions.md#technology-of-the-modules)). |
| computer key | The signing key of one of a person's computers, registered under her person record. Its fingerprint, the SHA-256 of its public part, names it, and other computers trust it by its countersignature. | `make_computer_key` creates a new key after a restore or a copy. |
| countersignature | The signed record by which the first coordinator's computer to receive a new key's registration stamps it. | `countersign_key_registration` creates it ([D-954](../decisions.md#records-and-trust)). |
| heavy run | A training run, an evaluation or an inference run of Models and datasets, which holds the hardware that runs the models. | Training run 19 shows Running in the list, and a second run waits Queued behind it. |
| training pack | The signed download that brings PyTorch to a computer that trains, since the installer carries ONNX Runtime only ([D-1096](../decisions.md#design-points-fixed-before-the-code)). | A laptop that queues its first training run lists the pack's download. |
| version record | The record of a new version of PACHA that the shared folder holds. | `download_new_version` reads it, checks its signature and downloads the version in the background ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| folder of releases | The folder of the organisation's own cloud folder that holds the installers of each version of PACHA and one version record for each installer, so three records for one version ([D-1074](../decisions.md#repository-release-and-documents)). | `StoreReleaseFiles` reads its records, and `ReleaseFolder` downloads the package that the newest record names. |
| release key | PACHA's own key, which signs every version record, and each record names its installer's SHA-256. PACHA carries the public half only and checks each record's signature with it before it installs a version (C50 of [D-1075](../decisions.md#repository-release-and-documents)). | `ReleaseKey.signature_holds` tells whether a record's signature holds. |
| feed | A web address that describes the newest version in a small file, `latest.yml`, and serves its installer. | `UpdateFeed` serves `latest-linux.yml` and the AppImage on 127.0.0.1, the [loopback address](../repository-layout.md#background) of the computer. |
| update source | The place from which an installer takes the files of a new version. | PACHA's own source is a feed that serves the one version the core checked ([D-1050](../decisions.md#technology-of-the-modules)). |
| electron-updater | The library of the electron-builder project that replaces a running program with a new version from a feed. | electron-updater replaces the AppImage on Linux and runs the installer on Windows. |
| copy thread | The thread of its own on which a package is copied, so the core's one thread goes on answering the window and the exchanges ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A package of 300 MB takes minutes, and the person still lists tasks and cancels meanwhile. |
| checkpoint (of a module) | The arrival position of the last record a module handled, which the module keeps in its own file. | `DesktopShellSubscriber` keeps `checkpoint: ArrivalKey`, so a record seen twice changes nothing ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| arrival key | The value that orders records alike on every computer: the later notary stamp of the record's file, then the record's identifier. | A reaction hands the audience the arrival key of the record it handles, so the audience answers as of that arrival ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| transaction script | A pattern of business logic with one procedure for each operation. | `DesktopShell` sends `set_state` to the task itself, with no domain object in between ([D-1050](../decisions.md#technology-of-the-modules)). |
| ports and adapters | An architecture that puts storage and outside systems behind interfaces, the ports, each served by an adapter. | `CloudStorePort` hides the shared folder, and `DiskLockPort` hides the check that the disk is locked. |
| system operation | An operation that the interface calls on the system for one step of a use case. | `cancel_task` is the system operation of the step «cancel a task» of UC-50. |
| command (system operation) | A system operation that changes data and returns nothing. | `retry_task` continues a failed task. |
| query (system operation) | A system operation that returns data and changes nothing. | `get_update_offer` returns the newer PACHA version, if any. |
| design contract | The specification of one system operation by its preconditions and postconditions. | The contract of `cancel_task` says the task is Cancelled, or Stopping until its next safe point. |
| module file (SQLite) | The SQLite file in which one module keeps its data. Only that module writes it, and the other modules read it through its views, opened read-only ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The file of BC7 holds the task rows and the notice rows. |
| local API | The address on this computer through which the Electron window calls the Python core. It has one address for each operation of the catalog ([D-1050](../decisions.md#technology-of-the-modules); S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `get_background_task` has its own address, and the window calls it to show one task. |

## Design classes

The following diagram shows the module's own classes and the two ports it calls:

```mermaid
classDiagram
    class DesktopShell {
        <<service>>
    }
    class DesktopShellSubscriber {
        checkpoint ArrivalKey
    }
    class BackgroundTask {
        kind TaskKind
        state TaskState
        kept KeptUnits
        person PersonId
    }
    class ProgressRecord
    class Notice {
        read bool
    }
    class HardwareQueue
    class VersionRecord
    class CloudStorePort {
        <<port>>
    }
    class DiskLockPort {
        <<port>>
    }
    DesktopShell "1" --> "*" BackgroundTask : tasks by TaskId
    DesktopShell "1" --> "*" Notice : notices by PersonId
    DesktopShell ..> HardwareQueue : is_held
    DesktopShell ..> VersionRecord : signature_is_valid
    DesktopShell ..> CloudStorePort : newer_version, fetch_version
    DesktopShell ..> DiskLockPort : check_lock
```

The following table says what each of the 16 classes of the class diagram does, and adds `ReleaseKeyPort`, the port that the code uses to check a signature and that the class diagram lacks:

| Class | Kind | What it does |
|---|---|---|
| `DesktopShell` | service | Receives each operation of the module from the local API and does its work itself (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): one address per operation). |
| `DesktopShellSubscriber` | service | Reacts to records of other modules and keeps the checkpoint (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `BackgroundTask` | entity | One unit of background work with its kind, state, kept units and owner; offers `at_safe_point`, `set_state` and `describe`. |
| `ProgressRecord` | entity | The small record that a running training run writes after each epoch, so that any computer of the organisation shows its progress ([D-924](../decisions.md#phase-2-requirements-september-to-november-2026); strike S12, [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The class diagram gives it no attributes or links yet. |
| `HardwareQueue` | service | The queue of heavy tasks, with one instance; answers `is_held` ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `Notice` | entity | A notice for one person that she marks read ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `VersionRecord` | value | The record of a newer PACHA version in the shared folder, with its notes, its package and its signature ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1097](../decisions.md#design-points-fixed-before-the-code)). The record reads and writes its own file, and gives the text that the release key signs. |
| `MeasurementEvent` | entity | One entry of the measurement log ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `PeopleView`, `PendingWorkView`, `OutboxView`, `SearchView`, `StorageAccountView` | view | Read the roles, the waiting work, the size of the outbox, the searchable names and the storage account of other modules ([D-1038](../decisions.md#technology-of-the-modules): a module reads another's data only through its views). |
| `TaskView` | view | Offers the order of the queue to Models and datasets ([D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `unfinished_downloads`, which the class diagrams lack, gives Media the downloads that its next run goes on with (MA17 of [the Media design](media.md#when-media-reach-and-leave-a-computer)). |
| `CloudStorePort` | port | Reads and downloads the version records of the shared folder ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026); [D-1063](../decisions.md#rules-of-the-code): a protocol for every outside service). `ReleaseFolder` serves it over `ReleaseFilesPort`, which only carries bytes and which `StoreReleaseFiles` of the local API serves. |
| `ReleaseKeyPort` | port | Checks a signature against the release key; the class diagram lacks this port, and the code adds it so that the shell and the folder take any key that answers it (C50 of [D-1075](../decisions.md#repository-release-and-documents); C12 of [D-1066](../decisions.md#rules-of-the-code): a protocol for each outside service). `ReleaseKey` holds the public half and checks with Ed25519, and `NoReleaseKey` refuses every signature. |
| `DiskLockPort` | port | Checks the disk lock when PACHA opens ([D-959](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA checks at every start that the disk is locked). |

[D-1097](../decisions.md#design-points-fixed-before-the-code) reserves «release» for the export's record, so the two methods of `CloudStorePort` that find and fetch a new version of PACHA are `newer_version` and `fetch_version`.

## Services and stores

The following table lists where the module keeps and reads its data:

| Part | What it holds or does | Decision |
|---|---|---|
| SQLite file of BC7 | The task rows with their progress, the notice rows, the kept changes of the commands, the queue and the measurement log. Only BC7 writes it. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Local API | Carries each operation to `DesktopShell`; the window calls it and shows the answer. | S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Views read by BC7 | The service reads the roles in force, the waiting work, the searchable names and the size of the outbox, which is a file of its own. The subscriber reads `PeopleView`, `RefusedActView`, `OrganisationView`, `AssignmentView`, `FieldView`, `SequenceView` and `BackupView`, each over its owner's file opened read-only. | [D-1038](../decisions.md#technology-of-the-modules) |
| `TaskView` offered by BC7 | Models and datasets reads the queue's order and sends the next job sheet itself. | [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Waiting work | `PendingWorkOfOwners` in `local_api/pending_work.py` serves `PendingWorkView`: it asks the reads of each module over that module's file, opened read-only. Annotation, Synchronisation and membership, and the Field register each keep their reads in a file of their own, `pending_reads.py`. | [D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Outbox | Not used: the rows of BC7 are not records of a record file, so no command appends to the outbox. | [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |

### Who each notice goes to

`AudienceFromViews` answers the reactions' questions, each from its owner's file opened read-only ([D-1038](../decisions.md#technology-of-the-modules), C12 of [D-1066](../decisions.md#rules-of-the-code)). By the time the shell handles a record, the owners have handled every later one too. The roles are therefore read as of the record's arrival, and Annotation and Media note beside each record what it changed. A record handled again then lists the same notices (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](../decisions.md#design-points-fixed-before-the-code)). The following table gives each question:

| Question | Answer | View and rows |
|---|---|---|
| `coordinators` | The people whose coordinator role counted when the record arrived; nobody before this computer has an organisation. | `PeopleView.with_role_on_arrival` over Synchronisation and membership's grants |
| `escalating_expert` | The expert who escalated the fields of an escalation, also after a coordinator replaced its holder (UC-19 E10.1). | `AssignmentView.escalating_expert` over `escalation`, `assignment` and `assignment_closing` |
| `closed_by` | The assignment that a cancellation, a reassignment or a hand-back closed, with its people and the fields of an escalation that still waited for its holder. A replacement also gives the fields that the new escalation holds, and each list names an animal once. | `AssignmentView.closed_by` over `assignment_closing`, whose column `fields_left` is new, `reassignment` and `escalation_escalated_fields` |
| `settled_escalations` | Each escalation that the record left with nothing to answer, unless its holder's own answer, give-back or escalation on took the last field (UC-19 E7.1). | `AssignmentView.settled_by` over the new column `escalation.settled_by` |
| `reopened_fields` | Each field that the record took out of Final, with the authors of its counted answers who may still see the field ([D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). | `FieldView.reopened_by` over Annotation's new table `reopened_field` |
| `medium_name` | The code of the sequence that the record sent to repair, such as «ST07_R2-0133». | `SequenceView.code_in_repair` over Media's new table `medium_in_repair` |
| `deployments_without_verified_copy` | How many deployments a lost place left without a verified copy (UC-15 V6.2). | `BackupView.deployments_left_by` over Media's new table `lost_backup_place` |

A question whose owner holds no such row finds nobody, as `NobodyKnown` does in a shell made without an audience, so no reaction stops the records behind it ([D-370](../decisions.md#records-and-trust)). The subscriber's declaration names the audience, so a file written while the shell knew nobody replays once and lists the notices it lacked.

### What waits for a person in Annotation's file

`get_pending_work` shows a person the work that waits for her in each role ([UC-51](../use-cases/UC-51.md) main.2). The contract names no owner for a kind of item, so each kind comes from the module whose file holds its rows ([D-1114](../decisions.md#how-the-coding-runs)). The following table gives the items that Annotation's file fills today:

| Item | Role | What it counts | When it leaves her home |
|---|---|---|---|
| `BatchSequencesLeft` | Annotator | The sequences left for her in one batch that she holds, by the rule of the answering screen, `OwnStanding.is_left`. | No sequence is left, or she no longer holds the batch. |
| `AnswerToDoubt` | Annotator | The fields of one sequence that she flagged, that are Final and that hold a reply she has not opened. She waits since the first reply or since the field became Final, whichever came later ([D-717](../decisions.md#phase-2-requirements-september-to-november-2026)). | She opens the replies. |
| `ReviewBatchDoubts` | Expert | The doubts left for her in one review batch that she holds, by the rule of the review screen, `left_for_her`. | No doubt is left, or she no longer holds the batch. |
| `NamedReviewBatch` | Specialist | The same doubts, counted the same way, in a review batch assigned to her by name. | The same. |
| `EscalatedSequence` | Expert, specialist | One sequence with fields that experts escalated to her. Of two escalations, the item shows the nearer time limit. | No escalated field of the sequence is left for her. |
| `ConversationNamingHer` | Expert, specialist | The messages about one sequence that name her. | She writes about the same field after them, or a coordinator erases them. |
| `IdleAssignment` | Coordinator | One assignment without an answer for the days of the notice, which are 14 until a coordinator sets others ([D-519](../decisions.md#phase-2-requirements-september-to-november-2026)). Its subject names the person and the batch. | Its holder answers, or it ends. |
| `FieldNeedingAnotherExpert` | Coordinator | Every field that carries the mark `needs_another_expert`, in one item ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026)). Its days count from the oldest entry of these fields that waits in the review queue, and the item shows no days when none of them has an entry. | No field carries the mark. |
| `WorkByStage` | Coordinator | One item for each stage, whose subject is its name: `OpenBatches`, `DoubtsInReview` and `FinalFields`. | Never, since a stage with no work shows 0. |

The code decides four points that the design leaves open, and the planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

- **Fields answered per animal.** The two items of a review batch count a doubt once for each animal, because the review screen asks each animal in turn and counts its positions that way. Every other item that counts fields counts a field of a sequence once. One doubt on two animals therefore counts 2 on the specialist's home and 1 in the coordinator's `DoubtsInReview`.
- **Time limit.** An item carries a limit only when the limit binds the person who reads it. An idle assignment therefore shows none, although its holder may have one.
- **Restricted fields.** A reply or a message on a field kept from all her roles is not counted, since the count would tell her that the field holds something ([D-955](../decisions.md#privacy-and-storage)).
- **Missing names.** A sequence takes its code from Media, and a person her name from Synchronisation and membership. While that record has not arrived, the item still counts and leaves the name out.

### What waits for a person in the files of membership and of the register

Synchronisation and membership owns seven kinds of item, and the Field register owns `RegisterNotesYearlyLine`. Two of the seven also read other modules' files through their views ([D-1038](../decisions.md#technology-of-the-modules)): `LateActsGroup` reads Annotation's answers, and `FoundingStepsLeft` reads the traces of five steps. The specialist sees `AccessEnding`, and the coordinator sees every other kind. The following table gives each item:

| Item | What it counts | When it leaves her home |
|---|---|---|
| `AccessEnding` | Her access, whose last instant is the item's time limit. Of two grants in force the later end counts, and a grant without an end gives no item. | Her access ends, or a coordinator gives her a grant without an end. |
| `LateActsGroup` | The acts of one person, in one batch and with one reason, that arrived too late to count and that a coordinator may still count ([CE-7](../use-cases/common-exceptions.md#ce-7)). The days count from the first arrival. | A coordinator counts or leaves the group with `decide_late_acts`. |
| `RefusedActs` | Every refused act that no coordinator can count, in one item (UC-10 E18, E23). The days count from the first arrival. | Never, since the design names no act that closes a refused act. |
| `MemberAwaitingRole` | One active member without a role whom no coordinator recorded, by the rule of the access check ([D-933](../decisions.md#phase-2-requirements-september-to-november-2026)). The days count from the arrival of her sign-up. | A coordinator gives her a role, deactivates her or removes her. |
| `ClientPlacesUsed` | The people who signed up through the organisation's client, of the 100 that Google admits through a client it has not verified (UC-44 E14). From 80 to 99 the item carries the warning `ClientPlacesNearLimit`, and from 100 on `ClientFull`. | The organisation takes a client whose people Google does not count, such as the Internal client of a Workspace. |
| `FoundingStepsLeft` | One step of the founding's checklist, named by its key in `ChecklistStep` (UC-46 main.4). | The module that owns the step holds its trace, such as a first camera in the register. |
| `ClientSecretRenewal` | The client's secret, from 60 days before the day on which it expires (UC-46 V3). The time limit is the first instant of that day in UTC. | A coordinator registers a secret that expires later. |
| `RegisterNotesYearlyLine` | The typed notes and recorded audios that the register keeps in use (UC-51 V6). The days count from the day on which the line came back. | A coordinator answers the line, or the register keeps no note in use. |

The code decides five points that the design leaves open, and the planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

- **Subjects.** Three kinds name what they open: a group of late acts, a member and a step. The subject of a group joins the person's name, the batch's code and the reason, such as «assignment closed», which the window words. The other kinds name nothing, so none of them becomes the next thing to do.
- **Groups of late acts.** `late_act_groups` in `synchronisation/late_acts.py` makes the groups, and the home shows those that wait for a coordinator to count or leave. A group that she left and an answer that she discarded wait for nobody ([D-967](../decisions.md#phase-2-requirements-september-to-november-2026)). Two kinds of answer join no group: one that names the individual of an animal whose species an expert corrected later (UC-48 E2), and one that arrived after the reassignment that replaced its author (UC-02 E4). An answer whose text a coordinator blanked joins its group, since the folder of the field's readers keeps its value (UC-43 E8, [D-953](../decisions.md#records-and-trust)).
- **Places of the client.** The founder holds a place, a second computer takes none, and a person who leaves keeps hers. A replacement by a client with another identifier starts a new count, without the people who had left before it.
- **Steps of the checklist.** A step is done once its trace exists, and nothing else marks it. An organisation that keeps the first consensus rule, or that never uses Epicollect5, therefore keeps that step on the home.
- **The yearly line.** The first line shows as soon as the register keeps a note, and an answer closes it until the same calendar day a year later, or 28 February for an answer of 29 February. An answer that still waits to be sent closes the line too, and an answer that the arrival check refused does not.

### Which kinds give no item yet

The following kinds of UC-51 main.2 give no item yet. The test `test_pending_work_kinds.py` fails when a kind has neither a read nor a reason:

| Kind | Why |
|---|---|
| `SequencesToPrioritise` | A sequence that nobody has answered has no row in Annotation's file, and only Media lists it. No open task serves these sequences. |
| `CorrectionAsked` | No record of the design asks an expert to correct a Final field, so no task serves it. |
| `WorkByStage` for the cards to import and the sequences without a batch | Media holds both. No open task serves them. |
| The kinds of Models and datasets | Task D-PENDING-M (#439) builds them. |

Two points stay open, and the planner decides which task takes each ([D-1114](../decisions.md#how-the-coding-runs)):

- **A reply that returns.** A field may return to Open after she opened its reply, and [UC-45](../use-cases/UC-45.md) V3 tells her once more when the field is Final again. `AnswerToDoubt` does not come back then, because her answer keeps only the first opening, and an item that came back could never leave. The notice `DoubtAnswered` could tell her, but no code writes it yet.
- **The next thing of a specialist.** `next_thing_of` puts an annotator's batch and an expert's review batch first, but not a specialist's `NamedReviewBatch`, which competes by its time limit and its wait. UC-51 main.2 puts the batch that a person holds in a role first.

A module adds its items with one function and one line in `WORK_OF_OWNERS`, and changes nothing else (C13 of [D-1066](../decisions.md#rules-of-the-code)).

## What the code keeps beyond the design

The class diagram gives the task, the notice and the queue their attributes; the code adds what listing them needs. The following table lists each point the code decides, with its reason:

| Point | What the code does | Where | Reason |
|---|---|---|---|
| One way to start a task | Each module calls `BackgroundWork.start` when long work begins and reports whole units through `TaskProgress.advance`, which answers whether to go on. `ShellWork` serves both over the shell's file, so the task shows at once. | `shared_kernel/work.py`, `desktop_shell/work.py` | QA-9; [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Naming a changed list | A transaction of the shell's file that writes a list's rows names the list once it commits, through temporary triggers, and `/changes` pushes the name to every open window; a write that rolls back names nothing. The one-second beat that writes a download's progress announces it, and a read of the list never does. | `desktop_shell/announcements.py`, `OwnFile.after_each_commit`, `CoreThread.deliver_downloads` | QA-9, [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Naming the exchange | `RecordOutbox` calls its listener after an append that brought new records, and `AnnouncedExchange` calls the same at each exchange's start and end. Both send `exchange` to every window, and a failed send is logged and never undoes the act. | `RecordOutbox`, `local_api/exchange_announcements.py` | The arbiter's ruling of 25 December 2026 under [D-1114](../decisions.md#how-the-coding-runs), UC-10 |
| What a task works on | `BackgroundWork.start` and later `TaskProgress.work_on` name what a task works on: a card's import names its card at its start, and an archive's import its archive, then each card as its copy starts. The shell keeps each name once in `task_works_on`, which a replay never clears, so `TaskView.import_task_of` finds the latest import of a card or an archive, and `TaskView.import_started_at` gives that import's start for a card. | `store.note_works_on`, `TaskView.import_task_of`, `TaskView.import_started_at` | UC-14 main.4, V9.4; [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Time left | The units left take the time that the units done took per unit, so 30 of 120 files in 10 minutes leave 30 minutes. The working time comes from a counter that a change of the clock's setting cannot move. | `Progress.time_left` | QA-9, TC-16 |
| Total counted later | A module that counts its units after the start, such as Media's import of a card, gives the total through `TaskProgress.set_total`, and the shell keeps it in the task's progress record. The time of the count stays out of the working time, so a card read in 5 minutes whose first of 9 files takes 1 minute leaves 8 minutes. | `ShellTaskProgress.set_total` | UC-50 main.2, QA-9, [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026). The read of a card comes before its first file, so counting it would show a time left many times too long. |
| Kept changes | The five commands write `task_change` and `notice_read`, which a replay never clears. Against a record, the later of the two by PACHA's trusted time shows, and a tie shows the change. | `desktop_shell/store.py`, `shown_change` | The planner's ruling of 18 November 2026 under [D-1114](../decisions.md#how-the-coding-runs) |
| A report replaces a change | Each report of an end or a resume deletes the task's kept change, except that a resume keeps a cancel made after the retry. A report through `advance` keeps the change, so a cancelled task shows Stopping until its module calls `stopped`. | `desktop_shell/work.py`, `store.drop_change` | A report follows the command on this computer, while the trusted time may stand still or step back a second between them ([D-371](../decisions.md#records-and-trust)). A module learns of a retry only when it reads the list, so the person may cancel before the resume (UC-50 V1.2, E2.1). |
| Retry | A retry asks the other modules for the acts since the module's last report, which the recovery's change never moves. A retry that finds no act shows no reason to start again, even after an earlier retry that found one. | `event_since_stop`, `DesktopShell.retry_task` | UC-50 V2.2; Q2 of `retry_task` is silent on a retry that finds no act. |
| Retried work | Nothing tells a module that a person retried its task in the list, so the module asks for the tasks of its kind that a person retried and that no module has resumed. Models and datasets asks after each call of the window and continues the inference runs that it finds. | `BackgroundWork.retried`, `store.retried_tasks` | UC-50 V2; [the arbiter's ruling of 23 December 2026 under D-1114](../decisions.md#how-the-coding-runs) |
| A task that left the list | An update that changes the shell's tables empties the list (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A module asks whether the list still holds a task, and drops what it kept for one that left. | `BackgroundWork.holds` | [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Work that waits | A module that resumes a task whose work waits for its turn lists the task Queued. A task that had stopped goes behind the tasks that wait, and one that waited already keeps its place. | `BackgroundWork.resume` with `waits` | [D-1022](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Start again | A reason to start again sets the units done and the working time back to 0, which `TaskProgress.progress` hands to the module at `resume`. | `set_restart_reason` | UC-50 V2.2 |
| The start after a power cut | `recover_background_work` checks the disk lock before it reads or marks any task. It then sets Running the network tasks of the person who opened PACHA while that person's access holds, and Interrupted every other task that was running or stopping, each with the units it had finished, so a retry of an interrupted task continues at its next unit. | `DesktopShell.recover_background_work`, `NETWORK_KINDS` | UC-50 V3.1; [D-959](../decisions.md#phase-2-requirements-september-to-november-2026), [D-577](../decisions.md#records-and-trust), [D-571](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Work of this launch | `ShellWork` notes each task that a module starts or resumes after PACHA opened, and `recover_background_work` leaves those tasks alone. The inference run that waited first therefore stays Running, although the window asks for the recovery after the run started. | `ShellWork.goes_on_here` | UC-50 V3.1; [the arbiter's ruling of 23 December 2026 under D-1114](../decisions.md#how-the-coding-runs) |
| The start after a power cut (open) | `recover_background_work` sets the network tasks Running at its call and reads the access of the person who opened PACHA as it stood then, one minute before the core's timer starts its first exchange (`EXCHANGE_TICK`). The reaction that runs the missed synchronisation first is not built, so the scenario of UC-50 V3 ends pending at «only then». | `recover_background_work`, `Metronome`, `AutomaticExchanges`, `EXCHANGE_TICK` | Contract of `recover_background_work`, subscriber BC2 (relation L6), and [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026). No module lists an Epicollect fetch as a task yet, so the scenario plays the fetch ([D-572](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Safe point | Only a queued task stops at once. A running task shows Stopping until its module calls `stopped` at its next whole unit. | `BackgroundTask.at_safe_point` | UC-50 E2.1; [D-570](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Own tasks only | The list holds the tasks that the person started, and a person cannot read another person's task by its identifier. Her task that waits behind another person's shows only that it waits, with no organisation, progress or result. | `BackgroundTask.describe`, `HardwareQueue.ahead_of`, `DesktopShell._find_task_of_her` | UC-50 main.2; [D-936](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Offered actions | A task offers Cancel while it runs or waits, except a synchronisation and an erasure. After a failure or an interruption the task offers Retry and Dismiss, except a cancelled training run, and a cancelled photo transfer offers Start again. | `BackgroundTask.offered` | UC-50 V1, V2, V4, V5; [D-576](../decisions.md#phase-2-requirements-september-to-november-2026), [D-816](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Retry after a failure that cannot continue (open) | UC-50 E1.2 shows no Retry after a training run with a damaged checkpoint or an evaluation that cannot continue. The shell offers Retry after them, since `TaskProgress.fail` carries only a text and cannot tell them from other failures. | `BackgroundTask.offered`, `TaskProgress.fail` | UC-50 E1.2; open until Models and datasets can report a failure that cannot continue |
| How long a task is listed | A finished or cancelled task stays seven days from its end, a failed or interrupted one until she retries or dismisses it, and a cancelled upload until its photos are up, with a daily reminder. A cancelled training run ends Failed with the reason «cancelada» and stays seven days with its checkpoint. | `BackgroundTask.listed_until`, `list_background_tasks` | UC-50 main.2, V1.2; [D-573](../decisions.md#phase-2-requirements-september-to-november-2026), [D-936](../decisions.md#phase-2-requirements-september-to-november-2026), [D-816](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Three days without a coordinator | Each member's own exchange lists `NoCoordinatorSynchronised` for her, whatever her role, with a JSON text that holds the time of the last file from a coordinator's computer (`last_file_at`) and the six checks that stopped (`stopped`). The next such file ends the notice, which `end` deletes from her list. | `ShellStoreNotices`, which `CoordinatorDays` in `synchronisation/coordinator_days.py` calls | UC-10 E28; [D-908](../decisions.md#phase-2-requirements-september-to-november-2026), [D-987](../decisions.md#phase-2-requirements-september-to-november-2026) |
| What a task shows | Units, time left, speed, result and failure come from the task's rows, and the speed counts the module's own unit, so an upload that counts bytes shows bytes per second. A Cancelled or Stopping task shows the whole units it keeps, as a decimal text. | `BackgroundTask.describe` | UC-50 main.2; QA-9 |
| Cancel warning | Only an evaluation throws finished runs away, so only an evaluation warns. The hours are the time of its finished runs, which Models and datasets gives through `ShellReadings`, since the task's own working time includes the run in progress. | `BackgroundTask.hours_of_finished_work`, `ShellReadings.time_of_finished_runs` | UC-50 V1.1, V3.1; UC-32 V1, V2 |
| Notices | Notices come newest first by the trusted time, and two of the same instant keep one order by identifier. Without a filter, the list shows every notice, as the filter All does. The field and the assignment come from the columns that the reactions set, and the reason of a closure stays empty until a subscriber keeps one. | `store.notices_of`, `DesktopShell.list_notices` | UC-51 V2; [D-371](../decisions.md#records-and-trust) |
| Pending work | The roles come in the order of the enumeration. The next thing of a role follows UC-51 main.2 over the items that name something to open, which a count by stage does not: the batch she holds, then the nearest time limit, then the longest wait, with no time estimate. | `next_thing_of`, `DesktopShell.get_pending_work` | UC-51 main.2; [D-1038](../decisions.md#technology-of-the-modules) |
| Week and activity | Her week's figures and recent activity stay empty until the design names a view that counts them. | `DesktopShell.get_pending_work` | UC-51 main.2 |
| Queue of heavy tasks | A long run waits while another long run runs or stops. A quick request never waits, and the waiting long runs keep their order. | `HardwareQueue` | S7 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Refused acts | An arrived record that does not count lists one notice, «RecordNotCounted», for its author, whatever its type, because the bus hands the shell every refused record that no reaction takes. The notice's identifier comes from the record, so a second handing adds nothing. | `RefusedActNotice` and `RefusalNotices` in `desktop_shell/subscriber.py` | [D-370](../decisions.md#records-and-trust), C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Acts that came too late | A refused act that a coordinator may count also lists «RecordsKeptNotCounted» for each coordinator in force at its arrival. One notice covers the acts of one author and one arrival stamp, with the JSON keys `author`, `acts` and `cause`, and a second file with that stamp renews the number of acts. | `KeptActsNotice` in `desktop_shell/kept_acts.py`, which reads `RefusedActView` through the port `KeptActsReading` | UC-10 E9.1; [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1114](../decisions.md#how-the-coding-runs) |
| Reused identifiers | A copy that reuses the identifier of a counted record with other content tells each coordinator in force at its arrival, not its author. The text of the notice «ReusedIdentifier» holds the identifier and the paths of both files as the JSON keys `identifier`, `counted_in` and `kept_in`. | `RefusalNotices` | UC-10 E17.2; [D-583](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Notices of other modules' acts | The record types of the table of reactions below list notices, such as `GiveBack` and `Merge`, each dated by the record's arrival stamp. A reaction passes over a record that does not count, except a take of a batch, which may still move the fields of the answers that came before it ([CE-7](../use-cases/common-exceptions.md#ce-7)). | `REACTIONS` in `desktop_shell/reactions.py` | [D-370](../decisions.md#records-and-trust), C13 of [D-1066](../decisions.md#rules-of-the-code), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| The store's notices | A coordinator's exchange lists `StoreFull`, `RoomRunningOut` and `ItemsRemaining` for her alone, with no record behind them. The identifier comes from the kind, the person and the episode of the store's state, so each episode lists once; this `ItemsRemaining` counts the store's items, the backup place's counts deployments. | `ShellStoreNotices` in `desktop_shell/store_notices.py` | UC-10 E3.1, E3.2, E27.1; [D-591](../decisions.md#phase-2-requirements-september-to-november-2026), [D-890](../decisions.md#phase-2-requirements-september-to-november-2026) |
| A clock that is off | The check of the time lists `ClockOff` for this computer's person through the store's notices, with the error in whole seconds as its text. The identifier comes from the kind, the person and the first check that found the clock off, so each episode lists once. | `ShellStoreNotices`, which `ClockOffNotice` in `synchronisation/clock_rule.py` calls | UC-10 E19.2; [D-371](../decisions.md#records-and-trust), [D-1114](../decisions.md#how-the-coding-runs) |
| The record files that fail the arrival check | A coordinator's exchange lists `RecordFileRejected`, `RecordFileMissing`, `FileNameMismatch` and `MisplacedFile` for her alone through the store's notices, each with a JSON text that names the file. The identifier comes from the kind, the person and the file's key, folder and number, or from the file's path when its first line does not read. | `ShellStoreNotices`, which `FileFindings` in `synchronisation/file_findings.py` calls | UC-10 E13 to E16, E21, E22; [D-370](../decisions.md#records-and-trust), C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| A new key that waits | A coordinator's exchange lists `ComputerAdded` for her alone through the store's notices while the key waits for a countersignature. The identifier comes from the kind, the person and the new key's fingerprint, here and in `ComputerAddedNotice`, which lists the notice once the registration counts; each coordinator therefore has one notice for each key, and a read notice stays read. | `ShellStoreNotices`, which `WaitingKeyNotices` in `synchronisation/waiting_keys.py` calls; `notice_of_occasion` | UC-10 E12.3, UC-44 V4.1; [D-954](../decisions.md#records-and-trust), [D-1114](../decisions.md#how-the-coding-runs), C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| The check of the media in the store | A coordinator's computer lists three notices for her alone through the store's notices: `MediumMissingOrAltered` for an altered medium or one found missing a second time, `UnimportedFile` for a file that no import names, and `CopyRemoved` for a file of a «borrado» medium that the check deleted. Each text is JSON that names the file, and the identifier comes from the kind, the person, the problem, the finding and the time of the run that first found it, so a finding lists once while it stands. | `ShellStoreNotices`, which `StoreCheck` in `media/store_check.py` calls through `FindingNotices` | UC-10 E20.1, E24.1; [D-956](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), SC11 of [the Media design](media.md) |
| One notice for each record, person and field | The identifier comes from the record, the person, the kind and the field, so a repeat or a restart lists the same notices. The field and the assignment that a notice names go into two columns added to `notice`, so the update rebuilds the shell's file (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `notice_for`, `tools/module_tables/additions/desktop_shell.py` | C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| One repair notice for each sequence | A sequence sent to repair writes one `CardMedium` record for each failing medium. The notice's identifier comes from the sequence and from `since`, so each coordinator hears once, and a later repair of the same sequence lists again. | `RepairBody`, `notice_for` | UC-02 E1.2; Q1 and Q2 of `send_sequence_to_repair` |
| Who is told | A record names its author and sometimes one person, and the port `NoticeAudience` names the others. The core serves the port from the views of Annotation, Synchronisation and membership, and Media, as the table under «Who each notice goes to» gives. | `desktop_shell/audience.py`, `local_api/notice_audience.py` | [D-1038](../decisions.md#technology-of-the-modules), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| A body that does not read | A body that lacks a key lists nothing and stops no other record, since one wrong record must not keep a computer from handling the records behind it. | `read_body` | [D-370](../decisions.md#records-and-trust) |
| Outside facts | The port `ShellReadings` gives the shell four facts: whether a person's access holds, which act since a stop makes a retry start again, the task's own facts, and the time of an evaluation's finished runs. The task's own facts are the organisation's name, the days at the daily limit and the room on this computer, and PACHA's start composes the port from the other modules' views. | `desktop_shell/ports.py` | UC-50 main.2, V2.2 and V3.1; C12 of [D-1066](../decisions.md#rules-of-the-code) |
| A cancel that waits for its module | Publication ends only a task that shows Stopping. A dismissed export has ended already, so the list keeps the reason of its failure. | `BackgroundWork.is_stopping` | UC-50 V1.2, E2.1 and V4.1 |
| Outside facts at the start | The shell's composition in `local_api/desktop_shell_parts.py` reads access as a role in force through Synchronisation's people view. Only a retried export has a reading that can start it again, since it compares what stands with what it kept ([D-1114](../decisions.md#how-the-coding-runs), UC-11 E6.2). | `ViewReadings`, `export_restart_finder` and `RESTARTING_ACTS` in `local_api/desktop_shell_parts.py` | UC-50 main.2, V1.1, V2.2 and V3.1; C13 of [D-1066](../decisions.md#rules-of-the-code); the planner's ruling of 18 November 2026 under [D-1114](../decisions.md#how-the-coding-runs) |
| A task's own facts | No module serves them yet, so each task shows none, and an evaluation's cancel warning answers 501 until Models and datasets serves its finished runs. | `FACTS_OF_TASKS` in `local_api/desktop_shell_parts.py` | UC-50 main.2, V1.1, V2.2 and V3.1; C13 of [D-1066](../decisions.md#rules-of-the-code); the planner's ruling of 18 November 2026 under [D-1114](../decisions.md#how-the-coding-runs) |
| Heavy runs | Each record of a training run, an evaluation or an inference run of this computer lists or changes one task, named from the run. The task shows the state of the run's latest record by its time, and the person of its first. | `desktop_shell/runs.py`, `RUN_TYPES`, `task_of_run` | [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), UC-50 main.2 |
| Runs of other computers | A run that another computer runs lists nothing, since the list shows this computer's work only. The outbox remembers every key under which this computer made a record, so a replay lists the computer's runs while the secure store is silent and after a restore gave the computer a new key. | `RunParts.made_here`, `RecordOutbox.remembers_key` | UC-50 main.2, UC-10 E12.3; [D-580](../decisions.md#records-and-trust), [D-885](../decisions.md#phase-2-requirements-september-to-november-2026) |
| A computer made from a copy | A computer that starts from a copy of another's data folder remembers that computer's key. Its list therefore also shows the runs that the other computer starts later. | `RecordOutbox.remembers_key` | The secure store tells the two apart, but a silent store would then hide a computer's own runs ([D-1114](../decisions.md#how-the-coding-runs)). |
| A run while its record waits | A record lists its run when it joins the outbox, so the run shows within a second. A record that arrives and does not count, or that [PACHA took back](synchronisation-and-membership.md#pacha-takes-back-an-act-that-never-reached-the-store), leaves `run_record`, and the task follows the records that remain. | `RunListing`, table `run_record` | QA-9, [D-370](../decisions.md#records-and-trust) |
| States of a run | A run on an HPC, which its record marks with `on_hpc` or the state «Out on an HPC», shows Running and holds no hardware here; a run that waits for room shows Queued. A cancelled training run shows Failed «cancelada»; a cancelled evaluation or inference run shows Cancelled, since both are discarded whole. | `RunType.task_state`, `RunBody.runs_on_an_hpc` | UC-50 V1.2; UC-29, UC-32, UC-33 |
| Retried run | A run that starts again after it stopped takes its place in the queue from the retry, behind the runs that wait. | `_follow` in `desktop_shell/runs.py` | UC-29 V5 |
| Progress of a run | Models and datasets reports epochs or photos through `BackgroundWork.resume(task_of_run(run))`. A replay keeps the reported units, and each record moves the last report forward, never back. | `progress_record` | QA-9, C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Training pack | A run that trains on this computer, which lacks the pack, lists one download that the shell starts itself, so no replay clears it; a run on an HPC lists none, since the HPC builds its own worker from the job kit. A running download serves a later run, a later run starts an ended download again, and `TrainingPackDownload` installs only a pack whose signature checks. | `desktop_shell/training_pack.py`, `TrainingPackSource` | S3 and S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1096](../decisions.md#design-points-fixed-before-the-code) |
| Space freed | The shell tells the member whose PACHA deleted the weights for good how many bytes it freed. `NoticeKind` holds no value for it, so the notice takes `CopyRemoved`, the nearest, as the deleted file of the store's check does. | `FreedSpaceNotice` | UC-27 V2.2 |
| Timings of models | Each entry names the computer that timed, which logs its `ModelTiming` at once so that the comparison shows the minutes before any exchange (UC-26 E4.3); other computers log it once it counts, and no computer keeps a refused one ([D-370](../decisions.md#records-and-trust)). The timing itself shows as background work through `BackgroundWork.start`, since its record comes only once the timing ends. | `ModelTimingLog`, table `measurement_event` | [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Shown elsewhere | Review, decision and choice notices show through the queries of Models and datasets to the other expert who opens the evaluation, the model or the job. A retraining request shows in the pending work that Models and datasets reports. | No row in `REACTIONS` | UC-24 E3, UC-25 E3, UC-34 |

The import, the export and the synchronisation show as background work through `BackgroundWork.start`, never through their records. Their records come only when the work ends, and each computer lists only its own work (UC-50). The confirmed import, the backup, the restore, the removal of local copies and the restarted photo transfer show the same way, so none has a reaction. A removal that a power cut interrupts shows Interrupted with its finished units when PACHA opens again, and its retry continues from them (CE-2).

Three points of the reactions need a paragraph each. The first depends on the writers of other tasks, the second on the order of the bus, and the third is a choice of this task. The first concerns what the writer of a record sets:

- Where several commands write one record type, the writer sets the body key `act` to its command's name. A reaction answers only the commands whose design row names it, so a record of any other command lists nothing and asks the audience nothing.
- `send_sequence_to_repair` gives every record it writes the same `since`, the instant the media became unreadable (Q2 of that contract). If a writer gave each record its own instant, the reaction would list one notice for each failing medium. The reaction converts `since` to UTC, so two spellings of one instant name one notice.

The second point concerns what the audience answers. A replay hands the audience each record's own arrival key, and the views answer as of that key. The replay therefore lists the same notices for the people of the first handling: a person who became a coordinator after the record arrived gets no notice from it. If her exchange told her of a new key that still waited, that notice therefore leaves her list once the key is countersigned. The core subscribes the shell last, whatever the order of `WIRING` (`_subscribe` in `local_api/core.py`), because the audience answers from the notes that Annotation and Media write while they handle the record (C14 of [D-1066](../decisions.md#rules-of-the-code)). A shell that came before them would find no note: a discard would tell nobody, and a lost backup place would leave 0 deployments.

The third point concerns the author, and it is this task's own choice. `ComputerAdded`, `MediumMissingOrAltered` and `ItemsRemaining` go to every coordinator but the author, though the rows of `register_computer_key`, `make_computer_key`, the two repair commands and `record_backup_place_lost` tell every coordinator. The author made the act and knows it, so a coordinator who adds a computer, sends a medium to repair or records a lost place tells the others, and a member who finds an unreadable medium needs no notice of that find.

`NoticeKind` holds no value of its own for a give-back, so it lists `HandedBackElsewhere`, the nearest. A value of its own changes one line of the reaction.

The arbiter decided the kinds of five notices that no reaction writes yet, each reopenable ([D-1114](../decisions.md#how-the-coding-runs)). The following table gives each kind and the task that writes it:

| Notice | Kind | Told | Task |
|---|---|---|---|
| A message names a person (`write_message`, UC-45 V1). | `MessageNamesYou` | Each person that the message names. | A-NOTICES (#1013) |
| An expert proposes a threat category (UC-37 V3). | `ThreatCategoryProposed` | Each coordinator. | A-NOTICES (#1013) |
| A coordinator rejects the proposal (UC-37 V3). | `ThreatCategoryRejected` | The expert who proposed it, with the coordinator's reason. | A-NOTICES (#1013) |
| Somebody revokes a computer (`revoke_computer_key`, UC-36 V4.2). | `ComputerRevoked` | The person whose computer it was. | A-NOTICES (#1013) |
| A coordinator accepts a calibration (UC-47). | `FieldReopened`, as for an answer's author | Each coordinator. | A-BOX-AGREE (#1014) |

The following table lists what each reaction reads from its record. The writer of the record builds its body with these keys, and `act` holds the name of its command:

| Record type | Keys read | Notice kind | Told | Text |
|---|---|---|---|---|
| `GiveBack` | `escalation`, `field`, `reason` | `HandedBackElsewhere` | The expert who escalated the field. | The specialist's reason. |
| `Cancellation` | `reason` | `AssignmentCancelled` | The holder, and the expert who escalated the fields. | The coordinator's reason. |
| `Reassignment` | `reason` | `Replaced`; `BatchAssigned` for the new person, one per field of an escalation, which names it | The person replaced, the new person and the escalating expert. | The coordinator's reason. |
| `HandBack` | `reason`: her time ran out | `TimeLimitPassed` | The holder and the escalating expert, once for each escalated field that still waited. For a review batch, the holder and each coordinator, once ([UC-05](../use-cases/UC-05.md) V4). | The reason. |
| `RoleGrant` | `person`, `role`, `valid_from`, `removed_at` | `FolderAccess` | The person whose role was removed, unless another grant replaced it at once. | The role, as JSON. |
| `Answer`, `BatchAssignment`, `BoundingBox`, `Calibration`, `ConsensusRule`, `Discard`, `Escalation`, `FieldOfASequence`, `FieldValue`, `GiveBack`, `LateActsDecision`, `Merge`, `Message`, `Reassignment`, `RemovalRecord`, `Species`, `TaxonomicGroup`, `Track` | none | `Completed` | The person named and the escalating expert of each escalation that the record completed. | None. |
| `Answer`, `BatchAssignment`, `BoundingBox`, `ConsensusRule`, `FieldOfASequence`, `LateActsDecision`, `RemovalRecord`, `Track` | none | `FieldReopened` | The authors of the counted answers on each field that left Final, except those who may no longer see a restricted field ([D-955](../decisions.md#privacy-and-storage)), and each coordinator. | The count of fields, for a coordinator. |
| `Discard` | none | `FieldReopened` | The authors of the counted answers on each reopened field, and each coordinator. An author whose own answer the discard took out has nothing to check again and gets no notice ([D-1114](../decisions.md#how-the-coding-runs)). | The count of fields, for a coordinator. |
| `Calibration` | none | `FieldReopened` | The authors of the counted answers on each field that left Final. | None. |
| `Merge` | `undone_at` | `FieldReopened` | The authors of the counted answers on each field that the undoing reopened, and each coordinator. | The count of fields, for a coordinator. |
| `CalibrationPrepared` | none | `CalibrationAwaits` | Each coordinator. | None. |
| `ComputerKeyRegistration` | `act`: `register_computer_key` or `make_computer_key`; `person`, `computer_key` | `ComputerAdded` | Each coordinator but the author, once for each key. | The keys `person` and `act`, as JSON. |
| `CardMedium` | `act`: `send_sequence_to_repair` or `send_track_to_repair`; `media`, `sequence`, `since` | `MediumMissingOrAltered` | Each coordinator but the author, once for each sequence and instant. | The sequence's name. |
| `BackupPlace` | `act`: `record_backup_place_lost`; `backup_place` | `ItemsRemaining` | Each coordinator but the author, when deployments need a copy. | The key `deployments`, as JSON, which keeps the count apart from the store's bare count of items. |
| `FileDeletedForGood` | `model`, `space_freed` | `CopyRemoved` | The author. | The bytes freed. |
| `UploadFailure` | `path`, `medium` | `UploadFailed` | The author and each coordinator. | The two keys, as JSON; `medium` is null for a weekly bundle. |
| `MisplacedCopyRemoval` | `computer_key`, `folder`, `number`, `found_in` | `CopyRemoved` | Each coordinator, the author included; one notice per copy. | The four keys, as JSON. |
| `FolderAccessRemoval` | `accesses`, each with `folder`, `audience`, `holder`, `account`, `granter`, `granted_by` and `granted_at`; `sharing_turned_off` | `FolderAccess` | Each coordinator but the author, whose computer told her at once. | The accesses, each marked removed, and the folders, as JSON. |

The design contracts of `cancel_assignment`, `reassign_assignment` and `discard_assignment_answers` name no reaction, so the reactions to the first two follow the use cases (UC-16 E8.1, UC-19 E10.1). The planner chose the kinds of the new notices ([D-1114](../decisions.md#how-the-coding-runs)). `NoticeKind` has no value for a removed role, so that notice takes `FolderAccess`, the kind of a change of access. Every discard tells of the fields that it reopened, whichever command wrote it (UC-06 V6.2, UC-07 V5.2, UC-36 V12.4; [D-943](../decisions.md#phase-2-requirements-september-to-november-2026)).

A coordinator changes a grant's dates by removing the grant and giving a new one in one act, so the person keeps the role ([UC-16 E7.1](../use-cases/UC-16.md)). A grant that starts at the instant of a removal therefore replaces the removed grant. The two records arrive in either order, so the shell keeps each grant's start in the table `role_start`, and a replacing grant takes the notice of the removal back.

The run reactions read the following keys. Models and datasets has no writer of these records yet, so its tasks build each body with them, and every record of one run carries the same `run`:

| Record type | Keys read | What the shell keeps |
|---|---|---|
| `TrainingRun`, `Evaluation`, `InferenceRun` | `run`, `state`; optional `stop_reason`, `units_total`, `on_hpc`, `quick`, `trains` | The run's task in the list and the queue, and the pack's download when the run trains. |
| `TrainingRunRemoval` | `run` | The task leaves the list. |
| `ModelTiming` | `model`, `minutes_per_1000_media` | One event of the measurement log. |

The core hands the subscriber the outbox (`RunParts`), whose memory of keys tells the runs of this computer, whether or not the secure store answers. The source of the pack stays empty until task REL-PACK gives it, and that task runs `TrainingPackDownload.download` outside the subscriber, since a download takes minutes. Models and datasets reads the download's state through `TaskView`, whose methods wait for the task that fills them, and fails a waiting run with TrainingPackNotDownloaded once the download fails ([D-1114](../decisions.md#how-the-coding-runs)).

The following table lists the points that the code decides for the offer and the download of a new version of PACHA (UC-10 V5 and E6, UC-44 E1). The design gives `VersionRecord` no attributes and the ports no adapter, so each row says what the code chose:

| Point | What the code does | Where | Reason |
|---|---|---|---|
| Version numbers | A version is one to three whole numbers, ordered by number, so 1.10 comes after 1.9 and 1.1 equals 1.1.0. A tag with a suffix, such as «1.1.0-rc1», is no version that PACHA offers. | `Version` | C24 of [D-1066](../decisions.md#rules-of-the-code): Semantic Versioning. |
| What a version record holds | A JSON file with the version, the oldest version that reads the folder's files once it is out, the notes, the package's name, size and SHA-256, and the release key's signature. The reader refuses a package name with a path, so a record cannot send the download into another folder. | `VersionRecord.read`, `VersionRecord.file` | UC-10 V5.2 and E6.1 name the notes and the version needed; C50 of [D-1075](../decisions.md#repository-release-and-documents) names the signature. |
| What the key signs | Every field but the signature, as JSON with sorted keys and no spaces, after the line «pacha-version-record». A signature that the same key made over another file never passes for a version record. | `VersionRecord.signed_text` | C50 of [D-1075](../decisions.md#repository-release-and-documents) |
| Where the public half lives | `PUBLIC_HALF`, a constant of `release_key.py`, holds the public half as base64 text. The constant stays empty until a person with admin rights sets it, and a core with no readable public half logs why and refuses every record. | `release_key.PUBLIC_HALF`, `packed_release_key` | C50 of [D-1075](../decisions.md#repository-release-and-documents). A build that cannot check a signature must trust none, yet the core keeps annotating. |
| Which records the folder trusts | Only the records whose signature the release key made. The reader skips any other record and logs its version, so a record that another key signed sets neither the offer, nor its notes, nor the version needed, and never blocks the signed record beside it. | `ReleaseFolder._records` | The folder is shared, so any member may drop a file into it. C50 of [D-1075](../decisions.md#repository-release-and-documents); [D-592](../decisions.md#phase-2-requirements-september-to-november-2026). |
| Two checks | The reader checks each record when it reads it, and `signature_is_valid` checks the offered record again before the shell lists any task, as the sequence diagram has it, so X1 still fires for a port that hands over a failing record and leaves the file unchanged. The package must then have the signed SHA-256, or its task ends Failed with `SignatureInvalid` and the package is deleted. | `ReleaseFolder._records`, `DesktopShell._signature_is_valid`, `ReleaseFolder._copy` | X1 of `download_new_version` ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)); a member may replace the package after the signing. |
| The copy runs apart from the core's thread | `fetch_version` starts the copy thread and returns, so `download_new_version` returns while the package still arrives. A cancel stops the copy at its next chunk. | `ReleaseFolder.fetch_version`, `Downloads` | UC-10 V5.2, E6.1 and UC-50 V1: the window lists the task, shows its progress and cancels it, and the exchanges go on ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), QA-9). |
| The core's thread delivers the copy's reports | The copy thread never writes the shell's file and keeps its bytes and its end in memory. The core's thread writes both at a beat of one second, after a cancel and when the core closes, while a read of a task writes only an ended copy. | `Downloads.deliver`, `Downloads.deliver_ends`, `DesktopShell._deliver_downloads` | A SQLite connection serves only the thread that opened it, and each module's file has one writer ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A write during a read of the list would name the list and ask the window for another read without end (QA-9, [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Where the package goes | A package arrives as `updates/<version>/<package>.part` in the data folder and takes its name only after its digest checks, and the signed record then lands beside it as `version-record.json`. The copy stops at the signed size. | `ReleaseFolder._copy` | The install at the next start reads this folder. A larger file could fill the disk before the digest told. |
| The running version | The window hands the core its version in `PACHA_VERSION` at each launch, from Electron's version of the window's package, which the installer stamps with the tag's version. A candidate such as «1.0.0-rc.1» runs as the numbers before the hyphen, and a core that no window started, such as a test's, runs as 0.0. | `running_version` in `local_api/__main__.py`, `coreEnvironment` in `window/src/main/core-process.ts` | The core's own package metadata stays at the source tree's version, so it never names the release. S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the window hands the core what the launch needs; C24 of [D-1066](../decisions.md#rules-of-the-code). |
| A silent cloud store | `download_new_version` lists nothing and raises nothing. The two queries raise `ReleaseFolderUnreachableError`, which the local API answers as 503 «CloudStoreUnavailable». | `DesktopShell.download_new_version` | B1 of `download_new_version`; the two queries state no boundary failure. |
| The daily look | A task that finished the offered version needs nothing, and a task whose copy runs waits. A task that failed, was cancelled or kept an older version starts again from its first unit at the next look. | `DesktopShell._download`, `result_of` | UC-10 V5.1: PACHA looks every day ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| One task lists the download of a version | One task, `VERSION_DOWNLOAD`, lists every download of a version, as one task lists the training pack's. A look that finds it Running or Stopping with no copy, as after a retry or a power cut, resumes it through `fetch_version` with the version that the folder offers now. | `VERSION_DOWNLOAD`, `DesktopShell._download`, `store.restart_task` | UC-50 V2.1 and V3.1: a retried or interrupted task runs again, and a second task would leave the first Running with nobody to end it ([D-1096](../decisions.md#design-points-fixed-before-the-code), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| A retry of the download | `retry_task` sets the task Running, and the shell then starts the copy for the record that the last look checked. A retry before the first look of a start starts no copy, and that look resumes the task. | `DesktopShell._run_retried_download` | UC-50 V2.2: the retried task runs again at once, and no network call belongs in a retry. |
| One copy at a time | A look or a retry while a copy runs starts no second one. | `Downloads.serves` | Two copies would write one partial file and report into one task. |
| Version needed | `version_needed` is the record's version needed, when it is newer than the running version. `get_required_version` answers the highest version needed that the folder's records name, and the running version when the folder holds none. | `DesktopShell.get_update_offer`, `ReleaseFolder.required_version` | UC-10 E6.1, UC-44 E1.1 |
| Restart warning | `records_not_sent` counts the rows of the outbox's file, read through `OutboxView.size`, and `background_work_running` counts the tasks that run, whoever started them. | `OutboxView.size`, `DesktopShell._count_running` | UC-10 V5.2: the warning names both. |
| Where the folder of releases lies | The folder of releases is `releases` at the top of the organisation's shared folder, beside `models` and `media`, with no subfolder, so every member's computer reads it. The planner chose the place, and the project lead may reopen it. | `StoreReleaseFiles`, `RELEASES_FOLDER` | [D-1074](../decisions.md#repository-release-and-documents); [D-1114](../decisions.md#how-the-coding-runs). The design names the folder but not its place. |
| What the adapter reads | The adapter reads each file directly in the folder whose name ends in `.version-record.json`, as the release job names the records. A larger file than the largest record is skipped, so no large file under such a name fills memory. | `StoreReleaseFiles.version_records` | [D-1097](../decisions.md#design-points-fixed-before-the-code); any member may drop a file into the folder. |
| Before this computer keeps a folder | The adapter raises `ReleaseFolderUnreachableError`, so the two queries answer 503 «CloudStoreUnavailable» and the download lists nothing. | `StoreReleaseFiles` | The row «A silent cloud store». |
| When PACHA looks | The core's clock ticks once a minute, and `UpdateLook` runs a look at the first tick and then once a day by the trusted clock. A look that fails still counts, so the next one comes a day later. | `UpdateLook`, `Core.look_for_new_version`, `CoreThread.tick` | UC-10 V5.1; [D-592](../decisions.md#phase-2-requirements-september-to-november-2026); [D-371](../decisions.md#records-and-trust). |
| Whose look it is | The look calls `download_new_version` for the person whose key this computer holds, through the enforcement point. A tick counts no look on a computer of no organisation, without a trusted time or with a silent secure store, and logs no line of these, so the first tick after a founding looks at once. | `Core.look_for_new_version` | [D-190](../decisions.md#phase-2-requirements-september-to-november-2026); [D-371](../decisions.md#records-and-trust); the download lists a task for a person. |
| The folder of a person who signs up (open) | `get_required_version` reads the folder that this computer keeps, whatever storage account it names, and a joining computer keeps one only once its sign-up wrote the person file, so it gets 503 before then (UC-44 E1). `folders_shared_with` finds the folders shared with an account, but this read knows no account, and the planner names the task that gives it one ([D-1114](../decisions.md#how-the-coding-runs)). | `StoreReleaseFiles.version_records` | UC-44 E1.1; [D-592](../decisions.md#phase-2-requirements-september-to-november-2026). |
| Which package a computer gets | `newer_version` offers only the record whose package ends with the system's suffix: `.AppImage` on Linux, `.exe` on Windows and `.dmg` on macOS, and a system without an installer is offered nothing. `required_version` still counts the records of every system, since what the record files need does not depend on the installer. | `package_suffix_of`, `ReleaseFolder.newer_version`, `EVERY_PACKAGE` | C46 to C48 of [D-1075](../decisions.md#repository-release-and-documents) give each system its installer, and the release job writes one record for each. |
| The install at the next start | Before it opens a window or starts the core for work, the window runs the packed core once with `--ready-update`, which checks the kept record's signature and the package's SHA-256 again and names the newest version that passes. The window installs only that version and quits, so a new PACHA starts; a fault in the question or the install starts PACHA as it was, and the next start tries again. | `window/src/main/update-install.ts`, `ready-update.ts`, `desktop_shell/install_check.py` | [D-592](../decisions.md#phase-2-requirements-september-to-november-2026); C50 of [D-1075](../decisions.md#repository-release-and-documents); installation stays in Electron ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| What makes the install wait | Nothing runs at a start, so an install at the next start never cuts an exchange or work. A request to restart waits while `list_background_tasks` lists a running or stopping Synchronisation task of the person who asks, or while a page reports work that is not saved, and a core that does not answer counts as an exchange that runs. | `update-gate.ts`, `update-restart.ts`, the bridge's `installUpdate` and `reportUnsavedWork` | [D-592](../decisions.md#phase-2-requirements-september-to-november-2026) sets these two limits: never during an exchange, never with work not saved. |
| Other running work does not make the restart wait | An import or a training run that still runs lets the restart through, since UC-10 V5.2 has the offer warn about records not sent and work still running, and the person decides. The offer names that work from `background_work_running` of `get_update_offer`. | `UpdateRestart`, `DesktopShell.get_update_offer` | UC-10 V5.2; [D-592](../decisions.md#phase-2-requirements-september-to-november-2026). |
| An install that does not start | electron-updater announces a failed install as an «error» event and returns without quitting, and `quitAndInstallOrThrow` turns that event into an `InstallError`. PACHA then takes the single-instance lock again and starts as it was, at the next start and on a request to restart alike. | `quitAndInstallOrThrow`, `UpdaterInstaller` in `update-installers.ts` | [D-592](../decisions.md#phase-2-requirements-september-to-november-2026). A failed install that counted as started would leave PACHA with no window, no tray and no core. |
| The restart offer (open) | No page calls `installUpdate` or `reportUnsavedWork` yet, so the wait for unsaved work holds only once a screen reports its work. Task #316 builds the restart offer of UC-10 V5.2, and its author calls `reportUnsavedWork` for each screen that holds unsaved work. | `bridge.installUpdate`, `bridge.reportUnsavedWork` | UC-10 V5.2; [D-592](../decisions.md#phase-2-requirements-september-to-november-2026). |
| Who installs on each system | electron-updater installs on Linux and Windows from PACHA's feed, which serves the one checked version on the loopback address with the core's SHA-512, so a file changed after the check fails the updater's own check. macOS has an installer of PACHA's own that copies the app out of the disk image, since electron-updater there needs a signed app and the disk image carries an ad hoc signature. | `update-installers.ts`, `update-feed.ts` | [D-1050](../decisions.md#technology-of-the-modules); C47 of [D-1075](../decisions.md#repository-release-and-documents). |
| Removing an app on macOS | The macOS installer removes each app with the system's `rm`, as it copies with `ditto`. | `DiskImageInstaller` in `update-installers.ts` | [D-592](../decisions.md#phase-2-requirements-september-to-november-2026). Electron's file functions read the archive `app.asar` inside an app as a folder, so their recursive remove fails on every installed PACHA. |
| A remove that fails on macOS | A failed remove of a half-made copy, or of the old app after the swap, goes to the error output and keeps the install's result: after a good swap the new app starts, with `PACHA.app.previous` beside it. Each later install removes such a leftover before its swap, and fails while `rm` refuses it, until a person with the right to delete the leftover does so. | `DiskImageInstaller` in `update-installers.ts` | [D-592](../decisions.md#phase-2-requirements-september-to-november-2026); C10 of [D-1066](../decisions.md#rules-of-the-code). A cleanup that reported a failed install would leave the new app in place and start nothing. |
| A disk image that will not detach | After the swap, the macOS installer detaches the disk image as cleanup: a refused detach retries once with `-force`, and one that still fails goes to the error output and keeps its mount folder. The new app starts either way, and after a failed copy the copy's error stays the one thrown. | `DiskImageInstaller` in `update-installers.ts` | [D-592](../decisions.md#phase-2-requirements-september-to-november-2026); C10 of [D-1066](../decisions.md#rules-of-the-code). After the swap the new version is in place, so a failed detach must not report a failed install. |
| Where the public half comes from | The installer carries the release key's public half as `resources/release/public-half.txt`, and the window hands it to the core in `PACHA_RELEASE_PUBLIC_HALF` at each launch, empty when none. A core that receives an empty half, or that no window started, takes `PUBLIC_HALF`, and refuses every version record while that constant is empty. | `coreEnvironment`, `release_public_half`, `scripts/installer.sh` | C50 of [D-1075](../decisions.md#repository-release-and-documents). The update test builds its two installers with a throwaway half. |
| What an update keeps | The install replaces the program only, so the data folder and the computer's key stay ([D-1074](../decisions.md#repository-release-and-documents)). A module file whose tables changed in the new version is rebuilt from the record files at its opening, and no other file is touched (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `tests/integration/installer/test_update.py` | The test installs version 0.1.1 over 0.1.0 with invented data, on each system that builds an installer ([D-1104](../decisions.md#repository-release-and-documents)). On Windows the test sets `PACHA_DATA_DIR` for the account while it runs, because the [NSIS](../architecture.md#background) installer asks Explorer to start version 0.1.1 ([D-1114](../decisions.md#how-the-coding-runs)). |
| The restart | The first exchange after the update applies the record files that the older version left unread for their format. | `FormatReaders`, with the case E6 of [the arrival check](synchronisation-and-membership.md#how-the-arrival-check-decides-what-counts) | [D-592](../decisions.md#phase-2-requirements-september-to-november-2026); UC-10 E6.2 and contract B3 of `synchronise` |

## How a command travels

A command enters through the local API, which calls `DesktopShell`. The service reads the task by its identifier, asks it two questions, and sets the state. The following steps follow `cancel_task` (UC-50 V1; UC-14 V10 and V15 call it too):

1. The local API calls `cancel_task(member, task)`.
2. `DesktopShell` finds the task by its `TaskId`.
3. `DesktopShell` asks the task whether it is at a safe point and which whole units it has finished.
4. `DesktopShell` sets the state to Cancelled at a safe point, and to Stopping otherwise, then keeps the finished units.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant S as DesktopShell
    participant T as BackgroundTask
    API->>S: 1 cancel_task(member, task)
    S->>S: 2 find_task(task)
    S->>T: 3 at_safe_point()
    S->>T: 4 finished_units()
    alt at a safe point
        S->>T: 5 set_state(Cancelled)
    else not yet
        S->>T: 6 set_state(Stopping)
    end
    S->>T: 7 set_kept(units)
```

The command appends no record, because the task row belongs to BC7's own file ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Other modules react from their own subscribers. Models and datasets ends a cancelled training run as Failed and keeps its last checkpoint for seven days, and Media discards a cancelled card import whole.

## How a query travels

A query reads and changes nothing. The query enters through its own address, reads the module's rows or a view, and returns the tuple that its contract states. The following steps follow `get_update_offer` (UC-10 V5):

1. The local API calls `get_update_offer(member)`.
2. `DesktopShell` asks `CloudStorePort` for the newer version record.
3. `DesktopShell` asks `OutboxView` how many records still wait to be sent.
4. `DesktopShell` counts the running tasks in its own rows, and returns the offer.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant S as DesktopShell
    participant C as CloudStorePort
    participant O as OutboxView
    API->>S: 1 get_update_offer(member)
    S->>C: 2 newer_version()
    S->>O: 3 size()
    S->>S: 4 count_running()
    S-->>API: UpdateOffer
```

## Operations by use case

The module has 14 operations: 6 commands and 8 queries. The following table counts them by use case, and an operation that serves two use cases appears under both:

| Use case | Operations | Commands | Queries |
|---|---|---|---|
| UC-10 Synchronise | 3 | `download_new_version` | `get_update_offer`, `list_notices` |
| UC-14 Import media | 1 | `cancel_task` | none |
| UC-16 Review sequence | 1 | none | `list_notices` |
| UC-18 Correct a final record | 1 | none | `list_notices` |
| UC-19 Escalate a sequence | 1 | none | `list_notices` |
| UC-36 Manage people | 1 | none | `list_notices` |
| UC-37 Configure the consensus rule | 1 | none | `list_notices` |
| UC-44 Sign up | 1 | none | `get_required_version` |
| UC-45 Converse on a sequence | 1 | none | `list_notices` |
| UC-47 Calibrate the consensus rule | 1 | none | `list_notices` |
| UC-48 Identify an individual | 1 | none | `list_notices` |
| UC-50 Follow background work | 7 | `cancel_task`, `dismiss_task`, `recover_background_work`, `retry_task` | `get_background_task`, `get_cancel_warning`, `list_background_tasks` |
| UC-51 Consult pending work | 4 | `mark_notices_read` | `get_pending_work`, `list_matches`, `list_notices` |

`list_notices` serves ten use cases, because each of them shows the notices that concern its role.
