<!-- markdownlint-disable MD013 -- tables, diagrams and one-line paragraphs cannot wrap at 80 characters -->

# Domain model

## Overview

This page maps PACHA's seven modules and links to one page for each. Each module page lists its concepts, its rules and one entry for each pair of related concepts, 255 pairs in all (D-1080). The domain model holds 118 concepts, 244 associations and 11 generalisations, derived from the 49 approved expanded use cases, and the pages follow its division into one chapter for each module (D-1033).

The page also gives the relations with outside systems, the analysis patterns the model applies and the candidate concepts it leaves out.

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
| anticorruption layer | A translation layer that keeps an outside system's model out of a module's own model. | Models and datasets maps each category of a public model onto the organisation's species before the model is registered (K22). |
| conformist | A relation in which a module takes an outside party's model or protocol as it is, because it cannot change it. | PACHA takes RFC 3161 as the time-stamp authorities define it (K26). |
| open-host service | A relation in which a module publishes its data in a public format, a published language, that consumers read without knowing its own model. | Publication and analysis exports Camtrap DP 1.0.2 packages that GBIF can read (K23). |
| Camtrap DP | The Camera Trap Data Package, the standard for exchanging camera-trap data, which PACHA adopts as its published language (D-083, D-084). | A package holds the deployments, media and observations tables with a package descriptor. |
| HPC | A high-performance computer: a cluster that runs large jobs from a queue, often without a screen (D-477). | A university cluster that runs SLURM is an HPC, which PACHA reaches only through a job kit. |
| analysis pattern | A proven arrangement of classes for a modelling problem that recurs. | A person's status follows the Temporal pattern and keeps each change with its arrival. |
| strike | A candidate concept that the conceptual model leaves out, recorded with the rule of the book that excludes it. | S9 keeps records, record files, notary stamps and the outbox out of the model, because they are storage and communication (§8.1). |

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
| K01 | BC2 Synchronisation and membership | BC1 Annotation | Verified records in the order the cloud stamped them, each with its arrival time; people, role grants, specialties, time limits and the taxonomic groups that specialties name. Back: answers, flags, messages and other acts to send, and the verdict on each record. |
| K02 | BC2 Synchronisation and membership | BC3 Models and datasets | Verified records, and transfers of weights, dataset files and job results; the practitioner's own storage account for the job kit. Back: run, model and dataset records to send. |
| K03 | BC2 Synchronisation and membership | BC4 Field register | Verified records, the coordinators' folder and the Epicollect key. Back: camera, station, deployment, survey and visit records. |
| K04 | BC2 Synchronisation and membership | BC5 Media | Media transfers and the provider's hash after upload. Back: card and media records and the files to upload. |
| K05 | BC2 Synchronisation and membership | BC6 Publication and analysis | Who is a coordinator, and the record files an export used. Back: package and licence records. |
| K06 | BC2 Synchronisation and membership | BC7 Desktop shell | The synchronisation task, notices of refused acts and new versions of PACHA. |
| K07 | BC1 Annotation | BC7 Desktop shell | Tasks with progress and time left, notices, the work waiting for each role and measurement events. |
| K08 | BC3 Models and datasets | BC7 Desktop shell | The same four kinds of data. Back: the order of the queue of heavy tasks and the task that holds the hardware, through the Desktop shell's read-only view (D-1059, D-1079). |
| K09 | BC4 Field register | BC7 Desktop shell | The same four kinds of data. |
| K10 | BC5 Media | BC7 Desktop shell | The same four kinds of data. |
| K11 | BC6 Publication and analysis | BC7 Desktop shell | The same four kinds of data. |
| K12 | BC3 Models and datasets | BC1 Annotation | Proposals mapped onto field values, with probabilities, boxes, tracks, model and run; the current model of each job with its thresholds and automated categories; ranking scores and filled boxes. Back: answers at a chosen evidence level, observation fields and values, corrections of the current model's proposals, the batch an inference run covers, the tracks and boxes that crops are cut from, and the stretch of a track to fill. |
| K13 | BC5 Media | BC1 Annotation | Sequences, media with their file states, and which media this computer holds. Back: the media an assignment needs prepared, and the answers that stop a card from regrouping. |
| K14 | BC4 Field register | BC1 Annotation | Surveys, stations and deployments for partition scopes and batch codes, and cameras. Back: the stations where a sensitive species was recorded, which set generalised positions. |
| K15 | BC4 Field register | BC5 Media | The deployment, visit and station of a card. Back: cards and verified copies, which move a deployment to Ingested and then Archived, and the card media that serve as control photos (A50). |
| K16 | BC5 Media | BC3 Models and datasets | Media and sequences for inference, training and evaluation, and the media this computer cannot read. Back: which cards an inference run covered. |
| K17 | BC4 Field register | BC3 Models and datasets | Stations drawn into test groups, and deployments and surveys that scope a dataset or a retraining. |
| K18 | BC1 Annotation | BC6 Publication and analysis | The value of each field at each evidence level, boxes, behaviour spans, individuals, the rule version, sensitive species and the not-public marks. |
| K19 | BC4 Field register | BC6 Publication and analysis | Deployments split at periods without work, exact or generalised stations, surveys, contributors and trap-nights. |
| K20 | BC5 Media | BC6 Publication and analysis | Media with file names and fingerprints, and sequences as Camtrap DP events. |
| K21 | BC3 Models and datasets | BC6 Publication and analysis | Accepted models, per-category thresholds and model names. |

## How the modules meet outside systems

Eight relations join a module to an outside system (K22 to K29). An outside system that PACHA cannot change is either translated through an anticorruption layer or taken as it is, and PACHA publishes its own data as an open-host service. The following table lists each relation with its pattern and what flows:

| Relation | Upstream | Downstream | Pattern | What flows |
| --- | --- | --- | --- | --- |
| K22 | Third-party model publishers, such as MegaDetector and SpeciesNet | BC3 Models and datasets | anticorruption layer | Weights, a declared list of categories and a licence. Models and datasets maps each category onto the organisation's species and observation types, and lists the unmatched ones, before it registers the model. |
| K23 | BC6 Publication and analysis | Camtrap DP consumers, such as GBIF, data repositories and other organisations | open-host service | The deployments, media and observations tables with the package descriptor, in Camtrap DP 1.0.2, with generalised places and no media showing people. |
| K24 | BC6 Publication and analysis | camtrapR users, such as the organisation's R script | open-host service | camtrapR's record table and camera table with its problem periods, with a note that the script must run cameraOperation with hasProblems = TRUE. |
| K25 | Storage providers, Google Drive and OneDrive | BC2 Synchronisation and membership | anticorruption layer | Accounts, files, provider hashes and who can open each folder. File identifiers and permission formats stay out of the module's model. |
| K26 | RFC 3161 time-stamp authorities, such as Sectigo and Certum | BC2 Synchronisation and membership | conformist | Time-stamp tokens over each record file's fingerprint (TC-16). |
| K27 | Time servers: time.windows.com, time.google.com and time.cloudflare.com | BC2 Synchronisation and membership | conformist | The time, which the module cross-checks against the cloud store's replies. |
| K28 | Epicollect5 | BC4 Field register | anticorruption layer | Field entries uploaded or edited since the last read, through the read-only interface, at most 500 entries a request and 5 requests a minute. A saved form mapping translates them. |
| K29 | HPC job queues that run SLURM | BC3 Models and datasets | conformist | An .sbatch script that runs PACHA's own worker. The results return to their run by identifier and checksums. |

## Rules that bind every module

The following rules hold for all seven modules:

- Each module keeps its data in a SQLite file of its own, which only that module writes, so no module can corrupt another's data (D-1057).
- A module reads another's data only through the read-only views of the shared kernel, and the import checker refuses any other read, so each module's model stays its own (D-1038).
- Every act is already a record, so the record is the event: each module that must react subscribes to the record types it needs, whether the record was written here or arrived from another computer (D-1056).
- Each module that reacts to records keeps its checkpoint, catches up from the record files at every start and handles a record twice without effect, so a restart resumes where the module stopped (C52 of D-1079, D-1091).
- The shared kernel holds the record envelope, the verdict, the typed identifiers and the read-only views, and nothing more (D-1038, D-1050).
- Models and datasets keeps its data and rules in the Python core, and the models worker only runs models from job sheets, so the worker never opens a database (D-1058).
- PACHA reads records written by an older version at two levels, so a new version never rewrites a record file (D-1093, D-592). Synchronisation and membership keeps one adapter per old format of the record file, and each module keeps one adapter per old version of each record type it owns.
- The Desktop shell keeps its lists of background work, queue of heavy tasks, notices and measurement log in the Python core, and the Electron window only shows them (D-1059).

## Analysis patterns the model applies

The model applies 9 of the 14 analysis patterns of Object-Oriented Analysis and Design for Information Systems, Chapter 11, and leaves 5 aside. Each pair entry names the pattern it applies. The following table gives, for each pattern, whether the model applies it, where, and why:

| Pattern | Section | Applied | Where | Why or why not |
| --- | --- | --- | --- | --- |
| High cohesion | §11.2 | yes | Visit, EpicollectEntry, Carcass, KeptAnswer, Verdict, FieldConsensusSetting, ControlPhoto, AssignmentClosing, MessageErasure, RequestWithdrawal, AutomationWithdrawal, Discard, TaxonomicGroup, NumberFieldSetting, CardFailure, Answer, Proposal | A concept whose attributes stay empty together, or repeat across its objects, splits off a concept of its own (§11.2). A visit typed by hand has no Epicollect entry, so the entry's id and times leave the visit. |
| Specification class | §11.3 | yes | CameraModel, CameraMake | A specification holds what many objects share, and each object points at it (§11.3). The make Browning and its model describe many cameras. |
| Quantity | §11.4 | no | none | Quantity keeps a number with its unit (§11.4). Each number field keeps one unit for life (D-932), and every other measure has one fixed unit, such as metres for a station's altitude. |
| Measure | §11.5 | yes | Observation, ObservationField, FieldOfASequence | Measure records readings of many phenomena about one subject (§11.5). The subject is a sequence or one of its tracks, the phenomenon an observation field, and each observation one reading. A field of a sequence gathers the readings of one phenomenon on one subject, so «Especie» and «Sexo» of RIV03_R1-0437 are two phenomena of one subject. Organisations add phenomena without code (D-223). |
| Strategy | §11.6 | no | none | Strategy swaps whole algorithms behind one interface (§11.6). PACHA has one consensus rule with parameters (D-272), and the two audit models live inside the calibration (D-739). |
| Composite | §11.7 | no | none | Composite builds wholes from parts of the same kind (§11.7). No PACHA object holds parts of its own kind: each species links to its class, order and family directly (D-293), and S5 strikes a taxon tree. |
| Organisational hierarchy | §11.8 | no | none | This pattern models units inside units (§11.8). No use case gives an organisation sub-units, and roles are flat grants (D-199). |
| Object joining | §11.9 | yes | Merge, Individual, FieldValue | Object joining merges records that turn out to be one thing (§11.9). By superseding, «Oso andino 2» absorbs «Oso andino 3», and an expert can undo it (D-1015); a split or a merge of values works the same way (D-932). |
| Account/transaction | §11.10 | no | none | This pattern moves amounts between balances (§11.10). Nothing in PACHA does: trap-nights and counts are derived from deployments and answers. |
| Range or interval | §11.11 | yes | Deployment, Survey, PeriodWithoutWork, Card, BehaviourSpan, RoleGrant, RetrainingScope, DatasetVersion, BatchMembership, InferenceRun, Visit, NumberFieldSetting | A begin and an end of one span form one Interval value (§11.11). A deployment runs from 15 May 2026 to 8 October 2026, and a batch membership stays open while its sequence remains in the batch. |
| Effectivity | §11.12.1 | yes | RoleGrant, ConsensusRule | Effectivity says when a fact holds (§11.12.1). Sofía Mena's specialist grant holds from 16 October 2026 to 19 April 2027, and a rule version holds from its stamp to the next version's stamp. |
| History | §11.12.2 | yes | ConsensusRule, AcceptanceTarget, Calibration, CameraEvent, ObservationField, FieldValue, Individual, Characteristic, Detector | History keeps the past values of an object or a link (§11.12.2). Each rule version and each target version is an object that replaces the one before (Fig. 11-47), because calibrations, evaluations and acceptances name them. A field, a value, an individual and a characteristic keep their past versions as superseding records (Fig. 11-48, D-580), since nothing names a past one. |
| Temporal | §11.12.3 | yes | Person, ObservationField, A210 | Temporal answers what a value was at a given moment (§11.12.3). PACHA asks whether an expert still held her role when her answer arrived at 10:20 (D-370), and which fields were restricted when andes-2026-v2 was saved (I-44). UC-34 asks since when the current model of a job was set. |
| Bitemporal | §11.12.4 | yes | Observation, Calibration, ConsensusRule, RetrainingRequest, DatasetVersion | Bitemporal keeps two times: when a fact happened and when PACHA learned it (§11.12.4). An answer written offline at 09:50 is judged at its arrival at 10:20 (D-370), and a dataset version reads its labels as known when it was saved (D-524). |

## What the model leaves out

A strike is a candidate concept that the model leaves out, with the rule of the book that excludes it. The module pages list the strikes each module keeps outside the model, such as its records and notices. The following table gives all 31 strikes:

| ID | Candidate | Why the model leaves it out | Basis | Decisions |
| --- | --- | --- | --- | --- |
| S1 | Backup | N1 (§8.1) excludes storage: a backup run writes files to another disk. Partly reversed by BackupPlace and VerifiedCopy, which hold what UC-15 and UC-41 read back. | §8.1 | D-862, D-913 |
| S2 | Synchronisation | N1 (§8.1) excludes storage and communication; every computer derives the same state from the same records (D-235). | §8.1 | D-235, D-587 |
| S3 | Export package | N1 (§8.1) excludes storage: the package is a file. Narrowed by PublishedPackage, which keeps only the version numbers UC-11 reads back. | §8.1 | D-197, D-767 |
| S4 | Media import, Recognition import | No use case reads an import session back as a thing of its own (D-197). Who imported and when sit on the media (A27), on the Epicollect entries of the visits (A193) and, derived, on each card (A195). | §4.8.2 | D-197 |
| S5 | Taxon | Carried as a tree of taxa. Reopened by D-221 and answered by Species, a subclass of FieldValue with its taxonomy columns, not by a taxon tree. | §8.2 | D-221, D-293 |
| S6 | Agreement measurement | One number recomputed from the answers when asked (§8.3); CarriedField.agreement is derived. | §8.3 | D-704 |
| S7 | Analysis result | A value computed from others is a derived attribute, not a thing (§8.2.3); a saved report never changes and is a file. | §8.2.3 | D-204, D-792 |
| S8 | Deployment interval | A deployment is one continuous period (D-198). Partly reversed by PeriodWithoutWork: days a camera did not work inside one deployment (D-648). | §8.2 | D-198, D-648 |
| S9 | Record, Record file, Notary stamp, Notary, Witness record, Bundle, Bundle record, Outbox, Person file, Blanking act, Release record | How facts are stored, sealed and moved between computers: storage and communication (N1). The model keeps the facts; the record envelope carries author and time for every one of them. | §8.1 | D-580, D-587, D-972, D-953 |
| S10 | Computer key, Spare key, Countersignature, Storage client, Client record, Founding record, join code, Founding checklist item, Confidentiality commitment | Identity, trust and access to the store are a security profile, kept out of the domain like an account (§4.2 as G2 applied it). | §8.1 | D-772, D-885, D-954, D-899, D-1004, D-959 |
| S11 | Epicollect connection, Form mapping, Mapped question, Folder mapping, Import doubt, Visit change, Folder name pattern | Communication with other systems and the passing state of an import, such as the form mapping and the pattern of folder names. The domain keeps what stays: Visit, EpicollectEntry, KeptAnswer and CameraSpelling. | §8.1 | D-647, D-652, D-656, D-678 |
| S12 | Background task, Heavy task, Queue of heavy tasks, Computer, Progress record, Partition lock, Checkpoint, Measurement event, Calibration the Clock prepared and nobody accepted | How and where the software runs. Run states stay on the runs, and a checkpoint is a file. What the Clock computes changes nothing until a coordinator accepts it (D-712), so it is task output, not a calibration. The audit made with it is kept (Audit), because its disagreements and its flagged annotators stay when nobody accepts the values (UC-47 V3.2). The Desktop shell module keeps these tasks, their queue and the measurement log, with the notices of S13, in its own file in the Python core (D-1059). | §8.1 | D-577, D-924, D-936, D-535, D-904, D-119, D-712, D-1035, D-1081, D-1080, D-1059 |
| S13 | Review notice, Decision notice, Choice notice, Notice, Begun version, Late act group, Refused act | Messages between computers and screens. A record that fails the arrival check stays in the record history, marked not counted, where a coordinator may count it (D-370); the domain holds an act once it counts. Answers are the exception: a discard or a late count changes whether an answer votes, so Answer keeps that state (D-900). | §8.1 | D-370, D-989, D-900, D-601, D-1035 |
| S14 | Named view, Register notes answer, the open and set-aside sequences of an assignment | Interface state: a saved filter, the reply to a yearly question whose effect is on what it sends to «Papelera», and work never saved as an answer. | §8.1 | D-1010, D-483 |
| S15 | Backup (run), Backup password | S1 stands for the runs and their passwords; BackupPlace and VerifiedCopy keep what the use cases read back. | §8.1 | D-972, D-958, D-864 |
| S16 | Code replacement | A protected station's random code is one attribute of the station (Station.randomCode), not a concept. | §8.3 | - |
| S17 | Category count, Correction summary, Worked without data, Unrecoverable time, Sighting, Deployment group, Conversation, Category line of an evaluation | Values and links computed from others: derived attributes and associations (§8.2.3, §8.4.3). An evaluation's figures per category follow the threshold the expert moves (UC-25 step 2), so PACHA computes them from the predictions; the acceptance records them at the threshold she accepts. | §8.2.3 | D-668, D-981, D-927, D-829, D-450 |
| S18 | Sequence field, Sequence in batch, Version station, Role assignment, Rule version, Specialty, Shown field, Species list, Job | Other names for kept concepts: a sequence field is a FieldOfASequence (C51), a sequence in a batch a BatchMembership (C54) and a version station a StationPlacement (C76). A role assignment is a RoleGrant (C21), a rule version a ConsensusRule (C12), a specialty a TaxonomicGroup (C80), a shown field a ShownField (C81), the species list the species field's values and a job the field of A132. Answer left this strike on 10 November 2026: ruling R1 made it a concept (C112). | §10.2 | D-723, D-768, D-852, D-922, D-1035 |
| S19 | A71 ThreatCategoryProposal – Person (decidedBy) | An accepted proposal names the rule version that took it in (A209), and a rejected one keeps its reason. The coordinator who signed either act is in the record's envelope (D-580). | §8.1 | D-946, D-580 |
| S20 | Report-only figures, such as a batch's night share and expected minutes, or a run's elapsed time | PACHA computes these when it shows them, and no rule reads them. The model lists as derived attributes only the values a rule or an invariant reads, such as an evaluation's four target figures. | §8.2.3 | D-792, D-204 |
| S21 | Invariants I-18, I-21, I-22, I-26, I-28, I-30, I-31, I-32, I-35, I-37, I-38, I-40, I-41, I-42, I-46 and I-56 | The structure now holds each rule. I-26 repeated the state's own derivation. I-30 to I-32 gave way to the subclasses of Assignment and AssignmentClosing, I-38 to the current-model link of each job (A210), and I-40 to Detector and Classifier. I-41 became the derived mark AcceptedCategory.automated, and I-42 gave way to RequestWithdrawal. I-35 described a set PACHA deletes at its first cut (D-868). I-18, I-21 and I-22 gave way to Answer and Proposal, the subclasses of Observation (G8): an answer has one author and no probability, and a proposal has one model and one run. I-46 gave way to the link of a dataset version with Answer (A23). I-28 gave way to the 1..* end of A92 for «at least one field». Its second rule is true only when the batch is made: a batch asks the fields its asked fields depend on wherever they are not Final (D-502, D-510). That rule is a postcondition of accept_partition (§9.4), so the model holds no invariant for it. I-37 gave way to the subclasses of Reliability. I-56 gave way to the qualifier of A167. Their codes are not reused. | §9.3.2; §11.2; §9.1.5 | D-868, D-1035, D-643, D-502, D-510, D-723 |
| S22 | Who signed an act and when, where the model draws no author: a role grant or its removal, a change of a field or a value, the lift of a not-public mark, a deletion, a model's registration | Every record carries its author, its computer's key, the time it was made and the record it supersedes (D-580), and the cloud store stamps its arrival (D-370). The model draws an author or a time only where D-207 named the accountability, where the person takes part in the fact, or where a rule reads them. | §8.1 | D-580, D-370, D-207 |
| S23 | Role, Settings, Organisation settings, Species identified individually, Calibration schedule, Experts' check setting, Weights deletion, Reply opening, Random check, Agreement flag | Facts one attribute or value holds: Role is an enumeration, the settings are attributes of Organisation, and the calibration schedule is one attribute of Organisation. Species.identifiedIndividually, Model.weightsRetired, Answer.replyOpenedAt and ReviewBatch.isExpertsCheck hold the others; a random check is a review reason, and the agreement flag is A118. | §10.2 | D-723, D-399, D-1035 |
| S24 | Sensitive species, Individual version, Detector result, Category mapping, Declared training, Doubt, Translation, Value change, Visit note | Facts folded into an association, a primitive or a pattern: SpeciesConsensusSetting marks the sensitive species, an individual keeps its versions (§11.12.2), a detector result is a proposal, the category mapping is A134, and the declared training is Model.declaredPart with A136. A doubt is a message (A102, A103), a translation lives in MultilingualText, a value change is A198, and a visit note is a KeptAnswer. | §10.2 | D-852, D-922, D-1035 |
| S37 | A226 DatasetVersion – Detector (boxesDrawnBy) and the attribute DatasetVersion.detectionThreshold | A version records each detector and threshold that drew boxes in its scope, with how many sequences each drew (UC-08 postcondition). One link and one threshold held only one of them. DetectorUse (C114) holds each, with A240 and A241. | §9.2.2 | D-965, D-1035 |
| S38 | A150 CropPrediction – FieldValue (topCategories), with the association class PredictedCategory | Two of a crop's five top categories can map to one value (UC-28 V2), and an association class links a pair once (§9.2.2). PredictedCategory became an intermediary concept, with A242 and A243. | §9.2.2 | D-829, D-1035 |
| S39 | The attribute AcceptedCategory.alertLine | A category's alert line moves from month to month with that month's suggestions (UC-34 step 2), so no single value exists to derive (§8.2.3). PACHA computes each month's line when it shows the corrections summary, which strike S17 treats as computed. The flat 15% line of a category with no expected rate stays a rule of UC-34, read from the empty expectedRate. | §8.2.3 | D-843, D-887, D-1035 |
| S40 | The attributes Epoch.macroF1 and Epoch.validationAccuracy | A run may learn several fields, and each field shows its own overall accuracy and macro F1 (UC-31 V2.1). FieldMetric (C116), the association class of A248, holds them per epoch and field; its macro F1 is the average F1 of the epoch's metric rows of the field (UC-31 step 2). | §9.2.2 | D-819, D-1035 |
| S41 | A157 Epoch – CategoryMetric and A158 FieldValue – CategoryMetric | The reading of A157 promised one metric row per epoch and category, and two plain associations allowed several. CategoryMetric became the association class of A249 between Epoch and FieldValue, which links each pair once (§9.2.2). | §9.2.2 | D-819, D-1035 |
| S42 | A28 Acceptance – Person (acceptedBy) and A216 Rejection – Person (rejectedBy) | Both subclasses of ModelDecision named the expert who decided. A250 ModelDecision – Person holds that link once, since the superclass holds what both decisions share (§9.2.1). D-207's link «who accepted a model» is A250 read from an acceptance. | §9.2.1 | D-207, D-1035 |
| S31 | A124 Calibration – DrawingWeight and A125 Person – DrawingWeight | DrawingWeight became the association class of A239 Calibration – Person, which holds one drawing weight per calibration and person (D-709). Two intermediary links allowed several. Their codes are not reused. | §9.2.2 | D-709, D-1035 |
