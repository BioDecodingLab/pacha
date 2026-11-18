# Desktop shell design: the core holds the work lists, the window shows them

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

The Desktop shell, module BC7, keeps the background work, the queue of heavy tasks, the notices and the measurement log in the Python core. They live in its own SQLite file, so PACHA recovers from one place after a power cut ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The Electron window only shows these lists through the local API, and installation and self-update stay in Electron ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). This page holds the module's 16 design classes, its services and stores, the path of one command and one query, and its 14 operations by use case. [D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) keeps PACHA in the system tray when the window closes, so long work finishes unattended. [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) lets Models and datasets read the order of the queue through a view of the shell. [D-1097](../decisions.md#design-points-fixed-before-the-code) names the record of a new PACHA version «version record», so «release record» keeps its meaning for the export. The code now lists every module's long work through one kernel protocol, keeps each person's change to a task or a notice apart from the rows that records give, and turns a refused record of the main journey into a notice for its author.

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
| version record | The record of a new version of PACHA that the shared folder holds. | `download_new_version` reads it, checks its signature and downloads the version in the background ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| checkpoint (of a module) | The arrival position of the last record a module handled, which the module keeps in its own file. | `DesktopShellSubscriber` keeps `checkpoint: ArrivalKey`, so a record seen twice changes nothing ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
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

The following table says what each of the 16 classes does:

| Class | Kind | What it does |
|---|---|---|
| `DesktopShell` | service | Receives each operation of the module from the local API and does its work itself (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): one address per operation). |
| `DesktopShellSubscriber` | service | Reacts to records of other modules and keeps the checkpoint (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `BackgroundTask` | entity | One unit of background work with its kind, state, kept units and owner; offers `at_safe_point`, `set_state` and `describe`. |
| `ProgressRecord` | entity | The small record that a running training run writes after each epoch, so that any computer of the organisation shows its progress ([D-924](../decisions.md#phase-2-requirements-september-to-november-2026); strike S12, [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The class diagram gives it no attributes or links yet. |
| `HardwareQueue` | service | The queue of heavy tasks, with one instance; answers `is_held` ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `Notice` | entity | A notice for one person that she marks read ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `VersionRecord` | value | The record of a newer PACHA version in the shared folder ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1097](../decisions.md#design-points-fixed-before-the-code)). |
| `MeasurementEvent` | entity | One entry of the measurement log ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `PeopleView`, `PendingWorkView`, `OutboxView`, `SearchView`, `StorageAccountView` | view | Read the roles, the waiting work, the size of the outbox, the searchable names and the storage account of other modules ([D-1038](../decisions.md#technology-of-the-modules): a module reads another's data only through its views). |
| `TaskView` | view | Offers the order of the queue to Models and datasets ([D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `CloudStorePort` | port | Reads and downloads the version records of the shared folder ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026); [D-1063](../decisions.md#rules-of-the-code): a protocol for every outside service). |
| `DiskLockPort` | port | Checks the disk lock when PACHA opens ([D-959](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA checks at every start that the disk is locked). |

[D-1097](../decisions.md#design-points-fixed-before-the-code) reserves «release» for the export's record, so the two methods of `CloudStorePort` that find and fetch a new version of PACHA are `newer_version` and `fetch_version`.

## Services and stores

The following table lists where the module keeps and reads its data:

| Part | What it holds or does | Decision |
|---|---|---|
| SQLite file of BC7 | The task rows with their progress, the notice rows, the kept changes of the commands, the queue and the measurement log. Only BC7 writes it. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Local API | Carries each operation to `DesktopShell`; the window calls it and shows the answer. | S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Views read by BC7 | Five views of other modules, opened read-only. | [D-1038](../decisions.md#technology-of-the-modules) |
| `TaskView` offered by BC7 | Models and datasets reads the queue's order and sends the next job sheet itself. | [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Outbox | Not used: the rows of BC7 are not records of a record file, so no command appends to the outbox. | [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |

## What the code keeps beyond the design

The class diagram gives the task, the notice and the queue their attributes; the code adds what listing them needs. The following table lists each point the code decides, with its reason:

| Point | What the code does | Where | Reason |
|---|---|---|---|
| One way to start a task | Each module calls `BackgroundWork.start` when long work begins and reports whole units through `TaskProgress.advance`, which answers whether to go on. `ShellWork` serves both over the shell's file, so the task shows at once. | `shared_kernel/work.py`, `desktop_shell/work.py` | QA-9; [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Time left | The units left take the time that the units done took per unit, so 30 of 120 files in 10 minutes leave 30 minutes. The working time comes from a counter that a change of the clock's setting cannot move. | `Progress.time_left` | QA-9, TC-16 |
| Kept changes | The five commands write `task_change` and `notice_read`, which a replay never clears. Against a record, the later of the two by PACHA's trusted time shows, and a tie shows the change. | `desktop_shell/store.py`, `shown_change` | The planner's ruling of 18 November 2026 under [D-1114](../decisions.md#how-the-coding-runs) |
| A report replaces a change | Each report of an end or a resume deletes the task's kept change, except that a resume keeps a cancel made after the retry. A report through `advance` keeps the change, so a cancelled task shows Stopping until its module calls `stopped`. | `desktop_shell/work.py`, `store.drop_change` | A report follows the command on this computer, while the trusted time may stand still or step back a second between them ([D-371](../decisions.md#records-and-trust)). A module learns of a retry only when it reads the list, so the person may cancel before the resume (UC-50 V1.2, E2.1). |
| Retry | A retry asks the other modules for the acts since the module's last report, which the recovery's change never moves. A retry that finds no act shows no reason to start again, even after an earlier retry that found one. | `event_since_stop`, `DesktopShell.retry_task` | UC-50 V2.2; Q2 of `retry_task` is silent on a retry that finds no act. |
| Start again | A reason to start again sets the units done and the working time back to 0, which `TaskProgress.progress` hands to the module at `resume`. | `set_restart_reason` | UC-50 V2.2 |
| Safe point | Only a queued task stops at once. A running task shows Stopping until its module calls `stopped` at its next whole unit. | `BackgroundTask.at_safe_point` | UC-50 E2.1; [D-570](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Queue of heavy tasks | A long run waits while another long run runs or stops. A quick request never waits, and the waiting long runs keep their order. | `HardwareQueue` | S7 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Refused acts | An arrived record of the main journey that does not count lists one notice, «RecordNotCounted», for its author. The notice's identifier comes from the record, so a second handing adds nothing. | `RefusedActNotice` in `desktop_shell/subscriber.py` | [D-370](../decisions.md#records-and-trust), C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Outside facts | Whether a person's access holds, and which act since a stop makes a retry start again, come through the port `ShellReadings`, which PACHA's start composes from the other modules' views. | `desktop_shell/ports.py` | UC-50 V2.2 and V3.1; C12 of [D-1066](../decisions.md#rules-of-the-code) |

The import, the export and the synchronisation show as background work through `BackgroundWork.start`, never through their records. Their records come only when the work ends, and each computer lists only its own work (UC-50). The rule change's notice to every coordinator waits, since `NoticeKind` holds no kind for it and the planner decides one.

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
| UC-44 Sign up | 1 | none | `get_required_version` |
| UC-47 Calibrate the consensus rule | 1 | none | `list_notices` |
| UC-48 Identify an individual | 1 | none | `list_notices` |
| UC-50 Follow background work | 7 | `cancel_task`, `dismiss_task`, `recover_background_work`, `retry_task` | `get_background_task`, `get_cancel_warning`, `list_background_tasks` |
| UC-51 Consult pending work | 4 | `mark_notices_read` | `get_pending_work`, `list_matches`, `list_notices` |

`list_notices` serves seven use cases, because each of them shows the notices that concern its role.
