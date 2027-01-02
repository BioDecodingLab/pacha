# Models and datasets design: the core holds the rules, the worker runs the models

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

Models and datasets, module BC3, registers models, generates dataset versions, and starts, tracks and judges training runs, evaluations and inference runs. The module is a domain model behind ports and adapters ([D-1050](../decisions.md#technology-of-the-modules)). The module keeps its data and rules in the Python core, and the models worker only runs models from job sheets ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The worker never opens a database, so a job has one way in and one way out, on a laptop and on an HPC ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). This page holds the module's 72 design classes, its services and stores, the path of one command and one query, and its 158 operations by use case.

[D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) lets only this module write its file. [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) has the module read the queue's order through a view of the Desktop shell and send the next job sheet itself. [D-1096](../decisions.md#design-points-fixed-before-the-code) queues a training run on a computer without the training pack. The worker exists as the package `pacha_worker`: it takes job sheets over a pipe, runs detectors with ONNX Runtime, names their boxes with the classifiers that a sheet lists and returns the boxes with those names, quick jobs first (S7 and S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The worker also trains classifiers with PyTorch from the training pack, writes a checkpoint after each epoch and exports each trained model to ONNX, and it scores evaluations with ONNX Runtime ([D-1045](../decisions.md#phase-3-domain-modelling-november-2026), S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Right after a card's import, the core runs the current detector over the card's sequences on the computer that imported it, and turns the boxes into signed proposal records ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026)). The core also stores each model's weights: `ModelSource` downloads a public model of the release's table, or copies a file that a person gives, into a folder named by the model's identifier (S6 and S12 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

## Background

The following table defines each technical term this page relies on, with one example from the module:

| Term | Definition | Example |
|---|---|---|
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems. | A dataset version creates its training run and passes the base model as an argument. |
| ports and adapters | An architecture that puts storage and outside systems behind interfaces, the ports, each served by an adapter. | `WorkerPort` hides the models worker, and `JobKitPort` hides the kit for an HPC. |
| anticorruption layer | A translation layer that keeps an outside system's model out of a context's own model. | `ModelSourcePort` maps the categories of a public model onto the organisation's species. |
| job sheet | A message that lists everything one model job needs, so the worker runs it without opening a database. | A training job sheet holds the weights, the paths of the media and the settings. |
| read frame | A frame of a clip that the detector reads: one each second from the clip's start, or one every stride of frames (W23). | A clip of 15 seconds read once a second has 16 of them. |
| stride | The organisation's number of frames from one read frame to the next, which takes the place of the second ([D-252](../decisions.md#phase-2-requirements-september-to-november-2026)). | A clip with 30 frames a second and a stride of 15 gives a read frame every half second. |
| queue (of heavy tasks) | The line of heavy tasks that wait for one computer, each starting by itself when the one before ends. | A second training run waits as Queued while the first holds the GPU. |
| job kit | The bundle that an ML practitioner copies to an HPC: a script, the job sheet and a lock file of exact package versions. | `record_hpc_training_run` records a run that a job kit will run. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | `TaskView` gives the module the order of the queue ([D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| checkpoint (of a module) | The arrival position of the last record a module handled, which the module keeps in its own file. | `ModelsSubscriber` keeps `checkpoint: ArrivalKey` ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| checkpoint (of a training run) | The single file a training run keeps and overwrites after each epoch, with the last state and the best weights so far. | `retry_training_run` continues an Interrupted run from its checkpoint. |
| model | A detector or classifier, imported or trained here, that produces proposals. | A classifier names the detector whose boxes it reads. |
| dataset version | An immutable, hashed record of exactly which media and observations went into a training run. | `generate_dataset_version` records one version of a line. |
| unit (of stations) | Stations that share near-identical media and go to one side of the split together (UC-08 E5). A check counts the unit as one station. | Two cameras a few metres apart on the banks of a stream form one unit, and holding both back counts as one of the three stations required. |
| evidence level | How much agreement a field needs to enter a dataset version: Final fields only, those and the fields an expert answered, or every human answer ([D-529](../decisions.md#phase-2-requirements-september-to-november-2026), [D-530](../decisions.md#phase-2-requirements-september-to-november-2026)). | At the first level a count that is still Open in a sequence stays out of the version. |
| training run | One attempt to train a model on a dataset version with one configuration. | `start_training_run` starts one on this computer. |
| evaluation | One record of how a model does on the organisation's own cameras, with a recommended verdict. | An expert records a verdict on it with `record_verdict`. |
| acceptance target | One of the figures an evaluation is held to at the unseen stations. | `set_acceptance_targets` signs a new version of the targets. |
| current model | The model in use for one job; each job has one current model at a time. | `set_current_model` makes an accepted model the current one for the species job. |
| Queued | The state of a run started while the hardware is busy: it waits in the queue and starts by itself. | `queue_training_run` puts a run in this state. |
| module file (SQLite) | The SQLite file in which one module keeps its data. Only that module writes it, and the other modules read it through its views, opened read-only ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The file of Models and datasets holds the model, run and dataset version rows. |
| local API | The address on this computer through which the Electron window calls the Python core. It has one address for each operation of the catalog ([D-1050](../decisions.md#technology-of-the-modules); S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `start_training_run` has its own address, and the window calls it from the training screen. |
| ONNX Runtime | The library that runs a model saved in the open ONNX format, on the processor of any computer; the installer carries it and no PyTorch (C49 of [D-1075](../decisions.md#repository-release-and-documents)). | The worker runs MegaDetector v6 in ONNX through it. |
| early stopping | The rule that ends a run once a set number of epochs pass without a new lowest validation loss, counted only after the learning rate has fallen below half its top ([D-821](../decisions.md#phase-2-requirements-september-to-november-2026), [D-923](../decisions.md#phase-2-requirements-september-to-november-2026)). | A run of 50 epochs, best at epoch 12, starts counting at epoch 27 and stops after epoch 36. |
| ONNX export | A trained model written in the open ONNX format, which ONNX Runtime runs on any computer without PyTorch ([D-1045](../decisions.md#phase-3-domain-modelling-november-2026)). | The worker writes `model.onnx` beside `model.pt` at the end of a run. |
| letterbox | A photo scaled to fit a model's square input without distortion, with grey around it. | A photo of 2048 by 1536 pixels enters a detector of 640 as 640 by 480, with 80 rows of grey above and below. |
| overlap suppression | The rule that drops a box when a better box of the same category covers most of it, measured as the area they share over the area they cover together. | Two boxes on one tapir that overlap by 0.62 leave only the better one. |
| public model table | The list of public models that a release can download, each with its source, name, version, size, the address of its weights file and that file's SHA-256 (S12 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The first line is the Ultralytics build of MegaDetector v6, of size `MDV6-yolov9-c`, from Microsoft AI for Good. |
| SHA-256 | A fingerprint of 64 hexadecimal digits that a file's bytes give; another byte gives another fingerprint. | The adapter drops a download whose bytes give a fingerprint other than the table's. |
| part file | The file where a download keeps the bytes that arrived, so that a new try continues from them. | A download that stops at 131,072 bytes of 101,437,043 continues at the next import with `Range: bytes=131072-`. |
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
| `AcceptedCategory`, `AutomationWithdrawal`, `CategoryMetric`, `FieldMetric`, `JudgedTarget`, `FileDeletedForGood` | entity | What an acceptance records for one category, the withdrawal of a category's automation, the figures of one category and of one field at an epoch, a target as one evaluation was judged on it, and the record that a retired weights file is gone, with its size in bytes, `space_freed` ([D-895](../decisions.md#phase-2-requirements-september-to-november-2026)). Each row of `accepted_category` also names its `acceptance` and its `category`, from which Annotation reads what a current model automated ([D-839](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `Prediction`, `BoxPrediction`, `CropPrediction`, `PredictedCategory` | entity | What a model predicted for a medium: a box, or the top categories of a crop. |
| `ReviewNotice`, `DecisionNotice`, `ChoiceNotice` | entity | The notice that an expert is reviewing an evaluation, deciding on a model or choosing the model of a job, so that another expert reads her name. |
| `JobSheet`, `DatasetDraft`, `ModelTiming`, `Interval`, `ReviewQueueEntryRecord` | value | The job sheet ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)) and the other values the design needs. `ReviewQueueEntryRecord` must carry `model_label` for a doubted model label, or [Annotation](annotation.md#what-annotation-reads-of-the-models) sends the doubt to the experts. |
| `TrustedClock`, `RecordOutbox` | service | The cloud store's time ([D-371](../decisions.md#records-and-trust)) and the outbox of BC2 (strike S9). |
| 20 views | view | Read media, deployments, stations, answers, fields, people and the other data that the module needs from other modules ([D-1038](../decisions.md#technology-of-the-modules)). |
| `WorkerPort`, `JobKitPort`, `ModelSourcePort`, `CloudStorePort` | port | The models worker, the HPC kit, the public sources of models and the cloud store ([D-1063](../decisions.md#rules-of-the-code): a protocol for every outside service). |

## Services and stores

The following table lists where the module keeps and reads its data:

| Part | What it holds or does | Decision |
|---|---|---|
| SQLite file of Models and datasets | The model, dataset version, run, evaluation, request and setting rows. Only this module writes it. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Models worker | The package `pacha_worker`, a process of its own, runs a job sheet's model on its media files and returns the results, which the core turns into signed records. The worker runs detectors, classifiers on their boxes, the filling model, training and evaluation. | [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), S10 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `WorkerPort` | Submits a job sheet to the worker, measures a model and stops a job. `WorkerProcess` in `adapters.py` serves it, and `FakeWorker` in `tests/support/worker.py` stands in for it in the other modules' tests. | [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| `JobKitPort` | Writes the kit that an HPC runs; the kit carries a lock file of exact package versions. | [D-477](../decisions.md#phase-2-requirements-september-to-november-2026), S3 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `ModelSourcePort` | Checks that a public model or a file runs, gives its size and categories, lists the public models of the table, stores its weights in the model's folder and reports how its last download ended. `ModelSource` serves it, and `FakeSource` stands in for it in the tests. | S6 and S12 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-920](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `CloudStorePort`, `CloudFiles`, `StoreRoom` | Remove a retired weights file for good, tell whether the cloud store still holds it, how large it is and whether an account may delete it, and give the local store's free room. Synchronisation and membership lists the weights files that `CloudFileView` reads (task S15), and task MD-FILES gives the first two their adapters, with the bytes of a weights file that `CloudFiles.file_size` reads. `MediaView.free_room` serves the third from the disk of the data folder's `media` folder, in megabytes. | [D-895](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `ModelStore` in `store.py` | Reads the module's file for the commands and the queries: a model and its summary, its uses with their times, the runs that need its weights and the waiting deletions. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `records.py` | Writes the records `Model`, `ModelRemoval`, `WeightsDeletion` and `FileDeletedForGood`, and holds their handlers. | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1093](../decisions.md#design-points-fixed-before-the-code) |
| `DatasetSources` | Reads the dataset settings and what a request's scope holds: each station with its tracks, unit, habitat, locality, media, categories and the facts of its answers, the species field, the carried fields, the detectors that drew boxes and the media that the scope leaves out. Annotation's, Media's and the Field register's views will serve it; until then `ModelsPartsNotBuilt` answers 501, and tests use `FakeSources`. | [D-1038](../decisions.md#technology-of-the-modules), [D-529](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `People` | Gives the roles in force of a person, which `delete_dataset_version` reads to find a coordinator. `PeopleView` serves it, and tests use `FakePeople`. | [D-1038](../decisions.md#technology-of-the-modules) |
| `datasets.py`, `evidence.py`, `version_records.py`, `version_store.py` | The rules of the draw, the rule that selects the answers by evidence level, the records of lines, versions and begun versions with their handlers, and the reads of the versions in the module's file. `previews.py`, `scope_facts.py`, `version_reads.py`, `version_reports.py`, `result_reads.py` and `results.py` hold the rules and reads of the queries of QV1 to QV22. | [D-556](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `VersionViews` | Gives the code, locality and habitat of a station as a reader's role allows, a person's name and the role she held when she saved, the names of fields, the fields marked restricted since, the examples per category of the answers and the media that moved, are absent or show people. The views of the other modules will serve it; `ModelsViewsNotBuilt` refuses until then, and tests use `FakeVersionViews`. | [D-1038](../decisions.md#technology-of-the-modules), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| `SequenceViews` | Lists the sequences of a scope with their deployments and cards, the sequences of a card, the batches that hold sequences and what runs proposed for them. Media's and Annotation's views will serve it; tests use `FakeSequenceViews`. | [D-1038](../decisions.md#technology-of-the-modules), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| `JobValues` | Says whether a field exists, which of its values a category's name matches and which field is the species field. Task MD-VALUES serves them from Annotation's `FieldView` and `FieldValueView`; tests use `FakeFields`. | [D-1038](../decisions.md#technology-of-the-modules), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| `RetiredValues` | Says which of a set of values the organisation retired. Annotation's `FieldValueView` serves it in the running core; tests use `FakeFields`. | [D-1038](../decisions.md#technology-of-the-modules), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| `HardwareFit` | Gives the hardware that a model size needs and how many times slower this computer runs it, which the catalog files as hardware data. Task MD-HARDWARE serves it; until then no adapter does, and tests use `FakeHardware`. | [D-1050](../decisions.md#technology-of-the-modules), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| Training pack | The installer carries ONNX Runtime only. PyTorch comes as a signed training pack to computers that train. | S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `TaskView` of the Desktop shell | Gives the order of the queue; when a heavy run ends, this module sends the next job sheet itself. | [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `CardClassifications` | Starts the run after a card's import and the runs that a person starts, cancels or retries, starts again a run whose sequences a regrouping removed, lists each as background work and turns the worker's results into InferenceRun and Proposal records. The bodies of those two records live in `run_bodies.py`, and `RunTasks` keeps the list in step with them. | [D-833](../decisions.md#phase-2-requirements-september-to-november-2026), S10 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `TrackFilling`, `FillingModelPort` | Send the filling model's job for each box a person placed and each stretch to fill, and write the filled boxes as records. `LocalFillingModel` serves the port from the folder `filling` of the folder of models; tests use `FakeFilling`. | [D-469](../decisions.md#phase-2-requirements-september-to-november-2026), S10 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `ReferencePhotoChecks` | Runs the current detector on each reference photo that an expert gave on this computer, and marks a photo that shows a person not public. | [D-966](../decisions.md#phase-2-requirements-september-to-november-2026), S7 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `setting_rules.py`, `setting_rows.py`, `job_settings.py` | The comparison model in force and whether a model was ever current, the rows of the standing choices, and the records of UC-26 with their handlers. In the shared kernel, `setting_chains.py` picks the choices that stand, and `seen_versions.py` keeps what each expert was last shown. | [D-832](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `comparison.py`, `comparison_reads.py` | The rules of the comparison of a job's models, of the suggested trade-off and of the preview of a threshold, and the reads of evaluations, acceptances and choice notices behind them. | [D-818](../decisions.md#phase-2-requirements-september-to-november-2026), [D-965](../decisions.md#consensus-and-review) |
| `TimingLog` | Gives the time that this computer measured for 1,000 media of each model. `ShellTimingLog` serves it from the measurement log of the Desktop shell; tests use `FakeTimingLog`. | [D-1038](../decisions.md#technology-of-the-modules), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| `DetectorResults` | Gives a detector's stored results, with the best score of each, and the sequences that nobody has answered. No view serves it yet, since no module keeps a detector's stored boxes; tests use `FakeDetectorResults`. | [D-1038](../decisions.md#technology-of-the-modules), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| `TimingLine`, `ModelTimings` | Time models as background work: the thread apart searches this computer's photos, runs each model over the core's one worker and keeps each speed in `TimingStore`. An expert's timing also hands back a record, a plan's timing writes none, and tests use `FakeWorker`. | [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-836](../decisions.md#phase-2-requirements-september-to-november-2026), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| `CoordinatorsInForce` of the shared kernel | Tells whether a record's author was a coordinator when it arrived, or earlier if a decision counts it. `CoordinatorsInForceView` serves it from the people view of Synchronisation and membership. | [D-190](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `ModelFilesPort` | Gives the weights, input size and categories of a stored model. `LocalModelFiles` serves it to `CardClassifications` and `ReferencePhotoChecks` from the model's folder; tests use `FakeModelFiles`. | S6 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `RunScopes`, `InferenceLine` | Give the sequences of the cards, deployments, survey and batches that a person chose, and serve the line of runs (`CardClassifications`). `ViewRunScopes` serves the first from the views of Annotation, Media and the Field register; tests use `FakeScopes`. | [D-1038](../decisions.md#technology-of-the-modules), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| `RunViews`, `PlanViews` | Give the names, proposals and progress of a report, and the media, settings and queue of a plan. `RunReportViews` and `RunPlanViews` serve them over the line and the views; tests use `FakeRunViews`. | [D-1038](../decisions.md#technology-of-the-modules), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| `OptionViews` | Gives the cards, deployments, batches and names of jobs that a person picks from before a run. `RunOptionViews` serves it from the views of Media, the Field register and Annotation; tests use `FakeOptionViews`. | [D-1038](../decisions.md#technology-of-the-modules), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| `RunFields` | Says which fields' models run, which values stand for an animal and which name a sensitive species. `AnnotationRunFields` serves it from Annotation's `FieldView` and `FieldValueView`; tests use `FakeRunFields`. | [D-1038](../decisions.md#technology-of-the-modules), [D-980](../decisions.md#phase-2-requirements-september-to-november-2026), C12 of [D-1066](../decisions.md#rules-of-the-code) |
| `ModelsSubscriber` | Handles 37 reactions of the contracts: it keeps the boxes of each track and the stretches to fill, owes the check of each reference photo, classifies the sequences of a new card, reads changed deployments for the scope of a dataset version, and ends a cancelled run. It also keeps the blanked answers, the accepted proposals and the deployments of moved media, as the section [What the acts of other modules change](#what-the-acts-of-other-modules-change-uc-08-uc-14-uc-34-uc-43) says. | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |

[D-1096](../decisions.md#design-points-fixed-before-the-code) sets the rule for a computer without the training pack. `start_training_run` asks `TaskView` who holds the hardware, then checks whether this computer holds the pack. Without it, the run is Queued, no job sheet goes yet, and the Desktop shell downloads the pack as background work. The core sends the job sheet once the signature of the pack checks, and a failed download ends the run Failed with the stop reason `TrainingPackNotDownloaded`. The contracts of `start_training_run`, `queue_training_run`, `start_experiment_series` and `start_evaluation` carry that stop reason.

## How a model is imported and deleted (UC-27, UC-28)

A command checks its rules, appends one record and returns; the subscriber then keeps each record as a row of its own and derives the model's row from the rows that remain. An act counts only once its record arrives and passes the check, so a refused act removes only its own row ([D-370](../decisions.md#records-and-trust), [D-853](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table lists what the code decides beyond the design:

| Point | What the code does | Reason |
|---|---|---|
| Change of mapping | A new `Model` record carries the whole model and supersedes its latest record. The latest record by trusted time wins, the record's identifier breaking a tie. | The internal sequence diagram writes one superseding record; the time order is the same on every computer ([D-371](../decisions.md#records-and-trust)). |
| Guesses that protect stations | The Field register reads `proposed_by` and `model_category` of each `Proposal` and `mapped_value` of each `Model` record, so a new mapping also names the earlier guesses (UC-28 V4.2). An evaluation that keeps a guess writes the `sequence`, `proposed_by`, `model_category` and `names_sensitive_species` of a `Proposal`, so that the same reaction reads it (task MD5). | [D-949](../decisions.md#privacy-and-storage), [D-355](../decisions.md#privacy-and-storage) |
| Removal of a model | The model stays as a row with its removal, and leaves every list once the removal counts; its weights are then retired. | A deletion is a record of removal ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)), and UC-28 V1.2 still shows the removed model and its weights. |
| Model in use | `delete_model` keeps a model that an evaluation, an inference run or an acceptance used, the current model of a job, the detector of a classifier that is not removed, and the base of a training run in any state. The model that a training run made is no use of it, so UC-29 V2.1 deletes it and the run stays Finished. | Work done keeps its records ([D-216](../decisions.md#phase-2-requirements-september-to-november-2026)), and the chain of bases stays whole ([D-888](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Waiting deletion of weights | A deletion that has not arrived refuses a second one, and the weights are retired only when it counts. | UC-27 E3 and E5. |
| Removal of the file | `delete_retired_weight_files` removes each retired file whose account may delete it and records `FileDeletedForGood` with the file's size in bytes, `space_freed`. The two deletions call it for their own model, which removes nothing while their record waits. | The first PACHA whose account may delete the file removes it ([D-895](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Licence | MIT, Apache-2.0 and the other licences of `OPEN_LICENCES` forbid nothing. A text that names a non-commercial or a closed licence, such as «CC-BY-NC-4.0», forbids that use and makes the model «solo para uso local»; any other text is Unknown. | [D-849](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Declared training | Named stations mean the training part of the declared version, and no named station means all its stations. «No se sabe» keeps no version and no station. | [D-922](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Weights of a chosen file | The import stores the weights of a public model and of a chosen file alike, under the identifier of the new model. A file whose name does not end in «.onnx» takes that ending in the folder. | The contract's outside effect stores both, and its diagram draws only the public case. |
| Order of the body and the store | The service makes the record's body, and so the model's identifier, before it calls `store_weights(model_to_import, model)`. The call carries the identifier, which the design's call does not carry. | S6 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) names the folder by the identifier, and Synchronisation moves the folder of that name, so the weights cannot wait for an identifier that the next step makes. |
| A public model needs no download to be checked | `check_runnable` answers True for a model of the table, `weights_size` gives the table's size, and `categories_of` gives the table's categories, so the mapping and the room check run before any download. The next row gives the one exception to the first answer. | The download is refused unless its bytes give the table's SHA-256, so the file that arrives is the one that the release vetted, and a person without room never starts a download (UC-28 E6). |
| A downloaded file is opened before it is placed | After the SHA-256 check, `store_weights` opens the file with ONNX Runtime. A file that does not open, or that reads another input size or other categories than its line, raises `ModelNotRunnable` (409 in the local API), places nothing and marks its line in the adapter's memory as one that does not run. | X1 of `import_external_model`: a download may bring a different file. For a marked line `check_runnable` answers False and `categories_of` gives none, so UC-28 E1.1 lists NotRunnableModel and the next import stops at its check without a download. |
| A choice names one source or one file | A choice that names both a public source and a file, or neither, is no model: `check_runnable` answers False and the other calls refuse it with `InvalidInputError`. A public source that is not in the table is no model either. | A file is never a public model ([D-920](../decisions.md#phase-2-requirements-september-to-november-2026)), and a model that is not in the table enters as a file (UC-28 main.1). |
| A failed download | After its tries the download raises `ModelSourceError`, which the local API answers with 503 `ModelSourceUnavailable`, and nothing is registered. `get_download_outcome` then gives `DownloadFailed` or `FileDamaged` with the bytes that arrived and the bytes that the source announced, and answers 404 after a download that ended well or in a new core. | B1 of `import_external_model`, and UC-28 E7 and E7.1. The result has no value for a download that ended well. |

## Where the weights of a model live (UC-28)

Each model keeps its weights in one folder of this computer, named by the model's identifier, inside the folder `models` of the data folder (S6 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The folder holds the weights file and `model.json`, which says the side of the model's input and its categories. The worker reads the weights from that folder and never opens a database ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `WeightFiles` of Synchronisation and membership moves each model's folder to the shared folder and to the other computers once the exchange runs it, so that a computer that receives the files runs the model as the one that imported it does. No code runs that move yet, so the weights stay on the computer that imported them.

The folder takes shape in the hidden folder `models/.incoming` and moves into place in one step, so another computer's copy never reads half a folder. A download keeps what arrived in a part file of that hidden folder, named by the weights' SHA-256, and a new import continues from it. Keeping the retries and the progress of a download in `downloads.py`, apart from the checks of the model in `model_reader.py` and `model_source.py`, follows C15 of [D-1066](../decisions.md#rules-of-the-code).

The following table gives the files that serve the source and the folders:

| File | What it does | Decision |
|---|---|---|
| `public_models.py` | Holds `PUBLIC_MODELS`, the table of the release, finds the line that a person's choice names, ignoring case and the spaces around each text, and gives each line's row for the dialog with `to_import`. A line refuses a digest that is no SHA-256, a file name that is no plain ONNX name, and a missing size, input or list of categories. | S12 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), C13 of [D-1066](../decisions.md#rules-of-the-code) |
| `downloads.py` | Asks a source for a file with `requests`, from the byte that the part file reaches. A fault of the connection or a server error is tried again after 1, 2 and 4 seconds, a refused address is not, and a source that ignores the range replaces the part file. | S12 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), C12 and C15 of [D-1066](../decisions.md#rules-of-the-code) |
| `model_reader.py` | Opens a file with ONNX Runtime on one thread and gives the side of its input and its categories, from the names of its metadata or the shape of its output. A file that does not open, reads no square image, names an empty category or counts other categories than its output holds is no model PACHA can run. | TC-5, UC-28 E1 |
| `model_source.py` | Serves `ModelSourcePort` over the three files above and `ModelFolders`, and lists the table's rows in `public_models`. `ModelSource` opens each file with `model_reader.py` before it places the file, whether a person gave it or a download brought it. | S12 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `local_models.py` | Places a model's files in its folder and serves `ModelFilesPort`. | S6 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |

The table holds one line today:

| Source | Name | Version | Size | Weights file | Bytes |
|---|---|---|---|---|---|
| Microsoft AI for Good | MegaDetector | v6 | `MDV6-yolov9-c` | `MDV6-yolov9-c.onnx` on the publisher's record of model weights on Zenodo | 101,437,043 |

The address comes from that record. The SHA-256 is that of the bytes at the address, which agree with the MD5 that the record lists. The file's metadata names the AGPL-3.0 of its Ultralytics build, so the table holds no licence: the person declares it at the import, and a restriction raises the warning of UC-28 E3.

This build departs from UC-28, whose main flow imports MegaDetector v6 as `MDV6-mit-yolov9-c` under the MIT licence ([D-965](../decisions.md#consensus-and-review)). The publisher's record holds the MIT build only as a PyTorch checkpoint, and the installer carries ONNX Runtime only (S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), so that file cannot serve as the line. The line therefore keeps its own size, `MDV6-yolov9-c`, and never takes the name or the default threshold of 0.2 that [D-965](../decisions.md#consensus-and-review) gives the MIT build. The project lead decides whether to keep this build or to ship an ONNX export of the MIT build later, and an import of `MDV6-mit-yolov9-c` as a public model finds no line until then. A release adds a model with one line, and a nightly test downloads each line, so a changed address or file fails there ([D-1119](../decisions.md#rules-of-the-code)). The dialog of UC-28 asks for the four texts of the line and for no address, so its list reads the table.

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

## How the worker runs a job sheet

The core starts the worker when a job arrives and stops it once the worker owes no job an end (S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Each message is one line of strict JSON on the worker's standard input or output ([D-1050](../decisions.md#technology-of-the-modules)), and the messages live in `worker_messages.py`, which loads no database code ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The worker advances one step at a time, a step being one photo, one read frame of a clip (W23) or one batch of training. A quick job takes every step while it waits, and a long run then resumes at its next step, so the run keeps its place (S7 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following diagram shows a Recompute that arrives during an inference run:

```mermaid
sequenceDiagram
    participant M as Models
    participant P as WorkerProcess
    participant W as pacha_worker
    M->>P: submit(sheet Inference)
    P->>W: start, then RunJob
    W-->>P: Detected (medium 1)
    M->>P: submit(sheet Recompute)
    P->>W: RunJob
    W-->>P: Detected, Ended (Recompute)
    W-->>P: Detected (medium 2 onward), Ended (Inference)
    P->>W: close the input, so the worker stops
```

The following table gives the messages of the pipe:

| Message | Direction | What it carries |
|---|---|---|
| `RunJob` | core to worker | One job sheet. |
| `StopJob` | core to worker | The subject of a job to stop, waiting or running. |
| `Detected` | worker to core | The boxes of one medium at or above the sheet's lowest score, best first, each with the rankings of the classifiers that read its category. A clip gives one message, and each of its boxes carries the instant of its read frame (W23). |
| `Filled` | worker to core | One box that the filling model found: the medium, the instant into a clip, the rectangle and the score. |
| `MediumUnread` | worker to core | A medium the worker could not read, with the reason; the job goes on. |
| `Timed` | worker to core | The minutes that 1,000 media take, the figure that `ModelTiming` keeps. |
| `Checkpointed` | worker to core | One epoch of a training run finished and its checkpoint written: the rate, the losses, the best epoch, the count of early stopping and the epoch's validation figures per field and category. |
| `Trained` | worker to core | The kept model's PyTorch weights and ONNX export, its kept and last epochs, why it stopped, and its validation figures: one `FieldMetricFigures` per field, with the kernel's `CategoryMetricFigure` per category. |
| `Scored` | worker to core | The five most probable categories of each crop of one medium, for each field, the medium being the last photo scored. |
| `Ended` | worker to core | The last message of every job: finished, stopped, failed or refused, with the reason of a failure or a refusal, and its stop reason where the worker knows it. |

A sheet of Inference or Recompute, or a Resume of an inference run, may list classifiers, such as the species model, which names the animals in the detector's boxes (UC-33 V1). The worker runs each classifier on the boxes of the categories that the sheet names for it, and it returns the 20 most probable categories of each field with their probabilities, ranked ([D-130](../decisions.md#phase-11-the-business-model-august-to-september-2026), [D-1114](../decisions.md#how-the-coding-runs)). A species model holds thousands of categories, and 20 give the name and probability that 50 gave on 24 real animals. Each crop is cut as the worker reads the medium and is never stored (S6 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The core sends the species model, the models of turned-on fields and the comparison model (UR4).

The design leaves the following points open, and the code decides each one; the planner may reopen any of them ([D-1114](../decisions.md#how-the-coding-runs)):

| ID | Point | What the code decides |
|---|---|---|
| W1 | The values of `JobKind` and which kinds are quick | The kinds take the names that the sequence diagrams give. Four are quick: Recompute, FillTrack, CheckPhoto and Timing, each for a person who waits at the screen; the other five are long runs. |
| W2 | The fields of `RunSettings` | The input size of the model's square input, the lowest score a box keeps, 0.05 as UC-26 proposes ([D-965](../decisions.md#consensus-and-review) sets the thresholds above it), and the organisation's stride for clips ([D-252](../decisions.md#phase-2-requirements-september-to-november-2026)). Training adds its settings with its task. |
| W3 | How the pipe names a job | By the sheet's subject. The worker refuses a second sheet for a subject that waits or runs, and a sheet of a kind it has no runner for yet: PrepareModel. |
| W4 | How the worker reads a detector | In the layout of an Ultralytics export, MegaDetector v6's in ONNX: the photo enters letterboxed on grey 114, and overlap suppression drops a box above an overlap of 0.45, the default of YOLOv5. |
| W5 | What `measure` returns | The minutes for 1,000 media, which `time_models` stores in `ModelTiming`; loading the model counts for nothing. |
| W6 | How a failure travels | An unreadable medium, such as a clip that gives no frame, is reported and skipped, while a clip that breaks off keeps the frames read until then. A failing job ends failed with its reason while the next job runs; a worker that stops early gives each job it owed a failed end, and a sheet sent at such an end runs on a new worker. |
| W7 | How often a model loads | The worker keeps two detectors loaded, a long run's and a quick job's, so a sequence finds its model ready. The worker keeps four classifiers loaded for the same reason, the oldest leaving first. |
| W8 | How the core matches an end to its sheet | The core counts the sheets it sent for each subject, so a refused second sheet ends alone and the first job keeps its place. A second timing of one model fails before it leaves the core while the first runs, since a refusal names only the subject. |
| W9 | Where a sheet carries its labels | `JobSheet.crops` lists each crop with its medium, its box, its role (train, validate or score) and the people's answer per field; `RunSettings.fields` gives the categories of each field in the order of the model's outputs. [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) lists the labels on the sheet, which the class diagram's five attributes lacked. |
| W10 | Where the worker finds PyTorch | The worker imports PyTorch from its own import path, where the release that builds the training pack places it, and only when a training sheet runs. Without it the worker refuses the sheet with the stop reason TrainingPackNotDownloaded ([D-1096](../decisions.md#design-points-fixed-before-the-code)). |
| W11 | What the design leaves open in a run | AdamW at the schedule's rate; each crop resized to the square input with values from 0 to 1; each epoch's order drawn from the seed and the epoch's number, so a retry trains as the run would have. The rate reaches zero at the last epoch, and the warm-up's low rates never count toward early stopping. |
| W12 | How an evaluation scores | With the model's ONNX export and ONNX Runtime, against the letter of [D-1045](../decisions.md#phase-3-domain-modelling-november-2026), which names PyTorch, because [D-1096](../decisions.md#design-points-fixed-before-the-code) lets an evaluation that trains nothing run without the training pack. A sheet without crops scores its photos with a detector, and a Resume sheet without training settings continues after `RunSettings.resume_after`, the last photo scored. |
| W13 | Which stop reasons the worker gives | OutOfGraphicsMemory, CrashOrShutdown for a failure of the graphics card or a worker that stops early, CheckpointDamaged and MediaMissingOrChanged. The core counts the crashes in a row from them and from each `Checkpointed`, to name a repeated crash (UC-29 E19). |
| W14 | Which architecture a run from scratch trains | EfficientNetV2 in sizes S, M and L, as torchvision builds them, since [D-848](../decisions.md#phase-2-requirements-september-to-november-2026) names EfficientNetV2-S and leaves the list open. A new one is one class and one line in `ARCHITECTURES`, as C13 of [D-1066](../decisions.md#rules-of-the-code) asks. |
| W15 | How the pipe stays clean | The worker writes its messages to a copy of its standard output and points the standard output at the standard error, because PyTorch's exporter prints its progress there ([D-1050](../decisions.md#technology-of-the-modules)). |
| W16 | How the worker reads the filling model | As a tracker in ONNX with three inputs, the reference frame, its box and the frame to search, and two outputs, `found` and `score`. The release wraps EdgeTAM's own export into that form, since the worker keeps no copy of its memory logic ([D-469](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| W17 | Where the filling stops | A clip gives a frame every 0.1 s, the spacing of the use case's examples, and each known box adds its instant. A box counts as found at a score of 0.3 or more, the code's choice until the release measures the model, and the model fills inside the photos or inside one clip, never from one to the other (UC-02 V1.5). |
| W18 | Which frames the model fills | Between two known boxes, a forward and a backward pass each follow the animal, and a frame takes the mix of the two weighted by its distance from the box each pass started at. A frame that only one pass reaches keeps that pass's box, and a frame that none reaches stays empty, since PACHA fills no gap by itself (UC-02 V14.4). |
| W19 | How a sheet and a result name the classifiers | `JobSheet.classifiers` gives each classifier's input size, fields and detector categories, in the order of the weights after the detector's, and `with_classifiers` adds each classifier with its weights. `Detected` carries each box's rankings in the same line as the box, so the journal of a run never keeps a box without them. |
| W20 | How the worker reads a classifier | Each call takes one crop, so a model that fixes its batch at 1 runs. Each crop comes from the photo that the detector reads, so a recompute on the brighter copy names its boxes from that copy (UC-02 V16.2). |
| W21 | How the scores become probabilities | The model gives one raw score per category, and the worker turns the scores of each field into probabilities that add up to 1. Outputs that are probabilities already stay as they are (W22). |
| W22 | A model that gives probabilities itself | A field's outputs stay as they are when no value is below 0 and each row adds up to 1 within 0.0001, so a top probability of 0.95 still shows as 0.95 ([D-130](../decisions.md#phase-11-the-business-model-august-to-september-2026)). Raw scores meet both conditions only by rare accident. |
| W23 | Which frames of a clip the worker reads | The frames nearest to each whole second (0, 1, 2 and so on) up to the end of the clip, or one stride of frames apart when the organisation sets one ([D-252](../decisions.md#phase-2-requirements-september-to-november-2026)). Each box carries the exact multiple of that step, because Annotation reads a longer time between two boxes than the smallest one as a gap ([D-1114](../decisions.md#how-the-coding-runs)). |
| W24 | When a frame of a clip lies | At its timestamp from the first frame, or one frame after the frame before it when the timestamp does not rise, as in an AVI file with reordered pictures ([D-1114](../decisions.md#how-the-coding-runs)). |
| W25 | How the worker goes through a clip | Once, and only a read frame is turned into a picture, which the models get before the next frame is decoded, so a long clip does not fill the memory (UC-33 E3). Each read frame goes the way of a photo: detector, classifiers and the brighter copy when the sheet asks for it (UC-02 V16). |

The worker's files keep what a later job needs. `model.pt` holds the architecture, the size, the categories and the input size beside the weights, so a run that fine-tunes it rebuilds the network from the file alone. The rolling checkpoint holds the last epoch, the best weights, the best loss and the count of early stopping, so a retry continues the same run (UC-29 E3). A new run from another run's checkpoint reports the weights it kept from that run as epoch 0 (UC-29 V4).

Integration tests start the real worker on a tiny detector that each test builds with the onnx package, and one of them adds a tiny classifier. Another test has the worker's own process train a tiny network, then score two photos with its ONNX export. A unit test keeps that export within 1e-5 of the outputs of its PyTorch original, and another checks that the loop overfits two invented crops. A nightly test downloads MegaDetector v6 compact, an int8 ONNX export that a public repository holds, and runs it on three invented photos: one of its ten best boxes must cover each photo's bright block. A nightly benchmark on four cores keeps the same model under 48 minutes per 1,000 photos, the rate of 30,000 images a day that QA-3 sets ([D-1119](../decisions.md#rules-of-the-code)). The benchmark compares the mean of its five timed rounds of 20 photos with that budget, and it fails when the worker skips a photo that it cannot read. That export carries the AGPL-3.0 of its Ultralytics build, so the tests download it and PACHA never ships it.

## How the run after an import classifies a card

Media groups a card's media into sequences, and each Sequence record of a grouping that this computer makes marks its sequence owed a run. Once the import's operation returns, `start_owed` starts one inference run per card with the current detector, lists it as background work and sends one job sheet; a second card's run waits Queued for the first ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026)). The worker answers on its own thread, so `receive` only queues each result. `deliver` then writes the records on the core's thread, which alone may use the outbox and the module files (S10 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following diagram shows one card:

```mermaid
sequenceDiagram
    participant B as Bus
    participant S as ModelsSubscriber
    participant C as CardClassifications
    participant W as WorkerPort
    B->>S: Sequence and CardMedium records (waiting)
    S->>S: owe the sequence; keep each medium's card and copy
    C->>W: start_owed: InferenceRun record, task, job sheet
    W-->>C: Detected and MediumUnread, one per medium
    W-->>C: Ended (finished)
    C->>B: deliver: Proposal records, closing InferenceRun record
```

The design leaves the following points open, and the code decides each one; the planner may reopen any of them ([D-1114](../decisions.md#how-the-coding-runs)):

| ID | Point | What the code decides |
|---|---|---|
| IR1 | Which signal ends an import | The planner chose a grouping's Sequence record, handed while it waits on the computer that made it; `start_owed` runs once the import's operation returns, so a card grouped file by file still gets one run. A record that withdraws a sequence from annotation is no signal: it marks nothing owed, and `start_owed` skips that sequence unless the arrival check refuses the record ([D-302](../decisions.md#phase-2-requirements-september-to-november-2026), [D-370](../decisions.md#records-and-trust)). |
| IR2 | Which models run | The current detector and the classifiers that the plan of a run lists (UR2, UR4). Without a current detector, the owed sequences are taken with no run and get their proposals when an annotator opens them ([D-255](../decisions.md#phase-2-requirements-september-to-november-2026)), unless an update replaces the file while their Sequence records still wait (IR17). |
| IR3 | When the proposals are written | Once the worker ends the job finished. A cancel stops the worker at its next photo or read frame, and the run ends Failed with no proposal, even when the worker reports the job finished ([D-570](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| IR4 | What one proposal holds | Without a tracker, each sequence gets one proposal per model, field and category, with every box of that category on its photos, best first, and the value that the model's mapping gives, or none ([D-130](../decisions.md#phase-11-the-business-model-august-to-september-2026)). A clip's boxes stay out (IR26), so the proposal's probability is the best detector score of the boxes on the photos, or for a classifier the best probability that the classifier gave them. |
| IR5 | Which sequences a run covered (A140) | The sequences with at least one medium that the worker read, set by the closing record. A clip with a frame counts as read, and a medium without its copy, as after a cancelled import, is not sent. |
| IR6 | How a restart avoids a second run | `start_owed` marks the owed rows taken once the run's record is out, so a refused save leaves the card owed for the next look. After a cut between the two, the next look finds the sequences in that run's record and marks them, so each gets one run (IR18). |
| IR7 | Who started the run | Nobody: `started_by` stays empty, and the screen shows the run as started by PACHA ([D-856](../decisions.md#phase-2-requirements-september-to-november-2026)). The records carry the coordinator who imported the card as their author. |
| IR8 | What a run's record stores as its stop reason | A value of the enumeration `StopReason`, which the queries of UC-33 and UC-40 read: Cancelled after a cancel, and CannotContinue when the worker fails the job (UC-33 E3; C8 of [D-1066](../decisions.md#rules-of-the-code)). The task in the list keeps the worker's own words. |
| IR9 | When a second long run waits | A run that starts while another run holds the hardware writes a Queued record and keeps its job sheet here, as the list shows its task Queued (UC-33 E8, [D-394](../decisions.md#phase-2-requirements-september-to-november-2026)). When the holder ends, the module resumes the task of the run that waited longest and sends its sheet, passing over each run cancelled in the list, which ends Failed (S7 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| IR10 | What a restart does to the queue | The queue lives in memory, so the first look for owed work of each launch takes up the runs whose first record this computer's key signed (`first_key`). A run found Running gets one Interrupted record with the reason `CRASH_OR_SHUTDOWN`, signed by the person of that key, and the Queued runs return in the order of their records, so the first one starts by itself (UC-33 E10, [D-1022](../decisions.md#phase-2-requirements-september-to-november-2026), [the arbiter's ruling of 23 December 2026 under D-1114](../decisions.md#how-the-coding-runs)). |
| IR11 | Which record of a run its row shows | The same rule as UR11: the later time first, then the later step, then the greater identifier. A run's start and end may share one millisecond, in which the order of their identifiers is random ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| IR12 | Which record of a medium gives its sequence | The grouping's record outranks every first record, whatever their times, and the later record wins among records of one kind. Two computers may both record one file, so a first record can come after the grouping and name a sequence that never exists (MI19 in [media.md](media.md), UC-14 E16.1). |
| IR13 | Which task lists a run here | The shell makes each task's identifier, and no record carries it, so the line keeps the run's task in the table `run_task`, which no replay clears, and a retry resumes that task. `InferenceRunView.classification_of` reads it and gives the import's result the run after a card's import, its models and its sequences (UC-14 main.4, [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| IR14 | How the list agrees with the line | The line saves a run's record first, and then the list shows Running for the run whose sheet was sent and Queued for each run that waits; one task shows a run until the person dismisses it (UC-50 V4.2). A retry in the list changes the task alone, so the look after that call finds it with `BackgroundWork.retried` and continues the run as `retry_inference_run` does (UC-50 V2, [the arbiter's ruling of 23 December 2026 under D-1114](../decisions.md#how-the-coding-runs)). |
| IR15 | What a retry in the list answers when the run cannot continue | The task goes back to Failed with the reason of the table below, and a task whose run had finished before a cut shows Finished. No such task keeps a later look from the other work it owes ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| IR16 | What happens while the weights of a model are on their way | `start_owed` reads the files of every model of the run before the owed rows, so a look takes the same time however many cards wait (QA-6), and the log hears once of each model that is missing or damaged. The card gets its run at the first look after the files arrived ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026), [the arbiter's ruling of 23 December 2026 under D-1114](../decisions.md#how-the-coding-runs)). |
| IR17 | What an update that replaces the module's file does to the marks | The replay owes again each sequence whose Sequence record still waits, and the first look that finds the files of the run's models marks again, as taken, each one that a run of IR18 serves. A card that waited for its weights and whose records had arrived gets no run (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| IR18 | Which runs give a card its run after the import | Only runs with the usual settings and a detector that was current when they started count, however they ended; a run of a named detector counts once it is current, for each sequence that holds its result or still waits for it. Such a run serves a classifier only if it sent the classifier, so a run of a named species model leaves the sequence owed to the current one, and a recompute never counts ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026), [D-835](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| IR19 | What happens to a waiting run that lost a model | A run with a model removed since the cut, or whose files were lost or damaged, ends Failed with `CANNOT_CONTINUE` at the first look (UC-33 E3). |
| IR20 | What happens when a subscriber fails to take a run's records | The outbox already holds the records, and the bus hands them again at its next catch-up. The run therefore goes on, its task ends with it, and the next run starts ([D-577](../decisions.md#records-and-trust), UC-33 E8). |
| IR21 | What happens when a write is refused, as on a full disk | A later look completes the step: it records an end once, sends a waiting run, takes up a retry again, or repeats what the list refused (`RunTasks`, [D-577](../decisions.md#records-and-trust)). No other run waits for that step, since the worker is free (UC-33 E8). |
| IR22 | What happens when the worker's program cannot start | The run ends Failed with `CANNOT_CONTINUE`, and its task says that PACHA could not start `pacha-worker` (UC-33 E3). Each run behind it then tries to start the program in its turn. |
| IR23 | What the line does with a reason to start a retry again (UC-50 V2.2) | The line continues the run from its journal and ignores the reason. No act gives an inference run that reason yet, because the table `RESTARTING_ACTS` of the shell is empty, so the task that fills the table must also make the line drop the journal. |
| IR24 | What the line does while another program locks the module's file | `RunRecords` keeps in memory the latest record of a run whose row the file refused, until the file holds that record or a later one (IR11), and `TakenMarks` keeps the refused marks of the owed sequences. By these two the line judges each retry, each cancel and each new run that the line starts by itself, so no run goes on twice and no such new run repeats a detector over a sequence ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026), [D-835](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| IR25 | When a proposal marks a sensitive species | `names_sensitive_species` is 1 when the value names a species that the rule in force marks as sensitive when the run ends, as `FieldValueView.sensitive_among` reads it from Annotation ([D-949](../decisions.md#privacy-and-storage)). The Field register then protects the station, even when no annotator sees the proposal. |
| IR26 | Which boxes of a clip enter a proposal | None yet: the boxes of a clip stay out until the task A-CLIP-TRACKS joins them by their instants. The rule that joins boxes into tracks still expects one box of an animal on each medium ([D-1114](../decisions.md#how-the-coding-runs)). |
| IR27 | When the line reads the stride | Before it saves a record that says Running, so a locked file of Synchronisation leaves no run Running whose job sheet never went out (UC-33 E8). A run that waited, or that a retry continues, therefore reads its clips at the stride that holds when it starts. |

The following table gives the reasons of IR15, which `run_tasks.py` holds in Spanish:

| State of the retried task's run | What the list tells the person | What the run keeps |
|---|---|---|
| The run ended Failed. | The run ended, and she must start a new one (UC-33 E3). | Its end. |
| The detector, or a whole copy of its files, is no longer on this computer. | The model's files are missing or damaged. | It stays Interrupted for a later retry. |
| An update lost the link from the task to its run (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The report of the inference runs offers the retry. | It stays Interrupted for that retry. |
| The module's file holds no record of the run. | PACHA finds no record of the run, and she must start a new one. | Nothing, since no record tells what it ran. |

The unit tests arrange the records and a current detector, and an integration test imports a card through Media, the bus and the real SQLite files, then runs the tiny detector in the real worker. Two more integration tests withdraw a sequence with Media's `mark_medium_lost` on a second computer, and no run takes it on either computer.

## How a person starts, cancels and retries a run (UC-33, UC-02 V16)

Four commands put the runs of a person in the line that the run after an import already uses: `start_inference_run`, `cancel_inference_run`, `retry_inference_run` and `recompute_proposals`. `Models` checks the rules, plans the runs and hands each one to the line as a `RunOrder`. The line writes the InferenceRun records, lists the task, sends the job sheet and turns the worker's results into proposals, exactly as for a card ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026), [D-255](../decisions.md#phase-2-requirements-september-to-november-2026)). The following diagram shows a start over two batches:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant M as Models
    participant L as CardClassifications
    participant W as WorkerPort
    API->>M: start_inference_run(member, request)
    M->>M: models of the plan, weights check, sequences to classify
    M->>L: start(order of batch 1)
    L->>W: submit(sheet Inference)
    M->>L: start(order of batch 2)
    Note over L: batch 2 waits Queued
    W-->>L: Ended (batch 1)
    L->>W: submit(sheet of batch 2)
```

The design leaves the following points open, and the code decides each one; the planner may reopen any of them ([D-1114](../decisions.md#how-the-coding-runs)):

| ID | Point | What the code decides |
|---|---|---|
| UR1 | Who sends the sheet | The line sends it, and `Models` reaches it through the port `InferenceLine` ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The design drew `Models` creating the run and sending the sheet, but one object must know which run holds the hardware and receive the results, and the run after an import already is that object. |
| UR2 | Which models run | The current and the comparison model of each detector's job and of each field whose model runs: the species field and the turned-on ones ([D-306](../decisions.md#phase-2-requirements-september-to-november-2026), [D-980](../decisions.md#phase-2-requirements-september-to-november-2026)). The named model takes the place of the current model of each job it serves ([D-852](../decisions.md#consensus-and-review)), jobs come in the order of their identifiers, a shared model counts once, and a model that a counted removal names is left out ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| UR3 | Which sequences a run covers | Each model gets the sequences of each batch, or of the chosen cards, deployments and survey, that lack its usual result and whose media this computer holds (IQ4). A usual result comes from a Finished run with the organisation's settings in which the worker ran the model, so a recompute never gives one ([D-835](../decisions.md#phase-2-requirements-september-to-november-2026)); a classifier's result counts only for the detector whose boxes it read. |
| UR4 | What the sheet runs | The sheet runs the Current or Named detector with the lowest identifier (`run_detector`), then each classifier that lacks a sequence, on the boxes of the detector's animal categories (UC-33 V1). UC-33 asks a new species model to check again only the sequences with boxes ([D-247](../decisions.md#phase-2-requirements-september-to-november-2026)), which waits for a task that reads the boxes, since Models keeps none in its own file. |
| UR5 | Which run holds the hardware | The first new run holds it, and the batches follow in the order of their identifiers, each Queued behind the one before ([D-394](../decisions.md#phase-2-requirements-september-to-november-2026)). The sheet lists the media in the order of their paths. |
| UR6 | What a cancel does | A run that works ends Failed at once with the reason Cancelled, signed by the person who cancelled it, and no proposal is written ([D-570](../decisions.md#phase-2-requirements-september-to-november-2026)). The worker stops at its next photo or read frame, and the next run starts when the worker's end arrives. |
| UR7 | What a retry does | The core appends each result of a run to a journal file, which is no record and which a cancelled, failed or finished run deletes. A retry takes the boxes back from it, and its sheet of kind Resume lists only the media that the journal lacks (UC-33 E10, [D-577](../decisions.md#records-and-trust)). |
| UR8 | How a recompute runs | A quick request, which the worker takes ahead of a long run, so it never waits Queued, and S7 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) wins over the contract's wording. Its run is hers alone, with `uses_usual_settings` false. |
| UR9 | What a brighter copy is | A copy of each photo and read frame with its values doubled and capped at white (`BRIGHTER_FACTOR`), made in memory for the job; the stored media never change. |
| UR10 | What the record gains | The run gains `batch`, `deployments`, `survey`, `uses_usual_settings` and `uses_brighter_copy`, each with the value of the run after an import as its default, and each model use gains `names_boxes` and `read_again`, false and empty in every earlier record. The handler of the first five has a new class name, `ScopedRunRecorded`, so the first start that finds it replays every record ([D-1093](../decisions.md#design-points-fixed-before-the-code)). |
| UR11 | Which record of a run its row shows | The later time first, then the later step, then the greater identifier. A retry writes Queued or Running after Interrupted, so a step first would hide it ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-371](../decisions.md#records-and-trust)). |
| UR12 | What a run with no medium for the worker does | The run is recorded Finished with one record, covers no sequence and holds neither the hardware nor a task. That record keeps the run and its model uses (Q1 and Q3 of the contract) and gives no model a usual result ([D-835](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1114](../decisions.md#how-the-coding-runs)). |
| UR13 | Which parts of a plan get no run | A part where no model lacks a sequence gets no run ([D-835](../decisions.md#phase-2-requirements-september-to-november-2026)). A plan with no part left breaks P5 of the contract, which asks for a sequence to classify, and the operation raises `ValueError`. |
| UR14 | What a comparison detector leaves | The run records a comparison detector as used (Q3 of the contract) but never runs it, so a plan that includes one still finds sequences for it. A part where only that detector lacks a result gets the run of UR12, and the current detector never runs again over a sequence that no classifier lacks. |
| UR15 | What a cancel does to a run that waits or was interrupted | A run that waits leaves the line. Any other run, such as an interrupted one, only gets its end record. |
| UR16 | Which media a retry scores | A medium counts as finished when a line of the journal names it, whatever place it holds among today's media. A medium that a second import of the card added since the cut is scored, and no finished medium twice. |
| UR17 | What a retry does with an empty or repeating journal | A medium that the journal names twice keeps its first result. Without a journal the run starts at its first medium. |
| UR18 | When a retry waits | A retry behind a run that holds the hardware waits Queued ([D-577](../decisions.md#records-and-trust), [D-255](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| UR19 | Which threshold a recompute uses | The one she gave, else the detector's, and the worker keeps every box down to it ([D-965](../decisions.md#consensus-and-review)). |
| UR20 | What a run answers without its parts | A recompute, a retry or a new run with a model whose files are missing or damaged on this computer raises `UnknownIdentifierError`, and so does a recompute without a current detector or without the sequence's media. The contracts name no exception for these cases, so the local API answers 404, as for an identifier that names nothing ([D-1114](../decisions.md#how-the-coding-runs)). |
| UR21 | In which order a sheet lists the classifiers | In the order of their models' identifiers, which the plan and the stored record both give. The journal keeps each guess by that position, so a retry gives each guess to the model that made it (UC-33 E10, UC-02 E6). |
| UR22 | What a run leaves out of its proposals | Every model of a sheet reads every medium, so a model reads again what only another model lacks, and `read_again` lists those sequences as the run starts. A run with the organisation's settings records no proposal of them, while a recompute lists none and records every proposal ([D-835](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| UR23 | What a cut inside a journal line leaves | A power cut may leave the last line half written, so the next result starts a line of its own and every read skips the broken one. A run that is cut twice therefore scores no finished medium again (UC-33 E10, [D-577](../decisions.md#records-and-trust)). |

Unit tests cover each rule with the classes and boundaries of the plan, and Hypothesis checks the pure rules in `runs.py`. An integration test runs a person's runs, cancels one and recomputes a sequence, writes the records into a signed record file, and a second computer rebuilds the same rows from it.

## What the screens read about inference runs (UC-33, UC-40, UC-02 V16)

Nine queries tell the screens what a run would do, which runs go and what each run did, and the [next section](#what-a-person-picks-from-for-a-run-and-its-report-uc-33-uc-40) gives the query of the lists to pick from. All of them only read ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `RunPlans` answers the plan, the room and the earlier results, and `RunReports` answers the lists, the counts, the job kit and the recomputed proposals. Both read the runs through `RunReads` and the pure rules of `report_rules.py`.

What other modules own, such as names, media, estimates and the task of a run, comes through three ports ([D-1038](../decisions.md#technology-of-the-modules)): `RunViews`, `PlanViews` and `JobKitReader`. The running core serves the first two with `RunReportViews` and `RunPlanViews`, and serves the sequences of a scope with `ViewRunScopes`. No adapter serves `JobKitReader` yet, so only the offer of the kit of a run that is out on an HPC answers 501. Over a file without runs, the lists that narrow by no coverage answer empty.

The following table lists what the code decides beyond the design:

| ID | Point | Decision |
|---|---|---|
| IQ1 | Which runs the lists show | A run with the organisation's settings that names a card, deployment, survey or batch. A recompute and the model's work on one opened sequence are not listed ([D-255](../decisions.md#phase-2-requirements-september-to-november-2026), [D-835](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| IQ2 | Which sequences a run covers in a list | The sequences read once the run is Finished, and the sequences sent until then. A coverage with nothing chosen narrows nothing. |
| IQ3 | Which result counts | Each sequence has one counting result for each model, and for a classifier one under each detector whose boxes it read: that of the Finished run with the organisation's settings whose record arrived first ([D-926](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1091](../decisions.md#design-points-fixed-before-the-code)). Notary stamps, then identifiers, order the records, and a waiting one comes last; a run counts a sequence as not used only when earlier results replace all of its own on it. |
| IQ4 | What the plan counts | Each sequence that lacks the usual result, with media that this computer may still lack (UC-33 E5). Media in «Papelera», erased, retained, lost, unverified or unreadable are left out and go to no worker, and a retained one counts with those in «Papelera», as UC-20 E6 has it ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| IQ5 | What the free room answers | The size of every medium of the scope that a run reads, and the parts that fit the free room. The number of parts is 0 when no room is free. |
| IQ6 | What the estimate times | The media of the sequences that the detector or a classifier lacks, since the detector reads them all for the run (UR22). The time of the classifiers is not measured apart, and the time limit is compared with the total of all the planned runs. |
| IQ7 | What a row's date and reason say | The day the run started, or the day of its record while it has not. A failed run shows its stop reason, and a cancelled one «cancelada». |
| IQ8 | Which job kit is offered | The kit of the person's latest run that is out on an HPC. Without one, the local API answers 404. |
| IQ9 | Who started an import's run | Nobody, so `InferenceRunSummary.started_by` is optional ([D-856](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| IQ10 | Which job a row names for a model of several jobs | The first of the model's jobs by identifier. |
| IQ11 | When a row of a run still going shows progress | While the run goes on this computer, as UC-40 main.2 asks. An Interrupted run shows how far it came, such as 260 of 400 sequences, without an estimated end. |
| IQ12 | Which calendar a row's day follows | The UTC day, as QMD3 states for the models, and the period filter compares that day. A run started at 20:00 on 12 October at UTC-5 shows under 13 October. |
| IQ13 | What `queued_behind` gives in a plan of several runs | Every planned run names the same last run of the queue, and none when the hardware is free. Each run after the first still waits for the one before it (UC-33 V2.2), so the screen words that wait itself. |
| IQ14 | Which computer a run's screens name | The computer whose key signed the run's first record. The design gives a computer no name, so the core names it by the display name of its person, and the list's `ran_on` is empty on that computer ([D-1114](../decisions.md#how-the-coding-runs)). |
| IQ15 | What a run of another computer shows | Its computer and its state, and no progress, because no record carries the progress of an inference run. Only the run's own computer offers «Reintentar» ([D-1038](../decisions.md#technology-of-the-modules)). |
| IQ16 | How the finished sequences are counted | The line's memory gives them while the run works or waits, and the run's journal once the run is Interrupted. A sequence is finished when every medium of it that a run still reads has a result, so a medium left out since, or whose copy left the store, keeps none unfinished (UC-40 main.2, [D-577](../decisions.md#records-and-trust), [D-956](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| IQ17 | When a run should end | The time of the last report plus the time left at the speed so far. A run with no report yet, or waiting, takes its remaining media at the speed of IQ18 after the long runs ahead of it, and the end stays empty while a speed is unknown. |
| IQ18 | Which speed a plan and a report use | The minutes per 1,000 media that this computer measured for the detector, kept in the table `model_speed`, which no replay clears. The shell's measurement log cannot serve, because a plan's timing writes no record and so never enters that log ([D-836](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| IQ19 | What a plan of a detector without a speed does | `get_inference_plan` answers 503 `ModelSpeedUnknown` and lists one timing of the detector in the person's name, unless one waits or runs, and the timing writes no record, since only an expert's `time_models` may write one. A start reads no speed, so such a run starts, and its end stays empty until its first report (UC-33 main.2, [D-1114](../decisions.md#how-the-coding-runs)). |
| IQ20 | How many statements a read of a scope takes | A fixed number, and one more for each batch, however many sequences and media the scope holds, because a survey may hold 100,000 sequences. |
| IQ21 | What time a clip takes in a plan | That of its read frames, from the length that Media keeps, while it counts as one medium to classify; a clip without a known length counts as one photo. A stride counts at 30 frames a second, since Media keeps no clip's rate and a slower clip has fewer read frames ([D-1114](../decisions.md#how-the-coding-runs)). |

Unit tests cover the pure rules of `report_rules.py` and `run_estimates.py`, and the reads of the three adapters over the modules' files. An integration test reads the real SQLite file, and a test of the composed core plans and starts a run with the real worker. The scenarios of UC-33, UC-40 and UC-02 V16 run against the service, and eight flows of UC-33 report pending with their reason.

## What a person picks from for a run and its report (UC-33, UC-40)

A person picks cards, deployments, a survey or batches before a run starts, and narrows the report of the runs by the same things ([UC-33](../use-cases/UC-33.md) main step 1, [UC-40](../use-cases/UC-40.md) main step 1). `get_inference_options` gives an ML practitioner or a coordinator the lists to pick from in one read, and `list_surveys` of the Field register gives the surveys. The query writes no record and raises no exception. The arbiter of the design added the query and the changed results below on 23 December 2026, and each stays reopenable ([D-1114](../decisions.md#how-the-coding-runs)).

The following table gives the five lists of `InferenceOptions`:

| List | What each entry gives | What the list holds |
|---|---|---|
| `cards` | The card, its label, its deployment and its days. | Every imported card. |
| `deployments` | The deployment, its code, the code of its station and its surveys. | Every deployment that nobody deleted. |
| `batches` | The batch, its code and its cards. | Every annotation batch that nobody deleted, complete and cancelled ones included, so that a person can run a model again on a finished batch (UC-33 V2.1). |
| `models` | A `RegisteredModelRow`. | The rows of `list_registered_models`, in the same order. |
| `jobs` | The observation field, its name, its current model and its comparison model. | Every field that a listed model serves or that has a model in use. |

`RunOptions` in `run_options.py` applies the rules and the order. The port `OptionViews` hands it the rows of the other modules, and the adapter `RunOptionViews` in `option_views.py` reads them through the views of Media, the Field register and Annotation ([D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The running core has the adapter, so the query answers there. The following table lists what the code decides:

| ID | Point | What the code decides |
|---|---|---|
| IO1 | Which cards count as imported | A card with at least one medium, as in the list of imports (QR4 of [Media's design](media.md)). Both lists give a card the same days, through `card_days` of the shared kernel: a period still open ends on the day of the card's last file, and each day is a UTC day, as in IQ12. |
| IO2 | Which surveys a deployment names | Those that nobody deleted. A deployment outside every survey names none. |
| IO3 | Which cards a batch names | The cards of every sequence that the batch ever held, because a complete batch holds none any more. Annotation gives the sequences and Media their cards, and a sequence without media on this computer adds none. |
| IO4 | Which batches stay out | Review batches, which hold doubtful fields and no whole sequences. A batch kept to coordinators reaches a coordinator alone ([D-1021](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| IO5 | Which jobs a person sees | A coordinator sees every job. A person without that role sees only the jobs whose field every member may read ([D-360](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| IO6 | What no list gives | Coordinates, a place name or the name of a field team, because an ML practitioner sees a deployment only by its code ([D-354](../decisions.md#privacy-and-storage), [D-672](../decisions.md#phase-2-requirements-september-to-november-2026), [D-675](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| IO7 | Order | Cards come by label, deployments and batches by code, and jobs by name, each compared as LM6 compares the names of models. |
| IO8 | Who reads the models | One method reads the models for this query and for `list_registered_models`, so the code defines their order once. The address of `list_registered_models` stays closed to a coordinator. |
| IO9 | Which jobs join those that a listed model serves | The jobs with a model in use, because a new category mapping can take a job from the model that is still its current one ([D-852](../decisions.md#consensus-and-review)). A job shows the original name of its field, a retired field included, and a field that this computer lacks gives no job. |
| IO10 | How many statements the query runs | The same number for one card as for fifty, because each list comes from a fixed number of statements. |

The same task changed four results that the screens of UC-33 and UC-40 read. The following table gives each change and what needs it:

| Result | Change | What needs it |
|---|---|---|
| `InferenceRunRow` | Gains `inference_run`, the run's identifier. | «Reintentar» hands it to `retry_inference_run` (UC-40 main step 2), and the window joins the row with `list_active_inference_runs`. |
| `InferenceRunRow` | Gains `covers`, the cards, deployments, survey or batch of the run. | The report writes «tarjeta» or «despliegue» before the name. |
| `RunProgress` | `estimated_end` may be empty. | The row of a run without an estimate, such as an Interrupted one, still shows its progress (IQ11). |
| `PlannedRun` | Gains `sequences_chosen`, every sequence of the run's scope, counted once. Those left out or already classified count too. | The plan shows how many of the chosen sequences the run will classify, such as «399 de 400». |
| `LeftOutMedium` | Gains `sequence`, the medium's sequence. | The main scenario of UC-33 names the sequence that the plan leaves out. |

A coordinator may also read `get_weights_deletion`, because a coordinator may start the run whose model lost its weights (UC-33 E12). The body of that query waits for task Q-MD10.

Unit tests check who sees a restricted batch or job, which jobs have a row and the order of each list. An integration test reads the lists from the real SQLite files and counts the statements, and a service test asks the running core.

## How the filling model follows an animal and checks a reference photo (UC-02 V1, V7, V14; UC-49)

An annotator draws or moves a box, and the filling model follows the animal back and forward from it until the animal leaves the frame. She marks a stretch between two boxes and asks PACHA to fill it, and the model refills the stretch between the two ends ([D-469](../decisions.md#phase-2-requirements-september-to-november-2026)). The subscriber mirrors Annotation's box records in `track_box`, since this module never reads Annotation's file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A box that a person placed on this computer, while its record waits, owes a job, and so does each `StretchRefill` record that `fill_stretch` writes. The following diagram shows one placed box:

```mermaid
sequenceDiagram
    participant A as Annotation
    participant M as Models subscriber
    participant L as TrackFilling
    participant W as Models worker
    A->>M: BoundingBox record (placed, waiting)
    M->>M: keep the box, owe a following
    L->>L: start_owed: plan from the track's boxes
    L->>W: job sheet FillTrack, with the known boxes
    W-->>L: Filled for each frame, then Ended
    L->>A: removals of the old filled boxes, filled BoundingBox records
```

The worker takes the job ahead of any long run (S7 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and `deliver` writes the records on the core's thread. The filled boxes carry the answer, the assignment and the author of the box that started the job, so the assignment judges them at their arrival as it judges hers ([D-370](../decisions.md#records-and-trust)). The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| ID | Point | What the code decides |
|---|---|---|
| FF1 | How Models learns of a fill | Annotation's `fill_stretch` writes one `StretchRefill` record beside the removals, since a stretch with none of her boxes inside ends no box and still asks to be filled (UC-02 V14.4). Synchronisation counts the type as a «BoundingBox removal», and no removal alone starts a job, since `delete_boxes` fills no gap (UC-02 V14.4). |
| FF2 | Which boxes are known | Each box that a person placed or the detector proposed, where the later record wins of two on one frame, so a moved box replaces the one it moves (UC-02 V14.1). A filled box starts no placement, but it bounds a stretch at either end (UC-02 V14.3). |
| FF3 | Where a job starts and ends | At the placed box and the nearest known box on each side in the same series. On a side with no known box, the model follows the animal outward until it loses it (UC-02 V14.2). |
| FF4 | What a new fill replaces | The boxes that an earlier fill left strictly inside the job's span, between the two known boxes that bound it and to the series' end on a side with none, which end through removal records that the annotator signs. A job whose span changed while it ran writes nothing and its order is owed again, so the next job plans from the track as it stands and follows every side of the box (UC-02 V1.3). |
| FF5 | Who signs the filled boxes | This computer's key, in the name of the annotator who placed the box or asked for the stretch, with her answer and assignment. A job that fails, stops or is refused writes nothing ([D-570](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FF6 | Which order the frames follow | The order of the paths of the sequence's media on this computer, as the run after an import orders them, since Media's capture times are not in this module's file. |
| FF7 | A box moved to another animal | A give or a join writes a version that supersedes the box. The mirror hides the old version while the move waits or counts, and the moved box starts no job ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| FF8 | A computer without the model | `LocalFillingModel` gives None when the release placed no folder `filling`, and the orders are taken with no job, so every track stays as it is. A folder that cannot be read, or a worker's program that cannot start, leaves the orders owed and tells the log once. |
| FF9 | A stretch with no box at an end | `fill_stretch` demands a box on each end whatever made it (P5), so the plan is None and the order is taken with no job when a removal hid one of them. |
| FF10 | Where the detector's boxes come from | The mirror holds only the boxes of BoundingBox records, which a proposal of the detector does not write, so the detector's boxes bound no fill and the model follows the animal outward from the box she placed (UC-02 V14.2). The task that gives the detector's boxes to `track_box` must also give the plan her answer, or no job, when both ends of a stretch are the detector's: the plan anchors on the first end, and the filled boxes may join another annotator's answer under her name (FF5). |
| FF11 | Whose boxes a job reads | Only those of the annotator who placed the box or asked for the stretch, and the detector's, since each annotator keeps her own boxes on a shared track. Another annotator's boxes bound nothing and are never replaced (UC-02 V14.2). |
| FF12 | What the release has to place | The folder `filling`, whose `model.json` names the weights, gives the side of the input and lists no categories. |
| FF13 | An order whose mark the module's file refuses | The order sends one job, and each later look repeats the mark until the file takes it. A second job would write each box twice, and could draw again a box that the annotator deleted since (UC-02 V14.4). |

The reference photos follow the same pattern. When an expert gives a photo from outside PACHA in `create_individual` or `update_individual`, the subscriber keeps the file she gave as owed on her computer. `ReferencePhotoChecks.start_owed` sends the current detector's job `CheckPhoto` for it. A photo whose `person` box scores at least the expert's detection threshold gets a `NotPublicMark` record, signed in her name, which names no answer, since the detector's check sets the mark and no answer does (A61, [D-966](../decisions.md#phase-2-requirements-september-to-november-2026)). The contract names a person alone, so a vehicle marks nothing.

The expert would hear nothing of a check that was lost, so a photo stays owed until its check finishes ([D-965](../decisions.md#consensus-and-review), [D-966](../decisions.md#phase-2-requirements-september-to-november-2026)). While the detector's weights or the worker's program are missing, each look tries again, and the next launch repeats a check that a cut or a failed job stopped. With no current detector the photos are taken with no job. Once the outbox holds the `NotPublicMark` record, neither a subscriber that fails nor a refused write brings a second check, since a second mark signed after a coordinator's lift would keep the photo out of the packages again ([D-966](../decisions.md#phase-2-requirements-september-to-november-2026)).

A file that the worker cannot read leaves its photo unmarked, since no view of this module gives the path of Media's copy. The running core shares one worker among `CardClassifications`, `TrackFilling` and `ReferencePhotoChecks` through `ModelLines` ([architecture](../architecture.md#process-boundaries)). Each line looks for owed work when PACHA opens, after each exchange but the closing one and after each call of the window, and keeps only the results of its own jobs.

Unit tests cover each reaction, the line and the rules of the plan, and a property-based test checks the plan over generated tracks. An integration test runs the filling model on an invented clip through the real worker, and the scenarios of UC-02 V1, V7 and V14 run the whole path over the real runner with a tiny model ([D-1119](../decisions.md#rules-of-the-code)).

## How a dataset version is drawn, saved and removed (UC-08)

A version is one record that holds its whole draw, so every computer that receives the record holds the same split. The draw reads only counts, never a model's results ([D-556](../decisions.md#phase-2-requirements-september-to-november-2026)), and it takes the same inputs on every computer, so it gives the same stations. The following table lists the points of the code. The Reason column names the decision behind each row, and rows DV2, DV4, DV5, DV7, DV8, DV12, DV13, DV16, DV18, DV19, DV20, DV21, DV22, DV23, DV24 and DV25 fix points that the design leaves to the code:

| Point | What the code does | Reason |
|---|---|---|
| DV1 Records | `generate_dataset_version` appends a `LineOfVersions` record, for a draw afresh, and a `DatasetVersion` record that holds the placements, media, answers, fields, decisions and detectors. Its handler writes the version's row and the rows of each part. | A saved record is the event ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and a version never changes after it is saved ([D-265](../decisions.md#records-and-trust)). |
| DV2 Order | Each draw sorts the stations by the SHA-256 of the seed, the draw's number and the station's unit, so no Python version changes it. The seed hashes the scope, the share of the test, the minimum, the cap and the line's number on that scope. | Anyone who repeats the draw gets the same split ([D-556](../decisions.md#phase-2-requirements-september-to-november-2026)), and a new line draws afresh ([D-906](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| DV3 Draw | The draw holds back whole units, in the order, until about a fifth of the tracks are held back. The search checks each draw for the minimum of units, the half of the test, the habitats, the localities and the categories, and stops at the first draw that passes or at the cap of draws. | [D-556](../decisions.md#phase-2-requirements-september-to-november-2026), [D-642](../decisions.md#phase-2-requirements-september-to-november-2026). |
| DV4 No fair split | A scope with fewer units than the minimum, or whose smallest units already hold the share of the test together, has no fair split and makes no draw (E3.1). A scope where no draw holds back enough units, and no more than half of the test at one unit, has none after the cap of draws, and the version then holds no held-back station and no placement. | UC-08 E3 ([D-659](../decisions.md#phase-2-requirements-september-to-november-2026)). E3.1 states the rule, which stops 100,000 draws that all fail. |
| DV5 Groups | The held-back stations are group 1, and the other units are dealt into groups 2 to 5, the lightest group first, until each category at two units or more stands in two groups. A category whose units are all held back stays in group 1. | [D-645](../decisions.md#phase-2-requirements-september-to-november-2026), [D-658](../decisions.md#phase-2-requirements-september-to-november-2026). |
| DV6 Extension | A station new to a version that extends another keeps the draw of its hash: below the share it joins group 1, and above it a second draw from the hash picks one of groups 2 to 5. A station that shares a unit with a placed station follows it instead (DV20), and a parent that held back no station gives its new stations no draw (DV25). | [D-630](../decisions.md#phase-2-requirements-september-to-november-2026), [D-631](../decisions.md#phase-2-requirements-september-to-november-2026), [D-660](../decisions.md#phase-2-requirements-september-to-november-2026). |
| DV7 Line and number | A fresh draw names its line, which no other line may carry, and counts up from v1. A deleted version's number stays taken, so one number never names two versions. | [D-643](../decisions.md#phase-2-requirements-september-to-november-2026). |
| DV8 Hash | The hash is the SHA-256 of the canonical manifest, which holds the answers, placements, media, decisions and settings and leaves out the line's name and the number. | A renumbering on arrival keeps the hash that runs record ([D-629](../decisions.md#phase-2-requirements-september-to-november-2026), [D-906](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| DV9 Begun version | `begin_dataset_version` appends a `BegunVersion` record, and `abandon_dataset_version` appends a removal that supersedes the person's latest begun version of that parent and request. A removal that the arrival check refuses brings the begun version back. | UC-08 V3 and V4 ([D-906](../decisions.md#phase-2-requirements-september-to-november-2026), [D-228](../decisions.md#phase-2-requirements-september-to-november-2026), [D-370](../decisions.md#records-and-trust)). |
| DV10 Deletion | The author or a coordinator deletes a version that no training run names in any state, no evaluation rests on, no model declares and no version extends. The version leaves every read once its removal counts. | [D-216](../decisions.md#phase-2-requirements-september-to-november-2026), [D-527](../decisions.md#phase-2-requirements-september-to-november-2026), [D-922](../decisions.md#phase-2-requirements-september-to-november-2026). |
| DV11 Settings | A version drawn afresh takes the organisation's frames per second, crops per track and share of the test; a version that extends another takes its parent's. Every version takes the organisation's minimum of held-back stations. | The contract's Q11 to Q14; [D-554](../decisions.md#phase-2-requirements-september-to-november-2026). |
| DV12 Left out | A medium that the person left out gets the reason «near-identical copy», and the scope names the media that it leaves out by itself, such as those that show people. The version lists each with its reason. | UC-08 E5.2; the design names no other source of a reason. |
| DV13 Confirmation | `generate_dataset_version` does not read `confirmed_without_fair_split`: the screen shows the warning of E3 first, so a request that reaches the operation is confirmed. | The preview holds the warning (UC-08 E3). |
| DV14 Not built | The renumbering of a version on arrival (UC-08 E8) waits for its task, and so does the adapter of `DatasetSources`, which only reads the views and gives the facts of the answers. | The design states both, and no task has built them yet. |
| DV15 Failed checks | The saved version keeps no list of failed checks, since only the draft holds them, for the preview. The record of the checks run on confirmed categories (UC-08 V2.3) waits for its task. | `VersionBody` has no field for them, and the preview shows the draft (UC-08 main.4). |
| DV16 Placeable categories | A category counts as placeable when a station that records it holds at most half of the test, an approximation of the check that «a draw that passes the other checks holds it back». | The design states the check, and an exact answer would need a search of every draw. |
| DV17 Units | A unit counts as one station in every check, with the tracks of all its stations: the minimum, the half of the test, the places and the categories. Two cameras that share a unit never count as two places. | UC-08 E5.1, [D-556](../decisions.md#phase-2-requirements-september-to-november-2026). |
| DV18 Places | A draw must stand in as many habitats, and as many localities, as it holds back units, up to the places that the scope's placeable units stand in. Five habitats and four held-back units therefore need four habitats, and a unit with no known habitat adds none. | UC-08 main.2 asks for them «where they can be» ([D-627](../decisions.md#phase-2-requirements-september-to-november-2026)). Requiring all five failed every draw of such a scope, and the search ran to the cap. |
| DV19 Evidence level | `select_answers` takes the facts of each answer that the port gives and selects field by field in each sequence: Final only, Final or answered by an expert, or any human answer. Only the answers that lead enter, so a tie stays out, and a field that depends on the species enters only in a sequence where the species enters. | [D-529](../decisions.md#phase-2-requirements-september-to-november-2026) and [D-530](../decisions.md#phase-2-requirements-september-to-november-2026); the adapter only reads the views (ports and adapters, [D-1050](../decisions.md#technology-of-the-modules)). |
| DV20 Followers | A new station of a unit that holds a placed station follows the one placed first to its group, and its placement names it in `follows`. New stations of a unit with no placed station draw once, and the others follow the first. | UC-08 V4.2 makes leakage the one exception to [D-660](../decisions.md#phase-2-requirements-september-to-november-2026). The second case is the code's reading of E5, which keeps each unit on one side. |
| DV21 Kept split | A kept split keeps each station where the parent placed it, and a check that it fails goes into the draft for the preview. Only the stations of group 1 are held back, and a unit that now crosses the split counts in the checks by its held-back stations alone. | A station that trains is never held back, and its tracks never count in the test ([D-631](../decisions.md#phase-2-requirements-september-to-november-2026)). The contract names no check for a unit that crosses the split, so the split lists none. |
| DV22 Best draw | When no draw passes every check, the first draw that fails only the categories wins (E7.3). Failing that, the first draw that passes the minimum and the half of the test wins, with the checks it fails. | UC-08 E7 ([D-642](../decisions.md#phase-2-requirements-september-to-november-2026)). The second rule is the code's reading of E7.3, which names only the categories. |
| DV23 Types of a place | A station's unit, habitat and locality have a type each: `UnitKey` over text, and `HabitatNumber` and `LocalityNumber` over the unnamed number that every member sees. The adapter of `DatasetSources` reads habitats and localities from two views, so a swap fails mypy. | C7 of [D-1066](../decisions.md#rules-of-the-code) asks for a type for each kind of identifier, and the model types both numbers as integers ([D-999](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| DV24 Begun record | `generate_dataset_version` leaves standing the begun record of the same person, parent and request. `list_begun_versions` leaves that record out once its author's version is saved, even if the version is deleted later (QV1). | UC-08 V4.1 removes the begun record when the version is recorded ([D-906](../decisions.md#phase-2-requirements-september-to-november-2026)), and the contract of `generate_dataset_version` lists no such post. |
| DV25 Extension without a fair split | A version that extends a parent saved without a fair split (E3) holds back no station, places none and records no draw for the stations new to the line, so every station trains. A fresh draw, which starts a new line ([D-643](../decisions.md#phase-2-requirements-september-to-november-2026)), is the way to a test once the scope has grown. | A version saved under E3 holds back no station and has no five groups ([D-659](../decisions.md#phase-2-requirements-september-to-november-2026)), and an extension keeps the held-back stations of its parent ([D-630](../decisions.md#phase-2-requirements-september-to-november-2026)). The design does not combine the two rules, and a draw for the new stations alone would test a few of them at places that no check passed. |

## What the acts of other modules change (UC-08, UC-14, UC-34, UC-43)

Annotation, Media and the Field register write records that change the work of this module ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The handlers in `change_records.py` keep rows of their own for each record, so a refused record drops only its own rows. Every computer therefore reaches the same answer whatever order the records came in ([D-1091](../decisions.md#design-points-fixed-before-the-code)).

The following table lists what the code decides beyond the design:

| ID | Point | What the code does |
|---|---|---|
| CH1 | Accepted proposals | An answer gives one row for each model whose proposal became one of its values, whether the person accepted the proposals or saved an answer that kept one. The correction summary of UC-34 is to read these rows and leave out the answers that Annotation does not count, such as one whose assignment closed before it arrived. |
| CH2 | Blanked values | A version holds only the identifiers of its answers, so PACHA counts its blanked values when a person reads it ([D-1007](../decisions.md#phase-2-requirements-september-to-november-2026)). Only the blanking of a person who was a coordinator when it arrived counts, or earlier if a decision counts the blanking, since other roles may send an Answer record too ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026), UC-43 E8). |
| CH3 | Marks after a move | For `get_media_move_result`, Media reads from the kernel's `DatasetVersionView.marks_for` each version that holds a moved medium now at another station, with the evaluations made on it ([D-681](../decisions.md#phase-2-requirements-september-to-november-2026)). A medium that stands at the station where the version found it marks nothing, although the contract names each version that holds the sequences, so the planner may reopen the choice ([D-1114](../decisions.md#how-the-coding-runs)). |
| CH4 | Split after a move | A version that extends an older one keeps each placed station in its group, and Media keeps each sequence in one deployment. Within a version, no station and no sequence therefore crosses the split after a move, and the marks of CH3 show the media that moved ([D-630](../decisions.md#phase-2-requirements-september-to-november-2026), IFR-8). |
| CH5 | Regrouped sequences | A run that works or waits over a removed sequence ends as continued by a new run, which keeps its person, models and scope ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026)). The new run covers the sequences that now hold the old run's media, without the withdrawn ones ([D-302](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| CH6 | Which runs start again | The computer that holds the run starts it again, whether it regrouped or received the removal, since a computer that regroups may hold no copy. A cancelled run stays cancelled (UC-50 V1.2). |
| CH7 | Imported archive | Each card of the archive gets a run of its own, as after the import of one card ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| CH8 | Usual proposals after a regrouping | A restarted run with the usual settings leaves out each sequence that holds the usual result of its detector and of every classifier of the run, and each new sequence that another unfinished run sends to that detector and to all those classifiers ([D-835](../decisions.md#phase-2-requirements-september-to-november-2026), UR3). Otherwise a sequence that the old run was sent stays, since another run that lists it may never give its result. |
| CH9 | No media left | A run whose sequences have no media left on this computer fails because they are missing or changed, and no run continues it. |
| CH10 | Two computers at once | A restart cannot leave out a run whose record has not arrived yet. If the regrouping computer started one, both computers then propose for the new sequences. |
| CH11 | New sequences that the current detector still owes | A restarted recompute, or a restarted run of a detector that is not the current one, leaves the new sequences owed to the current detector on the computer that regrouped them ([UC-02](../use-cases/UC-02.md) V16). A detector that was current when the old run started and that another has replaced since takes the role `named` in the new run, so IR18 does not count that run ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| CH12 | No run in progress | CH6 covers a run still in progress. When a computer without copies regroups a card whose run has ended, no computer runs the models over the new sequences until an annotator's computer opens them ([D-255](../decisions.md#phase-2-requirements-september-to-november-2026)), as in IR2. |
| CH13 | Nothing left to send | A restarted run for which CH8 leaves no sequence still ends as continued, and no new run starts. The other results and runs cover its sequences. |
| CH14 | A detector without its files | The run goes on over its old media, and the new sequences stay owed. Once the files are back, a later look starts the run again or gives the new sequences a run of the current detector (IR16). |
| CH15 | A refused save | One act records the end of the old run and the start of the new one. A refused save therefore leaves the old run at work, and a later look starts it again (IR21). |

## How the screens preview, list and summarise dataset versions and read a card's results (UC-08, UC-14, UC-20, UC-38)

Nine queries serve these screens, and each leaves the module's file as it was ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following table lists them:

| Query | What it gives | Use case |
|---|---|---|
| `get_dataset_preview` | What a version would hold for a request: each category with its counts and warnings, the split, the checks and every warning of E1, E2, E3, E5 and E7. | UC-08 main step 2 |
| `list_category_proposals` | The fix proposed for each category with fewer training crops than the minimum. | UC-08 V2.1 |
| `list_begun_versions` | The versions that anyone began from a parent for a request, so the screen warns before a second begin. | UC-08 V4.1, E8 |
| `get_last_dataset_version` | The newest version of a line, as a summary. | UC-08 main step 5 |
| `get_dataset_export` | The folder, the parts, the left-out media and the dropped fields of a version's export, or of its copy for publication. | UC-08 V5.1, V5.2 |
| `get_dataset_version_listing`, `list_dataset_versions_no_longer_in_use` | The reports of the versions in use, with the count left out, and the reports of those no longer in use. | UC-38 main, V3 |
| `get_card_model_result` | What the finished runs over a card proposed, and which sequences have nothing. | UC-14 V13 |
| `get_sequences_without_result` | The sequences of a scope that a current detector has not covered, with their deployments, cards and batches. | UC-20 E3 |

The following table lists what the code decides beyond the design:

| ID | Point | What the code decides |
|---|---|---|
| QV1 | Which begun versions stand | A begun version stands until an abandon removes it or its author saves a version of the same parent and request at or after the begin, and deleting that version later brings the begun record back no more. Another author's begun version stays. |
| QV2 | Name of a begun version | The earlier begin takes the next free number of the parent's line and each later begin the number after it, so the name matches the renumbering of E8.2 ([D-906](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QV3 | What a preview counts | Each category counts the tracks of the answers that the evidence level selects, a track once however many people answered it ([D-529](../decisions.md#phase-2-requirements-september-to-november-2026), [D-530](../decisions.md#phase-2-requirements-september-to-november-2026)). A track gives at most the crops per track of the organisation ([D-554](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QV4 | Which part a track falls in | A track at a held-back station tests, one at a group 2 station validates and any other trains. A version with no groups trains on every station ([D-659](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QV5 | Night share | Frames without a recoverable hour leave the share and are counted apart as media left out. |
| QV6 | Warnings | A category warns below 1,000 frames, 50 tracks, 3 stations and 150 training crops, and a test below 30 tracks warns of too few to score and below 55 of the F1 minimum, both when it holds under 30. The limits are settings of the organisation ([D-526](../decisions.md#phase-2-requirements-september-to-november-2026), [D-641](../decisions.md#phase-2-requirements-september-to-november-2026), [D-962](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QV7 | Not tested at a new place | A category with no test track carries the mark, and so does every category of a version with no held-back station ([D-639](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QV8 | Decisions | A merge counts the tracks under the coarser rank and a drop removes the label. A cap leaves the counts as they are, since keeping whole tracks in the random order waits for its task ([D-560](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QV9 | Imbalance | The tracks of the largest category over those of the smallest, 1 for fewer than two categories. The design names no formula. |
| QV10 | Figures that only the views count | The empty share, the media showing people, the box sizes, the agreement and the accepted proposals come in `ScopeFigures` from the adapter of `DatasetSources`, and the module never recomputes them. |
| QV11 | Proposals | A thin category with a coarser rank proposes a merge together with the other categories of that rank, and one without proposes a drop. The cap is for larger categories. |
| QV12 | Warning of no fair split | The reason is one station holding every sequence, or too few stations. A version that extends a parent saved without a split warns of nothing new (DV25). |
| QV13 | No longer in use | A version is old when a newer version of its line exists and no current or accepted model trained on it, declares it or has an evaluation resting on it ([D-561](../decisions.md#phase-2-requirements-september-to-november-2026)). A model that a counted removal names holds no version in use. |
| QV14 | Report and views | The file gives the version, line, scope, runs, evaluations and blockers. The views give the author's name, the fields' names, the stations' texts and the media's state ([D-1038](../decisions.md#technology-of-the-modules)). |
| QV15 | Columns no task writes | `labels_changed` reads a column that stays 0 until the task of the label count writes it. `blanked_values` is counted when the version is read (CH2). |
| QV16 | Split notes | A report notes a missing split, a missing agreement figure and a fresh draw that does not compare. The two notes on a kept split's failed check and on a category without a held-back station wait, since a version keeps neither (DV15). |
| QV17 | Detector, request and replaced line | The report names the detector that drew the most sequences, and an empty name when none did. The request's reason is its first scope's reasons, and the replaced line is the earlier line on the same scope ([D-643](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QV18 | Export | The folder is `dataset-versions/` and the hash. The parts are the ten of the export, the media left out are the excluded ones plus those erased or retained, and the dropped fields are those marked restricted after the save ([D-681](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1007](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QV19 | A card's result | The finished runs over the card give the covered sequences, and only those of this card count, since a run covers every card that it started over. A covered sequence with no proposal is one where the detector found nothing, and a sequence no run covered has no result. |
| QV20 | Sequences without result | A sequence lacks a result when a current detector, or the current classifier of a field whose model runs, has not covered it with the usual settings; a classifier's result counts only over the boxes of the current detector ([D-835](../decisions.md#phase-2-requirements-september-to-november-2026), [D-980](../decisions.md#phase-2-requirements-september-to-november-2026)). With no current detector no sequence lacks one, since a classifier then has no box to read. |
| QV21 | Who may ask | The bodies leave the role to the local API's one enforcement point and use `member` as the reader of the stations ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QV22 | What waits for the views | In the running core only `list_begun_versions` answers, and the others answer that their task has not built the views of `VersionViews`, `SequenceViews` and `DatasetSources` ([D-1114](../decisions.md#how-the-coding-runs)). |
| QV23 | Copy for publication | With `for_publication`, the folder is the version's own with «-publication» after the hash, so the two copies stand side by side ([D-1114](../decisions.md#how-the-coding-runs)). That copy drops the file of each medium that shows people or carries the mark «no público» and keeps its row, marked, so every other part of the answer stays the same ([D-883](../decisions.md#phase-2-requirements-september-to-november-2026), [D-961](../decisions.md#phase-2-requirements-september-to-november-2026), [D-966](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QV24 | Files of both copies | The query names the folders and writes no file. MD-VERSION-FILES (#1016) writes the files of a version and of its copy for publication. |

## What a person reads of a model to import (UC-28, UC-29 V2)

Eleven of the module's 13 queries of UC-28 read a model to import, and one of them, `get_model_removal`, also serves UC-29 V2.2. The other two list the models a person picks from, as the section [Which models a person picks from](#which-models-a-person-picks-from-uc-27-uc-28) says. The eleven read the module's own file, the model source and the views, and change nothing ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The local API leaves the person's role to its one enforcement point ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)), so each query checks only the identifiers that it reads. The following table lists what the code decides beyond the design:

| ID | Point | What the code decides |
|---|---|---|
| QMD1 | How a summary finds its model | By name, version and size, since each size is a model of its own ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026)). A name that nobody registered, or whose model was removed, answers 404 as an unknown identifier. |
| QMD2 | When a summary shows a detection threshold | A classifier shows none. A detector shows the threshold that an expert set, else the default of its name, version and size: 0.2 for MegaDetector v6 in its compact size, none for any other ([D-965](../decisions.md#consensus-and-review)). |
| QMD3 | What `registered_on` and `training_can_start` read | The UTC date of the model's earliest `Model` record, which a change of mapping never moves ([D-580](../decisions.md#records-and-trust)). `training_can_start` is true only when the row holds an architecture, which no import sets, so only a model that PACHA trained says true ([D-848](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| QMD4 | Which mapping lines a list gives | A stored mapping reads sorted by category name, so every computer agrees. A proposal keeps the source's order and names each category once, and leaves out a category that no value matches, since a line needs a value. |
| QMD5 | What the matching rule is | The port `JobValues` matches a category to a value, as the design places `closestTo` in Annotation's view. That view decides the rule of the name match, and `FakeFields` matches the same text in any case. |
| QMD6 | What a file that does not run reports | Only `NotRunnableModel`, since such a file has no categories to read. A file that runs reports `CategoryUnmapped` once for each category without a line, in name order, as the import raises it. |
| QMD7 | Which identifiers a query checks | The job of a proposal, an unmatched list or a validation, and the detector of a validated classifier, which must be a registered detector. No step of the diagram reads the mapped values, the dataset version and the stations of a declaration, so the screen that offered them vouches for them. |
| QMD8 | What a use's time is | The time of its record: an evaluation's `ran_at`, a run's period start (its latest record while it waits), an acceptance's `decided_at`, a classifier's registration, and two new columns, `job_setting.current_since` and `training_run.configured_at`. Task MD9 fills the first with the time of the record that sets a current model, and tasks MD3 and MD4 fill the second; a row without its time makes the query raise `ValueError`. |
| QMD9 | Which runs the list names | Every training run that takes the model as its base, in any state, since `delete_model` refuses for all of them ([D-888](../decisions.md#phase-2-requirements-september-to-november-2026)); the contract's expression names only the Configured ones. A run that made the model is no use of it, and a run that used it in two roles is one use. |
| QMD10 | What a removal shows | The name, version and size of the model whose removal counts, and its weights' size: the first `FileDeletedForGood` record keeps the bytes in `space_freed`, `CloudFiles.file_size` gives them while the file stays, and `get_model_removal` converts them to megabytes of 1,000,000 bytes. The listing reads 0 once a record says the file left ([D-895](../decisions.md#phase-2-requirements-september-to-november-2026)), and a removal that still waits for its arrival answers 404. |
| QMD11 | How slow the model runs here | `HardwareNeed.slowdown` is how many times as long 1,000 media take on this computer as with the compact MegaDetector v6, 1.0 when this computer has the hardware, as UC-28 E4 words it. The design's «compared with the hardware it needs» gives no figure to divide by. |
| QMD12 | What stays a skeleton | `Model.summarise`, `Model.get_mapping` and `Model.get_uses` of the class diagram. The store reads the rows and the service builds each result, as for the other queries of this page except `list_registered_models` (LM8). |
| QMD13 | What waits for another task | Flow V4's last step, where a station counts as protected once a mapping names a sensitive species ([D-949](../decisions.md#privacy-and-storage), [D-355](../decisions.md#privacy-and-storage)), and flows V3 and E3 of UC-28, which need `start_evaluation` and `get_job_kit_refusal`. A scenario runs once its last operation has a body, so the task that builds each waiting operation binds its flow: FR-MAPPED completes the last step of V4, MD5 binds V3 (`start_evaluation`), and Q-MD2 binds E3 (`get_job_kit_refusal`). |
| QMD14 | Why UC-28 E10 still waits | No task yet builds the arrival check that refuses the removal of a model used meanwhile, or the notice that says why ([D-853](../decisions.md#phase-2-requirements-september-to-november-2026)). `set_current_model` has its body, so the binding reports the flow pending with this reason. |

## Which models a person picks from (UC-27, UC-28)

Two queries list the models that the screens of UC-27 and UC-28 offer. The planner added them to the catalog on 3 December 2026, and each stays reopenable ([D-1114](../decisions.md#how-the-coding-runs)). The following table gives each query:

| Query | What it lists | Who reads it |
| --- | --- | --- |
| `list_registered_models` | Every model of the organisation in any state, as one `RegisteredModelRow` with its kind, its jobs (the observation fields whose values it proposes), its state, its public source, the dataset version that trained it and whether its weights were retired. Rows come Current first, then Accepted, Registered, Superseded and Rejected, and by name, version and size within a state; a model without a size comes before the sizes of its name and version ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026)). | An expert or an ML practitioner who selects a model ([UC-27](../use-cases/UC-27.md) main step 1, [UC-28](../use-cases/UC-28.md) V1.1 and V4.1). |
| `list_public_models` | Each public model of the module's table, as a `ModelToImport` without a weights file, by source, name, version and size. The table ships with the version, so the query reaches no network and the window keeps no copy. | An ML practitioner who names the source of an import (UC-28 main step 1). |

Both queries have bodies. Each query has an address of its own (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The role matrix admits experts and ML practitioners to `list_registered_models`, and ML practitioners alone to `list_public_models` ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)).

The following table lists what the code decides in `list_registered_models` beyond the design:

| ID | Point | What the code decides |
|---|---|---|
| LM1 | Which models have a row | Every model that no counted removal names, in any state. A model whose removal has not arrived keeps its row until it counts ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026), [D-370](../decisions.md#records-and-trust)). |
| LM2 | Where state and `untested` come from | Both come from the model's row, which `get_model_summary` and `ModelStore.facts` also read. The accept or reject decision of [UC-25](../use-cases/UC-25.md) and the current model of [UC-26](../use-cases/UC-26.md) write the state, and a finished evaluation writes the mark, so no rule derives them on a read ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| LM3 | Retired weights | A model whose weights were retired keeps its row and its state, and shows `weights_retired` ([D-853](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| LM4 | Kind and jobs | A model that the table of detectors lists is a Detector, and any other model is a Classifier. Its jobs are the fields that its categories map to (A132), read from its row. |
| LM5 | Origin | `trained_here` is true when a training run names the model as the one it made (A20), and `dataset_version_name` is the name of that run's dataset version (A21). An imported model, public or from a file, gives false and none. |
| LM6 | Order | Rows come by state, then by name, version and size compared without case and accents; a model without a size comes first ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026)). Two models whose texts match once case and accents are dropped, such as «Águila» and «aguila», keep the order of their raw texts and then of their identifiers, so every computer lists them alike. |
| LM7 | Who may ask | The body ignores `member`: the local API checks the role at its one enforcement point ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| LM8 | Who builds the row | The store query returns the `RegisteredModelRow` itself, since a stored class would repeat its 13 fields. The service only sorts the rows. |

The following table lists what the code decides in `list_public_models` beyond the design:

| ID | Point | What the code decides |
|---|---|---|
| PM1 | Where the table lives | `ModelSource` keeps the table, which also vets each download, so one table serves the dialog and the vetting, and the service asks `ModelSourcePort.public_models()` for its rows. The class diagram holds no class for the contract's `publicModels`, so the port serves it (S12 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| PM2 | What a row holds | The source, name, version and size of a line, and no weights file. The address and the SHA-256 never leave the adapter, so the window names no address ([UC-28](../use-cases/UC-28.md) main step 1). |
| PM3 | Order | Rows come by source, then by name, version and size, each compared without case and accents as in LM6, because the contract names no comparison ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026)). Two rows whose texts match once case and accents are dropped keep the order of their raw texts, so every computer lists them alike. |
| PM4 | Network | The query reads the table in memory and reaches no network, so it answers while the computer is offline. Only `import_external_model` downloads. |
| PM5 | Who may ask | The body ignores `ml_practitioner`: the local API checks the role at its one enforcement point, which admits ML practitioners alone, so an expert gets 403 ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| PM6 | An empty table | A release without public models lists none, and the query raises no error. |

[UC-27](../use-cases/UC-27.md) main step 1 and [UC-28](../use-cases/UC-28.md) V1.1 and V4.1 read `list_registered_models`, and UC-28 main step 1 reads `list_public_models`. Task MD-LIST-UC28 binds their scenarios to the two queries.

## How an expert sets the models in use (UC-26)

The module serves five commands of UC-26: `post_choice_notice`, `set_current_model`, `set_comparison_model`, `set_detection_threshold` and `time_models`. Each choice is a record, and the module derives from the records each job's row, each detector's threshold and each model's state ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The module also serves the eleven queries that the screens of UC-26 read, and none of them changes a row. The running core answers `get_detection_setting`, `get_model_state_notice`, `list_model_timings` and `list_retired_values_proposed`. The other seven queries answer 501 until the values of the fields and the detectors' stored boxes have views.

The following table lists what the code decides beyond the design:

| ID | Point | What the code decides |
|---|---|---|
| SM1 | Which choice stands | A choice supersedes the one that its author saw, and of two choices that follow one, the first to reach the cloud store stands ([D-832](../decisions.md#phase-2-requirements-september-to-november-2026), [D-841](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A refused choice sets nothing, and a later choice that follows it still counts ([D-370](../decisions.md#records-and-trust)). |
| SM2 | What «changed meanwhile» means | The core keeps what it last showed each expert, which the choice notice of step 1, the list of comparison candidates and the expert's own choices fill. A refusal shows the new value, so the next try counts from it (UC-26 E2, E6), and the memory empties when the core stops. |
| SM3 | Which models may become current | Those that UC-26 E1 allows ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)), and a model that another job already uses. A model with retired weights may not, and choosing the current model again writes nothing. |
| SM4 | A detector never evaluated | The check of UC-26 E5 applies only while a detector is in use and the species job's model is a classifier ([D-920](../decisions.md#phase-2-requirements-september-to-november-2026)). With no detector in use no boxes have fed the species model, so the first detector passes. |
| SM5 | A detector with no threshold | A detector that has neither a typed threshold nor a default cannot become current ([D-965](../decisions.md#consensus-and-review)). |
| SM6 | Model states | The current model of a job is Current, and a model that a standing choice made current before is Superseded. A refused choice gives a model back the state that its review gave it. |
| SM7 | Comparison model | Only an accepted species model other than the current one can be compared; a model that another job uses may never have passed acceptance ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)). When the compared model becomes current, the slot empties and stays empty (UC-26 V2.5). |
| SM8 | Threshold values | A threshold lies from 0.05, the lowest score a stored result keeps, to 1. Confirming the value in force writes a record too, since the record names who confirmed it and when. |
| SM9 | What a new threshold starts | The command records the threshold and starts no run. The rebuild of the tracks and the new run of the species model of UC-26 V3 wait for a later task. |
| SM10 | Timing | `time_models` starts one background task ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)) that runs each model over the 64 photos of the earliest records that this computer holds, about 9 minutes for the three models of the UC-26 example. A model without weights here, one that the worker cannot time or one whose record cannot be saved stays untimed, and the task says how many. |
| SM11 | Preparing the new model | ONNX Runtime needs no preparation, so no `PrepareModel` job goes out. The worker times only detectors, and timing a classifier waits for a later task. |
| SM12 | What waits | `post_choice_notice`, `set_current_model` and `set_comparison_model` answer 501 until task MD-VALUES serves the values of the fields ([D-1114](../decisions.md#how-the-coding-runs)). |
| SM13 | Cancel and retry of a timing | The thread of the timing waits until the core's thread ran each report, so a cancel stops it before the next model, and the end of the task asks for a cancel once more (UC-50 V1). A retry of a timing that failed, or that a restart cut, runs again under the same task and times only the models that the task did not time (UC-50 V2). |
| SM14 | What stays a skeleton | `JobSetting`, `ChoiceNotice`, `ModelTiming.create`, `Model.is_usable`, `Classifier.evaluated_on` and `Detector.change_threshold` of the class diagram. The handlers, the rows and the service do their work. |
| SM15 | The view of one job's model | `ModelView.is_current_for` takes the model as well as the job, since the view reads the whole file, while the class diagram draws a view of one model ([D-1038](../decisions.md#technology-of-the-modules)). |
| SM16 | Paths of the sample | `time_models` reads the path of every imported photo before it returns, since only the core's thread may read the module's file. On four cores of the node at a load of 270 on 120, `test_timing_start_benchmark.py` took 0.66 s for the 390,000 files of a season, under the 1 s of QA-9 that the release gate measures again ([D-1119](../decisions.md#rules-of-the-code)). |
| SM17 | Which models a comparison lists | The accepted, current and superseded models of the job and every imported public model, provided each keeps its weights (UC-26 main.2, [D-851](../decisions.md#phase-2-requirements-september-to-november-2026)). The contract gives a row to every model of the job, but an expert could choose neither a model trained here that nobody accepted nor one without weights. |
| SM18 | Errors per 1,000 | A detector shows the animals that it misses, and any other model the animals that it names wrongly, both at the unseen stations. No evaluation keeps false alarms, so that figure stays empty. |
| SM19 | Suggestion | Among the timed models that an expert may put in use, the one with the fewest errors, and of two that err equally the faster one, when it errs less than the current model ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026)). The suggestion needs the current model's errors and time, and names the extra minutes per 1,000 media. |
| SM20 | Time to time a model | A model that this computer has not timed says that timing takes 184 s: 64 photos at 2.88 s, the slowest rate that QA-3 allows ([D-1114](../decisions.md#how-the-coding-runs), reopenable). |
| SM21 | Whose timing | The measurement log names the computer that timed each entry, and the comparison reads this computer's entries alone, since a timing says how fast one computer is (UC-26 E4). A detector that only a plan of inference runs timed has its speed in `model_speed` and no entry in the log, so the comparison calls that detector untimed and gives 184 s to time it (SM20). |
| SM22 | A setting that nobody made | `get_comparison_setting`, `get_current_model` and `get_detection_setting` answer 404 when no expert made the choice, since their results name who made it and when. A comparison model is never the current model ([I-39](../domain-model/models-and-datasets.md#rules)), so a choice that makes that model current says who emptied the slot, also when that choice came before another expert, who had not seen it, filled the slot. |
| SM23 | Preview | A sequence moves when the best box of its stored results reaches one threshold and not the other ([D-965](../decisions.md#consensus-and-review)). The count of sequences with a stored result counts unanswered ones alone, as UC-26 V3 does, although the contract counts every stored result. |
| SM24 | What a preview remembers | The preview notes nothing as seen, because the screen previews again while the expert types. If the preview noted the threshold as seen, another expert's change would pass without a refusal. |
| SM25 | Notices of other experts | `get_model_comparison` names the latest notice of another expert for the job. No act removes a choice notice yet, so the latest one shows however old it is. |
| SM26 | Removed models | A model that a counted removal names reads as no choice, since the choice and the removal can come from two computers in either order ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)). No model is then current, or the comparison slot is empty and `get_comparison_setting` still names the expert who filled it. |

### The keys that the comparison gives the window

The core writes no screen text ([D-1063](../decisions.md#rules-of-the-code)), so `get_model_comparison` gives keys that the window words in Spanish and in English ([D-466](../decisions.md#phase-2-requirements-september-to-november-2026)). Each measure has three keys: the key of the following table for its name, that key followed by `Meaning` for what it measures, and followed by `Method` for how PACHA makes it. Each row shows the figures of the model's latest finished evaluation, and the screen of UC-26 words the keys. The following table lists the measures:

| Key | What the measure is | How PACHA makes it |
|---|---|---|
| `AnimalSequencesFound` | The share of the sequences with animals in which the detector finds at least one, at its detection threshold. | PACHA compares the detector's boxes with people's answers at the stations that no training used. Higher is better, and the animals missed per 1,000 come from this figure. |
| `UnseenStationAccuracy` | The share of the animals that the model names correctly at stations that no training used. | PACHA compares each name that the model gives with people's answers. Higher is better, and the animals named wrongly per 1,000 come from this figure. |
| `SeenStationAccuracy` | The same share at the stations that the model learned from. | PACHA computes it as at the unseen stations. A much higher figure means that the model memorised the backgrounds. |
| `CoreScore` | The model's score on the test stations of the older dataset version that its version extends. | PACHA computes it only when a version extends another, so that models compare on the same stations. |
| `LargestF1Drop` | The largest loss of a category's F1, which combines precision and recall, against the model in use. | PACHA computes it at the unseen stations, over the categories with enough test tracks. Lower is better. |
| `ExpectedCalibrationError` | The distance between the confidence that the model states and its real accuracy. | PACHA groups the proposals by confidence and compares each group with its accuracy. Lower is better. |
| `GhostsPer100Individuals` | The real individuals that the model counts twice, per 100 individuals. | PACHA compares the identities that the model gives with those that people gave. Lower is better. |

A public model that was tested and not accepted also gets a `test_result`: `worth accepting`, `not worth accepting` or `not enough evidence`, the values of a verdict.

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

The module has 158 operations: 49 commands and 109 queries. The following table counts them by use case, and an operation that serves two use cases appears under both:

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
| UC-27 Delete model weights | 9 | 2 | 7 | `delete_model_weights`, `delete_retired_weight_files` |
| UC-28 Import an external model | 16 | 3 | 13 | `delete_model`, `import_external_model`, `update_category_mappings` |
| UC-29 Train the model | 28 | 10 | 18 | `cancel_training_run`, `configure_training_run_from_checkpoint`, `delete_model` and 7 more |
| UC-30 Read the training results | 5 | 0 | 5 | none |
| UC-31 Compare the training results | 7 | 0 | 7 | none |
| UC-32 Run the evaluation | 20 | 7 | 13 | `cancel_evaluation`, `delete_evaluation`, `fail_evaluation` and 4 more |
| UC-33 Run inference | 14 | 4 | 10 | `cancel_inference_run`, `record_hpc_inference_run`, `retry_inference_run` and 1 more |
| UC-34 Trigger retraining | 9 | 3 | 6 | `add_scope_to_retraining_request`, `trigger_retraining`, `withdraw_retraining_request` |
| UC-38 Report on dataset versions | 2 | 0 | 2 | none |
| UC-39 Report on evaluations | 4 | 1 | 3 | `retry_evaluation` |
| UC-40 Report on inference runs | 3 | 0 | 3 | none |

Use case UC-29 holds 28 operations, and UC-32, UC-25, UC-26 and UC-28 hold 20, 19, 16 and 16.
