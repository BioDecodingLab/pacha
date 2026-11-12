<!-- markdownlint-disable MD013 -- tables, diagrams and one-line paragraphs cannot wrap at 80 characters -->

# Models and datasets (BC3)

## Overview

This page holds the 33 concepts of Models and datasets (BC3), its rules and one entry for each of its 76 pairs. The module registers imported models through their category mapping, builds dataset versions from people's answers, and trains, evaluates and accepts models. The module also sets the current model of each job and runs inference on laptops or, through the job kit, on an HPC. The module is a domain model behind ports and adapters, because acceptance against targets at unseen stations, thresholds per category, stations drawn into five groups and queued runs are complicated rules ([D-1050](../decisions.md#technology-of-the-modules)).

The module keeps its data and rules in the Python core, in its own file, and the models worker only runs models from job sheets and never opens a database ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Starting a run on a computer without the training pack records the run as Queued and downloads the pack in the background ([D-1096](../decisions.md#design-points-fixed-before-the-code)). When a heavy run ends, the module reads the order of the queue through the Desktop shell's read-only view and sends the next job sheet itself ([D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

## Background

The following table defines each term that this page relies on, with one example from PACHA:

| Term | Definition | Example |
| --- | --- | --- |
| module (bounded context) | A part of the domain inside which one model and its words stay consistent. PACHA has seven, BC1 to BC7, and they run as modules of one Python core ([D-1049](../decisions.md#technology-of-the-modules)). | Annotation is BC1. Annotation keeps its own SQLite file, and the other modules read it only through views ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| concept | A kind of thing PACHA keeps facts about, with its attributes and invariants. | Camera is a concept, and CAM 205 is one camera, known by the label written on it. |
| association | A link between two concepts, with a role and a multiplicity at each end. | A29 links Organisation and Person: an organisation has many members, and a person record belongs to one organisation. |
| multiplicity | How many objects at one end of an association may link to one object at the other end, such as 1, 0..1 or *. | A batch shows 0..1 survey, and a survey is shown on * batches (A109). |
| role | The name that an association end gives to the class at that end. | In A109 the survey end has the role survey, and the batch end the role batches. |
| pair | One association or generalisation, shown as one entry with its diagram, its decisions and how each side reads it ([D-1080](../decisions.md#the-model-and-how-it-is-reviewed)). | P163 is the entry of association A109, Survey and Batch. |
| invariant | A rule about a module's data that always holds. The module that owns the data guards it. | Annotation guards that a field's state is derived from its counted answers and never stored ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| generalisation | A link from a general class to specific classes that share its facts and add their own. A generalisation is complete when every object belongs to one specific class, and disjoint when it belongs to at most one. | G8 makes Observation the general class of Answer and Proposal, complete and disjoint. |
| association class | An association that has attributes of its own. | ShownField is the association class of A91: it records when a coordinator shows the answers of a field of a sequence. |
| derived association | An association that PACHA computes from links it already holds and never records. Its pair entry gives its kind and its rule. | A batch's /survey is the one survey that holds every sequence of the batch, or none (A109). |
| qualifier | A key at one end of an association that picks one object among the many linked there. | In A167 a number picks at most one dataset version of a line of versions, counting from v1. |
| state machine | The states that an object passes through and the events that move it from one state to another. | A camera moves from Registered to Deployed when its deployment is saved (UC-13). |
| enumeration | A type whose values form a closed list. | DeploymentState holds the four states of a deployment: Active, Ended, Ingested and Archived. |
| primitive | A value built from several parts under a rule of its own, used as the type of an attribute. | Position is a primitive: a latitude and a longitude in WGS84 decimal degrees. |
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems. | Models and datasets draws a dataset version, judges an acceptance against its targets and tracks a run's states in such units. |
| ports and adapters | An architecture that keeps the domain model in the centre and puts storage and outside systems behind interfaces, the ports, each served by an adapter. | Models and datasets runs its models behind one port, with the model runtimes on a laptop and the job kit on an HPC as adapters ([D-477](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1050](../decisions.md#technology-of-the-modules)). |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Publication and analysis reads the Field register's deployments through a view and never writes them ([D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| job sheet | A message that lists everything one model job needs, so the worker runs it without opening a database ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A training job sheet lists a dataset version's labels, the paths of its media and the settings. |
| job kit | The bundle that an ML practitioner copies to an HPC: an .sbatch script, the job sheet and a lock file of exact package versions ([D-477](../decisions.md#phase-2-requirements-september-to-november-2026), S3 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The kit's script trains on the HPC and writes the model into a folder named after its run ([D-479](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| model | A detector or classifier, imported or trained here, that produces proposals. | A classifier names the detector whose boxes it reads ([D-850](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| training run | One attempt to train a model on a dataset version with one configuration, which includes the model's size and input size ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026)). | A run trains in epochs and measures each epoch on the validation stations. |
| dataset version | An immutable, hashed set of labelled media that a coordinator or an ML practitioner generates to train or test a model. | A dataset version is never deleted once a training run used it, nor while an evaluation rests on it ([D-214](../decisions.md#phase-2-requirements-september-to-november-2026), [D-527](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| line of versions | The dataset versions that extend one another from a first version and keep its test stations, so that their scores compare. | A fresh draw of test stations starts a new line ([D-824](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| evaluation | One record of how a model does on the organisation's own cameras, at stations it trained on and at stations it never saw, with a recommended verdict. | An evaluation of a model on the held-back stations measures its accuracy where it never trained. |
| acceptance target | One of the figures that an evaluation is held to at the unseen stations (UC-25). | A detector must find at least 0.98 of the sequences that hold an animal ([D-965](../decisions.md#consensus-and-review)). |
| current model | The model in use for one job: the detector, the species model and one for each other field. One model is current at a time for each job ([D-127](../decisions.md#phase-11-the-business-model-august-to-september-2026), [D-851](../decisions.md#phase-2-requirements-september-to-november-2026)). | Run inference uses the current model by default, and annotators see its proposals. |
| inference run | One run of one model per job over what a person selected, or over a card just imported, with its date and outcome. | PACHA runs the models in use over every card right after its import ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| verdict | The judgement on an evaluation: the expert's verdict after review, beside PACHA's recommended verdict ([D-830](../decisions.md#phase-2-requirements-september-to-november-2026), [D-831](../decisions.md#phase-2-requirements-september-to-november-2026)). | An expert accepts or rejects a model after reviewing its evaluation. |
| retraining request | A signed record of who asked for a new training, when, the summary it rests on and the scope of the new dataset ([D-553](../decisions.md#phase-2-requirements-september-to-november-2026), [D-845](../decisions.md#phase-2-requirements-september-to-november-2026)). | A request stays pending until a dataset version names it. |
| seen and unseen stations | Seen stations are those a model learned from. Unseen stations are the held-back stations on which neither the model nor its base models trained or chose an epoch ([D-556](../decisions.md#phase-2-requirements-september-to-november-2026), [D-628](../decisions.md#phase-2-requirements-september-to-november-2026)). | A model is judged at its unseen stations, never at the ones it trained on. |
| automated category | A category of a model whose labels PACHA uses by itself, with no person checking, in analyses and exports at the model level ([D-842](../decisions.md#phase-2-requirements-september-to-november-2026)). | A category is automated only when it has thirty test tracks and proven precision at its threshold. |
| shared kernel | A small model that several modules build against together, kept to what crosses their boundaries. | PACHA's shared kernel holds the record envelope, the verdict, the typed identifiers and the read-only views ([D-1038](../decisions.md#technology-of-the-modules)). |
| testing pyramid, diamond and reversed pyramid | Three shapes of a test suite, which Learning Domain-Driven Design, Ch. 10, matches to the pattern of the business logic: mostly unit tests, mostly integration tests, or mostly end-to-end tests. | Annotation's tests form a pyramid with its aggregates as units, Media's a diamond of integration tests over real folders, and those of Publication and analysis a reversed pyramid that exports a package and validates it (QA-7). |
| abstract class | A class with no object of its own, because each of its objects belongs to a specific class. | Observation is abstract: each observation is an answer or a proposal (G8). |
| analysis pattern | A proven arrangement of classes for a modelling problem that recurs. | A person's status follows the Temporal pattern and keeps each change with its arrival. |
| HPC | A high-performance computer: a cluster that runs large jobs from a queue, often without a screen ([D-477](../decisions.md#phase-2-requirements-september-to-november-2026)). | A university cluster that runs SLURM is an HPC, which PACHA reaches only through a job kit. |
| models worker | The process that runs the models from job sheets and never opens a database; the Python core turns its results into signed records ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The worker trains a model and returns the model and its metrics to the core. |
| training pack | The optional download that adds PyTorch to the models worker, checked by its signature, only on computers that train (S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A run started on a computer without the pack waits as Queued while the pack downloads ([D-1096](../decisions.md#design-points-fixed-before-the-code)). |

## What the module is

The following table gives the module's type and the patterns for its logic, architecture and tests, which Learning Domain-Driven Design, Ch. 10, picks for it:

| Property | Value |
| --- | --- |
| Type | core module |
| Business logic | Domain model |
| Architecture | Ports and adapters |
| Tests | Testing pyramid |
| Concepts in the model | 33 |
| Pairs reviewed here | 76 |

The module reads the data of other modules only through read-only views in the shared kernel, and the import checker refuses any other read ([D-1038](../decisions.md#technology-of-the-modules)). The following table lists what it reads:

| Module | Concepts read |
| --- | --- |
| BC1 Annotation | Observation, FieldOfASequence, ObservationField, FieldValue, Species, Track, BoundingBox, Individual, Discard, Batch |
| BC5 Media | Sequence, Media, Card |
| BC4 Field register | Station, Deployment, Survey |
| BC2 Synchronisation and membership | Person, RoleGrant, Organisation |
| BC7 Desktop shell | Background task, Queue of heavy tasks |

## Concepts

The following tables list the 33 concepts of the module by area of the model. Kind says whether a concept is independent, which makes sense alone, or dependent, which needs a partner named when it is created. Abstract marks a class with no object of its own, and history marks a concept that keeps its past versions:

### Models

| Concept | Kind | What it is |
| --- | --- | --- |
| Model (C13) | independent, abstract | A detector or a classifier, imported or trained here, that proposes values for its jobs, such as MegaDetector v6 or PACHA-Andes v3. |
| Detector (C92) | independent | A model that finds animals, people and vehicles in media and draws their boxes, such as MegaDetector v6; its job is «Tipo de observación». |
| Classifier (C93) | independent | A model that names the values of a field on the boxes a detector draws, such as PACHA-Andes v3 for the species. |
| ModelDecision (C94) | dependent, abstract | An expert's decision on a registered model: its acceptance or its rejection. |
| Acceptance (C95) | dependent | An expert's acceptance of a model on one evaluation, with each category's threshold and the targets in force, such as the acceptance of PACHA-Andes v4 on evaluation 12. |
| Rejection (C96) | dependent | An expert's rejection of a model, with her reasons, such as the rejection of PACHA-Andes v4b. |
| AcceptedCategory (C65) | dependent | What an acceptance records for one category its model can predict: its threshold, its precision at the test stations and whether it is automated. |
| AutomationWithdrawal (C97) | dependent | An expert's withdrawal of one category's automation from an accepted model, with her reasons, such as the tapir's in PACHA-Andes v4 after one test track was corrected. |
| TrainingRun (C14) | dependent | One attempt to train a model on a dataset version with one configuration, including the model size and input size. |
| Epoch (C66) | dependent | One pass of the training loop over the whole training set, with its losses and validation figures. |
| CategoryMetric (C15) | dependent | One row of precision, recall and F1 for one category at one epoch, measured on the stations of group 2. |
| FieldMetric (C116) | dependent | The validation figures of one learned field at one epoch, measured on the stations of group 2. |
| Evaluation (C17) | dependent | One record of how a model does on the organisation's own cameras, at the stations it trained on and at stations it never saw. |
| Verdict (C67) | dependent | The expert's judgement on an evaluation, recorded in Review the evaluation; the first to reach the cloud stays. |
| Prediction (C68) | dependent, abstract | What a model answered on one test item, as an evaluation keeps it: a box on a photo or a crop's categories. |
| BoxPrediction (C98) | dependent | A detector's box on one test photo, with its score, as an evaluation keeps it. A test photo of the version with no box prediction is a photo where the detector found nothing. |
| CropPrediction (C99) | dependent | A classifier's answer for one test crop: its five most probable categories and the people's answer beside them. |
| PredictedCategory (C69) | dependent | One of the five most probable categories of a crop prediction: the model's own category, the value it mapped to and its probability. |
| AcceptanceTarget (C70) | independent, history | One version of one acceptance target: the line an evaluation is held to at the unseen stations, such as version 2 of the calibration error, 0.08, which replaced 0.05. |
| JudgedTarget (C74) | dependent | One version of an acceptance target as one evaluation was judged on it, with the outcome. |
| InferenceRun (C18) | dependent | One run of one model per job, the models in use or a model the actor names in their place, over what a person selected or over a card just imported, with its date and outcome. |
| ModelUse (C71) | dependent | One model as one inference run used it: current for its job, named in its place or the comparison model, untested or not, at what threshold. |
| RetrainingRequest (C72) | dependent | What the ML practitioner records in Trigger retraining: a signed record of who asked, when, the summary it rests on and the scope. |
| RequestWithdrawal (C100) | dependent | A practitioner's withdrawal of a retraining request, with her reason. |
| RetrainingScope (C73) | dependent | What a retraining request asks the next dataset version to cover, given at the trigger or added later: surveys, deployments, a period and target fields. |

The following table gives the attributes of these concepts, with the rule of each derived attribute:

| Concept | Attribute | Type and multiplicity | Note |
| --- | --- | --- | --- |
| Model | name | String, 1 | - |
| Model | version | String, 1 | - |
| Model | architecture | String, 0..1 | - |
| Model | modelSize | String, 0..1 | - |
| Model | licence | String, 0..1 | - |
| Model | publicSource | String, 0..1 | - |
| Model | localUseOnly | Boolean, 1 | Initial value false. |
| Model | importedPublic | Boolean, 1 | Derived: True when it has a public source; such a model may be put in use before any test, marked «sin probar». |
| Model | learnedFromOwnPhotos | Boolean, 0..1 | - |
| Model | declaredPart | DeclaredPart, 0..1 | - |
| Model | weightsRetired | Boolean, 1 | Initial value false. |
| Model | untested | Boolean, 1 | Derived: True while it has no finished evaluation on the organisation's answered photos ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)). A public model made current before any test keeps the mark while it stays in use, with the result of the test added, such as «probado: no vale la pena» ([D-920](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Model | state | ModelState, 1 | Derived: Current while it is the current model of a job; Superseded once it was and no longer is; otherwise Accepted or Rejected by its decision, or Registered. |
| Model | provenance | String, 0..1 | - |
| Detector | detectionThreshold | Real, 0..1 | - |
| ModelDecision | decidedAt | DateTime, 1 | - |
| Rejection | reasons | String, 1 | - |
| AcceptedCategory | threshold | Real, 0..1 | - |
| AcceptedCategory | recommendedThreshold | Real, 0..1 | - |
| AcceptedCategory | thresholdUnchecked | Boolean, 1 | Initial value false. |
| AcceptedCategory | precision | Estimate, 0..1 | - |
| AcceptedCategory | testTracks | Integer, 1 | - |
| AcceptedCategory | automated | Boolean, 1 | Derived: True when its threshold was checked and equals its recommended threshold, its test tracks reached the minimum for automation in force at the acceptance, the whole range of its precision reached the precision line then in force, and no expert has withdrawn its automation. |
| AcceptedCategory | expectedRate | Real, 0..1 | Derived: 1 − its precision at its accepted threshold; 3 divided by its test tracks when its test was clean on more than three tracks; empty when it has no test track or a clean test of three tracks or fewer (UC-34 step 2, [D-887](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| AutomationWithdrawal | withdrawnAt | DateTime, 1 | - |
| AutomationWithdrawal | reasons | String, 1 | - |
| TrainingRun | state | TrainingRunState, 1 | Initial value Configured. |
| TrainingRun | stopReason | String, 0..1 | - |
| TrainingRun | maxEpochs | Integer, 1 | - |
| TrainingRun | patience | Integer, 1 | Initial value 10. |
| TrainingRun | architecture | String, 0..1 | - |
| TrainingRun | learningRate | Real, 1 | - |
| TrainingRun | modelSize | String, 1 | - |
| TrainingRun | inputSize | Integer, 1 | - |
| TrainingRun | batchSize | Integer, 1 | - |
| TrainingRun | seed | Integer, 1 | - |
| TrainingRun | trackDrawRule | String, 1 | - |
| TrainingRun | noValidation | Boolean, 1 | Derived: True on a version holding back no station: it trains a set number of epochs. |
| TrainingRun | checkpointKeptUntil | DateTime, 0..1 | - |
| TrainingRun | consecutiveCrashes | Integer, 1 | Initial value 0. |
| TrainingRun | period | `Interval<DateTime>`, 0..1 | - |
| TrainingRun | computeTime | Duration, 0..1 | - |
| Epoch | number | Integer, 1 | - |
| Epoch | trainingLoss | Real, 1 | - |
| Epoch | validationLoss | Real, 0..1 | - |
| Epoch | learningRate | Real, 1 | - |
| CategoryMetric | precision | Real, 1 | - |
| CategoryMetric | recall | Real, 1 | - |
| CategoryMetric | f1 | Real, 1 | - |
| FieldMetric | validationAccuracy | Real, 1 | - |
| FieldMetric | macroF1 | Real, 0..1 | Derived: The average F1 of the epoch's metric rows of that field's categories (UC-31 step 2). |
| Evaluation | state | EvaluationState, 1 | Initial value Queued. |
| Evaluation | level | EvaluationLevel, 0..1 | - |
| Evaluation | detectionThreshold | Real, 0..1 | - |
| Evaluation | ranAt | DateTime, 1 | - |
| Evaluation | stopReason | String, 0..1 | - |
| Evaluation | f1MinimumTestTracks | Integer, 1 | Derived: The organisation's minimum of test tracks for the F1 test among the targets it was judged on. |
| Evaluation | recommendedVerdict | RecommendedVerdict, 0..1 | Derived: Worth accepting when every target that judges its model passes, not worth accepting when one fails, not enough evidence otherwise (UC-25 step 2); empty until it finishes. |
| Evaluation | unseenAccuracy | Real, 0..1 | Derived: Its model's accuracy at the unseen stations: the stations of group 1 of its version that its model may not have seen (A212). Empty until it finishes, for a detector, and when no station is unseen. |
| Evaluation | seenAccuracy | Real, 0..1 | Derived: Its model's accuracy at the stations that trained it; empty until it finishes and for a detector. |
| Evaluation | coreScore | Real, 0..1 | Derived: Its unseen accuracy counted only at the test stations that its version keeps from the version it extends ([D-630](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Evaluation | ghostRate | Estimate, 0..1 | Derived: For a model of individuals: ghosts per 100 individuals, with its 95% range. |
| Evaluation | calibrationError | Estimate, 0..1 | Derived: How far its probabilities stray from the share it gets right, with its 95% range. |
| Evaluation | largestF1Drop | Estimate, 0..1 | Derived: The largest drop of one category's F1 against the model in use, on the same tracks, with its 95% range; only species with enough test tracks count. |
| Evaluation | animalRecallPerSequence | Estimate, 0..1 | Derived: A detector's share of animal sequences it finds at its threshold, with its 95% range; only a detector has it. |
| Evaluation | labelsChangedToday | Integer, 1 | Derived: How many of its test labels read differently today than when it ran; it can be scored again, and its original figures are never replaced. |
| Verdict | value | VerdictValue, 1 | - |
| Verdict | reasons | String, 1 | - |
| Verdict | reviewedAt | DateTime, 1 | - |
| Prediction | labelDiffersToday | Boolean, 1 | Derived: True when the people's label on its item differs today from when the evaluation ran. |
| BoxPrediction | box | Box, 1 | - |
| BoxPrediction | score | Real, 1 | - |
| PredictedCategory | modelCategory | String, 1 | - |
| PredictedCategory | probability | Real, 1 | - |
| AcceptanceTarget | kind | AcceptanceTargetKind, 1 | - |
| AcceptanceTarget | line | Real, 1 | - |
| AcceptanceTarget | signedAt | DateTime, 1 | - |
| AcceptanceTarget | version | Integer, 1 | Derived: 1 when it replaces no version; otherwise one more than the version it replaces. |
| JudgedTarget | outcome | TargetOutcome, 0..1 | Derived: From its figure's 95% range against the line: passes, fails or not enough evidence. Empty for a target that does not judge the evaluation: the precision line, a minimum of test tracks, a target for the other kind of model, and the F1 drop when no model was in use (UC-32 V5). |
| InferenceRun | state | InferenceRunState, 1 | Initial value Queued. |
| InferenceRun | period | `Interval<DateTime>`, 0..1 | - |
| InferenceRun | stopReason | String, 0..1 | - |
| InferenceRun | usesUsualSettings | Boolean, 1 | Initial value true. |
| InferenceRun | usesBrighterCopy | Boolean, 1 | Initial value false. |
| InferenceRun | mediaNotRead | Integer, 1 | Initial value 0. |
| ModelUse | role | ModelUseRole, 1 | - |
| ModelUse | untestedWhenRun | Boolean, 1 | - |
| ModelUse | detectionThreshold | Real, 0..1 | - |
| RetrainingRequest | madeAt | DateTime, 1 | - |
| RetrainingRequest | summaryPeriod | `Interval<DateTime>`, 1 | - |
| RetrainingRequest | summary | String, 1 | Derived: The corrections summary of the model it concerns over summaryPeriod, as known at madeAt, the one she read. |
| RetrainingRequest | state | RetrainingState, 1 | Derived: Answered once a dataset version names it; Withdrawn once withdrawn; Pending otherwise. |
| RequestWithdrawal | withdrawnAt | DateTime, 1 | - |
| RequestWithdrawal | reason | String, 1 | - |
| RetrainingScope | addedAt | DateTime, 1 | - |
| RetrainingScope | period | `Interval<Date>`, 0..1 | - |
| RetrainingScope | reasons | String, 1 | - |

### Datasets and export

| Concept | Kind | What it is |
| --- | --- | --- |
| DatasetVersion (C16) | dependent | A record of exactly which media and observations went into training, so a run can be repeated; immutable save for a blanked value. |
| LineOfVersions (C75) | independent | The dataset versions that extend one another from a first version and keep its test stations, such as andes-2026-v1 and andes-2026-v2. |
| StationPlacement (C76) | dependent | Where one dataset version puts one station: its group and its place in the version's random order. |
| CarriedField (C77) | dependent | One observation field a dataset version carries, as a target it checks or riding along. |
| DetectorUse (C114) | dependent | One detector at one detection threshold as it drew boxes of one dataset version, such as MegaDetector v6 at 0.2 over 4,120 sequences. |
| HeldMedium (C101) | dependent | One medium as a dataset version holds it, with the station the medium stood at when the version was saved. |
| ExcludedMedium (C115) | dependent | One medium a dataset version left out, with the reason. |
| CategoryDecision (C117) | dependent | What the actor decided for one category of a target field in one dataset version: merged into its coarser rank, dropped, or kept with the larger categories capped. |

The following table gives the attributes of these concepts, with the rule of each derived attribute:

| Concept | Attribute | Type and multiplicity | Note |
| --- | --- | --- | --- |
| DatasetVersion | number | Integer, 1 | - |
| DatasetVersion | name | String, 1 | Derived: Its line and number, such as andes-2026-v2. |
| DatasetVersion | savedAt | DateTime, 1 | - |
| DatasetVersion | hash | Fingerprint, 1 | Unique. |
| DatasetVersion | seed | Integer, 1 | - |
| DatasetVersion | evidenceLevel | EvidenceLevel, 1 | - |
| DatasetVersion | framesPerSecond | Real, 1 | - |
| DatasetVersion | cropsPerTrack | Integer, 1 | - |
| DatasetVersion | testShare | Real, 1 | - |
| DatasetVersion | minimumHeldBackStations | Integer, 1 | - |
| DatasetVersion | peopleMediaIncluded | Boolean, 1 | - |
| DatasetVersion | scopePeriod | `Interval<Date>`, 0..1 | - |
| DatasetVersion | labelsChangedToday | Integer, 1 | Derived: How many of its labels read differently today than when it was saved; the version itself never changes. |
| DatasetVersion | blankedValues | Integer, 1 | Derived: How many of its values were blanked because their answers in a restricted field were blanked. |
| DatasetVersion | hasTestStations | Boolean, 1 | Derived: False when saved with too few stations for a fair split; a model trained on it is never accepted. |
| DatasetVersion | noLongerInUse | Boolean, 1 | Derived: True when no current or accepted model trained on it, no evaluation of such a model rests on it, and a newer version of its line exists ([D-561](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| DatasetVersion | trainingCropCap | Integer, 0..1 | - |
| DatasetVersion | agreementRank | TaxonRank, 0..1 | - |
| LineOfVersions | name | String, 1 | Unique. |
| StationPlacement | group | Integer, 1 | - |
| StationPlacement | drawOrder | Integer, 1 | - |
| StationPlacement | draw | Real, 0..1 | - |
| CarriedField | isTarget | Boolean, 1 | - |
| CarriedField | agreement | Real, 0..1 | Derived: The field's Krippendorff's alpha over the version's answers; empty for a field answered in time ranges, whose alpha per value PACHA computes when it shows it (UC-09 step 2), and when no sequence had two answers (UC-08 E4). |
| DetectorUse | detectionThreshold | Real, 1 | - |
| DetectorUse | sequencesDrawn | Integer, 1 | - |
| ExcludedMedium | reason | MediaExclusionReason, 1 | - |
| CategoryDecision | action | CategoryAction, 1 | - |

## Kept outside the conceptual model

The module also keeps the following items, which the model leaves out:

| Item | Why the model leaves it out |
| --- | --- |
| Checkpoint | S12: A checkpoint is a file: early stopping keeps the best version, and one rolling checkpoint serves crash recovery ([D-119](../decisions.md#phase-11-the-business-model-august-to-september-2026)). Run states stay on the runs. |
| Begun version, Review notice, Decision notice, Choice notice | S13: Messages between computers and screens stay out of the domain. |

## Rules

The module guards the following rules:

- One model is current for each job at a time ([D-127](../decisions.md#phase-11-the-business-model-august-to-september-2026), TC-6).
- Inference writes every proposal with its probability and applies no threshold ([D-130](../decisions.md#phase-11-the-business-model-august-to-september-2026), TC-6).
- Only the species field has a comparison model, and that model is Accepted and is not the field's current model ([D-306](../decisions.md#phase-2-requirements-september-to-november-2026), [D-938](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A dataset version holds answers people gave, never proposals, and never takes its labels at the model-only evidence level ([D-115](../decisions.md#phase-11-the-business-model-august-to-september-2026), [D-529](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A dataset version is immutable save for a blanked value; a version that extends another belongs to its line, and two versions of one line never share a number ([D-643](../decisions.md#phase-2-requirements-september-to-november-2026), [D-985](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1007](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A dataset version carries at least one target field and no field that was restricted when it was saved ([D-555](../decisions.md#phase-2-requirements-september-to-november-2026), [D-553](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1007](../decisions.md#phase-2-requirements-september-to-november-2026)).
- No model trained on a version without test stations is accepted ([D-659](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A station is placed in one of five groups, and a station that follows another lies in the same version and the same group ([D-658](../decisions.md#phase-2-requirements-september-to-november-2026), [D-556](../decisions.md#phase-2-requirements-september-to-november-2026)).
- An acceptance target applies to every species. The one exception is the minimum number of test animals behind the comparison of F1 scores, which an expert may raise for one species ([D-964](../decisions.md#phase-2-requirements-september-to-november-2026)). F1 is one score that combines a model's precision and its recall.
- A model's record never ends: deleting its weights keeps the record ([D-141](../decisions.md#phase-11-the-business-model-august-to-september-2026), TC-10).

The concepts carry the following invariants:

- I-39, Model: Only the species field has a comparison model, and that model is Accepted and is not the field's current model ([D-306](../decisions.md#phase-2-requirements-september-to-november-2026): An expert may set one comparison model beside the current species model; PACHA runs both on every sequence; [D-938](../decisions.md#phase-2-requirements-september-to-november-2026): The species program has no vote of its own; its guess counts only through people who accept it).
- I-78, Model: Only a Rejected or Superseded model has its weights retired ([D-171](../decisions.md#phase-2-requirements-september-to-november-2026): Weights are deleted only from a Rejected or Superseded model, by the expert or the ML practitioner; the record stays).
- I-79, Model: A model declares a part exactly when it declares a version, and only when it learned from the organisation's photos ([D-922](../decisions.md#phase-2-requirements-september-to-november-2026): At import PACHA asks whether the model learned from the organisation's photos, which version and part; a mapping may change later).
- I-76, Acceptance: An acceptance rests on an evaluation of its own model that an expert reviewed as worth accepting.
- I-77, TrainingRun: A run starts from a base model or from an architecture, never both and never neither ([D-848](../decisions.md#phase-2-requirements-september-to-november-2026): Training architectures come with PACHA; a run starts from a registered model whose weights remain or from an architecture).
- I-59, AcceptanceTarget: Only a minimum of test tracks for the F1 test may name a species ([D-964](../decisions.md#phase-2-requirements-september-to-november-2026): The minimum is 55 test animals, a setting the expert may raise for harder species).
- I-43, DatasetVersion: A version that extends another belongs to the same line; the first of a line extends none ([D-643](../decisions.md#phase-2-requirements-september-to-november-2026): A fresh draw starts a new line of versions with its own name; versions that extend it count up from v1; [D-985](../decisions.md#phase-2-requirements-september-to-november-2026): Fixes made without asking, among them: a version drawn afresh, the first of a new line, has no parent).
- I-44, DatasetVersion: A version carries no field that was restricted when it was saved ([D-553](../decisions.md#phase-2-requirements-september-to-november-2026): The ML practitioner may generate a dataset version as the coordinator does; a restricted field never enters a version; [D-1007](../decisions.md#phase-2-requirements-september-to-november-2026): Blanking an answer of a restricted field also blanks its value in every dataset version that holds it).
- I-45, DatasetVersion: No model trained on a version without test stations is accepted ([D-659](../decisions.md#phase-2-requirements-september-to-november-2026): A version saved with too few stations for a fair split holds back none; a model trained on it is never accepted).
- I-60, DatasetVersion: A version never takes its labels at the model-only evidence level, so no model learns from a model's guesses ([D-115](../decisions.md#phase-11-the-business-model-august-to-september-2026): Every observation a person classified enters the training dataset; the version records each observation's state then; [D-529](../decisions.md#phase-2-requirements-september-to-november-2026): Every field enters a dataset version on its own where it meets the evidence level; a species-dependent field only with the species).
- I-47, StationPlacement: A station is placed in one of five groups ([D-658](../decisions.md#phase-2-requirements-september-to-november-2026): Design B's five groups come from design A's random order: group 1 is A's held-back stations).
- I-57, StationPlacement: A station that follows another lies in the same version and the same group ([D-556](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA draws a version's held-back stations at random with checks; nobody moves them; the version records the order drawn).
- I-48, CarriedField: A version has at least one target field ([D-555](../decisions.md#phase-2-requirements-september-to-november-2026): Each dataset version has target fields, one or several; the other fields it carries ride along, not checked).

### States and transitions

The following table lists the concepts whose state changes, with the transitions and how PACHA keeps each state, citing the section of Object-Oriented Analysis and Design for Information Systems that applies:

| Concept | State attribute | States | Transitions | How the state is kept |
| --- | --- | --- | --- | --- |
| Model | state | Registered, Accepted, Current, Superseded, Rejected | Registered -> Accepted: an expert accepts it; Registered -> Rejected: an expert rejects it; Accepted -> Current: an expert makes it the current model of a job; Registered -> Current: an imported public model is put in use untested ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)); Current -> Superseded: another model becomes current for its last job; Superseded -> Current: it is made current again | Derived (§8.2.3) from its decision, gained once (§9.3.2), and from the jobs it is current for, which each job remembers (History, §11.12.2). |
| TrainingRun | state | Configured, Queued, Running, Interrupted, Finished, Failed | Configured -> Queued: started while the hardware is busy, or on a computer without the training pack, which PACHA then downloads as background work ([D-1096](../decisions.md#design-points-fixed-before-the-code)); Configured, Queued -> Running: the hardware is free and the computer holds the training pack, its signature checked (S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)); Running -> Interrupted: something nobody chose stops it, and its checkpoint is undamaged or it has none yet (UC-29 E3.1); Queued -> Interrupted: the check of its media fails when it is about to start (UC-29 step 4, E5, E11); Queued -> Failed: media it reads were erased (UC-29 step 4, E21), or the download of the training pack fails ([D-1096](../decisions.md#design-points-fixed-before-the-code)); Interrupted -> Queued: «Reintentar»; Running -> Finished: it completes; it registers a model unless it serves an evaluation; Running, Interrupted -> Failed: it cannot continue, or she cancels it | Stable transition (§9.3.1). |
| Evaluation | state | Queued, Running, Out on an HPC, Interrupted, Finished, Failed | Queued -> Running: the hardware is free and, for an evaluation that trains, the computer holds the training pack (S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1096](../decisions.md#design-points-fixed-before-the-code)); Queued -> Out on an HPC: sent in a job kit; Running -> Interrupted: a stop nobody chose; Interrupted -> Queued: «Reintentar»; it queues behind the runs waiting ([D-1022](../decisions.md#phase-2-requirements-september-to-november-2026)); Running, Out on an HPC -> Finished; Running, Interrupted -> Failed: it cannot continue; Queued -> Failed: the evaluation trains and the download of the training pack fails ([D-1096](../decisions.md#design-points-fixed-before-the-code)) | Stable transition (§9.3.1); reviewed is derived from its verdict. |
| InferenceRun | state | Queued, Running, Waiting for room, Out on an HPC, Interrupted, Finished, Failed | Queued -> Running: the computer is free; Running -> Waiting for room: the disk is full; Waiting for room -> Running: room is freed; Queued -> Out on an HPC: sent in a job kit; Running -> Interrupted: a stop nobody chose; Interrupted -> Queued: «Reintentar»; Running, Out on an HPC -> Finished; Running, Out on an HPC -> Failed: it cannot continue, she cancels it, or its results from the HPC fail their checksums (UC-33 V3, V7, E3, E13) | Stable transition (§9.3.1). |
| RetrainingRequest | state | Pending, Answered, Withdrawn | Pending -> Answered: a dataset version names it; Pending -> Withdrawn: a practitioner withdraws it with a reason; Answered -> Pending: the version that named it is deleted and no other names it | Derived (§8.2.3) from the versions that name it and from its withdrawal, gained once (§9.3.2). |

### Enumerations

The following table lists the closed lists of values that the concepts use:

| Enumeration | Values | Decision |
| --- | --- | --- |
| ModelState | Registered, Accepted, Current, Superseded, Rejected | [D-206](../decisions.md#phase-2-requirements-september-to-november-2026): Deploy the model becomes Set the current model; the state Active becomes Current; the replaced model becomes Superseded; [D-851](../decisions.md#phase-2-requirements-september-to-november-2026): An imported public model may be put in use before any test, marked 'sin probar'; it never labels anything by itself |
| ModelUseRole | current, comparison, named | [D-306](../decisions.md#phase-2-requirements-september-to-november-2026): An expert may set one comparison model beside the current species model; PACHA runs both on every sequence. named: an Accepted or Superseded model the actor named in place of the current model of its job (UC-33 V1). |
| TrainingRunState | Configured, Queued, Running, Interrupted, Finished, Failed | [D-815](../decisions.md#phase-2-requirements-september-to-november-2026): A run stopped by something nobody chose waits Interrupted; 'Reintentar' continues it from its last good checkpoint; [D-816](../decisions.md#phase-2-requirements-september-to-november-2026): A cancelled run ends Failed 'cancelada' and keeps its last checkpoint seven days; a new run may start from it |
| EvaluationState | Queued, Running, Out on an HPC, Interrupted, Finished, Failed | [D-826](../decisions.md#phase-2-requirements-september-to-november-2026): An evaluation waits in the queue on busy hardware, or goes to an HPC in a job kit; [D-828](../decisions.md#phase-2-requirements-september-to-november-2026): UC-32 approved: stations shown by their part in the split; an interrupted evaluation continues; a cancelled one is discarded |
| EvaluationLevel | design A alone, designs A and B, designs A and B and the two stress tests | [D-827](../decisions.md#phase-2-requirements-september-to-november-2026): The practitioner picks design A, A and B, or A, B and the stress tests; the evaluation records which ran |
| VerdictValue | worth accepting, not worth accepting | [D-832](../decisions.md#phase-2-requirements-september-to-november-2026): The first verdict to reach the cloud stays; PACHA tells other experts who is reviewing; nothing is blocked. On screen: «Vale la pena aceptarlo», «No vale la pena» ([D-083](../decisions.md#phase-11-the-business-model-august-to-september-2026)). |
| RecommendedVerdict | worth accepting, not worth accepting, not enough evidence | [D-830](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA's recommended verdict follows UC-25's targets at the unseen stations; the seen-unseen gap shows but never decides; [D-838](../decisions.md#phase-2-requirements-september-to-november-2026): Each target is judged on its 95% interval: passes, fails or 'sin evidencia suficiente'; a third recommended verdict exists. On screen: «Vale la pena aceptarlo», «No vale la pena», «No hay evidencia suficiente» ([D-083](../decisions.md#phase-11-the-business-model-august-to-september-2026)). |
| TargetOutcome | passes, fails, not enough evidence | [D-838](../decisions.md#phase-2-requirements-september-to-november-2026): Each target is judged on its 95% interval: passes, fails or 'sin evidencia suficiente'; a third recommended verdict exists. On screen the third reads «sin evidencia suficiente» ([D-838](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| AcceptanceTargetKind | animal recall per sequence, F1 drop, calibration error, ghosts, precision, minimum test tracks for automation, minimum test tracks for F1 | [D-474](../decisions.md#phase-2-requirements-september-to-november-2026): The acceptance checklist keeps five targets as PACHA's defaults and adds a ghost target for models of individuals; [D-919](../decisions.md#phase-2-requirements-september-to-november-2026): The coordinator changes five acceptance targets, signed and versioned; each evaluation records the targets it was judged on. A coordinator changes five kinds: every kind but the ghosts and the minimum of test tracks for F1, which an expert raises for a species ([D-919](../decisions.md#phase-2-requirements-september-to-november-2026), [D-964](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| InferenceRunState | Queued, Running, Waiting for room, Out on an HPC, Interrupted, Finished, Failed | [D-856](../decisions.md#phase-2-requirements-september-to-november-2026): UC-40 approved: the run after an import is named by its card; runs filter by what they covered; queued and interrupted states; [D-394](../decisions.md#phase-2-requirements-september-to-november-2026): Run inference covers deployments, a survey or batches; a busy computer queues the new run |
| RetrainingState | Pending, Answered, Withdrawn | [D-845](../decisions.md#phase-2-requirements-september-to-november-2026): A retraining request is a stored, signed record (who, when, summary, scope) with three states. On screen: «Pendiente», «Atendido», «Retirado» ([D-083](../decisions.md#phase-11-the-business-model-august-to-september-2026)). |
| EvidenceLevel | Final fields, Final fields and expert answers, every human answer, models only | [D-529](../decisions.md#phase-2-requirements-september-to-november-2026): Every field enters a dataset version on its own where it meets the evidence level; a species-dependent field only with the species; [D-204](../decisions.md#phase-2-requirements-september-to-november-2026): Analysis results are not stored; the evidence level is a parameter written into the report or package. On screen: «Donde varios coincidieron», «…y lo que revisó una experta», «Todo lo que alguien anotó», «Solo modelos». A dataset version never uses the last (I-60). |
| MediaExclusionReason | shows people, near-identical copy | [D-883](../decisions.md#phase-2-requirements-september-to-november-2026): The mark «no público» is a record of its own: any person or vehicle answer or proposal sets it; coordinators lift it. UC-08 step 1 and [D-883](../decisions.md#phase-2-requirements-september-to-november-2026) for people; UC-08 E5.2 for a copy of a near-identical group. |
| CategoryAction | merge into coarser rank, drop, cap training crops | [D-526](../decisions.md#phase-2-requirements-september-to-november-2026): A category with fewer than 150 training crops brings a proposed fix; 150 is a setting of the organisation. The three fixes of UC-08 V2.1 ([D-526](../decisions.md#phase-2-requirements-september-to-november-2026)). The cap itself is DatasetVersion.trainingCropCap. |
| DeclaredPart | training stations, all stations | [D-922](../decisions.md#phase-2-requirements-september-to-november-2026): At import PACHA asks whether the model learned from the organisation's photos, which version and part; a mapping may change later. Asked at import when a model learned from the organisation's photos. |

### Primitives

The following table lists the values built from several parts:

| Primitive | Structure | Rule |
| --- | --- | --- |
| Estimate | value, low, high: Real | low ≤ value ≤ high: a figure with its 95% range, counted in independent units such as tracks or sequences ([D-838](../decisions.md#phase-2-requirements-september-to-november-2026)). |

## Pairs

The following 76 entries give one pair each, the riskiest first ([D-1032](../decisions.md#the-model-and-how-it-is-reviewed)). A pair whose concepts sit in two modules appears in the module that needs the pair most, and the other module lists it at the end of its page.

### P231: Station and HeldMedium (A228)

```mermaid
classDiagram
    Station "stationWhenSaved 1" -- "heldMedia *" HeldMedium
```

- Reading: A station is named by many held media. A held medium names the station it stood at when its version was saved.
- Decisions:
  - [D-1034](../decisions.md#phase-3-domain-modelling-november-2026): The completeness check of 6 November 2026 against the operations adds what the approved use cases need.

### P173: ObservationField and Model (A132)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    ObservationField "jobs 1..*" -- "models *" Model
```

- Reading: A field is the job of many models. A model proposes one or several fields, its jobs: «Tipo de observación» for a detector, the species field for a species model.
- Derivation: `self.mappedValue.field->asSet()`
- Kind: derived association.
- Decisions:
  - [D-852](../decisions.md#consensus-and-review): One model in use per job: detector, species model, one per other field; a suggestion counts only once accepted.
  - [D-555](../decisions.md#phase-2-requirements-september-to-november-2026): Each dataset version has target fields, one or several; the other fields it carries ride along, not checked.
  - [D-924](../decisions.md#phase-2-requirements-september-to-november-2026): A running training run writes a progress record after each epoch, and UC-30 names its computer; UC-31 compares runs only on the fields every selected run learned.

### P194: AcceptanceTarget and Person (A223)

```mermaid
classDiagram
    AcceptanceTarget "targetsSigned *" -- "signedBy 1" Person
```

- Reading: A target version is signed by one coordinator, or by an expert for a species minimum; the founder signs PACHA's default lines when she founds the organisation (UC-46). A person signs many target versions.
- Decisions:
  - [D-919](../decisions.md#phase-2-requirements-september-to-november-2026): The coordinator changes five acceptance targets, signed and versioned; each evaluation records the targets it was judged on.
  - [D-964](../decisions.md#phase-2-requirements-september-to-november-2026): The minimum is 55 test animals, a setting the expert may raise for harder species.

### P198: TrainingRun and Track (A220)

```mermaid
classDiagram
    TrainingRun "trainingRuns *" -- "trainingTracks 1..*" Track
```

- Reading: A run trains on an exact list of tracks. A track trains many runs.
- Decisions:
  - [D-629](../decisions.md#phase-2-requirements-september-to-november-2026): Train the model runs experiment series; each run records the version fingerprint, the rule, the seed and its tracks.

### P66: InferenceRun and Model (A18)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    InferenceRun "inferenceRuns *" -- "models 1..*" Model : ModelUse (association class)
```

- Reading: A run uses one model per job, the current one or one the actor names, and the comparison model beside the species model. A model is used by many runs.
- Kind: association class ModelUse.
- Decisions:
  - [D-852](../decisions.md#consensus-and-review): One model in use per job: detector, species model, one per other field; a suggestion counts only once accepted.
  - [D-306](../decisions.md#phase-2-requirements-september-to-november-2026): An expert may set one comparison model beside the current species model; PACHA runs both on every sequence.
  - [D-833](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA runs the current models over every card right after its import; each sequence is run once per model version.
  - [D-127](../decisions.md#phase-11-the-business-model-august-to-september-2026): One model is current at a time and runs by default; another accepted model may be chosen per run.

### P177: Acceptance and FieldValue (A135)

```mermaid
classDiagram
    Acceptance "acceptances *" -- "acceptedCategories *" FieldValue : AcceptedCategory (association class)
```

- Reading: An acceptance records one line per category its model can predict. A value is an accepted category of many acceptances.
- Kind: association class AcceptedCategory.
- Decisions:
  - [D-837](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA picks each category's threshold on validation stations (group 2) and checks every target at the test stations (group 1).
  - [D-839](../decisions.md#phase-2-requirements-september-to-november-2026): The precision target and 30 test tracks decide only which categories are automated, never the model's verdict.
  - [D-843](../decisions.md#phase-2-requirements-september-to-november-2026): Each category gets its own alert line; its expected rate is one minus its precision at its threshold at the test stations.

### P213: DatasetVersion and CardMedium (A172)

```mermaid
classDiagram
    DatasetVersion "datasetVersions *" -- "media *" CardMedium : HeldMedium (association class)
```

- Reading: A version lists the card media it holds, kept as they were when moved later. A card medium is held by many versions.
- Kind: association class HeldMedium.
- Decisions:
  - [D-681](../decisions.md#phase-2-requirements-september-to-november-2026): Moved media take their answered sequences whole; a version holding them keeps them as they were.
  - [D-912](../decisions.md#phase-2-requirements-september-to-november-2026): A card moves with its media when all move to another deployment; a camera gains an optional serial number.
  - [D-961](../decisions.md#phase-2-requirements-september-to-november-2026): Each organisation decides, by a coordinator's signed choice, whether dataset versions include media showing people.
  - [D-1034](../decisions.md#phase-3-domain-modelling-november-2026): The completeness check of 6 November 2026 against the operations adds what the approved use cases need.

### P178: AutomationWithdrawal and Person (A218)

```mermaid
classDiagram
    AutomationWithdrawal "automationWithdrawals *" -- "withdrawnBy 1" Person
```

- Reading: A withdrawal names the expert who made it. An expert withdraws the automation of many categories.
- Decisions:
  - [D-906](../decisions.md#phase-2-requirements-september-to-november-2026): Versions and evaluations show how many labels differ today, and an evaluation is scored again beside its original figures; only an expert withdraws a category's automation.

### P190: CardMedium and BoxPrediction (A148)

```mermaid
classDiagram
    CardMedium "medium 1" -- "predictions *" BoxPrediction
```

- Reading: A test photo has many box predictions. A box prediction lies on one photo.
- Decisions:
  - [D-918](../decisions.md#phase-2-requirements-september-to-november-2026): For a detector the evaluation also keeps every box of every test photo with its score.

### P193: CropPrediction and BoundingBox (A221)

```mermaid
classDiagram
    CropPrediction "predictions *" -- "crop 1" BoundingBox
```

- Reading: A crop prediction answers for one box, the one its crop was cut from. A box is the crop of many predictions.
- Decisions:
  - [D-829](../decisions.md#phase-2-requirements-september-to-november-2026): The evaluation keeps every prediction (crop, five most probable categories, people's answer); C15 stays for training runs.

### P197: TrainingRun and ObservationField (A219)

```mermaid
classDiagram
    TrainingRun "trainingRuns *" -- "learnedFields 1..*" ObservationField
```

- Reading: A run learns one or several fields. A field is learned by many runs.
- Decisions:
  - [D-924](../decisions.md#phase-2-requirements-september-to-november-2026): A running training run writes a progress record after each epoch, and UC-30 names its computer; UC-31 compares runs only on the fields every selected run learned.
  - [D-555](../decisions.md#phase-2-requirements-september-to-november-2026): Each dataset version has target fields, one or several; the other fields it carries ride along, not checked.

### P203: Person and RequestWithdrawal (A160)

```mermaid
classDiagram
    Person "withdrawnBy 1" -- "requestWithdrawals *" RequestWithdrawal
```

- Reading: A practitioner withdraws many requests. A withdrawal is made by one practitioner.
- Decisions:
  - [D-845](../decisions.md#phase-2-requirements-september-to-november-2026): A retraining request is a stored, signed record (who, when, summary, scope) with three states.

### P214: DatasetVersion and Survey (A173)

```mermaid
classDiagram
    DatasetVersion "datasetVersions *" -- "surveys *" Survey
```

- Reading: A version may be generated over several surveys. A survey is in the scope of many versions.

### P94: Model over Detector, Classifier (G5)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Model <|-- Detector
    Model <|-- Classifier
```

- Kind: generalisation, complete and disjoint.
- Reason: A model never changes kind, and each kind has a property of its own, the detector its threshold and the classifier the detector it reads; one class would need an invariant to keep them apart.
- Decisions:
  - [D-850](../decisions.md#phase-2-requirements-september-to-november-2026): A classifier names the detector whose boxes it reads; each size of a model is a model of its own.
  - [D-965](../decisions.md#consensus-and-review): The detection threshold is a setting of each detector, set by an expert in Set the current model; 0.2 for MegaDetector v6.

### P95: ModelDecision over Acceptance, Rejection (G6)

```mermaid
classDiagram
    class ModelDecision {
        <<abstract>>
    }
    ModelDecision <|-- Acceptance
    ModelDecision <|-- Rejection
```

- Kind: generalisation, complete and disjoint.
- Reason: An acceptance records an evaluation, the targets in force and each category, a rejection its reasons.
- Decisions:
  - [D-841](../decisions.md#phase-2-requirements-september-to-november-2026): While an expert decides on a model, other experts are told; the first decision to reach the cloud stays.
  - [D-919](../decisions.md#phase-2-requirements-september-to-november-2026): The coordinator changes five acceptance targets, signed and versioned; each evaluation records the targets it was judged on.

### P96: Prediction over BoxPrediction, CropPrediction (G7)

```mermaid
classDiagram
    class Prediction {
        <<abstract>>
    }
    Prediction <|-- BoxPrediction
    Prediction <|-- CropPrediction
```

- Kind: generalisation, complete and disjoint.
- Reason: A detector's prediction is a box with a score on a photo, a classifier's a crop with five categories and the people's answer.
- Decisions:
  - [D-829](../decisions.md#phase-2-requirements-september-to-november-2026): The evaluation keeps every prediction (crop, five most probable categories, people's answer); C15 stays for training runs.
  - [D-918](../decisions.md#phase-2-requirements-september-to-november-2026): For a detector the evaluation also keeps every box of every test photo with its score.

### P212: DatasetVersion and ObservationField (A171)

```mermaid
classDiagram
    DatasetVersion "datasetVersions *" -- "fields 1..*" ObservationField : CarriedField (association class)
```

- Reading: A version carries one or more fields. A field is carried by many versions.
- Kind: association class CarriedField.
- Decisions:
  - [D-555](../decisions.md#phase-2-requirements-september-to-november-2026): Each dataset version has target fields, one or several; the other fields it carries ride along, not checked.
  - [D-980](../decisions.md#phase-2-requirements-september-to-november-2026): The detector and the species program always run; a coordinator turns each other field's program on; versions record their fields.

### P64: AcceptedCategory and AutomationWithdrawal (A217)

```mermaid
classDiagram
    AcceptedCategory "acceptedCategory 1" -- "withdrawal 0..1" AutomationWithdrawal
```

- Reading: An accepted category has one withdrawal of its automation, or none. A withdrawal concerns one accepted category.
- Decisions:
  - [D-906](../decisions.md#phase-2-requirements-september-to-november-2026): Versions and evaluations show how many labels differ today, and an evaluation is scored again beside its original figures; only an expert withdraws a category's automation.

### P78: Model and ModelDecision (A213)

```mermaid
classDiagram
    class ModelDecision {
        <<abstract>>
    }
    class Model {
        <<abstract>>
    }
    Model "model 1" -- "decision 0..1" ModelDecision
```

- Reading: A model has one decision, or none while it waits. A decision concerns one model.
- Decisions:
  - [D-841](../decisions.md#phase-2-requirements-september-to-november-2026): While an expert decides on a model, other experts are told; the first decision to reach the cloud stays.

### P79: Acceptance and Evaluation (A214)

```mermaid
classDiagram
    Acceptance "acceptance 0..1" -- "restsOn 1" Evaluation
```

- Reading: An acceptance rests on one evaluation of its model. An evaluation grounds one acceptance, or none.
- Decisions:
  - [D-837](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA picks each category's threshold on validation stations (group 2) and checks every target at the test stations (group 1).

### P80: Acceptance and AcceptanceTarget (A215)

```mermaid
classDiagram
    Acceptance "acceptances *" -- "targetsInForce 1..*" AcceptanceTarget
```

- Reading: An acceptance records the target versions in force when the expert made it. A target version is in force at many acceptances.
- Decisions:
  - [D-919](../decisions.md#phase-2-requirements-september-to-november-2026): The coordinator changes five acceptance targets, signed and versioned; each evaluation records the targets it was judged on.

### P86: RetrainingRequest and RequestWithdrawal (A225)

```mermaid
classDiagram
    RetrainingRequest "request 1" -- "withdrawal 0..1" RequestWithdrawal
```

- Reading: A request has one withdrawal, or none. A withdrawal ends one request.
- Decisions:
  - [D-845](../decisions.md#phase-2-requirements-september-to-november-2026): A retraining request is a stored, signed record (who, when, summary, scope) with three states.

### P211: DatasetVersion and Station (A170)

```mermaid
classDiagram
    DatasetVersion "datasetVersions *" -- "stations *" Station : StationPlacement (association class)
```

- Reading: A version places many stations in its groups. A station is placed by many versions.
- Kind: association class StationPlacement.
- Decisions:
  - [D-556](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA draws a version's held-back stations at random with checks; nobody moves them; the version records the order drawn.
  - [D-628](../decisions.md#phase-2-requirements-september-to-november-2026): The test holds out whole stations; cross-validation in five groups and two stress tests; 'station' replaces 'location'.
  - [D-658](../decisions.md#phase-2-requirements-september-to-november-2026): Design B's five groups come from design A's random order: group 1 is A's held-back stations.

### P188: Person and Evaluation (A144)

```mermaid
classDiagram
    Person "ranBy 1" -- "evaluationsRun *" Evaluation
```

- Reading: An ML practitioner runs many evaluations. An evaluation is run by one person.
- Decisions:
  - [D-161](../decisions.md#phase-2-requirements-september-to-november-2026): Evaluating a model is two use cases: Run the evaluation (ML practitioner) and Review the evaluation (Expert).

### P189: Person and Verdict (A146)

```mermaid
classDiagram
    Person "reviewedBy 1" -- "verdicts *" Verdict
```

- Reading: An expert records many verdicts. A verdict is recorded by one expert.
- Decisions:
  - [D-161](../decisions.md#phase-2-requirements-september-to-november-2026): Evaluating a model is two use cases: Run the evaluation (ML practitioner) and Review the evaluation (Expert).
  - [D-832](../decisions.md#phase-2-requirements-september-to-november-2026): The first verdict to reach the cloud stays; PACHA tells other experts who is reviewing; nothing is blocked.

### P196: TrainingRun and Person (A26)

```mermaid
classDiagram
    TrainingRun "trainingRuns *" -- "startedBy 1" Person
```

- Reading: A training run is started by one person. A person has started many runs.
- Decisions:
  - [D-207](../decisions.md#phase-2-requirements-september-to-november-2026): Annotator becomes Person; associations record who assigned, who trained, who imported and who accepted.

### P202: Person and RetrainingRequest (A159)

```mermaid
classDiagram
    Person "madeBy 1" -- "requestsMade *" RetrainingRequest
```

- Reading: An ML practitioner makes many requests. A request is made by one person.
- Decisions:
  - [D-845](../decisions.md#phase-2-requirements-september-to-november-2026): A retraining request is a stored, signed record (who, when, summary, scope) with three states.

### P204: Person and RetrainingScope (A163)

```mermaid
classDiagram
    Person "addedBy 1" -- "scopesAdded *" RetrainingScope
```

- Reading: A person adds many scopes. A scope keeps the person who gave or added it.
- Decisions:
  - [D-845](../decisions.md#phase-2-requirements-september-to-november-2026): A retraining request is a stored, signed record (who, when, summary, scope) with three states.

### P208: DatasetVersion and Answer (A23)

```mermaid
classDiagram
    DatasetVersion "datasetVersions *" -- "observations 1..*" Answer
```

- Reading: A dataset version holds one or more answers; its labels are read from them as known when it was saved. An answer is in many versions.
- Decisions:
  - [D-115](../decisions.md#phase-11-the-business-model-august-to-september-2026): Every observation a person classified enters the training dataset; the version records each observation's state then.
  - [D-524](../decisions.md#phase-2-requirements-september-to-november-2026): A version stays as saved when its labels change later; PACHA marks how many changed; the next version carries the new labels.
  - [D-1007](../decisions.md#phase-2-requirements-september-to-november-2026): Blanking an answer of a restricted field also blanks its value in every dataset version that holds it.

### P210: Person and DatasetVersion (A169)

```mermaid
classDiagram
    Person "generatedBy 1" -- "versionsGenerated *" DatasetVersion
```

- Reading: A coordinator or an ML practitioner generates many versions. A version is generated by one person.
- Decisions:
  - [D-553](../decisions.md#phase-2-requirements-september-to-november-2026): The ML practitioner may generate a dataset version as the coordinator does; a restricted field never enters a version.

### P227: Organisation and Model (A188)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Organisation "organisation 1" -- "models *" Model
```

- Reading: An organisation has many models. Each model belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-852](../decisions.md#consensus-and-review): One model in use per job: detector, species model, one per other field; a suggestion counts only once accepted.

### P228: Organisation and AcceptanceTarget (A189)

```mermaid
classDiagram
    Organisation "organisation 1" -- "acceptanceTargets *" AcceptanceTarget
```

- Reading: An organisation has many acceptance targets. Each acceptance target belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-919](../decisions.md#phase-2-requirements-september-to-november-2026): The coordinator changes five acceptance targets, signed and versioned; each evaluation records the targets it was judged on.

### P229: Organisation and LineOfVersions (A190)

```mermaid
classDiagram
    Organisation "organisation 1" -- "linesOfVersions *" LineOfVersions
```

- Reading: An organisation has many lines of versions. Each line of versions belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-643](../decisions.md#phase-2-requirements-september-to-november-2026): A fresh draw starts a new line of versions with its own name; versions that extend it count up from v1.

### P72: Evaluation and AcceptanceTarget (A151)

```mermaid
classDiagram
    Evaluation "evaluations *" -- "targets *" AcceptanceTarget : JudgedTarget (association class)
```

- Reading: An evaluation is judged on the acceptance targets then in force. A target judges many evaluations.
- Kind: association class JudgedTarget.
- Decisions:
  - [D-919](../decisions.md#phase-2-requirements-september-to-november-2026): The coordinator changes five acceptance targets, signed and versioned; each evaluation records the targets it was judged on.
  - [D-838](../decisions.md#phase-2-requirements-september-to-november-2026): Each target is judged on its 95% interval: passes, fails or 'sin evidencia suficiente'; a third recommended verdict exists.

### P82: TrainingRun and Epoch (A155)

```mermaid
classDiagram
    TrainingRun "trainingRun 1" -- "epochs * ordered" Epoch
```

- Reading: A run has its epochs in order. An epoch belongs to one run.
- Decisions:
  - [D-819](../decisions.md#phase-2-requirements-september-to-november-2026): A run chooses its best epoch on the stations of group 2, which it never trains on; group 1 stays untouched.
  - [D-923](../decisions.md#phase-2-requirements-september-to-november-2026): A run continued from a checkpoint keeps its best weights; a configured run holds the checkpoint it continues.

### P88: RetrainingRequest and RetrainingScope (A162)

```mermaid
classDiagram
    RetrainingRequest "request 1" -- "scopes 1..* ordered" RetrainingScope
```

- Reading: A request carries its first scope and each scope added later, in date order. A scope belongs to one request.
- Decisions:
  - [D-845](../decisions.md#phase-2-requirements-september-to-november-2026): A retraining request is a stored, signed record (who, when, summary, scope) with three states.

### P89: LineOfVersions and DatasetVersion (A167)

```mermaid
classDiagram
    LineOfVersions "line [number: Integer] 1" -- "version 0..1" DatasetVersion
```

- Reading: A line has at most one version for each number, in order from v1. A version belongs to one line.
- Decisions:
  - [D-643](../decisions.md#phase-2-requirements-september-to-november-2026): A fresh draw starts a new line of versions with its own name; versions that extend it count up from v1.

### P67: Model and Evaluation (A19)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Model "model 1" -- "evaluations *" Evaluation
```

- Reading: A model has many evaluations. An evaluation is of one model.
- Decisions:
  - [D-161](../decisions.md#phase-2-requirements-september-to-november-2026): Evaluating a model is two use cases: Run the evaluation (ML practitioner) and Review the evaluation (Expert).

### P69: DatasetVersion and Evaluation (A143)

```mermaid
classDiagram
    DatasetVersion "datasetVersion 1" -- "evaluations *" Evaluation
```

- Reading: A dataset version is the ground of many evaluations, and is then never deleted. An evaluation rests on one dataset version.
- Decisions:
  - [D-527](../decisions.md#phase-2-requirements-september-to-november-2026): A dataset version an evaluation rests on is never deleted, as one a training run used.
  - [D-216](../decisions.md#phase-2-requirements-september-to-november-2026): A failed or never-used attempt with nothing pointing at it may be deleted; work done or decided is kept, hidden by status.

### P70: Evaluation and Verdict (A145)

```mermaid
classDiagram
    Evaluation "evaluation 1" -- "verdict 0..1" Verdict
```

- Reading: An evaluation has one verdict once reviewed, or none yet. A verdict judges one evaluation.
- Decisions:
  - [D-161](../decisions.md#phase-2-requirements-september-to-november-2026): Evaluating a model is two use cases: Run the evaluation (ML practitioner) and Review the evaluation (Expert).
  - [D-832](../decisions.md#phase-2-requirements-september-to-november-2026): The first verdict to reach the cloud stays; PACHA tells other experts who is reviewing; nothing is blocked.

### P71: Evaluation and Prediction (A147)

```mermaid
classDiagram
    class Prediction {
        <<abstract>>
    }
    Evaluation "evaluation 1" -- "predictions *" Prediction
```

- Reading: An evaluation keeps every prediction. A prediction belongs to one evaluation.
- Decisions:
  - [D-829](../decisions.md#phase-2-requirements-september-to-november-2026): The evaluation keeps every prediction (crop, five most probable categories, people's answer); C15 stays for training runs.
  - [D-918](../decisions.md#phase-2-requirements-september-to-november-2026): For a detector the evaluation also keeps every box of every test photo with its score.

### P73: AcceptanceTarget and itself (A222)

```mermaid
classDiagram
    AcceptanceTarget "replaces 0..1" -- "replacedBy 0..1" AcceptanceTarget
```

- Reading: A target version replaces the version before it, if there is one, and keeps the line it replaced. A target version is replaced by at most one.
- Kind: analysis pattern: History: superseding versions.
- Decisions:
  - [D-919](../decisions.md#phase-2-requirements-september-to-november-2026): The coordinator changes five acceptance targets, signed and versioned; each evaluation records the targets it was judged on.

### P77: TrainingRun and DatasetVersion (A21)

```mermaid
classDiagram
    TrainingRun "trainingRuns *" -- "datasetVersion 1" DatasetVersion
```

- Reading: A training run trains on one dataset version. A version is used by many runs.
- Decisions:
  - [D-527](../decisions.md#phase-2-requirements-september-to-november-2026): A dataset version an evaluation rests on is never deleted, as one a training run used.

### P183: InferenceRun and Deployment (A137)

```mermaid
classDiagram
    InferenceRun "inferenceRuns *" -- "deployments *" Deployment
```

- Reading: A run may cover several deployments. A deployment is covered by many runs.
- Decisions:
  - [D-394](../decisions.md#phase-2-requirements-september-to-november-2026): Run inference covers deployments, a survey or batches; a busy computer queues the new run.
  - [D-325](../decisions.md#phase-2-requirements-september-to-november-2026): Run inference starts from what to classify: cards, deployments, a survey or batches; a version never uses the model level.

### P184: InferenceRun and Survey (A138)

```mermaid
classDiagram
    InferenceRun "inferenceRuns *" -- "survey 0..1" Survey
```

- Reading: A run may cover one survey. A survey is covered by many runs.
- Decisions:
  - [D-394](../decisions.md#phase-2-requirements-september-to-november-2026): Run inference covers deployments, a survey or batches; a busy computer queues the new run.
  - [D-325](../decisions.md#phase-2-requirements-september-to-november-2026): Run inference starts from what to classify: cards, deployments, a survey or batches; a version never uses the model level.

### P185: InferenceRun and Card (A139)

```mermaid
classDiagram
    InferenceRun "inferenceRuns *" -- "cards *" Card
```

- Reading: A run may cover several cards; the run PACHA starts after an import is named by its card. A card is covered by many runs.
- Decisions:
  - [D-833](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA runs the current models over every card right after its import; each sequence is run once per model version.
  - [D-856](../decisions.md#phase-2-requirements-september-to-november-2026): UC-40 approved: the run after an import is named by its card; runs filter by what they covered; queued and interrupted states.

### P186: InferenceRun and Sequence (A140)

```mermaid
classDiagram
    InferenceRun "inferenceRuns *" -- "coveredSequences *" Sequence
```

- Reading: A run covers the sequences it reached; an interrupted run covers part of its scope. A sequence is covered by many runs; it uses the earliest usual result of each model version ([D-926](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Decisions:
  - [D-833](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA runs the current models over every card right after its import; each sequence is run once per model version.
  - [D-926](../decisions.md#phase-2-requirements-september-to-november-2026): When two results of one model version reach a sequence, the earliest counts and the later stays in the history.
  - [D-601](../decisions.md#phase-2-requirements-september-to-november-2026): When a record reaches the cloud twice, the copy with the earliest stamp counts.

### P205: RetrainingScope and Survey (A164)

```mermaid
classDiagram
    RetrainingScope "retrainingScopes *" -- "surveys *" Survey
```

- Reading: A scope may name several surveys. A survey is named by many scopes.
- Decisions:
  - [D-845](../decisions.md#phase-2-requirements-september-to-november-2026): A retraining request is a stored, signed record (who, when, summary, scope) with three states.

### P206: RetrainingScope and Deployment (A165)

```mermaid
classDiagram
    RetrainingScope "retrainingScopes *" -- "deployments *" Deployment
```

- Reading: A scope may name several deployments. A deployment is named by many scopes.
- Decisions:
  - [D-845](../decisions.md#phase-2-requirements-september-to-november-2026): A retraining request is a stored, signed record (who, when, summary, scope) with three states.

### P63: Detector and Classifier (A133)

```mermaid
classDiagram
    Detector "readsDetector 1" -- "classifiers *" Classifier
```

- Reading: A detector feeds many classifiers with its boxes. A classifier reads the boxes of one detector.
- Decisions:
  - [D-850](../decisions.md#phase-2-requirements-september-to-november-2026): A classifier names the detector whose boxes it reads; each size of a model is a model of its own.
  - [D-920](../decisions.md#phase-2-requirements-september-to-november-2026): An untested public model shows at the organisation's default threshold, marked 'sin probar'; a classifier records the detector it reads.

### P76: Model and TrainingRun (A153)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Model "baseModel 0..1" -- "runsBasedOn *" TrainingRun
```

- Reading: A model is the base of many runs. A run starts from one registered model whose weights remain, or from an architecture.
- Decisions:
  - [D-848](../decisions.md#phase-2-requirements-september-to-november-2026): Training architectures come with PACHA; a run starts from a registered model whose weights remain or from an architecture.
  - [D-888](../decisions.md#phase-2-requirements-september-to-november-2026): A station counts as unseen only if no model in the chain of bases trained or validated on it.
  - [D-847](../decisions.md#phase-2-requirements-september-to-november-2026): A training run may replace the base model's categories with the dataset version's.

### P83: TrainingRun and Epoch (A156)

```mermaid
classDiagram
    TrainingRun "bestOf *" -- "bestEpoch 0..1" Epoch
```

- Reading: A run has one best epoch, chosen on group 2; a continued run may take it from the earlier run. An epoch is the best of its own run, of runs that continue it, or of none.
- Rule: The epoch with the lowest validation loss among its own epochs and those of the run it continues
- Kind: derived association.
- Decisions:
  - [D-119](../decisions.md#phase-11-the-business-model-august-to-september-2026): The best version is kept by early stopping; a single rolling checkpoint is kept for crash recovery.
  - [D-819](../decisions.md#phase-2-requirements-september-to-november-2026): A run chooses its best epoch on the stations of group 2, which it never trains on; group 1 stays untouched.
  - [D-923](../decisions.md#phase-2-requirements-september-to-november-2026): A run continued from a checkpoint keeps its best weights; a configured run holds the checkpoint it continues.

### P90: DatasetVersion and itself (A168)

```mermaid
classDiagram
    DatasetVersion "parent 0..1" -- "extensions *" DatasetVersion
```

- Reading: A version may extend one earlier version, keeping its test stations. A version may be extended by several versions.
- Decisions:
  - [D-216](../decisions.md#phase-2-requirements-september-to-november-2026): A failed or never-used attempt with nothing pointing at it may be deleted; work done or decided is kept, hidden by status.
  - [D-630](../decisions.md#phase-2-requirements-september-to-november-2026): A version that extends an older one keeps its test stations; its model gets a core and an extended score.
  - [D-985](../decisions.md#phase-2-requirements-september-to-november-2026): Fixes made without asking, among them: a version drawn afresh, the first of a new line, has no parent.

### P91: StationPlacement and itself (A227)

```mermaid
classDiagram
    StationPlacement "follows 0..1" -- "followers *" StationPlacement
```

- Reading: A placement may follow another, whose station shares near-identical media with it. A placement is followed by many placements.
- Decisions:
  - [D-556](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA draws a version's held-back stations at random with checks; nobody moves them; the version records the order drawn.

### P179: Model and Station (A212)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Model "modelsThatMaySeeIt *" -- "stationsMayHaveSeen *" Station
```

- Reading: A model may have seen many stations: those it or its bases trained on or chose an epoch on, or those declared at import. A station may have been seen by many models.
- Rule: For a model trained here, the stations of groups 2 to 5 of its version, or every station of a version that holds back none, and the same for each model in its chain of bases; for an imported model, the stations of the declared part of its declared version, or every station when nobody knows
- Kind: derived association.
- Decisions:
  - [D-922](../decisions.md#phase-2-requirements-september-to-november-2026): At import PACHA asks whether the model learned from the organisation's photos, which version and part; a mapping may change later.
  - [D-925](../decisions.md#phase-2-requirements-september-to-november-2026): An evaluation records the job's model in use at its start; stations an imported model may have seen show apart.
  - [D-888](../decisions.md#phase-2-requirements-september-to-november-2026): A station counts as unseen only if no model in the chain of bases trained or validated on it.

### P65: Model and DatasetVersion (A136)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Model "modelsDeclaring *" -- "declaredVersion 0..1" DatasetVersion
```

- Reading: An imported model may declare the version of the organisation's photos it learned from. A version is declared by many imported models.
- Decisions:
  - [D-922](../decisions.md#phase-2-requirements-september-to-november-2026): At import PACHA asks whether the model learned from the organisation's photos, which version and part; a mapping may change later.
  - [D-925](../decisions.md#phase-2-requirements-september-to-november-2026): An evaluation records the job's model in use at its start; stations an imported model may have seen show apart.

### P68: Model and Evaluation (A142)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Model "modelInUse 0..1" -- "evaluationsComparing *" Evaluation
```

- Reading: A model in use is compared against by many evaluations. An evaluation records the model in use for the job at its start, or none.
- Decisions:
  - [D-925](../decisions.md#phase-2-requirements-september-to-november-2026): An evaluation records the job's model in use at its start; stations an imported model may have seen show apart.
  - [D-852](../decisions.md#consensus-and-review): One model in use per job: detector, species model, one per other field; a suggestion counts only once accepted.

### P74: Evaluation and TrainingRun (A152)

```mermaid
classDiagram
    Evaluation "servesEvaluation 0..1" -- "ownRuns *" TrainingRun
```

- Reading: An evaluation trains the models its design B and stress tests need. A run serves one evaluation, or none.
- Decisions:
  - [D-825](../decisions.md#phase-2-requirements-september-to-november-2026): The evaluation trains the models design B and the stress tests need; they serve only its figures.
  - [D-828](../decisions.md#phase-2-requirements-september-to-november-2026): UC-32 approved: stations shown by their part in the split; an interrupted evaluation continues; a cancelled one is discarded.

### P75: Model and TrainingRun (A20)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Model "model 0..1" -- "trainingRun 0..1" TrainingRun
```

- Reading: A model comes from one training run, or from none when imported. A run produces one model, or none when it failed or served an evaluation.
- Decisions:
  - [D-142](../decisions.md#phase-11-the-business-model-august-to-september-2026): Train the model and Run inference gain a failure ending; a failed run records why.

### P81: TrainingRun and itself (A154)

```mermaid
classDiagram
    TrainingRun "continuedFrom 0..1" -- "continuations *" TrainingRun
```

- Reading: A run may continue from another run's checkpoint, keeping its best weights. A run may be continued by several runs.
- Decisions:
  - [D-923](../decisions.md#phase-2-requirements-september-to-november-2026): A run continued from a checkpoint keeps its best weights; a configured run holds the checkpoint it continues.
  - [D-815](../decisions.md#phase-2-requirements-september-to-november-2026): A run stopped by something nobody chose waits Interrupted; 'Reintentar' continues it from its last good checkpoint.
  - [D-816](../decisions.md#phase-2-requirements-september-to-november-2026): A cancelled run ends Failed 'cancelada' and keeps its last checkpoint seven days; a new run may start from it.

### P85: CategoryMetric and TrainingRun (A22)

```mermaid
classDiagram
    CategoryMetric "categoryMetrics *" -- "bestOfRuns *" TrainingRun
```

- Reading: A metric row counts for the runs whose best epoch it belongs to, or for none. A run has one metric row per category: those of its best epoch.
- Derivation: `self.bestEpoch.categoryMetric`
- Kind: derived association.
- Decisions:
  - [D-819](../decisions.md#phase-2-requirements-september-to-november-2026): A run chooses its best epoch on the stations of group 2, which it never trains on; group 1 stays untouched.
  - [D-829](../decisions.md#phase-2-requirements-september-to-november-2026): The evaluation keeps every prediction (crop, five most probable categories, people's answer); C15 stays for training runs.

### P87: Model and RetrainingRequest (A161)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Model "concerns 1" -- "retrainingRequests *" RetrainingRequest
```

- Reading: A model's corrections may trigger many requests. A request concerns the model whose corrections summary it rests on.
- Decisions:
  - [D-844](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA recommends a retrain on two grounds only: a correction rate past its line, or an unknown species reaching 150 crops.
  - [D-927](../decisions.md#phase-2-requirements-september-to-november-2026): The alert line counts suggestions above the accepted threshold; the request is recorded on the summary she read.

### P93: DatasetVersion and RetrainingRequest (A174)

```mermaid
classDiagram
    DatasetVersion "answeringVersions *" -- "retrainingRequest 0..1" RetrainingRequest
```

- Reading: A version may answer one retraining request. A request is answered by the versions that name it, which make it Answered.
- Decisions:
  - [D-845](../decisions.md#phase-2-requirements-september-to-november-2026): A retraining request is a stored, signed record (who, when, summary, scope) with three states.
  - [D-931](../decisions.md#phase-2-requirements-september-to-november-2026): UC-38: a version generated for a retraining request answers it; practitioners and coordinators follow versions.

### P209: DatasetVersion and Deployment (A24)

```mermaid
classDiagram
    DatasetVersion "datasetVersions *" -- "heldBack *" Deployment
```

- Reading: A version holds back many deployments: those at its group 1 stations whose media it holds. A deployment is held back by many versions.
- Rule: The deployments at its group 1 stations whose media it holds
- Kind: derived association.
- Decisions:
  - [D-203](../decisions.md#phase-2-requirements-september-to-november-2026): The test set is the association Dataset version - Deployment, role heldBack, many at both ends.
  - [D-556](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA draws a version's held-back stations at random with checks; nobody moves them; the version records the order drawn.
  - [D-628](../decisions.md#phase-2-requirements-september-to-november-2026): The test holds out whole stations; cross-validation in five groups and two stress tests; 'station' replaces 'location'.

### P243: DatasetVersion and DetectorUse (A240)

```mermaid
classDiagram
    DatasetVersion "datasetVersion 1" -- "detectorUses 1..*" DetectorUse
```

- Reading: A version records each detector and threshold that drew its boxes. A detector use belongs to one version.
- Decisions:
  - [D-965](../decisions.md#consensus-and-review): The detection threshold is a setting of each detector, set by an expert in Set the current model; 0.2 for MegaDetector v6.

### P244: Detector and DetectorUse (A241)

```mermaid
classDiagram
    Detector "detector 1" -- "detectorUses *" DetectorUse
```

- Reading: A detector drew boxes of many versions. A detector use is of one detector.
- Decisions:
  - [D-965](../decisions.md#consensus-and-review): The detection threshold is a setting of each detector, set by an expert in Set the current model; 0.2 for MegaDetector v6.

### P245: CropPrediction and PredictedCategory (A242)

```mermaid
classDiagram
    CropPrediction "prediction 1" -- "topCategories 1..5" PredictedCategory
```

- Reading: A crop prediction keeps its five most probable categories. A predicted category belongs to one crop prediction.
- Decisions:
  - [D-829](../decisions.md#phase-2-requirements-september-to-november-2026): The evaluation keeps every prediction (crop, five most probable categories, people's answer); C15 stays for training runs.

### P246: PredictedCategory and FieldValue (A243)

```mermaid
classDiagram
    PredictedCategory "predictedCategories *" -- "mappedValue 1" FieldValue
```

- Reading: A predicted category names the value its model category mapped to when the evaluation ran. A value is the mapping of many predicted categories.
- Decisions:
  - [D-829](../decisions.md#phase-2-requirements-september-to-november-2026): The evaluation keeps every prediction (crop, five most probable categories, people's answer); C15 stays for training runs.

### P247: Evaluation and Detector (A244)

```mermaid
classDiagram
    Evaluation "evaluationsOnItsBoxes *" -- "detectorInUse 0..1" Detector
```

- Reading: An evaluation of a classifier records the detector in use at its start, whose boxes it reads; a detector's evaluation records none. A detector's boxes are read by many evaluations.
- Decisions:
  - [D-920](../decisions.md#phase-2-requirements-september-to-november-2026): An untested public model shows at the organisation's default threshold, marked 'sin probar'; a classifier records the detector it reads.

### P248: DatasetVersion and Deployment (A245)

```mermaid
classDiagram
    DatasetVersion "versionsScoped *" -- "scopeDeployments *" Deployment
```

- Reading: A version may be generated over several deployments. A deployment is in the scope of many versions.

### P249: DatasetVersion and CardMedium (A246)

```mermaid
classDiagram
    DatasetVersion "versionsExcluding *" -- "excludedMedia *" CardMedium : ExcludedMedium (association class)
```

- Reading: A version records each medium it left out. A medium is left out of many versions.
- Kind: association class ExcludedMedium.
- Decisions:
  - [D-883](../decisions.md#phase-2-requirements-september-to-november-2026): The mark «no público» is a record of its own: any person or vehicle answer or proposal sets it; coordinators lift it.

### P250: HeldMedium and Survey (A247)

```mermaid
classDiagram
    HeldMedium "heldMedia *" -- "surveyWhenSaved 0..1" Survey
```

- Reading: A held medium names the survey it counted in when its version was saved, or none. A survey is named by many held media.
- Decisions:
  - [D-628](../decisions.md#phase-2-requirements-september-to-november-2026): The test holds out whole stations; cross-validation in five groups and two stress tests; 'station' replaces 'location'.

### P251: Epoch and ObservationField (A248)

```mermaid
classDiagram
    Epoch "epochs *" -- "measuredFields *" ObservationField : FieldMetric (association class)
```

- Reading: An epoch measures each field its run learns. A field is measured at many epochs.
- Kind: association class FieldMetric.
- Decisions:
  - [D-819](../decisions.md#phase-2-requirements-september-to-november-2026): A run chooses its best epoch on the stations of group 2, which it never trains on; group 1 stays untouched.

### P252: Epoch and FieldValue (A249)

```mermaid
classDiagram
    Epoch "epochs *" -- "categories *" FieldValue : CategoryMetric (association class)
```

- Reading: An epoch measures many categories, one metric row each. A category is measured at many epochs.
- Kind: association class CategoryMetric.
- Decisions:
  - [D-819](../decisions.md#phase-2-requirements-september-to-november-2026): A run chooses its best epoch on the stations of group 2, which it never trains on; group 1 stays untouched.

### P253: ModelDecision and Person (A250)

```mermaid
classDiagram
    class ModelDecision {
        <<abstract>>
    }
    ModelDecision "decisions *" -- "decidedBy 1" Person
```

- Reading: A decision names the expert who made it. An expert has made many decisions.
- Decisions:
  - [D-207](../decisions.md#phase-2-requirements-september-to-november-2026): Annotator becomes Person; associations record who assigned, who trained, who imported and who accepted.
  - [D-841](../decisions.md#phase-2-requirements-september-to-november-2026): While an expert decides on a model, other experts are told; the first decision to reach the cloud stays.

### P254: DatasetVersion and FieldValue (A251)

```mermaid
classDiagram
    DatasetVersion "versionsDeciding *" -- "decidedCategories *" FieldValue : CategoryDecision (association class)
```

- Reading: A version records what the actor decided for each category she merged, dropped or capped around. A value is decided in many versions.
- Kind: association class CategoryDecision.
- Decisions:
  - [D-526](../decisions.md#phase-2-requirements-september-to-november-2026): A category with fewer than 150 training crops brings a proposed fix; 150 is a setting of the organisation.

## Pairs reviewed in another module

The following table lists the pairs that reach this module and appear on another page:

| Pair | Concepts | Reviewed in |
| --- | --- | --- |
| P174 | ObservationField - Model (A210) | [Annotation](annotation.md#p174-observationfield-and-model-a210) |
| P175 | ObservationField - Model (A211) | [Annotation](annotation.md#p175-observationfield-and-model-a211) |
| P182 | Batch - InferenceRun (A10) | [Annotation](annotation.md#p182-batch-and-inferencerun-a10) |
| P191 | FieldValue - CropPrediction (A149) | [Annotation](annotation.md#p191-fieldvalue-and-cropprediction-a149) |
| P195 | AcceptanceTarget - Species (A224) | [Annotation](annotation.md#p195-acceptancetarget-and-species-a224) |
| P161 | Model - PrioritisedSet (A107) | [Annotation](annotation.md#p161-model-and-prioritisedset-a107) |
| P172 | Model - ModelPrecision (A127) | [Annotation](annotation.md#p172-model-and-modelprecision-a127) |
| P176 | Model - FieldValue (A134) | [Annotation](annotation.md#p176-model-and-fieldvalue-a134) |
| P180 | Proposal - Model (A15) | [Annotation](annotation.md#p180-proposal-and-model-a15) |
| P181 | InferenceRun - Proposal (A17) | [Annotation](annotation.md#p181-inferencerun-and-proposal-a17) |
| P207 | RetrainingScope - ObservationField (A166) | [Annotation](annotation.md#p207-retrainingscope-and-observationfield-a166) |
| P187 | Person - InferenceRun (A141) | [Synchronisation and membership](synchronisation-and-membership.md#p187-person-and-inferencerun-a141) |
