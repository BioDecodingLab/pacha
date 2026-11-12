# Models and datasets design: the core holds the rules, the worker runs the models

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

Models and datasets, module BC3, registers models, generates dataset versions, and starts, tracks and judges training runs, evaluations and inference runs. The module is a domain model behind ports and adapters ([D-1050](../decisions.md#technology-of-the-modules)). It keeps its data and rules in the Python core, and the models worker only runs models from job sheets ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The worker never opens a database, so a job has one way in and one way out, on a laptop and on an HPC ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). This page holds the module's 72 design classes, its services and stores, the path of one command and one query, and its 155 operations by use case. [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) lets only this module write its file. [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) has the module read the queue's order through a view of the Desktop shell and send the next job sheet itself. [D-1096](../decisions.md#design-points-fixed-before-the-code) queues a training run on a computer without the training pack.

## Background

The following table defines each technical term this page relies on, with one example from the module:

| Term | Definition | Example |
|---|---|---|
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems. | A dataset version creates its training run and passes the base model as an argument. |
| ports and adapters | An architecture that puts storage and outside systems behind interfaces, the ports, each served by an adapter. | `WorkerPort` hides the models worker, and `JobKitPort` hides the kit for an HPC. |
| anticorruption layer | A translation layer that keeps an outside system's model out of a context's own model. | `ModelSourcePort` maps the categories of a public model onto the organisation's species. |
| job sheet | A message that lists everything one model job needs, so the worker runs it without opening a database. | A training job sheet holds the weights, the paths of the media and the settings. |
| queue (of heavy tasks) | The line of heavy tasks that wait for one computer, each starting by itself when the one before ends. | A second training run waits as Queued while the first holds the GPU. |
| job kit | The bundle that an ML practitioner copies to an HPC: a script, the job sheet and a lock file of exact package versions. | `record_hpc_training_run` records a run that a job kit will run. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | `TaskView` gives the module the order of the queue ([D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| checkpoint (of a module) | The arrival position of the last record a module handled, which the module keeps in its own file. | `ModelsSubscriber` keeps `checkpoint: ArrivalKey` ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| checkpoint (of a training run) | The single file a training run keeps and overwrites after each epoch, with the last state and the best weights so far. | `retry_training_run` continues an Interrupted run from its checkpoint. |
| model | A detector or classifier, imported or trained here, that produces proposals. | A classifier names the detector whose boxes it reads. |
| dataset version | An immutable, hashed record of exactly which media and observations went into a training run. | `generate_dataset_version` records one version of a line. |
| training run | One attempt to train a model on a dataset version with one configuration. | `start_training_run` starts one on this computer. |
| evaluation | One record of how a model does on the organisation's own cameras, with a recommended verdict. | An expert records a verdict on it with `record_verdict`. |
| acceptance target | One of the figures an evaluation is held to at the unseen stations. | `set_acceptance_targets` signs a new version of the targets. |
| current model | The model in use for one job; each job has one current model at a time. | `set_current_model` makes an accepted model the current one for the species job. |
| Queued | The state of a run started while the hardware is busy: it waits in the queue and starts by itself. | `queue_training_run` puts a run in this state. |
| module file (SQLite) | The SQLite file in which one module keeps its data. Only that module writes it, and the other modules read it through its views, opened read-only ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The file of Models and datasets holds the model, run and dataset version rows. |
| local API | The address on this computer through which the Electron window calls the Python core. It has one address for each operation of the catalog ([D-1050](../decisions.md#technology-of-the-modules); S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `start_training_run` has its own address, and the window calls it from the training screen. |
| HPC | A high-performance computer: a cluster that runs large jobs from a queue, often without a screen ([D-477](../decisions.md#phase-2-requirements-september-to-november-2026)). | `record_hpc_training_run` records a run that a job kit will start on one. |

## Design classes

Each arrow shows how the messages of the design travel along its link: `-->` one way, `<-->` both ways, and `--` where no message uses the link yet (Object-Oriented Analysis and Design for Information Systems, §13.6).

The following diagram shows the classes of a model and of the decisions about it:

```mermaid
classDiagram
    class Model {
        <<abstract>>
        name str
        architecture
        licence
        weights_retired bool
    }
    class Detector
    class Classifier
    class Evaluation
    class Verdict
    class ModelDecision {
        <<abstract>>
    }
    class Acceptance
    class Rejection
    class AcceptanceTarget
    Model <|-- Detector
    Model <|-- Classifier
    Model "1" <--> "*" Evaluation : A19
    Evaluation "1" --> "0..1" Verdict : A145
    Model "1" <--> "0..1" ModelDecision : A213
    ModelDecision <|-- Acceptance
    ModelDecision <|-- Rejection
    Evaluation "*" -- "*" AcceptanceTarget : targets A151
```

The following diagram shows the classes of datasets and runs:

```mermaid
classDiagram
    class LineOfVersions
    class DatasetVersion {
        number int
        hash Fingerprint
        seed int
        evidence_level
    }
    class TrainingRun {
        state
        architecture
        batch_size int
    }
    class Epoch
    class Evaluation
    class Model
    class InferenceRun
    class RetrainingRequest
    LineOfVersions "1" <--> "0..1" DatasetVersion : qualified by number A167
    DatasetVersion "1" <--> "*" TrainingRun : A21
    DatasetVersion "1" <--> "*" Evaluation : A143
    TrainingRun "1" -- "*" Epoch : A155
    Model "0..1" <-- "0..1" TrainingRun : A20
    InferenceRun "*" --> "1..*" Model : A18
    Model "1" --> "*" RetrainingRequest : A161
```

The following table says what each of the 72 classes does:

| Class | Kind | What it does |
|---|---|---|
| `Models` | service | Receives each operation of the module from the local API and delegates to the domain classes (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): one address per operation). |
| `ModelsSubscriber` | service | Reacts to records of other modules and keeps the checkpoint (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026); [D-1093](../decisions.md#design-points-fixed-before-the-code): one adapter for each old version of a record type). |
| `Model`, `Detector`, `Classifier` | entity | A registered model with its architecture, size, licence and weights; a detector finds boxes and a classifier reads them. |
| `ModelDecision`, `Acceptance`, `Rejection`, `AcceptanceTarget`, `Verdict` | entity | An expert's decision on a model, the targets an evaluation is held to, and the verdict on an evaluation. |
| `DatasetVersion`, `LineOfVersions`, `BegunVersion`, `HeldMedium`, `ExcludedMedium` | entity | An immutable version, the line of versions it belongs to, a version begun and not yet saved, a medium it keeps with its station and survey when saved, and a medium it excludes with a reason. |
| `CarriedField`, `StationPlacement`, `CategoryDecision` | entity | One field that a version carries, where the version puts one station, and what an expert decided for one category of a target field. |
| `TrainingRun`, `Epoch`, `Evaluation`, `InferenceRun` | entity | A training run with its epochs, an evaluation, and an inference run, each with its states. |
| `RetrainingRequest`, `RetrainingScope`, `RequestWithdrawal` | entity | A request for retraining, its scope, and its withdrawal. |
| `JobSetting`, `ModelUse`, `DetectorUse` | entity | The current and the comparison model of a job; the role of a model in a run and whether it was untested then; the detection threshold and the sequences drawn for a version. |
| `AcceptedCategory`, `AutomationWithdrawal`, `CategoryMetric`, `FieldMetric`, `JudgedTarget`, `FileDeletedForGood` | entity | What an acceptance records for one category, the withdrawal of a category's automation, the figures of one category and of one field at an epoch, a target as one evaluation was judged on it, and the record that a retired weights file is gone ([D-895](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `Prediction`, `BoxPrediction`, `CropPrediction`, `PredictedCategory` | entity | What a model predicted for a medium: a box, or the top categories of a crop. |
| `ReviewNotice`, `DecisionNotice`, `ChoiceNotice` | entity | The notice that an expert is reviewing an evaluation, deciding on a model or choosing the model of a job, so that another expert reads her name. |
| `JobSheet`, `DatasetDraft`, `ModelTiming`, `Interval`, `ReviewQueueEntryRecord` | value | The job sheet ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)) and the other values the design needs. |
| `TrustedClock`, `RecordOutbox` | service | The cloud store's time ([D-371](../decisions.md#records-and-trust)) and the outbox of BC2 (strike S9). |
| 20 views | view | Read media, deployments, stations, answers, fields, people and the other data that the module needs from other modules ([D-1038](../decisions.md#technology-of-the-modules)). |
| `WorkerPort`, `JobKitPort`, `ModelSourcePort`, `CloudStorePort` | port | The models worker, the HPC kit, the public sources of models and the cloud store ([D-1063](../decisions.md#rules-of-the-code): a protocol for every outside service). |

## Services and stores

The following table lists where the module keeps and reads its data:

| Part | What it holds or does | Decision |
|---|---|---|
| SQLite file of Models and datasets | The model, dataset version, run, evaluation, request and setting rows. Only this module writes it. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Models worker | Runs detection, tracking, filling, inference, training and evaluation from a job sheet, reads the media files, and returns the model and its metrics; the core turns them into signed records. | [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), S10 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `WorkerPort` | Submits a job sheet to the worker, measures a model and stops a job. | [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `JobKitPort` | Writes the kit that an HPC runs; the kit carries a lock file of exact package versions. | [D-477](../decisions.md#phase-2-requirements-september-to-november-2026), S3 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `ModelSourcePort` | Checks that a public model runs, stores its weights and reads its categories. | S12 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Training pack | The installer carries ONNX Runtime only. PyTorch comes as a signed training pack to computers that train. | S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `TaskView` of the Desktop shell | Gives the order of the queue; when a heavy run ends, this module sends the next job sheet itself. | [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `ModelsSubscriber` | Handles 37 reactions of the contracts: it classifies the sequences of a new card, reads changed deployments for the scope of a dataset version, blanks the value of a blanked answer in every version that holds it, and ends a cancelled run. | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |

[D-1096](../decisions.md#design-points-fixed-before-the-code) sets the rule for a computer without the training pack. `start_training_run` asks `TaskView` who holds the hardware, then checks whether this computer holds the pack. Without it, the run is Queued, no job sheet goes yet, and the Desktop shell downloads the pack as background work. The core sends the job sheet once the signature of the pack checks, and a failed download ends the run Failed with the stop reason `TrainingPackNotDownloaded`. The contracts of `start_training_run`, `queue_training_run`, `start_experiment_series` and `start_evaluation` carry that stop reason.

## How a command travels

A command enters through the local API, which calls `Models`. The service reads views and its own rows, delegates to the domain classes, appends the records, and submits the job. The following steps follow `start_training_run` (UC-29):

1. The local API calls `start_training_run(ml_practitioner, configuration)`.
2. `Models` asks `TaskView` who holds the hardware and checks whether this computer holds the training pack. It then finds the dataset version and the base model in its own rows.
3. The dataset version creates the `TrainingRun`, because it is the mandatory side of A21, and the service appends the run. The run is Running, or Queued without the training pack.
4. With the training pack, the service reads the media paths from `MediaView` and creates the `JobSheet`.
5. `Models` submits the job sheet through `WorkerPort`. Without the pack, the sheet goes once the signature of the pack checks.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant M as Models
    participant T as TaskView
    participant V as DatasetVersion
    participant R as TrainingRun
    participant O as RecordOutbox
    participant D as MediaView
    participant J as JobSheet
    participant W as WorkerPort
    API->>M: 1 start_training_run(ml_practitioner, configuration)
    M->>T: 2 holder_of_hardware()
    M->>M: 3 holds_training_pack()
    M->>V: 8 start_training(configuration, started_by, started_at, base_model_size)
    V->>R: 8.2 create(configuration, tracks, state Running or Queued)
    M->>O: 9 append(run)
    opt this computer holds the training pack
        M->>D: 10 media_paths(dataset_version)
        M->>J: 11 create(kind Training, run, weights, media_paths, settings)
        M->>W: 12 submit(sheet)
    end
```

The worker returns the model and its metrics to the core, and the core turns them into signed records (S10 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Other modules react from their own subscribers, and the Desktop shell lists the run as background work with its progress ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

## How a query travels

A query reads the module's rows or a view and changes nothing. The following steps follow `get_queue_position` (UC-29):

1. The local API calls `get_queue_position(ml_practitioner, training_run)`.
2. `Models` finds the run in its own rows.
3. `Models` asks `TaskView` for the computer, the task that holds the hardware, the runs ahead and the time the run should start.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant M as Models
    participant T as TaskView
    API->>M: 1 get_queue_position(ml_practitioner, training_run)
    M->>M: 2 find_run(training_run)
    M->>T: 3 queue_position_of(run)
    M-->>API: QueuePosition
```

The queue belongs to the Desktop shell ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), so the module reads its order and never writes it.

## Operations by use case

The module has 155 operations: 49 commands and 106 queries. The following table counts them by use case, and an operation that serves two use cases appears under both:

| Use case | Operations | Commands | Queries | Commands named |
|---|---|---|---|---|
| UC-02 Annotate sequence | 2 | 1 | 1 | `recompute_proposals` |
| UC-08 Generate dataset | 9 | 4 | 5 | `abandon_dataset_version`, `begin_dataset_version`, `delete_dataset_version` and 1 more |
| UC-14 Import media | 1 | 0 | 1 | none |
| UC-20 Prioritise sequences for annotation | 1 | 0 | 1 | none |
| UC-21 Analyse observations | 1 | 1 | 0 | `doubt_model_label` |
| UC-24 Review the evaluation | 8 | 3 | 5 | `end_review_notice`, `post_review_notice`, `record_verdict` |
| UC-25 Accept the model | 19 | 7 | 12 | `accept_model`, `end_decision_notice`, `post_decision_notice` and 4 more |
| UC-26 Set the current model | 16 | 5 | 11 | `post_choice_notice`, `set_comparison_model`, `set_current_model` and 2 more |
| UC-27 Delete model weights | 8 | 2 | 6 | `delete_model_weights`, `delete_retired_weight_files` |
| UC-28 Import an external model | 14 | 3 | 11 | `delete_model`, `import_external_model`, `update_category_mappings` |
| UC-29 Train the model | 28 | 10 | 18 | `cancel_training_run`, `configure_training_run_from_checkpoint`, `delete_model` and 7 more |
| UC-30 Read the training results | 5 | 0 | 5 | none |
| UC-31 Compare the training results | 7 | 0 | 7 | none |
| UC-32 Run the evaluation | 20 | 7 | 13 | `cancel_evaluation`, `delete_evaluation`, `fail_evaluation` and 4 more |
| UC-33 Run inference | 13 | 4 | 9 | `cancel_inference_run`, `record_hpc_inference_run`, `retry_inference_run` and 1 more |
| UC-34 Trigger retraining | 9 | 3 | 6 | `add_scope_to_retraining_request`, `trigger_retraining`, `withdraw_retraining_request` |
| UC-38 Report on dataset versions | 2 | 0 | 2 | none |
| UC-39 Report on evaluations | 4 | 1 | 3 | `retry_evaluation` |
| UC-40 Report on inference runs | 2 | 0 | 2 | none |

Use case UC-29 holds 28 operations, and UC-32, UC-25 and UC-26 hold 20, 19 and 16.
